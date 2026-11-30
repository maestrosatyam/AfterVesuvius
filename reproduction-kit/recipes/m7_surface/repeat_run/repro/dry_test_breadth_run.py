#!/usr/bin/env python3
"""Offline dry test for breadth run (reproduce_breadth_run.py), its launcher, and their use of the shared ledger module. No bucket, no model weights.

Usage: python -I dry_test_breadth_run.py <repro directory> <inputs/breadth_scans.json>   (the first argument is the directory holding this script; the test writes its result into it: run it on a copy)

Everything runs against a loopback HTTP stand-in server (NETBUDGET_TEST_HOSTS) serving a synthetic bucket of 35 scans (the real scan table), through
ledger/netbudget_v21.py. A stub network returns logits that are a pointwise function of its normalised input, so every arm's mask is known in closed
form; the synthetic scans are of several kinds (published mask = per-patch z-score arm / declared-normalisation arm / neither, arms indistinguishable, no bright candidate, zero-filled,
zero speckle, wrong identity, constant coarse volume for the tie rule). Writes dry_result_breadth_run.json into the breadth run directory;
launch_breadth_run.py --write-manifest reads it.
"""
import hashlib, http.server, importlib.util, json, math, os, shutil, socketserver, subprocess, sys, tempfile, threading, time
import numpy as np
import numcodecs
import torch

D = os.path.abspath(sys.argv[1]); SCANS_JSON = sys.argv[2]
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


# ------------------------------------------------------------------ stand-in server (started before the module is imported)
class Srv:
    def __init__(self):
        self.served = 0; self.hits = []; self.flaky_seen = set(); self.reads = {}
        self.faults = dict(redirect=[], gzip=[], flaky=[], flip_second=False, nohead=False, redirect_head=[])
        self.bucket = None
SRV = Srv(); SRV2 = Srv()


def make_handler(srv):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def _send(self, code, body, hdrs=()):
            self.send_response(code); self.send_header("Content-Length", str(len(body))); self.send_header("Connection", "close")
            for k, v in hdrs: self.send_header(k, v)
            self.end_headers(); self.wfile.write(body); srv.served += len(body)
        def _head(self, code, length, hdrs=()):
            self.send_response(code); self.send_header("Content-Length", str(length)); self.send_header("Connection", "close")
            for k, v in hdrs: self.send_header(k, v)
            self.end_headers()
        def do_HEAD(self):
            key = self.path.lstrip("/"); srv.hits.append("HEAD:" + key); f = srv.faults
            if f["nohead"]: return self._head(405, 0)
            if any(k in key for k in f["redirect_head"]): return self._head(302, 5, [("Location", "/elsewhere/x")])
            body = srv.bucket.serve(key, Srv()) if srv.bucket else None
            if body is None: return self._head(404, 120)
            self._head(200, len(body))
        def do_GET(self):
            key = self.path.lstrip("/"); srv.hits.append(key); f = srv.faults
            chunk_like = not key.endswith((".zarray", "metadata.json"))
            if chunk_like and any(k in key for k in f["redirect"]): return self._send(302, b"moved", [("Location", "/elsewhere/x")])
            if chunk_like and any(k in key for k in f["gzip"]): return self._send(200, os.urandom(3000), [("Content-Encoding", "gzip")])
            if key in f["flaky"] and key not in srv.flaky_seen:
                srv.flaky_seen.add(key); return self._send(503, b"slow")
            body = srv.bucket.serve(key, srv) if srv.bucket else None
            if body is None: return self._send(404, b"<Error/>")
            self._send(200, body)
    return H


class TS(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True; allow_reuse_address = True
    def handle_error(self, request, client_address): pass


S1 = TS(("127.0.0.1", 0), make_handler(SRV)); PORT = S1.server_address[1]; threading.Thread(target=S1.serve_forever, daemon=True).start()
S2 = TS(("127.0.0.1", 0), make_handler(SRV2)); PORT2 = S2.server_address[1]; threading.Thread(target=S2.serve_forever, daemon=True).start()
os.environ["NETBUDGET_TEST_HOSTS"] = f"127.0.0.1:{PORT}"                       # before the module is imported
BASE = f"http://127.0.0.1:{PORT}"

spec = importlib.util.spec_from_file_location("runner", os.path.join(D, "reproduce_breadth_run.py")); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
lspec = importlib.util.spec_from_file_location("launcher", os.path.join(D, "launch_breadth_run.py")); L = importlib.util.module_from_spec(lspec); lspec.loader.exec_module(L)
nb = R.nb
sys.path.insert(0, os.path.join(D, "ledger")); import netbudget_suite as SU
REAL_SCANS = list(R.SCANS)
FAILS, PASSES = [], []


def check(name, cond, detail=""):
    (PASSES if cond else FAILS).append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(detail)[:600]) if detail and not cond else ""), flush=True)


SHAPE = (1536, 1536, 1536); COSHAPE = (192, 192, 192)
KINDS = "ABADNXACTAZABNADYACAXBANTAYDAZCANBA"      # one letter per scan in (scroll, stamp) order
assert len(KINDS) == 35 and all(KINDS.count(k) == n for k, n in dict(A=13, B=4, C=3, D=3, N=4, X=2, T=2, Z=2, Y=2).items()), KINDS
KIND = {(s[0], s[1]): KINDS[i] for i, s in enumerate(REAL_SCANS)}
IDX = {(s[0], s[3]): i for i, s in enumerate(REAL_SCANS)}                  # (scroll, CT volume folder) -> scan index
PARAM = {k: (140.0, 34.0) for k in "ABCTYXNZ"}; PARAM["D"] = (88.0, 80.0)   # fine-level CT: base, half-width of the uniform noise
GAIN = 4.0
XCUT = float(np.log(0.2 / 0.8)) / GAIN
BLOSC = numcodecs.Blosc(cname="zstd", clevel=1, shuffle=1)
PRED_BYTES = {}
CKPT_MU, CKPT_SD = 87.54424285888672, 47.74376678466797


