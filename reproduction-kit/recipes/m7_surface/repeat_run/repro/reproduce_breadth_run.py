#!/usr/bin/env python3
"""breadth run: breadth across scans. Does the published m7 mask match per-patch z-score (per-patch z-score arm), the declared normalisation (declared-normalisation arm), or neither,
on one fixed block in each of the 35 remaining scans with a non-mirrored m7 prediction?

Two stages, each a separate launch with its own byte cap and its own ledger:
  --stage probe   no model, no checkpoint. Reads metadata and the coarse CT chunks of all 35 scans, picks one block per scan by the fixed rule,
                  asks the bucket for the size of every object the run will read (HEAD, no body), and writes blocks_breadth_run.json and
                  run_budget.json (derived byte total and the run cap = 1.1 x that total).
  --stage run     reads blocks_breadth_run.json and run_budget.json (both pinned by sha256 on the command line), runs the declared-normalisation and per-patch z-score arms on the chosen
                  blocks, reads the published cell, scores, applies the stage rule. Its cap must equal run_budget.json's run cap.

Usage (through launch_breadth_run.py, which checks the sha256 of this file first):
  python launch_breadth_run.py --stage probe --out DIR --cap 1000000000
  python launch_breadth_run.py --stage run --out DIR --cap <run_cap_bytes> -- --ckpt C --plans P --blocks B --blocks-sha256 H --budget R --budget-sha256 H2

Arms per block, on the cell covered by exactly 8 upstream patches (about 95^3 voxels inside a context of about 288^3):
  i   CTNormalization from plans.json      ii  per-patch instance z-score      iii the published prediction zarr (read, not computed)
Network: every request goes through ledger/netbudget_v21.py (host allow-list, redirects and Content-Encoding refused, reserve-before-read byte cap,
retries on 429/5xx, ledger file); assert_real_run_env() runs first. No labels.
"""
import argparse, hashlib, importlib, importlib.metadata as md, json, math, os, platform, resource, sys, threading, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ledger"))
import netbudget_v21 as nb
import requests

BASE_DEFAULT = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
BASE = BASE_DEFAULT
PROBE_CAP_MAX = 1_000_000_000      # worst case of the probe stage: 35 scans x 12 coarse chunks x 2.1 MB = 0.88 GB plus metadata
RUN_CAP_CEILING = 4_000_000_000    # a derived run cap above this is refused
BUDGET_MARGIN = 1.1                # run cap = 1.1 x derived total, rounded up to the next million bytes
META_ALLOWANCE = 100_000           # per scan in the run stage: metadata.json and two .zarray objects (repeat run: 4.2 KB each)
CAP_INFER_S = 10800.0
CAP_WALL_S = {"probe": 3600.0, "run": 14400.0}
CAP_RSS_MB = 13000
CKPT_SHA = "17465b77591b794638e671f1a9f79c4cf1e79821f302e6fc235e3725e5da7d7e"
PLANS_SHA = "5358b6973982815b727384d8ed3d6ef86db047c07ff00d85f8ae390f07c49fbc"
PATCH = 192
THRESH = 0.2
RUNSTAMP = "20260413222639"
RECHECK_MOD = 8                    # CT chunks with sum(index) % 8 == 0 are read twice; every published chunk is read twice
MIN_POS = 1000                     # a block counts only if some arm has at least this many positive voxels
BRIGHT, NEAR_LO, NEAR_HI, DARK = 120.0, 70.0, 105.0, 55.0
DIST_MAX, MATCH_MIN, RUNNER_MIN_FRAC = 0.95, 0.99, 0.80
PINS = {"python": "3.13.18", "torch": "2.15.0+cpu", "numpy": "2.5.5", "scipy": "1.18.1", "numcodecs": "0.17.1",
        "dynamic-network-architectures": "0.4.4", "requests": "2.34.2", "urllib3": "2.8.0"}
