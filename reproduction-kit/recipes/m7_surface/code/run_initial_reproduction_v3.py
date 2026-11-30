#!/usr/bin/env python3
"""initial reproduction run: published m7 surface predictions vs the model under the normalisation declared in plans.json.

Usage: python -I run_initial-run.py --ckpt <checkpoint_best.pth> --plans <plans.json> --out <dir>

Arms per block, on the cell covered by exactly 8 upstream patches:
  declared normalisation: CTNormalization from plans.json;  per-patch instance z-score;
  the published prediction zarr
Reads only from the open bucket (host allow-list, 2 GB byte cap with pre-flight).
No labels.
"""
import argparse, hashlib, importlib, json, math, os, resource, sys, threading, time
import urllib.error, urllib.parse, urllib.request
import numpy as np

HOST = "vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
BASE = f"https://{HOST}/"
CAP_BYTES = 2_000_000_000
CAP_INFER_S = 3600.0
CAP_WALL_S = 7200.0
CAP_RSS_MB = 13000
CKPT_SHA = "17465b77591b794638e671f1a9f79c4cf1e79821f302e6fc235e3725e5da7d7e"
PATCH = 192
THRESH = 0.2
RUNSTAMP = "20260413222639"
MIN_POS = 1000          # M3: a block counts toward thresholds only if some arm has >= MIN_POS positives
BRIGHT, NEAR_LO, NEAR_HI, DARK = 120.0, 70.0, 105.0, 55.0
SLOTS = ["bright", "near", "bright", "dark", "bright", "near", "bright", "near", "bright", "dark", "bright", "near"]
SCANS = [  # (scroll, CT volume folder = prediction metadata source.volume_name, level)
    ("PHerc0009B", "20260319104112-2.401um-0.3m-77keV-masked.zarr", 2),
    ("PHerc0125", "20250821151825-9.362um-1.2m-113keV-masked.zarr", 0),
    ("PHerc0175A", "20250521115057-8.640um-1.2m-116keV-masked.zarr", 0),
    ("PHerc0343P", "20260304131111-2.215um-0.4m-111keV-masked.zarr", 2),
    ("PHerc0500P2", "20250526151718-2.215um-0.4m-111keV-masked.zarr", 2),
    ("PHerc1447", "20250521151220-8.640um-1.2m-116keV-masked.zarr", 0),
    ("PHerc1545", "20250821151648-9.362um-1.2m-113keV-masked.zarr", 0),
    ("PHercMANBp", "20251216152116-2.399um-0.2m-78keV-masked.zarr", 2),
]
T0 = time.time()


def rss_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def watchdog():
    def run():
        while True:
            time.sleep(10)
            if time.time() - T0 > CAP_WALL_S or rss_mb() > CAP_RSS_MB:
                sys.stderr.write("STOP RULE HIT: total wall or RSS limit\n"); os._exit(3)
    threading.Thread(target=run, daemon=True).start()


class CapReached(Exception):
    pass


class Net:
    """All network access. Host allow-list, byte counter over response bodies, pre-flight."""
    def __init__(self):
        self.bytes = 0; self.requests = 0; self.by_kind = {}

    def get(self, key, worst, kind):
        url = BASE + urllib.parse.quote(key)
        if urllib.parse.urlsplit(url).hostname != HOST:
            raise RuntimeError("host not allowed: " + url)
        if self.bytes + worst > CAP_BYTES:
            raise CapReached(f"byte cap: {self.bytes} + worst-case {worst} > {CAP_BYTES}")
        try:
            r = urllib.request.urlopen(url, timeout=180)
            if urllib.parse.urlsplit(r.geturl()).hostname != HOST:
                raise RuntimeError("redirect off the allow-list: " + r.geturl())
            body = r.read(); ok = True
        except urllib.error.HTTPError as e:
            body = e.read(); ok = False
            if e.code not in (403, 404):
                raise
        self.bytes += len(body); self.requests += 1
        self.by_kind[kind] = self.by_kind.get(kind, 0) + len(body)
        return body if ok else None