class Bucket:
    def __init__(self, trend=False, bad_identity=(), resolution_as_int=False):
        self.bad, self.res_int = set(bad_identity), resolution_as_int; self.cache = {}

    def kind(self, i): return KINDS[i]

    def coarse_chunk(self, i, idx):
        key = ("co", i, idx)
        if key not in self.cache:
            k = KINDS[i]; rng = np.random.default_rng(int(hashlib.sha256(repr(("co", i, idx)).encode()).hexdigest()[:8], 16))
            z = (idx[0] * 128 + np.arange(128))[:, None, None]; y = (idx[1] * 128 + np.arange(128))[None, :, None]; x = (idx[2] * 128 + np.arange(128))[None, None, :]
            if k in "ABCDX": v = 135.0 + 0.12 * z + 0.08 * y + 0.05 * x + rng.uniform(-8, 8, (128,) * 3)
            elif k == "T": v = np.full((128,) * 3, 150.0)
            elif k == "N": v = 90.0 + rng.uniform(-8, 8, (128,) * 3)
            elif k == "Z": v = np.zeros((128,) * 3)
            else: v = np.where(rng.random((128,) * 3) < 0.03, 0.0, 150.0)          # Y: bright with 3 % zero speckle
            self.cache[key] = np.clip(v, 0, 255).astype(np.uint8)
        return self.cache[key]

    def ct_chunk(self, i, idx):
        key = ("ct", i, idx)
        if key not in self.cache:
            base, hw = PARAM[KINDS[i]]
            rng = np.random.default_rng(int(hashlib.sha256(repr((i, idx)).encode()).hexdigest()[:8], 16))
            self.cache[key] = np.clip(base + rng.uniform(-hw, hw, (128,) * 3), 1, 255).astype(np.uint8)
        return self.cache[key]

    def ct_box(self, i, lo, hi):
        out = np.empty([h - l for l, h in zip(lo, hi)], np.uint8)
        for cz in range(lo[0] // 128, (hi[0] - 1) // 128 + 1):
            for cy in range(lo[1] // 128, (hi[1] - 1) // 128 + 1):
                for cx in range(lo[2] // 128, (hi[2] - 1) // 128 + 1):
                    idx = (cz, cy, cx); a = self.ct_chunk(i, idx); src, dst = [], []
                    for d in range(3):
                        c0 = idx[d] * 128; s0, s1 = max(lo[d], c0), min(hi[d], c0 + 128)
                        src.append(slice(s0 - c0, s1 - c0)); dst.append(slice(s0 - lo[d], s1 - lo[d]))
                    out[tuple(dst)] = a[tuple(src)]
        return out

    def published(self, i, x):
        k = KINDS[i]; x = x.astype(np.float32)
        if k == "B": return (np.clip(x, 0, 212) - CKPT_MU) / CKPT_SD > XCUT                    # declared-normalisation arm in closed form
        if k == "C": return x > 120                                                          # neither arm
        base, hw = PARAM[k]; n = 2.0 * hw
        return (x - (base - 0.5)) / np.sqrt((n * n - 1.0) / 12.0) > XCUT                      # per-patch z-score arm in closed form

    def pred_chunk(self, i, idx):
        key = (i, idx)
        if key not in PRED_BYTES:
            lo = [v * 192 for v in idx]; hi = [l + 192 for l in lo]
            m = self.published(i, self.ct_box(i, lo, hi))
            PRED_BYTES[key] = bytes(BLOSC.encode(np.ascontiguousarray(np.where(m, 255, 0).astype(np.uint8))))
        return PRED_BYTES[key]

    def serve(self, key, srv):
        parts = key.split("/"); scroll = parts[0]
        zarray = lambda shape, chunks, comp: json.dumps(dict(shape=list(shape), chunks=[chunks] * 3, dtype="|u1", fill_value=0, order="C", filters=None,
                                                             dimension_separator="/", compressor=comp, zarr_format=2)).encode()
        if len(parts) < 3: return None
        if parts[1] == "volumes":
            i = IDX.get((scroll, parts[2]))
            if i is None: return None
            lev = int(parts[3]); L0 = REAL_SCANS[i][2]
            if lev not in (L0, L0 + 3): return None
            shape = SHAPE if lev == L0 else COSHAPE
            if parts[4] == ".zarray": return zarray(shape, 128, None)
            idx = tuple(int(p) for p in parts[4:7])
            if any(v >= (12 if lev == L0 else 2) for v in idx): return None                   # outside the chunk grid: absent
            if lev == L0:
                body = self.ct_chunk(i, idx).tobytes(); srv.reads[key] = srv.reads.get(key, 0) + 1
                if srv.faults["flip_second"] and srv.reads[key] == 2 and sum(idx) % 8 == 0:
                    body = bytes([body[0] ^ 1]) + body[1:]
                return body
            return self.coarse_chunk(i, idx).tobytes()
        if parts[1] == "representations":
            stamp = parts[4][:14]
            i = next((j for j, s in enumerate(REAL_SCANS) if s[0] == scroll and s[1] == stamp), None)
            if i is None: return None
            L0 = REAL_SCANS[i][2]
            if key.endswith("metadata.json"):
                vol = REAL_SCANS[i][3] + ("X" if (REAL_SCANS[i][0] in self.bad or KINDS[i] == "X") else "")
                md = dict(generated_at="2026-05-06T00:00:00Z", model=dict(disable_tta=True), post_processing=dict(threshold_value=0.2, topo_postprocess=False),
                          source=dict(volume_name=vol, resolution=(L0 if self.res_int else str(L0))))
                return json.dumps(md).encode()
            if parts[-1] == ".zarray": return zarray(SHAPE, 192, BLOSC.get_config())
            pidx = tuple(int(p) for p in parts[-3:])
            if any(v >= 8 for v in pidx): return None
            return self.pred_chunk(i, pidx)
        return None


def reset_server(bucket=None, **faults):
    SRV.served = 0; SRV.hits.clear(); SRV.flaky_seen.clear(); SRV.reads.clear(); SRV2.served = 0; SRV2.hits.clear()
    SRV.faults = dict(redirect=[], gzip=[], flaky=[], flip_second=False, nohead=False, redirect_head=[]); SRV.faults.update(faults); SRV.bucket = bucket or Bucket()
    SRV2.bucket = SRV.bucket


class StubDecoder: deep_supervision = True


class StubNet:
    decoder = StubDecoder()
    def load_state_dict(self, sd, strict=True): return None
    def eval(self): return self
    def __call__(self, x): return torch.cat([torch.zeros_like(x), GAIN * x], dim=1)


def scan_name(i): return f"{REAL_SCANS[i][0]} {REAL_SCANS[i][1]}"


# ------------------------------------------------------------------ independent expectations (assembled arrays, plain arithmetic)
def expected_block(i, bucket):
    """The block the rule must choose for synthetic scan i, computed on the assembled coarse volume."""
    C = np.zeros(COSHAPE, np.uint8)
    for cz in range(2):
        for cy in range(2):
            for cx in range(2):
                a = bucket.coarse_chunk(i, (cz, cy, cx)); z0, y0, x0 = cz * 128, cy * 128, cx * 128
                C[z0:z0 + 128, y0:y0 + 128, x0:x0 + 128] = a[:COSHAPE[0] - z0, :COSHAPE[1] - y0, :COSHAPE[2] - x0]
    Zc, Yc, Xc = COSHAPE
    pts = [(int(f * Zc), yy, xx) for f in (0.25, 0.5, 0.75) for (yy, xx) in ((Yc // 2 - Yc // 4, Xc // 2), (Yc // 2 + Yc // 4, Xc // 2), (Yc // 2, Xc // 2 - Xc // 4), (Yc // 2, Xc // 2 + Xc // 4))]
    chunks = {tuple(c // 128 for c in p) for p in pts}
    P = [(R.steps(n)) for n in SHAPE]; out = []
    for ia in range(1, len(P[0]) - 2):
        for ib in range(1, len(P[1]) - 2):
            for ic in range(1, len(P[2]) - 2):
                lo = [P[0][ia], P[1][ib], P[2][ic]]; hi = [P[0][ia + 1] + 192, P[1][ib + 1] + 192, P[2][ic + 1] + 192]
                if not any(all(lo[d] >= ch[d] * 1024 and hi[d] <= min((ch[d] + 1) * 128, COSHAPE[d]) * 8 for d in range(3)) for ch in chunks): continue
                v = C[lo[0] // 8:-(-hi[0] // 8), lo[1] // 8:-(-hi[1] // 8), lo[2] // 8:-(-hi[2] // 8)]
                if float((v == 0).mean()) >= 0.01: continue
                m = float(v.mean())
                if m > 120.0: out.append((m, tuple(lo), [ia, ib, ic], hi))
    if not out: return None
    ms = sorted(o[0] for o in out); med = ms[(len(ms) - 1) // 2]
    return sorted((o for o in out if o[0] == med), key=lambda o: o[1])[0]


def expected_bytes(blocks, bucket):
    """Derived total from first principles for a list of (scan index, lo, hi, cell_lo, cell_hi)."""
    tot = 0
    for (i, lo, hi, cl, ch) in blocks:
        cts = [(cz, cy, cx) for cz in range(lo[0] // 128, (hi[0] - 1) // 128 + 1) for cy in range(lo[1] // 128, (hi[1] - 1) // 128 + 1) for cx in range(lo[2] // 128, (hi[2] - 1) // 128 + 1)]
        tot += len(cts) * 2097152 + sum(2097152 for c in cts if sum(c) % 8 == 0)
        prs = [(a, b, c) for a in range(cl[0] // 192, (ch[0] - 1) // 192 + 1) for b in range(cl[1] // 192, (ch[1] - 1) // 192 + 1) for c in range(cl[2] // 192, (ch[2] - 1) // 192 + 1)]
        tot += 2 * sum(len(bucket.pred_chunk(i, c)) for c in prs)
    return tot


def ledger_events(res):
    ev = {}
    for v in res.get("net", {}).get("by_note", {}).values():
        for k, n in v.get("events", {}).items(): ev[k] = ev.get(k, 0) + n
    return ev


# ------------------------------------------------------------------ case runners
def run_probe(name, extra=None, cap=1_000_000_000, bucket=None, faults=None, base=None, standin=True, out=None, scans=None, prep=None):
    out = out or tempfile.mkdtemp(prefix="breadth_probe_"); os.makedirs(out, exist_ok=True)
    keep = R.SCANS; R.SCANS = scans if scans is not None else REAL_SCANS
    reset_server(bucket, **(faults or {}))
    argv = sys.argv; sys.argv = ["probe", "--stage", "probe", "--out", out, "--cap", str(cap), "--base", base or BASE] + (["--standin"] if standin else []) + (extra or [])
    if prep: prep(out)
    t = time.time(); err = None
    try: R.main()
    except Exception:
        import traceback; err = traceback.format_exc()
    finally:
        sys.argv = argv; R.SCANS = keep
    o = os.path.join(out, "observed.json"); res = json.load(open(o)) if os.path.exists(o) else {}
    print(f"--- probe case {name}: status={res.get('status')} blocks={len(json.load(open(os.path.join(out, 'blocks_breadth_run.json'))).get('blocks', [])) if os.path.exists(os.path.join(out, 'blocks_breadth_run.json')) else None} "
          f"ledger={res.get('net', {}).get('bytes')} served={SRV.served} {time.time() - t:.0f}s outcome={json.dumps(res.get('outcome'))[:200]}", flush=True)
    if err: print(err)
    return res, err, out


def run_stage(name, probe_out, extra=None, bucket=None, faults=None, base=None, standin=True, scans=None, blocks=None, budget=None, cap=None, sha_blocks=None, sha_budget=None, out=None, skip=()):
    out = out or tempfile.mkdtemp(prefix="breadth_run_"); os.makedirs(out, exist_ok=True)
    blocks = blocks or os.path.join(probe_out, "blocks_breadth_run.json"); budget = budget or os.path.join(probe_out, "run_budget.json")
    cap = cap if cap is not None else json.load(open(budget))["run_cap_bytes"]
    ck = os.path.join(out, "c.pth"); open(ck, "wb").write(b"dummy")
    plans = os.path.join(out, "p.json"); json.dump({"foreground_intensity_properties_per_channel": {"0": {
        "mean": CKPT_MU, "std": CKPT_SD, "percentile_00_5": 0.0, "percentile_99_5": 212.0}}}, open(plans, "w"))
    R.CKPT_SHA = hashlib.sha256(b"dummy").hexdigest(); R.PLANS_SHA = hashlib.sha256(open(plans, "rb").read()).hexdigest()
    R.build_net = lambda p: StubNet()
    keep = R.SCANS; R.SCANS = scans if scans is not None else REAL_SCANS
    real_load = torch.load; torch.load = lambda *a, **k: {"network_weights": {}}
    reset_server(bucket, **(faults or {}))
    args = ["--ckpt", ck, "--plans", plans, "--blocks", blocks, "--blocks-sha256", sha_blocks or R.file_sha(blocks), "--budget", budget, "--budget-sha256", sha_budget or R.file_sha(budget)]
    for s_ in skip:
        j = args.index(s_); del args[j:j + 2]
    argv = sys.argv; sys.argv = ["run", "--stage", "run", "--out", out, "--cap", str(cap), "--base", base or BASE] + (["--standin"] if standin else []) + args + (extra or [])
    t = time.time(); err = None
    try: R.main()
    except Exception:
        import traceback; err = traceback.format_exc()
    finally:
        sys.argv = argv; torch.load = real_load; R.SCANS = keep
    o = os.path.join(out, "observed.json"); res = json.load(open(o)) if os.path.exists(o) else {}
    print(f"--- run case {name}: rows={len(res.get('rows', []))} not_reached={len(res.get('not_reached', []))} dropped={len(res.get('dropped_scans', []))} "
          f"ledger={res.get('net', {}).get('bytes')} served={SRV.served} {time.time() - t:.0f}s outcome={json.dumps(res.get('outcome'))[:260]}", flush=True)
    if err: print(err)
    return res, err, out


def rewrite(probe_out, mut_blocks=None, mut_budget=None):
    """Copies of the probe outputs with a mutation applied and the pinned hashes made consistent."""
    d = tempfile.mkdtemp(prefix="breadth_run_mut_"); bl = json.load(open(os.path.join(probe_out, "blocks_breadth_run.json"))); bu = json.load(open(os.path.join(probe_out, "run_budget.json")))
    if mut_blocks: mut_blocks(bl)
    bp = os.path.join(d, "blocks_breadth_run.json"); json.dump(bl, open(bp, "w"), indent=1); bu["blocks_sha256"] = R.file_sha(bp)
    if mut_budget: mut_budget(bu)
    up = os.path.join(d, "run_budget.json"); json.dump(bu, open(up, "w"), indent=1)
    return d


def pick(kinds, n=None):
    s = [x for i, x in enumerate(REAL_SCANS) if KINDS[i] in kinds]
    return s[:n] if n else s


def unit_tests():
    # ---- scan table
    tbl = json.load(open(SCANS_JSON))
    check("scan list file is the fixed one (sha256 0953e85237f998f6...)", hashlib.sha256(open(SCANS_JSON, "rb").read()).hexdigest().startswith("0953e85237f998f6"))
    check("script table equals the list file: 35 scans, volume folders and levels identical", sorted((r["scroll"], r["stamp"], r["level"], r["volume_name"]) for r in tbl) == sorted(R.SCANS) and len(R.SCANS) == 35)
    check("table: 24 level-0 and 11 level-2 scans, 30 scrolls, sorted by (scroll, stamp), no duplicates, stamp = prefix of the volume folder",
          sum(s[2] == 0 for s in R.SCANS) == 24 and sum(s[2] == 2 for s in R.SCANS) == 11 and len({s[0] for s in R.SCANS}) == 30
          and [(s[0], s[1]) for s in R.SCANS] == sorted((s[0], s[1]) for s in R.SCANS) and len({(s[0], s[1]) for s in R.SCANS}) == 35 and all(s[3][:14] == s[1] for s in R.SCANS))
    s1 = {"PHerc0009B", "PHerc0125", "PHerc0175A", "PHerc0343P", "PHerc1545"}
    check("table excludes the five scans that gave initial reproduction run blocks and the mirrored PHercParis4", not any(s[0] in s1 or s[0] == "PHercParis4" for s in R.SCANS))
    check("table includes PHerc0500P2 (two scans), PHerc1447 and PHercMANBp", sum(s[0] == "PHerc0500P2" for s in R.SCANS) == 2 and any(s[0] == "PHerc1447" for s in R.SCANS) and any(s[0] == "PHercMANBp" for s in R.SCANS))
    # ---- identity
    ct = dict(volume_name="v", resolution="2", disable_tta=True, threshold=0.2, topo=False, ct_shape=[1536] * 3, pred_shape=[1536] * 3, ct_dtype="uint8", pred_dtype="uint8", coarse_shape=[192] * 3)
    check("identity ok on a good record (resolution as string and as integer)", R.identity_ok(ct, "v", 2) and R.identity_ok(dict(ct, resolution=2), "v", 2))
    check("identity rejects wrong volume / level / TTA / shape / threshold / topo / coarse shape / small volume / dtype / empty",
          not R.identity_ok(dict(ct, volume_name="x"), "v", 2) and not R.identity_ok(ct, "v", 0) and not R.identity_ok(dict(ct, disable_tta=False), "v", 2)
          and not R.identity_ok(dict(ct, pred_shape=[1, 2, 3]), "v", 2) and not R.identity_ok(dict(ct, threshold=0.5), "v", 2) and not R.identity_ok(dict(ct, topo=True), "v", 2)
          and not R.identity_ok(dict(ct, coarse_shape=[100] * 3), "v", 2) and not R.identity_ok(dict(ct, ct_shape=[500] * 3, pred_shape=[500] * 3, coarse_shape=[63] * 3), "v", 2)
          and not R.identity_ok(dict(ct, ct_dtype="uint16"), "v", 2) and not R.identity_ok({}, "v", 2))
    check("pins match this environment", R.env_mismatch(R.env_info()) == {}, R.env_mismatch(R.env_info()))
    keep = dict(R.PINS); R.PINS["numpy"] = "0.0"; check("pins mismatch is detected", "numpy" in R.env_mismatch(R.env_info())); R.PINS.update(keep)
    # ---- block rule
    cs = lambda ms, lo=None: [dict(grid=[1, 1, 1], lo=(lo[i] if lo else [i, 0, 0]), hi=[0, 0, 0], coarse_mean=m, stratum=R.stratum(m)) for i, m in enumerate(ms)]
    check("choose_block: no bright candidate gives None (near, dark and between only)", R.choose_block(cs([90.0, 60.0, 30.0, 110.0, 119.9])) is None and R.choose_block([]) is None)
    check("choose_block: odd count picks the middle one, even count the LOWER median", R.choose_block(cs([130.0, 121.0, 150.0]))["coarse_mean"] == 130.0 and R.choose_block(cs([121.0, 122.0, 150.0, 160.0]))["coarse_mean"] == 122.0)
    check("choose_block: stratum bright means strictly above 120", R.stratum(120.0) is None and R.stratum(120.01) == "bright" and R.stratum(70.0) == "near" and R.stratum(105.0) == "near" and R.stratum(54.9) == "dark")
    tie = cs([140.0, 140.0, 140.0], lo=[[5, 0, 0], [2, 9, 9], [2, 3, 7]])
    check("choose_block: ties by lowest (z, y, x) of the context origin", R.choose_block(tie)["lo"] == [2, 3, 7])
    check("choose_block ignores non-bright candidates when counting the median", R.choose_block(cs([90.0, 130.0, 140.0, 100.0, 150.0]))["coarse_mean"] == 140.0)
    # ---- budget derivation
    per, tot, cap = R.derive_budget([dict(ct=[(0, 1000), (1, 2000), (8, 3000)], pred=[500, 700])], 1)
    check("derive_budget: CT + re-read of chunks with index sum % 8 == 0 + 2 x published + 100 KB per scan", per[0]["ct_bytes"] == 6000 and per[0]["ct_recheck_bytes"] == 4000 and per[0]["pred_bytes"] == 1200 and tot == 6000 + 4000 + 2400 + 100000, (per, tot))
    check("derive_budget: run cap is 1.1 x total rounded up to the next million bytes", cap == int(math.ceil(1.1 * tot / 1e6) * 1e6) and cap % 10 ** 6 == 0 and cap >= 1.1 * tot)
    _, tot2, cap2 = R.derive_budget([dict(ct=[(0, 2097152)] * 5 + [(1, 2097152)] * 30, pred=[400000] * 3)] * 35, 35)
    check("derive_budget: 35 blocks of 35 uncompressed chunks (5 of them re-read) sit near the repeat run figure (about 3 GB derived, cap below the 4 GB ceiling)", 2.8e9 < tot2 < 3.3e9 and cap2 < R.RUN_CAP_CEILING, (tot2, cap2))
    # ---- decision functions
    def row(di, dii, dio, counted=True, pos=1000):
        r = dict(dice_declared_published=di, dice_zscore_published=dii, dice_declared_zscore=dio, counted=counted, pos=dict(declared_normalisation=pos, per_patch_zscore=pos, published_mask=pos)); r["class"] = R.block_class(r); return r
    check("block_class: boundaries (Dice(declared,zscore) 0.95 is INDISTINGUISHABLE, 0.9499 distinguishable; match 0.99 inclusive)",
          R.block_class(row(.5, .5, .95)).startswith("INDISTINGUISHABLE") and R.block_class(row(.5, .99, .9499)) == "agrees with per-patch z-score" and R.block_class(row(.99, .98, .9)) == "agrees with declared normalisation"
          and R.block_class(row(.9, .9899, .9)) == "OTHER" and R.block_class(row(.99, .99, .5)) == "agrees with per-patch z-score")
    mk = lambda *rs: list(rs)
    o, _ = R.stage_outcome(mk(row(.5, .995, .5), row(.5, .996, .6), row(.5, .999, .7)))
    check("stage CONSISTENT: every distinguishable block agrees with per-patch z-score", o == "CONSISTENT", o)
    o, _ = R.stage_outcome(mk(row(.5, .995, .5), row(.5, .996, .6), row(.5, .999, .7), row(.995, .6, .6)))
    check("stage MIXED: one agrees with declared normalisation block", o == "MIXED", o)
    o, _ = R.stage_outcome(mk(row(.5, .995, .5), row(.5, .996, .6), row(.5, .999, .7), row(.99, .993, .99), row(.97, .999, .5)))
    check("stage CONSISTENT with an INDISTINGUISHABLE (run) block present (it is not distinguishable, not an exception)", o == "CONSISTENT", o)
    o, _ = R.stage_outcome(mk(row(.5, .995, .5), row(.5, .996, .6), row(.5, .999, .7), row(.5, .999, .7), row(.9, .9, .8)))
    check("stage MIXED: one OTHER block with 4 of 5 blocks matching (runner valid fraction exactly 0.8)", o == "MIXED", o)
    o, _ = R.stage_outcome(mk(row(.5, .995, .5), row(.5, .6, .6), row(.5, .6, .7), row(.5, .6, .7)))
    check("stage INCONCLUSIVE (runner): fewer than 80 % of counted blocks have a Dice >= 0.99 against the published mask", o == "INCONCLUSIVE (runner)", o)
    o, _ = R.stage_outcome(mk(row(.99, .995, .99), row(.99, .995, .97), row(.99, .995, .96)))
    check("stage INCONCLUSIVE (no distinguishable block)", o == "INCONCLUSIVE (no distinguishable block)", o)
    o, _ = R.stage_outcome([])
    o2, _ = R.stage_outcome(mk(row(.5, .995, .5, counted=False, pos=10)))
    check("stage INCONCLUSIVE when no block is counted (empty, or only blocks below 1,000 positives)", o == o2 == "INCONCLUSIVE (no counted block)", (o, o2))
    o, info = R.stage_outcome(mk(row(.5, .995, .5), row(.9, .9, .9, counted=False, pos=999)))
    check("a block below 1,000 positives in every arm is not counted (and cannot make the stage MIXED)", o == "CONSISTENT" and info["counted"] == 1, (o, info))
    # ---- ledger module's own suite through this script's copy
    class V21Adapter:
        name = "netbudget_v21"; supports_range = True; supports_head = True; supports_concurrency = True; block_bytes = 262_144
        def head(self, url, note): return nb.head(url, note)
        def configure(self, cap, ledger, allowed):
            nb.LEDGER_NAME = "suite"; nb.CAP_BYTES = int(cap); nb.LEDGER = ledger; nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(allowed); nb.BACKOFF = 0.02
        def get(self, url, note, max_bytes=None, retries=0, byte_range=None):
            kw = dict(note=note, max_bytes=max_bytes, retries=retries)
            if byte_range is not None: kw["byte_range"] = byte_range
            return nb.fetch(url, **kw)
        def counted(self): return nb.total()
    saved_hosts = set(nb.ALLOWED_HOSTS); saved_backoff = nb.BACKOFF
    suite = SU.run_suite(V21Adapter(), verbose=False)
    nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(saved_hosts); nb.BACKOFF = saved_backoff
    check(f"ledger module known-answer suite passes on the copied module ({len(suite)} cases)", len(suite) >= 30 and all(r["pass_"] for r in suite), [r["case"] for r in suite if not r["pass_"]])
    check("module identity: version 2.1, file hash is the published one", nb.__version__ == "2.1" and hashlib.sha256(open(nb.__file__, "rb").read()).hexdigest().startswith("cef9cd1ddc5c57d9"))
    # ---- ZArr: re-read, HEAD sizes
    tmp = tempfile.mkdtemp(); nb.LEDGER_NAME = "u"; nb.CAP_BYTES = 10 ** 9; nb.LEDGER = os.path.join(tmp, "l.json"); R.BASE = BASE
    i0 = 0; vol0 = REAL_SCANS[i0]
    reset_server(flip_second=True); z = R.ZArr(f"{vol0[0]}/volumes/{vol0[3]}/{vol0[2]}", "ct"); z.chunk((0, 0, 0)); z.chunk((0, 0, 1))
    try: z.recheck(lambda idx: True); ok = False
    except R.ChunkChanged: ok = True
    check("re-read of a changed chunk raises ChunkChanged", ok)
    reset_server(); nb.LEDGER = os.path.join(tmp, "l2.json"); z = R.ZArr(f"{vol0[0]}/volumes/{vol0[3]}/{vol0[2]}", "ct"); z.chunk((0, 0, 0)); z.chunk((1, 0, 0))
    check("re-read of unchanged chunks passes and counts", z.recheck(lambda idx: True) == 2)
    before = nb.total(); n, b = z.object_size((2, 2, 2))
    check("object_size: HEAD gives the exact chunk size and adds 0 bytes to the ledger", (n, b) == (2097152, "head") and nb.total() == before, (n, b, nb.total() - before))
    reset_server(nohead=True); n, b = z.object_size((2, 2, 2))
    check("object_size: HEAD refused (405) falls back to the raw chunk size for an uncompressed array", (n, b) == (2097152, "fallback"), (n, b))
    zp = R.ZArr(f"{vol0[0]}/representations/predictions/surfaces/{vol0[1]}-surface-20260413222639-surface-m7-L{vol0[2]}-th0.2.zarr/0", "pred")
    reset_server(nohead=True); n, b = zp.object_size((0, 0, 0))
    check("object_size: fallback for a compressed array is the worst-case bound", (n, b) == (192 ** 3 + 65536, "fallback"), (n, b))
    reset_server(); n, b = zp.object_size((0, 0, 0)); n2, b2 = zp.object_size((99, 99, 99))
    check("object_size: compressed chunk size from HEAD equals the served body; an absent chunk counts as 600", b == "head" and n == len(SRV.bucket.pred_chunk(0, (0, 0, 0))) and (n2, b2) == (600, "absent"), (n, b, n2, b2))
    # ---- launcher (stub child in a temporary copy)
    ld = tempfile.mkdtemp(prefix="breadth-runlaunch_"); os.makedirs(os.path.join(ld, "ledger"))
    for f in L.LISTED: shutil.copy(os.path.join(D, f), os.path.join(ld, f))
    STUB = '''import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledger")); import netbudget_v21 as nb
a = sys.argv; out = a[a.index("--out") + 1]; cap = int(a[a.index("--cap") + 1]); base = a[a.index("--base") + 1]; stage = a[a.index("--stage") + 1]
nb.LEDGER_NAME = "breadth_" + stage; nb.CAP_BYTES = cap; nb.LEDGER = os.path.join(out, "net_ledger_breadth_%s.json" % stage)
for i in range(30): nb.fetch(base + "/@KEY@/%d/0/0" % (i % 3), note="stub", max_bytes=3_000_000)
led = json.load(open(nb.LEDGER)); json.dump({"outcome": {"stub": "done"}, "argv": a[1:], "net": {"bytes": led["total_bytes"], "requests": led["requests"]}}, open(os.path.join(out, "observed.json"), "w"))
print("stub done")
'''
    open(os.path.join(ld, "reproduce_breadth_run.py"), "w").write(STUB.replace("@KEY@", f"{REAL_SCANS[0][0]}/volumes/{REAL_SCANS[0][3]}/{REAL_SCANS[0][2]}"))
    man = os.path.join(ld, "BREADTH_RUN_MANIFEST.json")
    try: L.run(os.path.join(ld, "o0"), 10 ** 8, [], standin_port=PORT, iface="lo", manifest=man, d=ld); ok = False
    except SystemExit as e: ok = "no manifest" in str(e)
    check("launcher refuses to run without a manifest", ok)
    json.dump(dict(dryrun_all_pass=False, hashes=L.hashes(ld)), open(man, "w"))
    try: L.run(os.path.join(ld, "o0"), 10 ** 8, [], standin_port=PORT, iface="lo", manifest=man, d=ld); ok = False
    except SystemExit as e: ok = "did not pass" in str(e)
    check("launcher refuses when the dry test did not pass", ok)
    json.dump(dict(dryrun_all_pass=True, hashes=L.hashes(ld), stamp="t"), open(man, "w"))
    reset_server(); out1 = os.path.join(ld, "o1")
    code = L.run(out1, 10 ** 8, ["--blocks", "B", "--budget", "U"], stage="run", standin_port=PORT, iface="lo", manifest=man, d=ld)
    rec = json.load(open(os.path.join(out1, "launch_report.json"))); bs = rec["backstop"]
    check("launcher passes the stage to the script, runs it inside rx_backstop: exit 0, not killed, cap 1.1 x remaining + 50 MB for the same explicit cap, ledger named for the stage",
          code == 0 and rec["stage"] == "run" and not bs["killed"] and bs["backstop_cap"] == int(1.1 * 10 ** 8 + 50_000_000) and rec["cap_bytes"] == 10 ** 8 and os.path.exists(os.path.join(out1, "net_ledger_breadth_run.json")), bs)
    check("launch report: ledger bytes equal the server's payload, interface/ledger ratio >= 1, hashes of all listed files, IST stamps, pass table",
          rec["ledger_bytes"] == SRV.served and bs["interface_over_ledger"] is not None and bs["interface_over_ledger"] >= 1.0 and set(rec["manifest_hashes"]) == set(L.LISTED)
          and rec["started"].endswith("IST") and rec["ended"].endswith("IST") and len(rec["pass_table"]) == 3, (rec["ledger_bytes"], SRV.served))
    argv = json.load(open(os.path.join(out1, "observed.json")))["argv"]
    check("launcher passes stage, out, cap and the script arguments to the script in order, then the stand-in switches",
          argv[:6] == ["--stage", "run", "--out", out1, "--cap", str(10 ** 8)] and argv[6:10] == ["--blocks", "B", "--budget", "U"] and argv[10:12] == ["--standin", "--base"], argv)
    txt = open(os.path.join(out1, "launch_report.json")).read() + open(os.path.join(out1, "rx_backstop_report.json")).read()
    check("launch and backstop reports hold no absolute paths", "/" + "home/" not in txt and "/" + "tmp/" not in txt and "/" + "opt/" not in txt, [w for w in ("/" + "home/", "/" + "tmp/", "/" + "opt/") if w in txt])
    try: L.run(out1, 10 ** 8, ["--blocks", "B", "--budget", "U"], stage="run", standin_port=PORT, iface="lo", manifest=man, d=ld); ok = False
    except SystemExit as e: ok = "one run per directory" in str(e)
    check("launcher refuses a second launch in the same directory", ok)
    check("launcher without --cap, or without a valid --stage, prints the usage and runs nothing", L.main(["--stage", "probe", "--out", os.path.join(ld, "o9")]) == 2 and L.main(["--out", os.path.join(ld, "o9"), "--cap", "1"]) == 2 and not os.path.exists(os.path.join(ld, "o9")))
    with open(os.path.join(ld, "launch_breadth_run.py"), "a") as f: f.write("\n# changed\n")
    try: L.run(os.path.join(ld, "o2"), 10 ** 8, [], standin_port=PORT, iface="lo", manifest=man, d=ld); ok = False
    except SystemExit as e: ok = "differs from the manifest" in str(e)
    check("launcher refuses when a listed file differs from the manifest, before anything else (no directory created)", ok and not os.path.exists(os.path.join(ld, "o2")))
    shutil.copy(os.path.join(D, "launch_breadth_run.py"), os.path.join(ld, "launch_breadth_run.py"))
    try: L.run(os.path.join(ld, "o4"), 10 ** 8, [], standin_port=None, iface="lo", manifest=man, d=ld); ok = False
    except RuntimeError as e: ok = "NETBUDGET_TEST_HOSTS" in str(e)
    check("launcher: assert_real_run_env refuses a real-mode launch while NETBUDGET_TEST_HOSTS is set (module's own refusal)", ok)


def e2e_probe():
    bk = Bucket(); reset_server(bk)
    exp = {i: expected_block(i, bk) for i in range(35)}
    n_blocks = sum(1 for v in exp.values() if v is not None)
    check("independent expectation: bright blocks exist for the A, B, C, D, T kinds only (25), none for N, Z, Y; X is bright but fails identity",
          all((exp[i] is not None) == (KINDS[i] in "ABCDTX") for i in range(35)) and n_blocks == 27, (n_blocks, [KINDS[i] for i in range(35) if exp[i] is None]))
    res, err, out = run_probe("full probe (35 scans)")
    bf = json.load(open(os.path.join(out, "blocks_breadth_run.json"))); bu = json.load(open(os.path.join(out, "run_budget.json")))
    check("probe runs without error; status COMPLETE; 25 blocks, 8 scans with no bright candidate, 2 dropped for identity, 0 not probed",
          err is None and bf["status"] == "COMPLETE" and len(bf["blocks"]) == 25 and len(bf["no_bright"]) == 8 and len(bf["dropped_scans"]) == 2 and not bf["not_probed"], (len(bf["blocks"]), len(bf["no_bright"]), len(bf["dropped_scans"])))
    got = {(b["scroll"], b["stamp"]): b for b in bf["blocks"]}
    ok, bad = True, []
    for i in range(35):
        if KINDS[i] in "ABCDT":
            b = got.get((REAL_SCANS[i][0], REAL_SCANS[i][1])); m, lo, g, hi = exp[i]
            if not (b and b["lo"] == list(lo) and b["grid"] == g and b["hi"] == hi and abs(b["coarse_mean"] - m) < 1e-3): ok = False; bad.append(i)
    check("every chosen block equals the independent expectation (lower median of the bright candidates, ties by lowest origin)", ok, bad)
    tiei = [i for i in range(35) if KINDS[i] == "T"]
    check("constant-coarse scans (every bright candidate ties on the mean) get the candidate with the lowest (z, y, x) origin, among more than one candidate",
          all(got[(REAL_SCANS[i][0], REAL_SCANS[i][1])]["lo"] == list(exp[i][1]) and got[(REAL_SCANS[i][0], REAL_SCANS[i][1])]["n_bright_candidates"] > 1 for i in tiei))
    check("no-bright scans are labelled INDISTINGUISHABLE (no bright candidate; not run) and are exactly the N, Z, Y scans",
          {x["scan"] for x in bf["no_bright"]} == {scan_name(i) for i in range(35) if KINDS[i] in "NZY"} and all(x["verdict"] == "INDISTINGUISHABLE (no bright candidate; not run)" for x in bf["no_bright"]))
    check("identity-failed scans (kind X) are dropped and named; no substitution", {x["scan"] for x in bf["dropped_scans"]} == {scan_name(i) for i in range(35) if KINDS[i] == "X"})
    check("probe ledger equals the server's payload; every request is in the ledger (GET and HEAD); no refusals or retries",
          res["net"]["bytes"] == SRV.served and res["net"]["requests"] == len(SRV.hits) and not any(k.startswith(("refused", "retry", "failed", "short")) for k in ledger_events(res)), (res["net"]["bytes"], SRV.served, res["net"]["requests"], len(SRV.hits)))
    check("HEAD requests cost 0 ledger bytes: the ledger's 'head_ct' and 'head_pred' notes hold bytes 0 and positive request counts",
          res["net"]["by_note"]["head_ct"]["bytes"] == 0 and res["net"]["by_note"]["head_pred"]["bytes"] == 0 and res["net"]["by_note"]["head_ct"]["requests"] > 100, {k: v["bytes"] for k, v in res["net"]["by_note"].items()})
    sel = [(i, exp[i][1], exp[i][3], None, None) for i in range(35) if KINDS[i] in "ABCDT"]
    full = []
    for (i, lo, hi, _, _) in sel:
        P = [R.steps(n) for n in SHAPE]; g = exp[i][2]; cl, ch = R.cell_of(P, g); full.append((i, list(lo), hi, cl, ch))
    et = expected_bytes(full, bk)
    check("derived total equals the first-principles sum (CT chunks, re-reads of index-sum % 8 chunks, 2 x published, 100 KB per scan)", bu["derived_total_bytes"] == et + 100000 * 25, (bu["derived_total_bytes"], et + 100000 * 25))
    check("run cap = 1.1 x derived total rounded up to the next million; status OK; below the 4 GB ceiling; all sizes from HEAD (no fallback)",
          bu["status"] == "OK" and bu["run_cap_bytes"] == int(math.ceil(1.1 * bu["derived_total_bytes"] / 1e6) * 1e6) and bu["run_cap_bytes"] < R.RUN_CAP_CEILING and bu["head_basis"]["fallback"] == 0 and bu["head_basis"]["head"] > 500, bu["head_basis"])
    check("budget file pins the blocks file by sha256; the observed outcome carries both hashes",
          bu["blocks_sha256"] == R.file_sha(os.path.join(out, "blocks_breadth_run.json")) == res["outcome"]["blocks_sha256"] and res["outcome"]["budget_sha256"] == R.file_sha(os.path.join(out, "run_budget.json")))
    check("blocks file carries the coarse chunk hashes, probe chunks and candidate counts by stratum for every probed scan", len(bf["probe_chunk_hashes"]) > 100 and all("candidates" in v for v in bf["scans"].values()))
    check("probe stage needs no checkpoint and loads no model: it ran without --ckpt/--plans and observed.json has no inference time", "inference_s" not in res and not res["rows"])
    check("e2e probe cap: the stage cap was the explicit 1,000,000,000 and the ledger stayed under it", res["cap_bytes"] == 1_000_000_000 and res["net"]["bytes"] < 1_000_000_000, res["net"]["bytes"])
    # ---- probe faults
    c, err, _ = run_probe("probe cap 5 MB", cap=5_000_000)
    cb = json.load(open(os.path.join(_, "blocks_breadth_run.json"))); cbu = json.load(open(os.path.join(_, "run_budget.json")))
    check("probe byte cap: clean stop, ledger never over the cap, scans not probed are listed, status INCOMPLETE, budget status INCOMPLETE PROBE",
          err is None and c["net"]["bytes"] <= 5_000_000 and cb["status"] == "INCOMPLETE" and len(cb["not_probed"]) > 0 and cbu["status"] == "INCOMPLETE PROBE" and c["net"]["bytes"] == SRV.served, (c.get("net", {}).get("bytes"), cb["status"], cbu["status"]))
    c, err, _ = run_probe("probe cap above the maximum", cap=2_000_000_000)
    check("probe refuses a cap above the fixed maximum, nothing requested", err is None and str(c["outcome"]["run"]).startswith("REFUSED") and not SRV.hits, c.get("outcome"))
    g_i = next(i for i in range(35) if KINDS[i] == "A"); vg = REAL_SCANS[g_i]
    c, err, o2 = run_probe("gzip on one scan's coarse chunks", faults=dict(gzip=[f"{vg[0]}/volumes/{vg[3]}/{vg[2] + 3}/"]))
    cb = json.load(open(os.path.join(o2, "blocks_breadth_run.json")))
    check("module refuses Content-Encoding on one scan's coarse chunks: that scan dropped with the refusal named, the other 34 handled as before, event in the ledger",
          err is None and any(scan_name(g_i) == x["scan"] and "ContentEncodingRefused" in x["reason"] for x in cb["dropped_scans"]) and len(cb["blocks"]) == 24 and ledger_events(c).get("refused_content_encoding", 0) >= 1, ([x for x in cb["dropped_scans"]], len(cb["blocks"])))
    r_i = next(i for i in range(35) if KINDS[i] == "B"); vr = REAL_SCANS[r_i]
    c, err, o3 = run_probe("redirect on a HEAD of one scan's published chunks", faults=dict(redirect_head=[f"{vr[0]}/representations/"]))
    cb = json.load(open(os.path.join(o3, "blocks_breadth_run.json")))
    check("module refuses a redirect on HEAD: the scan is dropped with RedirectRefused named, Location never requested, refused/redirect recorded in the ledger",
          err is None and any(scan_name(r_i) == x["scan"] and "RedirectRefused" in x["reason"] for x in cb["dropped_scans"]) and not any(h.startswith("elsewhere") for h in SRV.hits) and len(cb["blocks"]) == 24, ([x for x in cb["dropped_scans"]], ledger_events(c)))
    c, err, o4 = run_probe("HEAD not supported (405)", faults=dict(nohead=True))
    b4 = json.load(open(os.path.join(o4, "run_budget.json")))
    check("HEAD refused everywhere: sizes fall back (CT exact because uncompressed, published by the worst-case bound); status OK; fallback count recorded; derived total larger than with HEAD",
          err is None and b4["status"] == "OK" and b4["head_basis"]["fallback"] > 500 and b4["head_basis"]["head"] == 0 and b4["derived_total_bytes"] > bu["derived_total_bytes"], (b4["head_basis"], b4["derived_total_bytes"], bu["derived_total_bytes"]))
    fk = f"{vg[0]}/volumes/{vg[3]}/{vg[2] + 3}/.zarray"
    c, err, _ = run_probe("503 then 200 on a coarse .zarray", faults=dict(flaky=[fk]))
    ev = ledger_events(c)
    check("module retries a 503, every attempt charged: probe completes, retry event recorded, ledger equals the server's payload", err is None and c["status"] == "COMPLETE" and ev.get("retry_status_503", 0) == 1 and c["net"]["bytes"] == SRV.served, (ev, c.get("net", {}).get("bytes"), SRV.served))
    c, err, o5 = run_probe("host not on the allow-list", base=f"http://127.0.0.1:{PORT2}")
    b5 = json.load(open(os.path.join(o5, "run_budget.json")))
    check("host off the allow-list: every scan dropped with the refusal named, the other server received 0 requests, 0 bytes in the ledger, budget status NO BLOCKS",
          err is None and len(c["dropped_scans"]) == 35 and all("not an allowed host" in x["reason"] for x in c["dropped_scans"]) and not SRV2.hits and c.get("net", {}).get("bytes", 0) == 0 and b5["status"] == "NO BLOCKS", (c.get("dropped_scans", [])[:1], SRV2.hits[:2], b5["status"]))
    rr, err, _ = run_probe("real mode while NETBUDGET_TEST_HOSTS is set", standin=False)
    check("assert_real_run_env refuses (NETBUDGET_TEST_HOSTS set), nothing requested, outcome REFUSED", err is None and str(rr["outcome"]["run"]).startswith("REFUSED") and "NETBUDGET_TEST_HOSTS" in rr["outcome"]["run"] and not SRV.hits, rr.get("outcome"))
    same_out = tempfile.mkdtemp(prefix="breadth_probe_")
    first, _, _ = run_probe("first probe in a directory", scans=pick("AT", 2), out=same_out)
    h0 = R.file_sha(os.path.join(same_out, "observed.json"))
    s2, err, _ = run_probe("second probe in the same directory", scans=pick("AT", 2), out=same_out)
    check("a second run in the same output directory is refused and does NOT overwrite the first run's observed.json (written to observed_refused.json)",
          err is None and R.file_sha(os.path.join(same_out, "observed.json")) == h0 and os.path.exists(os.path.join(same_out, "observed_refused.json")) and "one run per directory" in json.load(open(os.path.join(same_out, "observed_refused.json")))["outcome"]["run"] and not SRV.hits)
    keep = dict(R.PINS); R.PINS["scipy"] = "0.0"
    em, err, _ = run_probe("environment mismatch, no flag")
    check("environment mismatch refuses to run, no request made", err is None and str(em["outcome"]["run"]).startswith("REFUSED") and not SRV.hits, em.get("outcome"))
    em2, err, _ = run_probe("environment mismatch with --allow-env-mismatch", extra=["--allow-env-mismatch"], scans=pick("AT", 2))
    check("--allow-env-mismatch runs and records the mismatch", err is None and "scipy" in em2.get("env_mismatch", {}) and em2.get("status") == "COMPLETE")
    R.PINS.update(keep)
    ri, err, _ = run_probe("resolution stored as integer", bucket=Bucket(resolution_as_int=True), scans=pick("AT", 2))
    check("resolution as integer or string both pass identity", err is None and not ri["dropped_scans"] and ri["status"] == "COMPLETE")
    keepc = R.RUN_CAP_CEILING; R.RUN_CAP_CEILING = 1_000_000
    oc, err, o6 = run_probe("run cap above the ceiling", scans=pick("AT", 3)); R.RUN_CAP_CEILING = keepc
    check("derived cap above the ceiling: budget status OVER CEILING (the run stage will refuse it)", err is None and json.load(open(os.path.join(o6, "run_budget.json")))["status"] == "OVER CEILING")
    return out


def e2e_launcher_real():
    ld = tempfile.mkdtemp(prefix="breadth-runreal_"); os.makedirs(os.path.join(ld, "ledger"))
    for f in L.LISTED: shutil.copy(os.path.join(D, f), os.path.join(ld, f))
    man = os.path.join(ld, "BREADTH_RUN_MANIFEST.json"); json.dump(dict(dryrun_all_pass=True, hashes=L.hashes(ld), stamp="t"), open(man, "w"))
    reset_server(); out = os.path.join(ld, "probe")
    code = L.run(out, 1_000_000_000, [], stage="probe", standin_port=PORT, iface="lo", manifest=man, d=ld)
    rec = json.load(open(os.path.join(out, "launch_report.json"))); obs = json.load(open(os.path.join(out, "observed.json"))); bs = rec["backstop"]
    bf = json.load(open(os.path.join(out, "blocks_breadth_run.json")))
    check("the real probe script through the launcher and rx_backstop (separate process, isolated mode): exit 0, not killed, outcome OK with 25 blocks, ledger equals the server's payload",
          code == 0 and not bs["killed"] and rec["script_outcome"]["status"] == "OK" and len(bf["blocks"]) == 25 and rec["ledger_bytes"] == SRV.served, (code, rec.get("script_outcome"), rec["ledger_bytes"], SRV.served))
    check("launcher + script wiring: ledger file named for the stage, launch report records the stage and all hashes, backstop cap = 1.1 x the same explicit cap + 50 MB, pass table has 3 rows, no absolute paths in the reports",
          os.path.exists(os.path.join(out, "net_ledger_breadth_probe.json")) and rec["stage"] == "probe" and set(rec["manifest_hashes"]) == set(L.LISTED) and bs["backstop_cap"] == int(1.1 * 1_000_000_000 + 50_000_000) and len(rec["pass_table"]) == 3
          and not any(w in open(os.path.join(out, "launch_report.json")).read() + open(os.path.join(out, "rx_backstop_report.json")).read() for w in ("/" + "home/", "/" + "tmp/", "/" + "opt/")))
    check("the script run by the launcher records its own sha256 equal to the manifest's, and the launch report's script outcome carries the two hashes the run stage needs",
          obs["script_sha256"] == rec["manifest_hashes"]["reproduce_breadth_run.py"] and len(rec["script_outcome"]["blocks_sha256"]) == 64 and len(rec["script_outcome"]["budget_sha256"]) == 64)


def e2e_run(probe_out):
    bu = json.load(open(os.path.join(probe_out, "run_budget.json"))); bk = Bucket()
    full, err, out_full = run_stage("full run stage (25 blocks)", probe_out)
    rows = full.get("rows", []); by = {(r["scroll"], r["stamp"]): r for r in rows}
    check("run stage: no error; 25 blocks scored; none missing, none dropped", err is None and len(rows) == 25 and not full.get("not_reached") and not full.get("dropped_scans"), (full.get("not_reached"), full.get("dropped_scans")))
    check("blocks and budget files are recorded by hash in observed.json; module recorded with the published file hash and the effective allow-list",
          full["blocks_file"]["sha256"] == R.file_sha(os.path.join(probe_out, "blocks_breadth_run.json")) and full["budget_file"]["run_cap_bytes"] == bu["run_cap_bytes"] and full["module"]["sha256"].startswith("cef9cd1d") and any(h.startswith("127.0.0.1:") for h in full["effective_allow_list"]))
    want = {"A": "agrees with per-patch z-score", "T": "agrees with per-patch z-score", "B": "agrees with declared normalisation", "C": "OTHER", "D": "INDISTINGUISHABLE (run)"}
    badc = [(r["scroll"], KINDS[next(i for i, s in enumerate(REAL_SCANS) if s[0] == r["scroll"] and s[1] == r["stamp"])], r["class"], round(r["dice_declared_zscore"], 3), round(r["dice_zscore_published"], 3), round(r["dice_declared_published"], 3))
            for r in rows if want[KINDS[next(i for i, s in enumerate(REAL_SCANS) if s[0] == r["scroll"] and s[1] == r["stamp"])]] != r["class"]]
    check("every block gets the class its synthetic kind implies (published = per-patch z-score arm: agrees with per-patch z-score; = declared-normalisation arm: agrees with declared normalisation; neither: OTHER; arms alike: INDISTINGUISHABLE)", not badc, badc)
    check("stage outcome MIXED (agrees with declared normalisation and OTHER blocks present); counts of no-bright and dropped scans carried from the probe", full["outcome"]["stage"] == "MIXED" and full["outcome"]["no_bright_scans"] == 8 and full["outcome"]["dropped_in_probe"] == 2 and full["outcome"]["blocks_scored"] == 25, full.get("outcome"))
    check("clean run: ledger equals the server's payload; within the explicit cap; and within 5 % of the derived total (so the derivation, not the margin, covers the run)",
          full["net"]["bytes"] == SRV.served and full["net"]["bytes"] <= bu["run_cap_bytes"] and 0.95 * bu["derived_total_bytes"] <= full["net"]["bytes"] <= bu["derived_total_bytes"], (full["net"]["bytes"], bu["derived_total_bytes"], bu["run_cap_bytes"]))
    check("ledger notes: ct, pred, meta and both re-read kinds; no refusals, retries or short reads", {"ct", "pred", "meta", "ct_recheck", "pred_recheck"} <= set(full["net"]["by_note"]) and not any(k.startswith(("refused", "retry", "failed", "short")) for k in ledger_events(full)), ledger_events(full))
    check("rows carry hashes (arm masks i, ii, published cell), re-read counts, counted flag, class, candidate counts; chunk hashes recorded",
          all(set(r["arm_sha"]) == {"declared_normalisation", "per_patch_zscore"} and len(r["published_sha"]) == 64 and r["rechecked_chunks"]["ct"] > 0 and r["rechecked_chunks"]["pred"] > 0 and r["counted"] and "n_bright_candidates" in r for r in rows) and len(full["chunk_hashes"]) > 500)
    check("the declared-normalisation and per-patch z-score arms differ where they should (Dice(declared,zscore) < 0.95 on every non-D block) and agree on D (>= 0.95)", all((r["dice_declared_zscore"] < 0.95) == (KINDS[next(i for i, s in enumerate(REAL_SCANS) if s[0] == r["scroll"] and s[1] == r["stamp"])] != "D") for r in rows))
    check("expected_candidate.json written", os.path.exists(os.path.join(out_full, "expected_candidate.json")))
    # ---- stage outcomes on small sets
    s_cons = pick("ATDN", 7); p, _, po = run_probe("probe CONSISTENT set", scans=s_cons)
    c, err, _ = run_stage("CONSISTENT set", po, scans=s_cons)
    check("stage CONSISTENT on a set whose distinguishable blocks all match per-patch z-score arm (an INDISTINGUISHABLE block present)", err is None and c["outcome"]["stage"] == "CONSISTENT" and any(r["class"].startswith("INDISTINGUISHABLE") for r in c["rows"]) and len(c["rows"]) >= 3, c.get("outcome"))
    s_ind = pick("DN", 4); p, _, po2 = run_probe("probe indistinguishable set", scans=s_ind)
    c, err, _ = run_stage("indistinguishable set", po2, scans=s_ind)
    check("stage INCONCLUSIVE (no distinguishable block) when only D scans have blocks", err is None and c["outcome"]["stage"] == "INCONCLUSIVE (no distinguishable block)", c.get("outcome"))
    # ---- refusals before anything is read
    sub = [REAL_SCANS[i] for i in (0, 1, 3, 4, 5, 7, 8)]; p, _, so = run_probe("probe fault subset", scans=sub)
    def refused(name, **kw):
        r, e, _ = run_stage(name, so, scans=sub, **kw); return r, e
    r, e = refused("wrong blocks hash", sha_blocks="0" * 64)
    check("run refuses a blocks file whose sha256 differs from --blocks-sha256; nothing requested", e is None and "blocks file sha256" in str(r["outcome"]) and not SRV.hits, r.get("outcome"))
    r, e = refused("wrong budget hash", sha_budget="0" * 64)
    check("run refuses a budget file whose sha256 differs from --budget-sha256; nothing requested", e is None and "budget file sha256" in str(r["outcome"]) and not SRV.hits, r.get("outcome"))
    r, e = refused("missing argument", skip=("--budget-sha256",))
    check("run refuses a missing --budget-sha256; nothing requested", e is None and "required" in str(r["outcome"]) and not SRV.hits, r.get("outcome"))
    r, e = refused("cap differs from the derived cap", cap=json.load(open(os.path.join(so, "run_budget.json")))["run_cap_bytes"] + 1_000_000)
    check("run refuses a --cap that differs from the derived run cap; nothing requested", e is None and "derived run cap" in str(r["outcome"]) and not SRV.hits, r.get("outcome"))
    d = rewrite(so, mut_blocks=lambda b: b.__setitem__("blocks", b["blocks"][::-1]))
    r, e, _ = run_stage("unsorted blocks", so, scans=sub, blocks=os.path.join(d, "blocks_breadth_run.json"), budget=os.path.join(d, "run_budget.json"))
    check("run refuses blocks that are not in (scroll, stamp) order; nothing requested", e is None and "order" in str(r["outcome"]) and not SRV.hits, r.get("outcome"))
    d = rewrite(so, mut_blocks=lambda b: b.__setitem__("status", "INCOMPLETE"))
    r, e, _ = run_stage("incomplete probe", so, scans=sub, blocks=os.path.join(d, "blocks_breadth_run.json"), budget=os.path.join(d, "run_budget.json"))
    check("run refuses a blocks file from an incomplete probe; nothing requested", e is None and "not a complete probe" in str(r["outcome"]) and not SRV.hits, r.get("outcome"))
    d = rewrite(so, mut_budget=lambda b: b.__setitem__("status", "OVER CEILING"))
    r, e, _ = run_stage("over ceiling budget", so, scans=sub, blocks=os.path.join(d, "blocks_breadth_run.json"), budget=os.path.join(d, "run_budget.json"))
    check("run refuses a budget whose status is not OK; nothing requested", e is None and "not a complete probe" in str(r["outcome"]) and not SRV.hits, r.get("outcome"))
    d = rewrite(so, mut_budget=lambda b: b.__setitem__("blocks_sha256", "1" * 64))
    bp = os.path.join(d, "run_budget.json")
    r, e, _ = run_stage("budget of another blocks file", so, scans=sub, blocks=os.path.join(d, "blocks_breadth_run.json"), budget=bp)
    check("run refuses a budget derived from a different blocks file; nothing requested", e is None and "different blocks file" in str(r["outcome"]) and not SRV.hits, r.get("outcome"))
    r, e, _ = run_stage("real mode while NETBUDGET_TEST_HOSTS is set", so, scans=sub, standin=False)
    check("run: assert_real_run_env refuses, nothing requested, outcome REFUSED", e is None and str(r["outcome"]["run"]).startswith("REFUSED") and "NETBUDGET_TEST_HOSTS" in r["outcome"]["run"] and not SRV.hits, r.get("outcome"))
    # ---- faults during the run stage
    bi = json.load(open(os.path.join(so, "blocks_breadth_run.json")))["blocks"]
    c, err, _ = run_stage("chunk changes on second read", so, scans=sub, faults=dict(flip_second=True))
    check("ABORT when an input chunk changes between two reads of the same run", err is None and str(c.get("outcome")).startswith("ABORT"), c.get("outcome"))
    d = rewrite(so, mut_budget=lambda b: b.__setitem__("run_cap_bytes", 120_000_000))
    c, err, _ = run_stage("byte cap 120 MB", so, scans=sub, blocks=os.path.join(d, "blocks_breadth_run.json"), budget=os.path.join(d, "run_budget.json"))
    check("run byte cap: clean stop, ledger never over the cap (reserve-before-read), blocks not reached listed with the cap named, rows + not reached = all blocks",
          err is None and c["net"]["bytes"] <= 120_000_000 and len(c["not_reached"]) > 0 and len(c["rows"]) + len(c["not_reached"]) == len(bi) and any("cap" in x["reason"] for x in c["not_reached"]) and c["net"]["bytes"] == SRV.served, (c.get("net", {}).get("bytes"), len(c["rows"]), len(c["not_reached"])))
    keep = R.CAP_INFER_S; R.CAP_INFER_S = 1.0
    ic, err, _ = run_stage("inference cap", so, scans=sub); R.CAP_INFER_S = keep
    check("inference cap: nothing starts, every block listed as not reached", err is None and not ic["rows"] and len(ic["not_reached"]) == len(bi) and all(x["reason"] == "inference cap" for x in ic["not_reached"]))
    vb = REAL_SCANS[next(i for i, s in enumerate(REAL_SCANS) if s[0] == bi[0]["scroll"] and s[1] == bi[0]["stamp"])]
    rd, err, _ = run_stage("redirect on one scan's CT chunks", so, scans=sub, faults=dict(redirect=[f"{vb[0]}/volumes/{vb[3]}/{vb[2]}/"]))
    ev = ledger_events(rd)
    check("module refuses the redirect: that block not scored and named with RedirectRefused, the others scored, Location never requested, refused event in the ledger",
          err is None and len(rd["rows"]) == len(bi) - 1 and sum("RedirectRefused" in x["reason"] for x in rd["not_reached"]) == 1 and ev.get("refused_redirect", 0) >= 1 and not any(h.startswith("elsewhere") for h in SRV.hits), (len(rd.get("rows", [])), rd.get("not_reached"), ev))
    gz, err, _ = run_stage("gzip on one scan's published chunks", so, scans=sub, faults=dict(gzip=[f"{vb[0]}/representations/"]))
    check("module refuses Content-Encoding on published chunks: that block not scored and named, refused_content_encoding in the ledger", err is None and len(gz["rows"]) == len(bi) - 1 and sum("ContentEncodingRefused" in x["reason"] for x in gz["not_reached"]) == 1 and ledger_events(gz).get("refused_content_encoding", 0) >= 1, (len(gz.get("rows", [])), ledger_events(gz)))
    fk = f"{vb[0]}/volumes/{vb[3]}/{vb[2]}/.zarray"
    fl, err, _ = run_stage("503 then 200 on a CT .zarray", so, scans=sub, faults=dict(flaky=[fk]))
    ev = ledger_events(fl)
    check("module retries a 503: run completes, retry event recorded, ledger equals the server's payload", err is None and len(fl["rows"]) == len(bi) and ev.get("retry_status_503", 0) == 1 and fl["net"]["bytes"] == SRV.served, (ev, fl.get("net", {}).get("bytes"), SRV.served))
    ho, err, _ = run_stage("host not on the allow-list", so, scans=sub, base=f"http://127.0.0.1:{PORT2}")
    check("host off the allow-list: every scan dropped with the refusal named, the other server received 0 requests, 0 bytes in the ledger", err is None and len(ho["dropped_scans"]) == len(bi) and all("not an allowed host" in v.get("error", "") for v in ho["scans"].values()) and not SRV2.hits and ho.get("net", {}).get("bytes", 0) == 0, (ho.get("scans"), SRV2.hits[:2]))
    bad_id = REAL_SCANS[next(i for i, s in enumerate(REAL_SCANS) if s[0] == bi[1]["scroll"] and s[1] == bi[1]["stamp"])][0]
    idr, err, _ = run_stage("identity changed since the probe", so, scans=sub, bucket=Bucket(bad_identity=[bad_id]))
    check("identity changed between probe and run: that scan dropped, its block listed as not reached, the others scored", err is None and any(bad_id in x for x in idr["dropped_scans"]) and any(x["reason"].startswith("scan dropped") for x in idr["not_reached"]) and len(idr["rows"]) == len(bi) - 1, (idr.get("dropped_scans"), len(idr.get("rows", []))))
    d = rewrite(so, mut_blocks=lambda b: b["blocks"][0].__setitem__("lo", [b["blocks"][0]["lo"][0] + 1] + b["blocks"][0]["lo"][1:]))
    gd, err, _ = run_stage("blocks file geometry tampered", so, scans=sub, blocks=os.path.join(d, "blocks_breadth_run.json"), budget=os.path.join(d, "run_budget.json"))
    check("a block whose geometry differs from the rule's positions is not run and is listed", err is None and any(x["reason"] == "block geometry differs from blocks file" for x in gd["not_reached"]) and len(gd["rows"]) == len(bi) - 1, gd.get("not_reached"))
    d = rewrite(so, mut_blocks=lambda b: b["blocks"][0].__setitem__("ct_shape", [1, 2, 3]))
    sd, err, _ = run_stage("shape recorded in the probe differs", so, scans=sub, blocks=os.path.join(d, "blocks_breadth_run.json"), budget=os.path.join(d, "run_budget.json"))
    check("a CT shape that differs from the one recorded by the probe drops that scan", err is None and len(sd["dropped_scans"]) == 1 and len(sd["rows"]) == len(bi) - 1, (sd.get("dropped_scans"), len(sd.get("rows", []))))
    same_out = tempfile.mkdtemp(prefix="breadth_run_")
    run_stage("first run in a directory", so, scans=sub, out=same_out)
    h0 = R.file_sha(os.path.join(same_out, "observed.json"))
    s2, err, _ = run_stage("second run in the same directory", so, scans=sub, out=same_out)
    check("run: a second run in the same output directory is refused and the first run's observed.json is untouched", err is None and R.file_sha(os.path.join(same_out, "observed.json")) == h0 and os.path.exists(os.path.join(same_out, "observed_refused.json")))
    od = tempfile.mkdtemp(prefix="breadth_run_clean_"); env = {k: v for k, v in os.environ.items() if k != "NETBUDGET_TEST_HOSTS"}
    reset_server()
    p = subprocess.run([sys.executable, "-I", os.path.join(D, "reproduce_breadth_run.py"), "--stage", "probe", "--out", od, "--cap", "1000000", "--base", "http://127.0.0.1:9"], env=env, capture_output=True, text=True)
    o = os.path.join(od, "observed.json"); eff = json.load(open(o)).get("effective_allow_list") if os.path.exists(o) else None
    check("real mode in a clean process: assert_real_run_env passes and records exactly the two S3 hosts before anything runs (pointed at a closed local port, which the allow-list refuses: no network request is made at all)",
          eff == sorted(nb.REAL_HOSTS) and not SRV.hits, (eff, p.stderr[-300:]))


if __name__ == "__main__":
    t = time.time(); unit_tests(); po = e2e_probe(); e2e_launcher_real(); e2e_run(po)
    n_p, n_f = len(PASSES), len(FAILS)
    print(f"\nDRY TEST breadth run: {n_p} passed, {n_f} failed, {time.time() - t:.0f} s")
    for f in FAILS: print("  FAILED:", f)
    json.dump(dict(all_pass=(n_f == 0), passed=n_p, failed=n_f, failed_checks=FAILS, seconds=round(time.time() - t)), open(os.path.join(D, "dry_result_breadth_run.json"), "w"), indent=1)
    sys.exit(1 if FAILS else 0)