SCANS = [  # (scroll, stamp, level, CT volume folder = prediction metadata source.volume_name), sorted by (scroll, stamp); inputs/breadth_scans.json
    ("PHerc0139", "20250728140407", 0, "20250728140407-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0175B", "20250521125822", 0, "20250521125822-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0191", "20250821151635", 0, "20250821151635-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0211", "20250821151803", 0, "20250821151803-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0257", "20250821151750", 0, "20250821151750-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0268", "20251110183117", 0, "20251110183117-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0306B", "20250521133212", 0, "20250521133212-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0332", "20251211183505", 2, "20251211183505-2.399um-0.2m-78keV-masked.zarr"),
    ("PHerc0343", "20250521140437", 0, "20250521140437-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0358", "20250821151737", 0, "20250821151737-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0483A", "20250521140913", 0, "20250521140913-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0483B", "20251124083638", 0, "20251124083638-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0490A", "20250521151210", 0, "20250521151210-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0490B", "20250521151215", 0, "20250521151215-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0500P2", "20250526151718", 2, "20250526151718-2.215um-0.4m-111keV-masked.zarr"),
    ("PHerc0500P2", "20250820143440", 0, "20250820143440-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0800", "20250521135224", 0, "20250521135224-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc0813", "20250821151723", 0, "20250821151723-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0814", "20250804134230", 0, "20250804134230-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0814", "20260309142202", 2, "20260309142202-2.399um-0.2m-78keV-masked.zarr"),
    ("PHerc0826", "20250821151701", 0, "20250821151701-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0841", "20250821151531", 0, "20250821151531-9.366um-1.2m-113keV-masked.zarr"),
    ("PHerc0841", "20260319124803", 2, "20260319124803-2.403um-0.2m-77keV-masked.zarr"),
    ("PHerc0846A", "20250728152254", 0, "20250728152254-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc0846A", "20260319102732", 2, "20260319102732-2.403um-0.2m-77keV-masked.zarr"),
    ("PHerc0846B", "20250804142305", 0, "20250804142305-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc1203", "20250820131727", 0, "20250820131727-9.362um-1.2m-113keV-masked.zarr"),
    ("PHerc1203", "20260319130212", 2, "20260319130212-2.403um-0.2m-77keV-masked.zarr"),
    ("PHerc1218", "20250521120456", 0, "20250521120456-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc1299", "20260309130042", 2, "20260309130042-2.399um-0.2m-78keV-masked.zarr"),
    ("PHerc1447", "20250521151220", 0, "20250521151220-8.640um-1.2m-116keV-masked.zarr"),
    ("PHerc1451", "20260319101107", 2, "20260319101107-2.399um-0.2m-78keV-masked.zarr"),
    ("PHercMAN5", "20260311104824", 2, "20260311104824-2.399um-0.2m-78keV-masked.zarr"),
    ("PHercMANB", "20260323091048", 2, "20260323091048-2.399um-0.2m-78keV-masked.zarr"),
    ("PHercMANBp", "20251216152116", 2, "20251216152116-2.399um-0.2m-78keV-masked.zarr"),
]
T0 = time.time()
STAGE = "probe"


def ist_now():
    import datetime
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d %H:%M:%S IST")


def rss_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def watchdog():
    def run():
        while True:
            time.sleep(10)
            if time.time() - T0 > CAP_WALL_S[STAGE] or rss_mb() > CAP_RSS_MB:
                sys.stderr.write("STOP RULE HIT: total wall or RSS limit\n"); os._exit(3)
    threading.Thread(target=run, daemon=True).start()


class ChunkChanged(Exception):
    pass


REFUSALS = (nb.CapExceeded, nb.HostNotAllowed, nb.RedirectRefused, nb.ContentEncodingRefused, nb.UnexpectedStatus,
            nb.ShortRead, nb.RetryableStatus, requests.exceptions.RequestException)


def url_of(key):
    return BASE.rstrip("/") + "/" + key


def get(key, max_bytes, note):
    """The only body-reading network call of this script: one object through netbudget_v21 (None for an absent key)."""
    return nb.fetch(url_of(key), note=note, max_bytes=max_bytes, retries=2)


