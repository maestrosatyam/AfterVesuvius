#!/usr/bin/env python3
"""repeat run: one-command reproduction of initial reproduction run on its 12 fixed blocks, with input hashes, mask hashes and a contrast arm.

Usage (through the launcher, which checks this file's sha256 first):
  python launch_repeat_run.py --script reproduce_repeat_run.py --sha256 <hash> -- \
      --ckpt <checkpoint_best.pth> --plans <plans.json> --blocks blocks.json --out <dir> \
      [--reference result.json] [--expected expected.json] [--quick] [--arms declared_normalisation,per_patch_zscore,block_zscore]

Arms per block, on the cell covered by exactly 8 upstream patches:
  i   CTNormalization from plans.json            ii  per-patch instance z-score
  iii the published prediction zarr (read, not computed)
  iv  contrast: z-score with mean/std of the whole context (about 288^3) instead of per patch
Network: every request goes through ledger/netbudget_v21.py (the shared byte ledger: host allow-list, redirects and
Content-Encoding refused, reserve-before-read byte cap, retries on 429/5xx, ledger file); assert_real_run_env() runs first.
No labels.
"""
import argparse, hashlib, importlib, importlib.metadata as md, json, os, platform, resource, sys, threading, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ledger"))
import netbudget_v21 as nb
import requests

BASE_DEFAULT = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
BASE = BASE_DEFAULT
CAP_BYTES = 1_500_000_000          # repeat run cap
CAP_INFER_S = 5400.0
CAP_WALL_S = 7200.0
CAP_RSS_MB = 13000
CKPT_SHA = "17465b77591b794638e671f1a9f79c4cf1e79821f302e6fc235e3725e5da7d7e"
PLANS_SHA = "5358b6973982815b727384d8ed3d6ef86db047c07ff00d85f8ae390f07c49fbc"
PATCH = 192
THRESH = 0.2
RUNSTAMP = "20260413222639"
RECHECK_MOD = 8                    # CT chunks with sum(index) % 8 == 0 are read twice; every published chunk is read twice
TOL_DICE, TOL_POS = 0.001, 0.001   # REPRODUCED tolerances (fixed before the run)
SPEC_MARGIN, SPEC_MIN_BLOCKS = 0.002, 10
QUICK_BLOCKS = (8, 2, 7)
PINS = {"python": "3.13.18", "torch": "2.15.0+cpu", "numpy": "2.5.5", "scipy": "1.18.1", "numcodecs": "0.17.1",
        "dynamic-network-architectures": "0.4.4", "requests": "2.34.2", "urllib3": "2.8.0"}
SCANS = {  # scroll -> (CT volume folder = prediction metadata source.volume_name, level)
    "PHerc0009B": ("20260319104112-2.401um-0.3m-77keV-masked.zarr", 2),
    "PHerc0125": ("20250821151825-9.362um-1.2m-113keV-masked.zarr", 0),
    "PHerc0175A": ("20250521115057-8.640um-1.2m-116keV-masked.zarr", 0),
    "PHerc0343P": ("20260304131111-2.215um-0.4m-111keV-masked.zarr", 2),
    "PHerc1545": ("20250821151648-9.362um-1.2m-113keV-masked.zarr", 0),
}
IST = None
T0 = time.time()


def ist_now():
    import datetime
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d %H:%M:%S IST")


def rss_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def watchdog():
    def run():
        while True:
            time.sleep(10)
            if time.time() - T0 > CAP_WALL_S or rss_mb() > CAP_RSS_MB:
                sys.stderr.write("STOP RULE HIT: total wall or RSS limit\n"); os._exit(3)
    threading.Thread(target=run, daemon=True).start()


class ChunkChanged(Exception):
    pass


REFUSALS = (nb.CapExceeded, nb.HostNotAllowed, nb.RedirectRefused, nb.ContentEncodingRefused, nb.UnexpectedStatus,
            nb.ShortRead, nb.RetryableStatus, requests.exceptions.RequestException)