class ZArr:
    """Minimal zarr v2 reader (uint8, C order, raw or blosc chunks)."""
    def __init__(self, net, key, kind):
        self.net, self.key, self.kind = net, key.rstrip("/"), kind
        raw = net.get(self.key + "/.zarray", 4096, "meta")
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
        self.cache = {}

    def chunk(self, idx):
        if idx not in self.cache:
            raw = self.net.get(self.key + "/" + self.sep.join(map(str, idx)), self.worst, self.kind)
            if raw is None:
                a = np.full(self.chunks, self.fill, self.dtype)
            else:
                buf = self.codec.decode(raw) if self.codec is not None else raw
                a = np.frombuffer(buf, self.dtype).reshape(self.chunks)
            self.cache[idx] = a
        return self.cache[idx]

    def box(self, lo, hi):
        out = np.empty([h - l for l, h in zip(lo, hi)], self.dtype)
        rng = [range(l // c, (h - 1) // c + 1) for l, h, c in zip(lo, hi, self.chunks)]
        for cz in rng[0]:
            for cy in rng[1]:
                for cx in rng[2]:
                    idx = (cz, cy, cx); a = self.chunk(idx)
                    src, dst = [], []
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


def stratum(m):
    if m > BRIGHT: return "bright"
    if NEAR_LO <= m <= NEAR_HI: return "near"
    if m < DARK: return "dark"
    return None


def dice(a, b):
    s = int(a.sum()) + int(b.sum())
    return 1.0 if s == 0 else 2.0 * int((a & b).sum()) / s


def identity_ok(chk, vol, L):
    """M5 input identity for one scan, from its recorded checks. resolution is stored as a string upstream."""
    try:
        return (chk["volume_name"] == vol and int(chk["resolution"]) == L and chk["disable_tta"] is True
                and float(chk["threshold"]) == THRESH and chk["topo"] is False
                and tuple(chk["ct_shape"]) == tuple(chk["pred_shape"])
                and chk["ct_dtype"] == "uint8" and chk["pred_dtype"] == "uint8"
                and all(c in (s // 8, -(-s // 8)) for c, s in zip(chk["coarse_shape"], chk["ct_shape"]))
                and all(s >= 4 * PATCH for s in chk["ct_shape"]))
    except (KeyError, TypeError, ValueError):
        return False


def classify(rows):
    """Fixed precedence (M2): INCONCLUSIVE -> NOTHING TO REPORT -> REPORT -> PUBLISHED-AGREES-WITH-DECLARED -> MIXED."""
    c = [r for r in rows if r["counted"]]
    br = [r for r in c if r["stratum_fullres"] == "bright"]
    info = {"scored": len(rows), "counted": len(c), "counted_bright": len(br)}
    if len(c) < 6 or len(br) < 2:
        return "INCONCLUSIVE (counts)", info
    best = sum(1 for r in c if max(r["dice_declared_published"], r["dice_zscore_published"]) >= 0.99) / len(c)
    info["runner_valid_fraction"] = best
    if best < 0.80:
        return "INCONCLUSIVE (runner validity)", info
    f_i = sum(1 for r in c if r["dice_declared_published"] >= 0.99) / len(c)
    f_ii = sum(1 for r in c if r["dice_zscore_published"] >= 0.99) / len(c)
    b_i_low = sum(1 for r in br if r["dice_declared_published"] < 0.95) / len(br)
    b_ii_low = sum(1 for r in br if r["dice_zscore_published"] < 0.95) / len(br)
    info.update(frac_i_ge_099=f_i, frac_ii_ge_099=f_ii, bright_frac_i_lt_095=b_i_low, bright_frac_ii_lt_095=b_ii_low)
    if f_i == 1.0:
        return "NOTHING TO REPORT", info
    if f_ii >= 0.80 and b_i_low >= 0.5:
        return "REPORT", info
    if f_i >= 0.80 and b_ii_low >= 0.5:
        return "PUBLISHED-AGREES-WITH-DECLARED", info
    return "MIXED", info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True); ap.add_argument("--plans", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    watchdog()
    res = {"run": "initial reproduction run", "script_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
           "scans": {}, "dropped_scans": [], "blocks": [], "rows": [], "not_reached": []}

    def save():
        res["net"] = dict(bytes=net.bytes, requests=net.requests, by_kind=net.by_kind)
        res["peak_rss_mb"] = rss_mb(); res["wall_s"] = time.time() - T0
        json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)

    net = Net()
    import torch
    from scipy import ndimage
    torch.manual_seed(0); np.random.seed(0); torch.set_num_threads(os.cpu_count() or 4)
    res["env"] = dict(torch=torch.__version__, numpy=np.__version__, threads=torch.get_num_threads())

    # ---- pre-flight: checkpoint identity and safe load (five numpy names; no widening) ----
    h = hashlib.sha256()
    with open(a.ckpt, "rb") as f:
        for blk in iter(lambda: f.read(1 << 24), b""):
            h.update(blk)
    assert h.hexdigest() == CKPT_SHA, "checkpoint sha256 mismatch"
    plans = json.load(open(a.plans)); ip = plans["foreground_intensity_properties_per_channel"]["0"]
    model = build_net(plans)
    with torch.serialization.safe_globals([np.dtype, np._core.multiarray.scalar, np.dtypes.Float32DType,
                                           np.dtypes.Float64DType, np.dtypes.Int64DType]):
        ck = torch.load(a.ckpt, map_location="cpu", weights_only=True)
    model.load_state_dict(ck["network_weights"], strict=True); del ck
    model.decoder.deep_supervision = False; model.eval()
    res["load_mode"] = ("weights_only=True, allowlist: numpy.dtype, numpy._core.multiarray.scalar, "
                        "numpy.dtypes.Float32DType, Float64DType, Int64DType")
    print("checkpoint loaded", flush=True)

    # ---- M5: input identity per scan ----
    S = {}
    for scroll, vol, L in SCANS:
        stamp = vol[:14]
        pred_key = f"{scroll}/representations/predictions/surfaces/{stamp}-surface-{RUNSTAMP}-surface-m7-L{L}-th0.2.zarr"
        try:
            raw = net.get(pred_key + "/metadata.json", 65536, "meta")
            md = json.loads(raw)
            src = md["source"]
            chk = dict(volume_name=src.get("volume_name"), resolution=src.get("resolution"),
                       disable_tta=md["model"].get("disable_tta"),
                       threshold=md["post_processing"].get("threshold_value"),
                       topo=md["post_processing"].get("topo_postprocess"), generated_at=md.get("generated_at"))
            ct = ZArr(net, f"{scroll}/volumes/{vol}/{L}", "ct")
            co = ZArr(net, f"{scroll}/volumes/{vol}/{L + 3}", "probe")
            pr = ZArr(net, pred_key + "/0", "pred")
            chk.update(ct_shape=ct.shape, pred_shape=pr.shape, coarse_shape=co.shape, ct_dtype=str(ct.dtype),
                       pred_dtype=str(pr.dtype), ct_compressor=ct.comp, pred_compressor=pr.comp)
            ok = identity_ok(chk, vol, L)
        except CapReached:
            raise
        except Exception as e:  # any mismatch or missing object drops the scan; no substitution
            chk, ok = {"error": repr(e)}, False
        res["scans"][scroll] = chk
        if ok:
            S[scroll] = dict(ct=ct, co=co, pr=pr, pos=[steps(s) for s in ct.shape], L=L, vol=vol)
        else:
            res["dropped_scans"].append(scroll)
        print("identity", scroll, "OK" if ok else "DROPPED", flush=True)
    save()

    # ---- first step: probe (coarse CT only) and candidates ----
    cands = {}
    for scroll in sorted(S):
        s = S[scroll]; co = s["co"]; Zc, Yc, Xc = co.shape; P = s["pos"]; shape = s["ct"].shape
        pts = [(int(fz * Zc), y, x) for fz in (0.25, 0.5, 0.75)
               for (y, x) in ((Yc // 2 - Yc // 4, Xc // 2), (Yc // 2 + Yc // 4, Xc // 2),
                              (Yc // 2, Xc // 2 - Xc // 4), (Yc // 2, Xc // 2 + Xc // 4))]
        idxs = sorted({tuple(p // c for p, c in zip(pt, co.chunks)) for pt in pts})
        out = []
        for idx in idxs:
            data = co.chunk(idx).astype(np.float32)
            c0 = [i * c for i, c in zip(idx, co.chunks)]                       # coarse origin of the chunk
            c1 = [min(o + c, n) for o, c, n in zip(c0, co.chunks, co.shape)]   # coarse end (valid data)
            f0 = [o * 8 for o in c0]; f1 = [min(e * 8, n) for e, n in zip(c1, shape)]
            ax = []
            for d in range(3):
                ok_d = [(i, P[d][i], P[d][i + 1] + PATCH) for i in range(1, len(P[d]) - 2)
                        if P[d][i] >= f0[d] and P[d][i + 1] + PATCH <= f1[d]]
                ax.append(ok_d)
            for (ia, zl, zh) in ax[0]:
                for (ib, yl, yh) in ax[1]:
                    for (ic, xl, xh) in ax[2]:
                        sl = tuple(slice(l // 8 - o, -(-h // 8) - o) for l, h, o in zip((zl, yl, xl), (zh, yh, xh), c0))
                        v = data[sl]
                        if v.size == 0 or float((v == 0).mean()) >= 0.01:
                            continue
                        m = float(v.mean()); st = stratum(m)
                        if st:
                            out.append(dict(scroll=scroll, grid=(ia, ib, ic), lo=(zl, yl, xl), hi=(zh, yh, xh),
                                            coarse_mean=m, stratum=st))
        cands[scroll] = out
        res["scans"][scroll]["probe"] = dict(
            chunks=idxs, candidates={k: sum(1 for c in out if c["stratum"] == k) for k in ("bright", "near", "dark")})
        print("probe", scroll, res["scans"][scroll]["probe"]["candidates"], flush=True)
    res["probe_bytes"] = net.by_kind.get("probe", 0)
    n_bright = sum(1 for v in cands.values() for c in v if c["stratum"] == "bright")
    if not S:
        res["outcome"] = "NO RESULT: every scan was dropped at the identity check; nothing read, no inference"; save()
        print(json.dumps(res["outcome"])); return
    if n_bright < 2:
        tot = {k: sum(1 for v in cands.values() for c in v if c["stratum"] == k) for k in ("bright", "near", "dark")}
        res["outcome"] = (f"NULL GUARD: {n_bright} bright candidates in {len(S)} probed scans "
                          f"(candidates by stratum: {tot}); no inference run"); save()
        print(json.dumps(res["outcome"])); return

    # ---- block choice: fixed slot order, round-robin over scans by id, median pick (M4) ----
    order = sorted(S); ptr = {k: 0 for k in ("bright", "near", "dark")}; chosen = []

    def overlaps(c, d):
        return c["scroll"] == d["scroll"] and all(c["lo"][i] < d["hi"][i] and d["lo"][i] < c["hi"][i] for i in range(3))

    def pick(st):
        for k in range(len(order)):
            scroll = order[(ptr[st] + k) % len(order)]
            pool = [c for c in cands[scroll] if c["stratum"] == st]
            free = [c for c in pool if not any(overlaps(c, d) for d in chosen)]
            if not free:
                continue
            ms = sorted(c["coarse_mean"] for c in pool); med = ms[(len(ms) - 1) // 2]
            free.sort(key=lambda c: (abs(c["coarse_mean"] - med), c["lo"]))
            ptr[st] = (ptr[st] + k + 1) % len(order)
            return free[0]
        return None

    for slot in SLOTS:
        c = None
        for st in [slot] + [x for x in ("bright", "near") if x != slot]:
            c = pick(st)
            if c:
                break
        if c:
            chosen.append(dict(c, slot=slot))
    res["blocks"] = chosen
    save()
    json.dump(chosen, open(os.path.join(a.out, "blocks.json"), "w"), indent=1)   # written before any inference
    print("blocks chosen:", len(chosen), flush=True)

    # ---- inference and scoring ----
    G = gaussian_map(); cut = float(np.log(THRESH / (1.0 - THRESH)))
    infer_s, max_pass, coding = 0.0, 20.0, {}

    def fwd(x):
        with torch.inference_mode():
            return model(torch.from_numpy(x)[None, None])[0].float().numpy()

    for bi, b in enumerate(chosen):
        if infer_s + 16 * max_pass > CAP_INFER_S:
            res["not_reached"] = [dict(index=i, scroll=c["scroll"], lo=c["lo"], slot=c["slot"], reason="inference cap")
                                  for i, c in enumerate(chosen) if i >= bi]
            break
        s = S[b["scroll"]]; P = s["pos"]; g = b["grid"]; lo, hi = b["lo"], b["hi"]
        try:
            ctx = s["ct"].box(lo, hi)
            cell_lo = [max(P[d][g[d] + 1], P[d][g[d] - 1] + PATCH) for d in range(3)]
            cell_hi = [min(P[d][g[d]] + PATCH, P[d][g[d] + 2]) for d in range(3)]
            pub_raw = s["pr"].box(cell_lo, cell_hi)
        except CapReached as e:
            res["not_reached"] = [dict(index=i, scroll=c["scroll"], lo=c["lo"], slot=c["slot"], reason=str(e))
                                  for i, c in enumerate(chosen) if i >= bi]
            break
        # value coding of the published array, decided per block from the cell actually scored:
        # binary only if every value is in {0, 1} or in {0, 255}; anything else is read as probability * 255
        u = np.unique(pub_raw)
        is_binary = bool(set(u.tolist()) <= {0, 1} or set(u.tolist()) <= {0, 255})
        cd = coding.setdefault(b["scroll"], dict(values_seen=[], binary_blocks=0, probability_blocks=0))
        cd["values_seen"] = sorted(set(cd["values_seen"]) | set(u.tolist()))[:32]
        cd["binary_blocks" if is_binary else "probability_blocks"] += 1
        res["scans"][b["scroll"]]["published_coding"] = cd
        pub = (pub_raw > 0) if is_binary else (pub_raw.astype(np.float32) / 255.0 > THRESH)
        acc = {k: np.zeros((2,) + ctx.shape, np.float32) for k in ("declared_normalisation", "per_patch_zscore")}
        wsum = np.zeros(ctx.shape, np.float32); pstats = []
        for dz in (0, 1):
            for dy in (0, 1):
                for dx in (0, 1):
                    o = [P[d][g[d] + k] - lo[d] for d, k in zip(range(3), (dz, dy, dx))]
                    sl = tuple(slice(x, x + PATCH) for x in o)
                    x = ctx[sl].astype(np.float32)
                    t = time.time()
                    xi = (np.clip(x, ip["percentile_00_5"], ip["percentile_99_5"]) - ip["mean"]) / max(ip["std"], 1e-8)
                    mu, sd = float(x.mean()), float(x.std())
                    xii = (x - mu) / max(sd, 1e-8)
                    t1 = time.time(); acc["declared_normalisation"][(slice(None),) + sl] += fwd(xi.astype(np.float32)) * G
                    t2 = time.time(); acc["per_patch_zscore"][(slice(None),) + sl] += fwd(xii.astype(np.float32)) * G
                    t3 = time.time()
                    wsum[sl] += G
                    infer_s += t3 - t; max_pass = max(max_pass if bi else 0.0, t2 - t1, t3 - t2)
                    pstats.append((round(mu, 2), round(sd, 2)))
        csl = tuple(slice(l - o, h - o) for l, h, o in zip(cell_lo, cell_hi, lo))
        masks = {}
        for k in ("declared_normalisation", "per_patch_zscore"):
            bl = acc[k][(slice(None),) + csl] / (wsum[csl] + 1e-8)
            masks[k] = (bl[1] - bl[0]) > cut
        masks["published_mask"] = pub
        st3 = np.ones((3, 3, 3))
        m_full = float(ctx.mean())
        row = dict(index=bi, scroll=b["scroll"], volume=s["vol"], level=s["L"], slot=b["slot"],
                   context_lo_zyx=list(lo), context_hi_zyx=list(hi), cell_lo_zyx=cell_lo, cell_hi_zyx=cell_hi,
                   cell_voxels=int(pub.size), coarse_mean=b["coarse_mean"], context_mean=m_full,
                   context_std=float(ctx.std()), stratum_fullres=stratum(m_full) or "between",
                   patch_mean_std=pstats,
                   dice_declared_published=dice(masks["declared_normalisation"], masks["published_mask"]), dice_zscore_published=dice(masks["per_patch_zscore"], masks["published_mask"]),
                   dice_declared_zscore=dice(masks["declared_normalisation"], masks["per_patch_zscore"]),
                   published_binary=is_binary,
                   pos={k: int(v.sum()) for k, v in masks.items()},
                   pos_frac={k: float(v.mean()) for k, v in masks.items()},
                   components_26={k: int(ndimage.label(v, structure=st3)[1]) for k, v in masks.items()})
        row["both_empty_all"] = all(v == 0 for v in row["pos"].values())
        row["counted"] = max(row["pos"].values()) >= MIN_POS
        res["rows"].append(row); res["inference_s"] = infer_s
        s["ct"].cache.clear(); s["pr"].cache.clear()
        save()
        print(f"block {bi} {b['scroll']} {row['stratum_fullres']} mean={m_full:.1f} "
              f"D(declared,published)={row['dice_declared_published']:.4f} D(zscore,published)={row['dice_zscore_published']:.4f} D(declared,zscore)={row['dice_declared_zscore']:.4f} "
              f"infer_s={infer_s:.0f} bytes={net.bytes}", flush=True)

    res["outcome"], res["outcome_info"] = classify(res["rows"])
    save()
    print("OUTCOME:", res["outcome"], json.dumps(res["outcome_info"]))


if __name__ == "__main__":
    main()