class ZArr:
    """Minimal zarr v2 reader (uint8, C order, raw or blosc chunks) that records sha256 of every raw chunk body."""
    def __init__(self, key, kind):
        self.key, self.kind = key.rstrip("/"), kind
        raw = get(self.key + "/.zarray", 65536, "meta")
        if raw is None:
            raise RuntimeError("no .zarray at " + self.key)
        m = json.loads(raw); self.meta = m
        self.shape, self.chunks = tuple(m["shape"]), tuple(m["chunks"])
        self.dtype = np.dtype(m["dtype"]); self.sep = m.get("dimension_separator", "."); self.fill = m.get("fill_value") or 0
        self.comp = m.get("compressor")
        assert m.get("zarr_format") == 2 and m.get("order", "C") == "C" and not m.get("filters"), m
        self.codec = None
        if self.comp is not None:
            import numcodecs
            self.codec = numcodecs.get_codec(self.comp)
        self.raw_bytes = int(np.prod(self.chunks)) * self.dtype.itemsize
        self.worst = self.raw_bytes + 65536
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

    def chunk_list(self, lo, hi):
        rng = [range(l // c, (h - 1) // c + 1) for l, h, c in zip(lo, hi, self.chunks)]
        return [(cz, cy, cx) for cz in rng[0] for cy in rng[1] for cx in rng[2]]

    def box(self, lo, hi):
        out = np.empty([h - l for l, h in zip(lo, hi)], self.dtype)
        for idx in self.chunk_list(lo, hi):
            a = self.chunk(idx); src, dst = [], []
            for i in range(3):
                c0 = idx[i] * self.chunks[i]
                s0, s1 = max(lo[i], c0), min(hi[i], c0 + self.chunks[i])
                src.append(slice(s0 - c0, s1 - c0)); dst.append(slice(s0 - lo[i], s1 - lo[i]))
            out[tuple(dst)] = a[tuple(src)]
        return out

    def object_size(self, idx):
        """Size in bytes of one chunk object from a HEAD request (no body). Returns (bytes, basis); basis 'head', 'absent' or 'fallback'.
        Fallback (HEAD failed or gave no length): the raw chunk size for an uncompressed array (exact), else the worst-case bound."""
        fb = self.raw_bytes if self.comp is None else self.worst
        try:
            h = nb.head(url_of(self._name(idx)), note="head_" + self.kind)
        except (nb.RedirectRefused, nb.HostNotAllowed):
            raise
        except requests.exceptions.RequestException:
            return fb, "fallback"
        if h["status"] == 200 and h["content_length"] is not None and (h["content_encoding"] in (None, "", "identity")):
            return int(h["content_length"]), "head"
        if h["status"] in (403, 404):
            return 600, "absent"                                   # the error body of an absent chunk is a few hundred bytes
        return fb, "fallback"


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


def identity_ok(chk, vol, L):
    """Input identity for one scan from its recorded checks. resolution is stored as a string upstream."""
    try:
        return (chk["volume_name"] == vol and int(chk["resolution"]) == L and chk["disable_tta"] is True
                and float(chk["threshold"]) == THRESH and chk["topo"] is False
                and tuple(chk["ct_shape"]) == tuple(chk["pred_shape"])
                and chk["ct_dtype"] == "uint8" and chk["pred_dtype"] == "uint8"
                and all(c in (s // 8, -(-s // 8)) for c, s in zip(chk["coarse_shape"], chk["ct_shape"]))
                and all(s >= 4 * PATCH for s in chk["ct_shape"]))
    except (KeyError, TypeError, ValueError):
        return False


def dice(a, b):
    s = int(a.sum()) + int(b.sum())
    return 1.0 if s == 0 else 2.0 * int((a & b).sum()) / s


def mask_sha(m):
    return hashlib.sha256(str(m.shape).encode() + np.packbits(m.ravel()).tobytes()).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 24), b""):
            h.update(blk)
    return h.hexdigest()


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


# ------------------------------------------------------------------ the fixed block rule (probe stage)
def probe_points(coarse_shape):
    Zc, Yc, Xc = coarse_shape
    return [(int(fz * Zc), y, x) for fz in (0.25, 0.5, 0.75)
            for (y, x) in ((Yc // 2 - Yc // 4, Xc // 2), (Yc // 2 + Yc // 4, Xc // 2), (Yc // 2, Xc // 2 - Xc // 4), (Yc // 2, Xc // 2 + Xc // 4))]


def candidates_in_chunk(data, idx, co_chunks, co_shape, shape, P):
    """All blocks (grid triple with one patch before and two after on each axis) whose context lies inside the footprint of one probed
    coarse chunk, with coarse zero fraction below 1 %. Returns dicts with the stratum of the coarse mean."""
    c0 = [i * c for i, c in zip(idx, co_chunks)]
    c1 = [min(o + c, n) for o, c, n in zip(c0, co_chunks, co_shape)]
    f0 = [o * 8 for o in c0]; f1 = [min(e * 8, n) for e, n in zip(c1, shape)]
    ax = []
    for d in range(3):
        ax.append([(i, P[d][i], P[d][i + 1] + PATCH) for i in range(1, len(P[d]) - 2) if P[d][i] >= f0[d] and P[d][i + 1] + PATCH <= f1[d]])
    out = []
    for (ia, zl, zh) in ax[0]:
        for (ib, yl, yh) in ax[1]:
            for (ic, xl, xh) in ax[2]:
                sl = tuple(slice(l // 8 - o, -(-h // 8) - o) for l, h, o in zip((zl, yl, xl), (zh, yh, xh), c0))
                v = data[sl]
                if v.size == 0 or float((v == 0).mean()) >= 0.01:
                    continue
                m = float(v.mean()); st = stratum(m)
                if st:
                    out.append(dict(grid=[ia, ib, ic], lo=[zl, yl, xl], hi=[zh, yh, xh], coarse_mean=m, stratum=st))
    return out


def choose_block(cands):
    """The bright candidate whose coarse mean is the lower median of the bright candidates' coarse means; ties by lowest (z, y, x) of the
    context origin. None when there is no bright candidate."""
    br = [c for c in cands if c["stratum"] == "bright"]
    if not br:
        return None
    ms = sorted(c["coarse_mean"] for c in br); med = ms[(len(ms) - 1) // 2]
    return sorted((c for c in br if c["coarse_mean"] == med), key=lambda c: tuple(c["lo"]))[0]


def cell_of(P, g):
    cell_lo = [max(P[d][g[d] + 1], P[d][g[d] - 1] + PATCH) for d in range(3)]
    cell_hi = [min(P[d][g[d]] + PATCH, P[d][g[d] + 2]) for d in range(3)]
    return cell_lo, cell_hi


def derive_budget(block_sizes, n_scans):
    """block_sizes: per block dict(ct=[(idx_sum, bytes)], pred=[bytes]). Derived total = CT bytes + CT re-read bytes (chunks with sum(idx) % 8 == 0)
    + 2 x published bytes + META_ALLOWANCE per scan; run cap = 1.1 x total rounded up to the next million bytes."""
    per = []
    for b in block_sizes:
        ct = sum(s for _, s in b["ct"]); ct_re = sum(s for i, s in b["ct"] if i % RECHECK_MOD == 0); pr = sum(b["pred"])
        per.append(dict(ct_bytes=ct, ct_recheck_bytes=ct_re, pred_bytes=pr, pred_recheck_bytes=pr, total=ct + ct_re + 2 * pr))
    tot = sum(p["total"] for p in per) + META_ALLOWANCE * n_scans
    cap = int(math.ceil(BUDGET_MARGIN * tot / 1e6) * 1e6)
    return per, tot, cap


# ------------------------------------------------------------------ decision rules (fixed before the run; breadth_run_rules.md)
def block_class(r):
    """DISTINGUISHABLE if Dice(declared,zscore) < 0.95, else INDISTINGUISHABLE (run). Among DISTINGUISHABLE, in this order: agrees with per-patch z-score if Dice(zscore,published) >= 0.99,
    agrees with declared normalisation if Dice(declared,published) >= 0.99, else OTHER."""
    if r["dice_declared_zscore"] >= DIST_MAX:
        return "INDISTINGUISHABLE (run)"
    if r["dice_zscore_published"] >= MATCH_MIN:
        return "agrees with per-patch z-score"
    if r["dice_declared_published"] >= MATCH_MIN:
        return "agrees with declared normalisation"
    return "OTHER"


def stage_outcome(rows):
    """Fixed precedence: INCONCLUSIVE (no counted block) -> INCONCLUSIVE (runner) -> INCONCLUSIVE (no distinguishable block) -> MIXED -> CONSISTENT.
    Blocks with fewer than MIN_POS positive voxels in every arm are listed and not counted."""
    c = [r for r in rows if r["counted"]]
    info = {"scored": len(rows), "counted": len(c), "classes": {}}
    for r in c:
        info["classes"][r["class"]] = info["classes"].get(r["class"], 0) + 1
    if not c:
        return "INCONCLUSIVE (no counted block)", info
    frac = sum(1 for r in c if max(r["dice_declared_published"], r["dice_zscore_published"]) >= MATCH_MIN) / len(c)
    info["runner_valid_fraction"] = frac
    if frac < RUNNER_MIN_FRAC:
        return "INCONCLUSIVE (runner)", info
    dist = [r for r in c if not r["class"].startswith("INDISTINGUISHABLE")]
    info["distinguishable"] = len(dist)
    if not dist:
        return "INCONCLUSIVE (no distinguishable block)", info
    if any(r["class"] in ("agrees with declared normalisation", "OTHER") for r in dist):
        return "MIXED", info
    return "CONSISTENT", info


# ------------------------------------------------------------------ common start-up
def start(a, stage, res):
    """Ledger configuration, real-run assertion, one run per directory, pins. Returns False if the run must stop (outcome already set)."""
    nb.LEDGER_NAME = "breadth_" + stage; nb.CAP_BYTES = a.cap; nb.LEDGER = os.path.join(a.out, f"net_ledger_breadth_{stage}.json")
    nb.CACHE = os.path.join(a.out, "unused_chunk_cache")
    res["module"] = dict(name="netbudget_v21", version=nb.__version__, sha256=hashlib.sha256(open(nb.__file__, "rb").read()).hexdigest())
    try:
        if a.standin:
            assert os.environ.get("NETBUDGET_TEST_HOSTS"), "stand-in mode needs NETBUDGET_TEST_HOSTS"
            res["effective_allow_list"] = sorted(nb.ALLOWED_HOSTS)
        else:
            res["effective_allow_list"] = nb.assert_real_run_env()
    except (RuntimeError, AssertionError) as e:
        res["outcome"] = {"run": "REFUSED: " + str(e)}; return False
    if os.path.exists(nb.LEDGER):
        res["refused_existing"] = True                             # observed_refused.json is written, so the first run's observed.json is not overwritten
        res["outcome"] = {"run": "REFUSED: a ledger exists in the output directory: one run per directory"}; return False
    if stage == "probe" and a.cap > PROBE_CAP_MAX:
        res["outcome"] = {"run": f"REFUSED: probe cap {a.cap} is above the fixed maximum {PROBE_CAP_MAX}"}; return False
    info = env_info(); res["env"] = info; mm = env_mismatch(info); res["env_mismatch"] = mm
    if mm and not a.allow_env_mismatch:
        res["outcome"] = {"run": "REFUSED: environment differs from the pins", "mismatch": mm}; return False
    return True


def scan_checks(scroll, stamp, L, vol, with_coarse):
    """Metadata and array headers of one scan; returns (checks dict, ZArr ct, ZArr coarse or None, ZArr pred)."""
    pred_key = f"{scroll}/representations/predictions/surfaces/{stamp}-surface-{RUNSTAMP}-surface-m7-L{L}-th0.2.zarr"
    m = json.loads(get(pred_key + "/metadata.json", 65536, "meta"))
    ct = ZArr(f"{scroll}/volumes/{vol}/{L}", "ct"); pr = ZArr(pred_key + "/0", "pred")
    co = ZArr(f"{scroll}/volumes/{vol}/{L + 3}", "probe") if with_coarse else None
    chk = dict(volume_name=m["source"].get("volume_name"), resolution=m["source"].get("resolution"),
               disable_tta=m["model"].get("disable_tta"), threshold=m["post_processing"].get("threshold_value"),
               topo=m["post_processing"].get("topo_postprocess"), generated_at=m.get("generated_at"),
               ct_shape=ct.shape, pred_shape=pr.shape, ct_dtype=str(ct.dtype), pred_dtype=str(pr.dtype),
               ct_chunks=ct.chunks, pred_chunks=pr.chunks, ct_compressor=ct.comp, pred_compressor=pr.comp,
               coarse_shape=(co.shape if co else tuple(-(-s // 8) for s in ct.shape)))
    return chk, ct, co, pr


# ------------------------------------------------------------------ stage: probe
def stage_probe(a, res, save):
    blocks, scans, no_bright, dropped, not_probed, sizes_all = [], {}, [], [], [], []
    basis = {"head": 0, "absent": 0, "fallback": 0}
    res.update(scans=scans, no_bright=no_bright, dropped_scans=dropped, not_probed=not_probed, head_basis=basis, status="COMPLETE", probe_chunk_hashes={})
    stop = False
    for k, (scroll, stamp, L, vol) in enumerate(SCANS):
        name = f"{scroll} {stamp}"
        if stop:
            not_probed.append(dict(scan=name, reason="byte cap reached earlier")); continue
        try:
            chk, ct, co, pr = scan_checks(scroll, stamp, L, vol, True)
            if not identity_ok(chk, vol, L):
                scans[name] = dict(chk, identity="FAILED"); dropped.append(dict(scan=name, reason="input identity check failed")); print("identity", name, "DROPPED", flush=True); continue
            P = [steps(s) for s in ct.shape]; Zc, Yc, Xc = co.shape
            idxs = sorted({tuple(p // c for p, c in zip(pt, co.chunks)) for pt in probe_points(co.shape)})
            cands = []
            for idx in idxs:
                cands += candidates_in_chunk(co.chunk(idx).astype(np.float32), idx, co.chunks, co.shape, ct.shape, P)
            ch = choose_block(cands); res["probe_chunk_hashes"].update(co.hashes)
            rec = dict(chk, identity="OK", probe_chunks=[list(i) for i in idxs],
                       candidates={s: sum(1 for c in cands if c["stratum"] == s) for s in ("bright", "near", "dark")})
            scans[name] = rec
            if ch is None:
                no_bright.append(dict(scan=name, verdict="INDISTINGUISHABLE (no bright candidate; not run)")); print("probe", name, rec["candidates"], "no bright candidate", flush=True); continue
            g = ch["grid"]; cell_lo, cell_hi = cell_of(P, g)
            cts = []
            for idx in ct.chunk_list(ch["lo"], ch["hi"]):
                n, b = ct.object_size(idx); basis[b] += 1; cts.append((sum(idx), n))
            prs = []
            for idx in pr.chunk_list(cell_lo, cell_hi):
                n, b = pr.object_size(idx); basis[b] += 1; prs.append(n)
            sizes_all.append(dict(ct=cts, pred=prs))
            blocks.append(dict(scroll=scroll, stamp=stamp, volume=vol, level=L, grid=g, lo=ch["lo"], hi=ch["hi"], cell_lo=cell_lo, cell_hi=cell_hi,
                               coarse_mean=ch["coarse_mean"], n_bright_candidates=rec["candidates"]["bright"], ct_shape=list(ct.shape),
                               pred_shape=list(pr.shape), n_ct_chunks=len(cts), n_pred_chunks=len(prs)))
            print("probe", name, rec["candidates"], "block", g, f"mean={ch['coarse_mean']:.1f}", flush=True)
        except nb.CapExceeded as e:
            res["status"] = "INCOMPLETE"; stop = True; not_probed.append(dict(scan=name, reason="cap: " + str(e)[:200]))
        except (nb.HostNotAllowed, nb.RedirectRefused, nb.ContentEncodingRefused, nb.UnexpectedStatus, nb.ShortRead, nb.RetryableStatus,
                requests.exceptions.RequestException, RuntimeError, ValueError, KeyError, AssertionError) as e:
            dropped.append(dict(scan=name, reason=f"{type(e).__name__}: {str(e)[:200]}")); print("probe", name, "DROPPED", type(e).__name__, flush=True)
        save()
    return blocks, sizes_all


# ------------------------------------------------------------------ stage: run
def stage_run(a, res, save):
    import torch
    from scipy import ndimage
    torch.manual_seed(0); np.random.seed(0); torch.set_num_threads(os.cpu_count() or 4)
    for path, want, what in ((a.ckpt, CKPT_SHA, "checkpoint"), (a.plans, PLANS_SHA, "plans.json")):
        assert file_sha(path) == want, what + " sha256 mismatch"
    plans = json.load(open(a.plans)); ip = plans["foreground_intensity_properties_per_channel"]["0"]
    model = build_net(plans)
    with torch.serialization.safe_globals([np.dtype, np._core.multiarray.scalar, np.dtypes.Float32DType, np.dtypes.Float64DType, np.dtypes.Int64DType]):
        ck = torch.load(a.ckpt, map_location="cpu", weights_only=True)
    model.load_state_dict(ck["network_weights"], strict=True); del ck
    model.decoder.deep_supervision = False; model.eval()
    res["load_mode"] = "weights_only=True, five allow-listed numpy names"
    print("checkpoint loaded", flush=True)
    bl = json.load(open(a.blocks)); blocks = bl["blocks"]
    res["blocks_file"] = dict(sha256=a.blocks_sha256, n_blocks=len(blocks), no_bright=len(bl.get("no_bright", [])), dropped=len(bl.get("dropped_scans", [])))
    S = {}
    for scroll, stamp, L, vol in SCANS:
        if not any(b["scroll"] == scroll and b["stamp"] == stamp for b in blocks):
            continue
        name = f"{scroll} {stamp}"
        try:
            chk, ct, _, pr = scan_checks(scroll, stamp, L, vol, False)
            ok = identity_ok(chk, vol, L)
            for b in blocks:
                if b["scroll"] == scroll and b["stamp"] == stamp and (list(ct.shape) != b["ct_shape"] or list(pr.shape) != b["pred_shape"]):
                    ok = False
        except Exception as e:                      # any refusal, mismatch or missing object drops the scan; no substitution
            chk, ok = {"error": f"{type(e).__name__}: {str(e)[:200]}"}, False
        res["scans"][name] = chk
        if ok:
            S[name] = dict(ct=ct, pr=pr, pos=[steps(s) for s in ct.shape], L=L, vol=vol)
        else:
            res["dropped_scans"].append(name)
        print("identity", name, "OK" if ok else "DROPPED", flush=True)
    save()
    G = gaussian_map(); cut = float(np.log(THRESH / (1.0 - THRESH)))
    infer_s, max_pass, cap_hit = 0.0, 20.0, False

    def fwd(x):
        with torch.inference_mode():
            return model(torch.from_numpy(x)[None, None])[0].float().numpy()

    try:
        for bi, b in enumerate(blocks):
            name = f"{b['scroll']} {b['stamp']}"; tag = dict(index=bi, scan=name)
            if cap_hit:
                res["not_reached"].append(dict(tag, reason="byte cap reached earlier")); continue
            if name not in S:
                res["not_reached"].append(dict(tag, reason="scan dropped at identity check")); continue
            if infer_s + 16 * max_pass > CAP_INFER_S:
                res["not_reached"].append(dict(tag, reason="inference cap")); continue
            s = S[name]; P = s["pos"]; g = b["grid"]
            lo = [P[d][g[d]] for d in range(3)]; hi = [P[d][g[d] + 1] + PATCH for d in range(3)]; cl, ch_ = cell_of(P, g)
            if lo != b["lo"] or hi != b["hi"] or cl != b["cell_lo"] or ch_ != b["cell_hi"]:
                res["not_reached"].append(dict(tag, reason="block geometry differs from blocks file")); continue
            try:
                ctx = s["ct"].box(lo, hi)
                pub_raw = s["pr"].box(cl, ch_)
                n1 = s["ct"].recheck(lambda idx: sum(idx) % RECHECK_MOD == 0)
                n2 = s["pr"].recheck(lambda idx: True)
            except nb.CapExceeded as e:
                cap_hit = True; res["not_reached"].append(dict(tag, reason="cap: " + str(e)[:200]))
                s["ct"].cache.clear(); s["pr"].cache.clear(); continue
            except REFUSALS as e:
                res["not_reached"].append(dict(tag, reason=f"refused by the ledger module: {type(e).__name__}: {str(e)[:200]}"))
                s["ct"].cache.clear(); s["pr"].cache.clear(); continue
            except ChunkChanged as e:
                res["outcome"] = "ABORT: input chunk changed between two reads in this run: " + str(e); save(); print(res["outcome"]); return
            u = set(np.unique(pub_raw).tolist())
            is_binary = bool(u <= {0, 1} or u <= {0, 255})
            pub = (pub_raw > 0) if is_binary else (pub_raw.astype(np.float32) / 255.0 > THRESH)
            acc = {k: np.zeros((2,) + ctx.shape, np.float32) for k in ("declared_normalisation", "per_patch_zscore")}; wsum = np.zeros(ctx.shape, np.float32); pst = []
            for dz in (0, 1):
                for dy in (0, 1):
                    for dx in (0, 1):
                        o = [P[d][g[d] + k] - lo[d] for d, k in zip(range(3), (dz, dy, dx))]
                        sl = tuple(slice(x, x + PATCH) for x in o)
                        x = ctx[sl].astype(np.float32)
                        mu, sd = float(x.mean()), float(x.std()); pst.append((round(mu, 2), round(sd, 2)))
                        t = time.time()
                        for k in ("declared_normalisation", "per_patch_zscore"):
                            if k == "declared_normalisation":
                                xin = (np.clip(x, ip["percentile_00_5"], ip["percentile_99_5"]) - ip["mean"]) / max(ip["std"], 1e-8)
                            else:
                                xin = (x - mu) / max(sd, 1e-8)
                            t1 = time.time(); acc[k][(slice(None),) + sl] += fwd(xin.astype(np.float32)) * G
                            max_pass = max(max_pass if infer_s else 0.0, time.time() - t1)
                        wsum[sl] += G; infer_s += time.time() - t
            csl = tuple(slice(l - o, h - o) for l, h, o in zip(cl, ch_, lo))
            masks = {}
            for k in ("declared_normalisation", "per_patch_zscore"):
                bq = acc[k][(slice(None),) + csl] / (wsum[csl] + 1e-8)
                masks[k] = (bq[1] - bq[0]) > cut
            masks["published_mask"] = pub
            st3 = np.ones((3, 3, 3))
            row = dict(index=bi, scroll=b["scroll"], stamp=b["stamp"], volume=s["vol"], level=s["L"], grid=g, context_lo_zyx=list(lo), context_hi_zyx=list(hi),
                       cell_lo_zyx=cl, cell_hi_zyx=ch_, cell_voxels=int(pub.size), coarse_mean=b["coarse_mean"], n_bright_candidates=b["n_bright_candidates"],
                       context_mean=float(ctx.mean()), context_std=float(ctx.std()), patch_mean_std=pst, published_binary=is_binary,
                       dice_declared_published=dice(masks["declared_normalisation"], pub), dice_zscore_published=dice(masks["per_patch_zscore"], pub), dice_declared_zscore=dice(masks["declared_normalisation"], masks["per_patch_zscore"]),
                       pos={k: int(v.sum()) for k, v in masks.items()}, pos_frac={k: float(v.mean()) for k, v in masks.items()},
                       components_26={k: int(ndimage.label(v, structure=st3)[1]) for k, v in masks.items()},
                       arm_sha={k: mask_sha(masks[k]) for k in ("declared_normalisation", "per_patch_zscore")}, published_sha=mask_sha(pub), rechecked_chunks={"ct": n1, "pred": n2})
            row["counted"] = max(row["pos"].values()) >= MIN_POS
            row["class"] = block_class(row)
            res["rows"].append(row); res["inference_s"] = infer_s
            res["chunk_hashes"].update(s["ct"].hashes); res["chunk_hashes"].update(s["pr"].hashes)
            s["ct"].cache.clear(); s["pr"].cache.clear()
            save()
            print(f"block {bi} {name} mean={row['context_mean']:.1f} D(declared,published)={row['dice_declared_published']:.4f} D(zscore,published)={row['dice_zscore_published']:.4f} "
                  f"D(declared,zscore)={row['dice_declared_zscore']:.4f} {row['class']}{'' if row['counted'] else ' (not counted)'} infer_s={infer_s:.0f} bytes={nb.total()}", flush=True)
    except nb.CapExceeded as e:
        res["not_reached"].append(dict(reason=str(e)))
    out = {}
    out["stage"], out["stage_info"] = stage_outcome(res["rows"])
    out["no_bright_scans"] = len(bl.get("no_bright", [])); out["dropped_in_probe"] = len(bl.get("dropped_scans", []))
    out["blocks_chosen"] = len(blocks); out["blocks_scored"] = len(res["rows"]); out["blocks_not_reached"] = len(res["not_reached"]) + len(res["dropped_scans"])
    res["outcome"] = out; res["finished"] = ist_now(); save()
    json.dump(dict(rows=res["rows"], chunk_hashes=res["chunk_hashes"], env=res["env"]), open(os.path.join(a.out, "expected_candidate.json"), "w"), indent=1)
    print("OUTCOME:", json.dumps({k: v for k, v in out.items() if not k.endswith("_info")}))


def main():
    global BASE, STAGE
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=("probe", "run")); ap.add_argument("--out", required=True)
    ap.add_argument("--cap", type=int, required=True)
    ap.add_argument("--ckpt"); ap.add_argument("--plans"); ap.add_argument("--blocks"); ap.add_argument("--blocks-sha256")
    ap.add_argument("--budget"); ap.add_argument("--budget-sha256")
    ap.add_argument("--allow-env-mismatch", action="store_true")
    ap.add_argument("--base", default=BASE_DEFAULT); ap.add_argument("--standin", action="store_true")
    a = ap.parse_args(); BASE = a.base; STAGE = a.stage
    watchdog()
    res = {"run": "breadth run", "stage": a.stage, "script_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(), "started": ist_now(),
           "rows": [], "not_reached": [], "dropped_scans": [], "scans": {}, "chunk_hashes": {}, "outcome": None, "cap_bytes": a.cap, "base": a.base, "standin": a.standin}
    os.makedirs(a.out, exist_ok=True)
    nb.LEDGER = os.path.join(a.out, f"net_ledger_breadth_{a.stage}.json")

    def save():
        if os.path.exists(nb.LEDGER):
            led = json.load(open(nb.LEDGER))
            res["net"] = dict(bytes=led["total_bytes"], requests=led["requests"],
                              by_note={k: dict(bytes=v["bytes"], requests=v["requests"], events=v.get("events", {})) for k, v in led["by_note"].items()})
        res["peak_rss_mb"] = rss_mb(); res["wall_s"] = time.time() - T0
        json.dump(res, open(os.path.join(a.out, "observed_refused.json" if res.get("refused_existing") else "observed.json"), "w"), indent=1)

    def refuse(msg):
        res["outcome"] = {"run": "REFUSED: " + msg}; save(); print(res["outcome"])

    if a.stage == "run":                              # arguments and pinned inputs are checked before anything is read from the network
        for need in ("ckpt", "plans", "blocks", "blocks_sha256", "budget", "budget_sha256"):
            if not getattr(a, need):
                return refuse(f"--{need.replace('_', '-')} is required for the run stage")
        if file_sha(a.blocks) != a.blocks_sha256:
            return refuse("blocks file sha256 differs from --blocks-sha256")
        if file_sha(a.budget) != a.budget_sha256:
            return refuse("budget file sha256 differs from --budget-sha256")
        bl = json.load(open(a.blocks)); bu = json.load(open(a.budget))
        if bl.get("status") != "COMPLETE" or bu.get("status") != "OK":
            return refuse(f"blocks status {bl.get('status')!r} / budget status {bu.get('status')!r}: not a complete probe")
        if bu.get("blocks_sha256") != a.blocks_sha256:
            return refuse("the budget file was derived from a different blocks file")
        if a.cap != bu["run_cap_bytes"]:
            return refuse(f"--cap {a.cap} differs from the derived run cap {bu['run_cap_bytes']}")
        order = [(b["scroll"], b["stamp"]) for b in bl["blocks"]]
        if order != sorted(order):
            return refuse("blocks are not in (scroll, stamp) order")
        res["budget_file"] = dict(sha256=a.budget_sha256, derived_total=bu["derived_total_bytes"], run_cap_bytes=bu["run_cap_bytes"])
    if not start(a, a.stage, res):
        save(); print(res["outcome"]); return
    save()
    if a.stage == "probe":
        blocks, sizes = stage_probe(a, res, save)
        out = a.out
        per, tot, cap = derive_budget(sizes, len(blocks))
        doc = dict(stage="probe", status=res["status"], n_scans=len(SCANS), blocks=blocks, no_bright=res["no_bright"], dropped_scans=res["dropped_scans"],
                   not_probed=res["not_probed"], probe_chunk_hashes=res["probe_chunk_hashes"], scans={k: dict(candidates=v.get("candidates"), probe_chunks=v.get("probe_chunks"), identity=v.get("identity"))
                                                        for k, v in res["scans"].items()})
        json.dump(doc, open(os.path.join(out, "blocks_breadth_run.json"), "w"), indent=1)       # written before any inference (none happens in this stage)
        bsha = file_sha(os.path.join(out, "blocks_breadth_run.json"))
        status = "OK" if res["status"] == "COMPLETE" and blocks else ("NO BLOCKS" if res["status"] == "COMPLETE" else "INCOMPLETE PROBE")
        if status == "OK" and cap > RUN_CAP_CEILING:
            status = "OVER CEILING"
        bud = dict(status=status, blocks_sha256=bsha, derived_total_bytes=tot, margin=BUDGET_MARGIN, run_cap_bytes=cap, ceiling_bytes=RUN_CAP_CEILING,
                   meta_allowance_per_scan=META_ALLOWANCE, head_basis=res["head_basis"], blocks=[dict(scan=f"{b['scroll']} {b['stamp']}", **p) for b, p in zip(blocks, per)],
                   estimate_inference_s=round(len(blocks) * 16 * 15.9), probe_bytes_counted=res.get("net", {}).get("bytes"))
        json.dump(bud, open(os.path.join(out, "run_budget.json"), "w"), indent=1)
        res["outcome"] = dict(stage="probe", status=status, blocks=len(blocks), no_bright=len(res["no_bright"]), dropped=len(res["dropped_scans"]), not_probed=len(res["not_probed"]),
                              derived_total_bytes=tot, run_cap_bytes=cap, blocks_sha256=bsha, budget_sha256=file_sha(os.path.join(out, "run_budget.json")))
        res["finished"] = ist_now(); save()
        print("OUTCOME:", json.dumps(res["outcome"]))
    else:
        stage_run(a, res, save)


if __name__ == "__main__":
    main()