def get(key, max_bytes, note):
    """The only network call of this script: one object through netbudget_v21 (None for an absent key)."""
    return nb.fetch(BASE.rstrip("/") + "/" + key, note=note, max_bytes=max_bytes, retries=2)


class ZArr:
    """Minimal zarr v2 reader (uint8, C order, raw or blosc chunks) that records sha256 of every raw chunk body."""
    def __init__(self, key, kind):
        self.key, self.kind = key.rstrip("/"), kind
        raw = get(self.key + "/.zarray", 65536, "meta")
        if raw is None:
            raise RuntimeError("no .zarray at " + self.key)
        m = json.loads(raw); self.meta = m
        self.shape, self.chunks = tuple(m["shape"]), tuple(m["chunks"])
        self.dtype = np.dtype(m["dtype"]); self.sep = m.get("dimension_separator", ".")
        self.fill = m.get("fill_value") or 0; self.comp = m.get("compressor")
        assert m.get("zarr_format") == 2 and m.get("order", "C") == "C" and not m.get("filters"), m
        self.codec = None
        if self.comp is not None:
            import numcodecs
            self.codec = numcodecs.get_codec(self.comp)
        self.worst = int(np.prod(self.chunks)) * self.dtype.itemsize + 65536
        self.cache = {}; self.hashes = {}

    def _name(self, idx):
        return self.key + "/" + self.sep.join(map(str, idx))

    def chunk(self, idx):
        if idx not in self.cache:
            raw = get(self._name(idx), self.worst, self.kind)
            if raw is None:
                a = np.full(self.chunks, self.fill, self.dtype); self.hashes[self._name(idx)] = "ABSENT"
            else:
                self.hashes[self._name(idx)] = hashlib.sha256(raw).hexdigest()
                buf = self.codec.decode(raw) if self.codec is not None else raw
                a = np.frombuffer(buf, self.dtype).reshape(self.chunks)
            self.cache[idx] = a
        return self.cache[idx]

    def recheck(self, select):
        """Read again the cached chunks chosen by select(idx); the body hash must not have changed."""
        n = 0
        for idx in sorted(self.cache):
            if not select(idx):
                continue
            raw = get(self._name(idx), self.worst, self.kind + "_recheck")
            h = "ABSENT" if raw is None else hashlib.sha256(raw).hexdigest()
            if h != self.hashes[self._name(idx)]:
                raise ChunkChanged(f"{self._name(idx)}: {self.hashes[self._name(idx)][:12]} then {h[:12]}")
            n += 1
        return n

    def box(self, lo, hi):
        out = np.empty([h - l for l, h in zip(lo, hi)], self.dtype)
        rng = [range(l // c, (h - 1) // c + 1) for l, h, c in zip(lo, hi, self.chunks)]
        for cz in rng[0]:
            for cy in rng[1]:
                for cx in rng[2]:
                    idx = (cz, cy, cx); a = self.chunk(idx); src, dst = [], []
                    for i in range(3):
                        c0 = idx[i] * self.chunks[i]
                        s0, s1 = max(lo[i], c0), min(hi[i], c0 + self.chunks[i])
                        src.append(slice(s0 - c0, s1 - c0)); dst.append(slice(s0 - lo[i], s1 - lo[i]))
                    out[tuple(dst)] = a[tuple(src)]
        return out


def steps(image_size, patch=PATCH, factor=0.5):
    """nnU-Net sliding-window positions, as villa utils/models/helpers.compute_steps_for_sliding_window."""
    target = max(1, int(patch * factor))
    n = int(np.ceil((image_size - patch) / target)) + 1
    mx = image_size - patch
    act = mx / (n - 1) if n > 1 else 99999999999
    return [min(int(np.round(act * i)), mx) for i in range(n)]


def gaussian_map(patch=PATCH, sigma_scale=8.0):
    from scipy.ndimage import gaussian_filter
    tmp = np.zeros((patch,) * 3, np.float32); tmp[(patch // 2,) * 3] = 1
    g = gaussian_filter(tmp, [patch / sigma_scale] * 3, 0, mode="constant", cval=0)
    g /= max(g.max(), 1e-12)
    return np.clip(g, 0, None)


def build_net(plans):
    arch = plans["configurations"]["3d_fullres"]["architecture"]
    kw = dict(arch["arch_kwargs"])
    for k in arch["_kw_requires_import"]:
        if kw.get(k) is not None:
            mod, name = kw[k].rsplit(".", 1)
            assert mod.startswith("torch.nn"), kw[k]
            kw[k] = getattr(importlib.import_module(mod), name)
    assert arch["network_class_name"] == "dynamic_network_architectures.architectures.unet.ResidualEncoderUNet"
    from dynamic_network_architectures.architectures.unet import ResidualEncoderUNet
    return ResidualEncoderUNet(input_channels=1, num_classes=2, deep_supervision=True, **kw)


def identity_ok(chk, vol, L):
    """M5 input identity for one scan from its recorded checks. resolution is stored as a string upstream."""
    try:
        return (chk["volume_name"] == vol and int(chk["resolution"]) == L and chk["disable_tta"] is True
                and float(chk["threshold"]) == THRESH and chk["topo"] is False
                and tuple(chk["ct_shape"]) == tuple(chk["pred_shape"])
                and chk["ct_dtype"] == "uint8" and chk["pred_dtype"] == "uint8"
                and all(s >= 4 * PATCH for s in chk["ct_shape"]))
    except (KeyError, TypeError, ValueError):
        return False


def dice(a, b):
    s = int(a.sum()) + int(b.sum())
    return 1.0 if s == 0 else 2.0 * int((a & b).sum()) / s


def mask_sha(m):
    return hashlib.sha256(str(m.shape).encode() + np.packbits(m.ravel()).tobytes()).hexdigest()


def env_info():
    cpu = ""
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip(); break
    except OSError:
        pass
    v = {"python": platform.python_version()}
    for p in ("torch", "numpy", "scipy", "numcodecs", "dynamic-network-architectures", "requests", "urllib3"):
        try:
            v[p] = md.version(p)
        except md.PackageNotFoundError:
            v[p] = None
    return dict(versions=v, cpu_model=cpu, cpu_count=os.cpu_count(), system=platform.system(), release=platform.release())


def env_mismatch(info):
    return {k: (PINS[k], info["versions"].get(k)) for k in PINS if info["versions"].get(k) != PINS[k]}


def reproduction_rule(rows, ref_rows, n_blocks_expected):
    """REPRODUCED if all expected blocks are scored and, per block, the three Dice values are within 0.001 of the
    initial reproduction run values and the positive counts of the declared-normalisation and per-patch z-score arms and the published mask within 0.1 %."""
    if len(rows) < n_blocks_expected:
        return "INCOMPLETE", {"scored": len(rows), "expected": n_blocks_expected}
    bad = []
    for r in rows:
        ref = ref_rows[r["index"]]
        for k in ("dice_declared_published", "dice_zscore_published", "dice_declared_zscore"):
            if abs(r[k] - ref[k]) > TOL_DICE:
                bad.append((r["index"], k, r[k], ref[k]))
        for a in ("declared_normalisation", "per_patch_zscore", "published_mask"):
            if abs(r["pos"][a] - ref["pos"][a]) > TOL_POS * max(ref["pos"][a], 1):
                bad.append((r["index"], "pos_" + a, r["pos"][a], ref["pos"][a]))
    return ("REPRODUCED" if not bad else "NOT REPRODUCED"), {"deviations": bad}


def specific_rule(rows, n_blocks_expected):
    """SPECIFIC if Dice(zscore,published) - Dice(blockzscore,published) >= 0.002 on at least 10 of 12 blocks, else NOT SPECIFIC."""
    if len(rows) < n_blocks_expected:
        return "INCOMPLETE", {"scored": len(rows), "expected": n_blocks_expected}
    diffs = [r["dice_zscore_published"] - r["dice_blockzscore_published"] for r in rows]
    n = sum(d >= SPEC_MARGIN for d in diffs)
    return ("SPECIFIC" if n >= SPEC_MIN_BLOCKS else "NOT SPECIFIC"), {"blocks_with_margin": n, "diffs": [round(d, 5) for d in diffs]}


def check_expected(obs, exp):
    """Hash-verified comparison with an expected-output file. Input chunk hashes and published-cell hashes must match
    exactly; arm-mask hashes exactly when the environment fingerprint is equal (else informational); numbers within tolerance."""
    out = {"input_chunks_compared": 0, "input_mismatch": [], "published_cell_mismatch": [], "arm_hash_mismatch": [],
           "arm_hashes_enforced": False, "number_deviations": []}
    for k, h in exp.get("chunk_hashes", {}).items():
        if k in obs["chunk_hashes"]:
            out["input_chunks_compared"] += 1
            if obs["chunk_hashes"][k] != h:
                out["input_mismatch"].append(k)
    same_env = (obs["env"]["versions"] == exp["env"]["versions"] and obs["env"]["cpu_model"] == exp["env"]["cpu_model"])
    out["arm_hashes_enforced"] = bool(same_env)
    eb = {b["index"]: b for b in exp["rows"]}
    for r in obs["rows"]:
        e = eb.get(r["index"])
        if e is None:
            continue
        if r["published_sha"] != e["published_sha"]:
            out["published_cell_mismatch"].append(r["index"])
        for a, h in e["arm_sha"].items():
            if a in r["arm_sha"] and r["arm_sha"][a] != h:
                out["arm_hash_mismatch"].append((r["index"], a))
        for k in ("dice_declared_published", "dice_zscore_published", "dice_declared_zscore"):
            if abs(r[k] - e[k]) > TOL_DICE:
                out["number_deviations"].append((r["index"], k, r[k], e[k]))
    ok = (not out["input_mismatch"] and not out["published_cell_mismatch"] and not out["number_deviations"]
          and (not same_env or not out["arm_hash_mismatch"]) and out["input_chunks_compared"] > 0)
    out["verdict"] = "CHECK PASSED" if ok else "CHECK FAILED"
    return out


def main():
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True); ap.add_argument("--plans", required=True)
    ap.add_argument("--blocks", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--reference"); ap.add_argument("--expected")
    ap.add_argument("--quick", action="store_true"); ap.add_argument("--arms", default=None)
    ap.add_argument("--allow-env-mismatch", action="store_true")
    ap.add_argument("--base", default=BASE_DEFAULT); ap.add_argument("--standin", action="store_true")
    ap.add_argument("--cap", type=int, default=CAP_BYTES)
    a = ap.parse_args(); BASE = a.base
    watchdog()
    arms = (a.arms or ("declared_normalisation,per_patch_zscore" if a.quick else "declared_normalisation,per_patch_zscore,block_zscore")).split(",")
    assert all(x in ("declared_normalisation", "per_patch_zscore", "block_zscore") for x in arms) and "declared_normalisation" in arms and "per_patch_zscore" in arms, arms
    res = {"run": "repeat run", "script_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
           "started": ist_now(), "quick": a.quick, "arms": arms, "rows": [], "not_reached": [], "dropped_scans": [],
           "scans": {}, "chunk_hashes": {}, "outcome": None, "cap_bytes": a.cap, "base": a.base, "standin": a.standin}
    os.makedirs(a.out, exist_ok=True)

    def save():
        if os.path.exists(nb.LEDGER):
            led = json.load(open(nb.LEDGER))
            res["net"] = dict(bytes=led["total_bytes"], requests=led["requests"],
                              by_note={k: dict(bytes=v["bytes"], requests=v["requests"], events=v.get("events", {})) for k, v in led["by_note"].items()})
        res["peak_rss_mb"] = rss_mb(); res["wall_s"] = time.time() - T0
        json.dump(res, open(os.path.join(a.out, "observed.json"), "w"), indent=1)

    # ---- ledger module: configuration, real-run assertion first, one run per output directory ----
    nb.LEDGER_NAME = "repeat-run"; nb.CAP_BYTES = a.cap; nb.LEDGER = os.path.join(a.out, "net_ledger_repeat_run.json")
    nb.CACHE = os.path.join(a.out, "unused_chunk_cache")           # RemoteArray is not used; nothing is cached on disk
    res["module"] = dict(name="netbudget_v21", version=nb.__version__, sha256=hashlib.sha256(open(nb.__file__, "rb").read()).hexdigest())
    try:
        if a.standin:
            assert os.environ.get("NETBUDGET_TEST_HOSTS"), "stand-in mode needs NETBUDGET_TEST_HOSTS"
            res["effective_allow_list"] = sorted(nb.ALLOWED_HOSTS)
        else:
            res["effective_allow_list"] = nb.assert_real_run_env()
    except (RuntimeError, AssertionError) as e:
        res["outcome"] = {"run": "REFUSED: " + str(e)}; save(); print(res["outcome"]); return
    if os.path.exists(nb.LEDGER):
        res["outcome"] = {"run": "REFUSED: a ledger exists in the output directory: one run per directory"}; save(); print(res["outcome"]); return
    save()
    # ---- environment assertion (pins) ----
    info = env_info(); res["env"] = info; mm = env_mismatch(info); res["env_mismatch"] = mm
    if mm and not a.allow_env_mismatch:
        res["outcome"] = {"run": "REFUSED: environment differs from the pins", "mismatch": mm}; save(); print(res["outcome"]); return
    import torch
    from scipy import ndimage
    torch.manual_seed(0); np.random.seed(0); torch.set_num_threads(os.cpu_count() or 4)
    # ---- checkpoint and plans identity, safe load ----
    for path, want, what in ((a.ckpt, CKPT_SHA, "checkpoint"), (a.plans, PLANS_SHA, "plans.json")):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for blk in iter(lambda: f.read(1 << 24), b""):
                h.update(blk)
        assert h.hexdigest() == want, what + " sha256 mismatch"
    plans = json.load(open(a.plans)); ip = plans["foreground_intensity_properties_per_channel"]["0"]
    model = build_net(plans)
    with torch.serialization.safe_globals([np.dtype, np._core.multiarray.scalar, np.dtypes.Float32DType,
                                           np.dtypes.Float64DType, np.dtypes.Int64DType]):
        ck = torch.load(a.ckpt, map_location="cpu", weights_only=True)
    model.load_state_dict(ck["network_weights"], strict=True); del ck
    model.decoder.deep_supervision = False; model.eval()
    res["load_mode"] = "weights_only=True, five allow-listed numpy names"
    print("checkpoint loaded", flush=True)
    # ---- blocks ----
    blocks = json.load(open(a.blocks))
    sel = list(QUICK_BLOCKS) if a.quick else list(range(len(blocks)))
    n_expected = len(sel)
    ref_rows = None
    if a.reference:
        ref_rows = {r["index"]: r for r in json.load(open(a.reference))["rows"]}
    # ---- identity per scan ----
    S = {}
    for scroll in sorted({blocks[i]["scroll"] for i in sel}):
        vol, L = SCANS[scroll]
        pred_key = f"{scroll}/representations/predictions/surfaces/{vol[:14]}-surface-{RUNSTAMP}-surface-m7-L{L}-th0.2.zarr"
        try:
            m = json.loads(get(pred_key + "/metadata.json", 65536, "meta"))
            ct = ZArr(f"{scroll}/volumes/{vol}/{L}", "ct"); pr = ZArr(pred_key + "/0", "pred")
            chk = dict(volume_name=m["source"].get("volume_name"), resolution=m["source"].get("resolution"),
                       disable_tta=m["model"].get("disable_tta"), threshold=m["post_processing"].get("threshold_value"),
                       topo=m["post_processing"].get("topo_postprocess"), generated_at=m.get("generated_at"),
                       ct_shape=ct.shape, pred_shape=pr.shape, ct_dtype=str(ct.dtype), pred_dtype=str(pr.dtype))
            ok = identity_ok(chk, vol, L)
        except Exception as e:                      # any refusal, mismatch or missing object drops the scan; no substitution
            chk, ok = {"error": f"{type(e).__name__}: {str(e)[:200]}"}, False
        res["scans"][scroll] = chk
        if ok:
            S[scroll] = dict(ct=ct, pr=pr, pos=[steps(s) for s in ct.shape], L=L, vol=vol)
        else:
            res["dropped_scans"].append(scroll)
        print("identity", scroll, "OK" if ok else "DROPPED", flush=True)
    save()
    G = gaussian_map(); cut = float(np.log(THRESH / (1.0 - THRESH)))
    infer_s, max_pass = 0.0, 20.0
    cap_hit = False
    n_pass = 8 * len(arms)

    def fwd(x):
        with torch.inference_mode():
            return model(torch.from_numpy(x)[None, None])[0].float().numpy()

    try:
        for bi in sel:
            b = blocks[bi]
            if cap_hit:
                res["not_reached"].append(dict(index=bi, scroll=b["scroll"], reason="byte cap reached earlier")); continue
            if b["scroll"] not in S:
                res["not_reached"].append(dict(index=bi, scroll=b["scroll"], reason="scan dropped at identity check")); continue
            if infer_s + n_pass * max_pass > CAP_INFER_S:
                res["not_reached"].append(dict(index=bi, scroll=b["scroll"], reason="inference cap")); continue
            s = S[b["scroll"]]; P = s["pos"]; g = b["grid"]
            lo = [P[d][g[d]] for d in range(3)]; hi = [P[d][g[d] + 1] + PATCH for d in range(3)]
            if lo != b["lo"] or hi != b["hi"]:
                res["not_reached"].append(dict(index=bi, scroll=b["scroll"], reason="block geometry differs from blocks file")); continue
            try:
                ctx = s["ct"].box(lo, hi)
                cell_lo = [max(P[d][g[d] + 1], P[d][g[d] - 1] + PATCH) for d in range(3)]
                cell_hi = [min(P[d][g[d]] + PATCH, P[d][g[d] + 2]) for d in range(3)]
                pub_raw = s["pr"].box(cell_lo, cell_hi)
                n1 = s["ct"].recheck(lambda idx: sum(idx) % RECHECK_MOD == 0)
                n2 = s["pr"].recheck(lambda idx: True)
            except nb.CapExceeded as e:
                cap_hit = True; res["not_reached"].append(dict(index=bi, scroll=b["scroll"], reason="cap: " + str(e)[:200]))
                s["ct"].cache.clear(); s["pr"].cache.clear(); continue
            except REFUSALS as e:
                res["not_reached"].append(dict(index=bi, scroll=b["scroll"], reason=f"refused by the ledger module: {type(e).__name__}: {str(e)[:200]}"))
                s["ct"].cache.clear(); s["pr"].cache.clear(); continue
            except ChunkChanged as e:
                res["outcome"] = "ABORT: input chunk changed between two reads in this run: " + str(e); res["rows"] = res["rows"]; save()
                print(res["outcome"]); return
            u = set(np.unique(pub_raw).tolist())
            is_binary = bool(u <= {0, 1} or u <= {0, 255})
            pub = (pub_raw > 0) if is_binary else (pub_raw.astype(np.float32) / 255.0 > THRESH)
            ctx_f = ctx.astype(np.float32); ctx_mu, ctx_sd = float(ctx_f.mean()), float(ctx_f.std())
            acc = {k: np.zeros((2,) + ctx.shape, np.float32) for k in arms}; wsum = np.zeros(ctx.shape, np.float32); pst = []
            for dz in (0, 1):
                for dy in (0, 1):
                    for dx in (0, 1):
                        o = [P[d][g[d] + k] - lo[d] for d, k in zip(range(3), (dz, dy, dx))]
                        sl = tuple(slice(x, x + PATCH) for x in o)
                        x = ctx[sl].astype(np.float32)
                        mu, sd = float(x.mean()), float(x.std()); pst.append((round(mu, 2), round(sd, 2)))
                        t = time.time()
                        for k in arms:
                            if k == "declared_normalisation":
                                xin = (np.clip(x, ip["percentile_00_5"], ip["percentile_99_5"]) - ip["mean"]) / max(ip["std"], 1e-8)
                            elif k == "per_patch_zscore":
                                xin = (x - mu) / max(sd, 1e-8)
                            else:
                                xin = (x - ctx_mu) / max(ctx_sd, 1e-8)
                            t1 = time.time(); acc[k][(slice(None),) + sl] += fwd(xin.astype(np.float32)) * G
                            max_pass = max(max_pass if infer_s else 0.0, time.time() - t1)
                        wsum[sl] += G; infer_s += time.time() - t
            csl = tuple(slice(l - o, h - o) for l, h, o in zip(cell_lo, cell_hi, lo))
            masks = {}
            for k in arms:
                bl = acc[k][(slice(None),) + csl] / (wsum[csl] + 1e-8)
                masks[k] = (bl[1] - bl[0]) > cut
            masks["published_mask"] = pub
            st3 = np.ones((3, 3, 3))
            row = dict(index=bi, scroll=b["scroll"], volume=s["vol"], level=s["L"], context_lo_zyx=list(lo), context_hi_zyx=list(hi),
                       cell_lo_zyx=cell_lo, cell_hi_zyx=cell_hi, cell_voxels=int(pub.size), context_mean=float(ctx.mean()),
                       context_std=float(ctx.std()), patch_mean_std=pst, published_binary=is_binary,
                       dice_declared_published=dice(masks["declared_normalisation"], pub), dice_zscore_published=dice(masks["per_patch_zscore"], pub), dice_declared_zscore=dice(masks["declared_normalisation"], masks["per_patch_zscore"]),
                       pos={k: int(v.sum()) for k, v in masks.items()}, pos_frac={k: float(v.mean()) for k, v in masks.items()},
                       components_26={k: int(ndimage.label(v, structure=st3)[1]) for k, v in masks.items()},
                       arm_sha={k: mask_sha(masks[k]) for k in arms}, published_sha=mask_sha(pub),
                       rechecked_chunks={"ct": n1, "pred": n2})
            if "block_zscore" in arms:
                row["dice_blockzscore_published"] = dice(masks["block_zscore"], pub); row["dice_zscore_blockzscore"] = dice(masks["per_patch_zscore"], masks["block_zscore"])
                row["dice_declared_blockzscore"] = dice(masks["declared_normalisation"], masks["block_zscore"])
            res["rows"].append(row); res["inference_s"] = infer_s
            res["chunk_hashes"].update(s["ct"].hashes); res["chunk_hashes"].update(s["pr"].hashes)
            s["ct"].cache.clear(); s["pr"].cache.clear()
            save()
            print(f"block {bi} {b['scroll']} mean={row['context_mean']:.1f} D(declared,published)={row['dice_declared_published']:.4f} "
                  f"D(zscore,published)={row['dice_zscore_published']:.4f}" + (f" D(blockzscore,published)={row['dice_blockzscore_published']:.4f}" if 'iv' in arms else "")
                  + f" infer_s={infer_s:.0f} bytes={nb.total()}", flush=True)
    except nb.CapExceeded as e:
        res["not_reached"].append(dict(reason=str(e)))
    # ---- outcomes by the rules fixed before the run ----
    out = {}
    if ref_rows is not None:
        out["reproduction"], out["reproduction_info"] = reproduction_rule(res["rows"], ref_rows, n_expected)
    else:
        out["reproduction"] = "NOT CHECKED (no reference given)"
    if "block_zscore" in arms:
        out["specific"], out["specific_info"] = specific_rule(res["rows"], n_expected)
    else:
        out["specific"] = "NOT RUN (no contrast arm)"
    if a.expected:
        out["expected_check"] = check_expected(res, json.load(open(a.expected)))
    res["outcome"] = out; res["finished"] = ist_now(); save()
    json.dump(dict(rows=res["rows"], chunk_hashes=res["chunk_hashes"], env=res["env"], arms=arms, quick=a.quick),
              open(os.path.join(a.out, "expected_candidate.json"), "w"), indent=1)
    print("OUTCOME:", json.dumps({k: v for k, v in out.items() if not k.endswith("_info")}))


if __name__ == "__main__":
    main()
