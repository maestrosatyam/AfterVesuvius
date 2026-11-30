#!/usr/bin/env python3
"""Offline dry test for repeat run (reproduce_repeat_run.py), its launcher, and their use of the shared ledger module. No bucket, no model weights.

Usage: python -I dry_test_repeat_run.py <repro directory> <inputs/initial_run_result.json> <blocks.json> <inputs/initial_run_result.json>   (the first argument is the directory holding this script; the test loads the scripts and ledger/ from it and writes dry_result.json into it: run it on a copy)

Everything runs against a loopback HTTP stand-in server (NETBUDGET_TEST_HOSTS) serving a synthetic bucket, through ledger/netbudget_v21.py;
a stub network returns logits that are a pointwise function of its (normalised) input, so every arm's mask is known in closed form.
Writes dry_result.json (all_pass, counts) into the repeat run directory; launch_repeat_run.py --write-manifest reads it.
"""
import functools, hashlib, http.server, importlib, importlib.util, json, os, shutil, socketserver, subprocess, sys, tempfile, threading, time
import numpy as np
import numcodecs
import torch

D = os.path.abspath(sys.argv[1])
SAVED = json.load(open(sys.argv[2])); REAL_BLOCKS = json.load(open(sys.argv[3])); REAL_RESULT = json.load(open(sys.argv[4]))
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"


# ------------------------------------------------------------------ stand-in server (started before the module is imported)
class Srv:
    def __init__(self):
        self.served = 0; self.hits = []; self.flaky_seen = set(); self.reads = {}
        self.faults = dict(redirect=[], gzip=[], flaky=[], flip_second=False)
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

spec = importlib.util.spec_from_file_location("runner", os.path.join(D, "reproduce_repeat_run.py")); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
lspec = importlib.util.spec_from_file_location("launcher", os.path.join(D, "launch_repeat_run.py")); L = importlib.util.module_from_spec(lspec); lspec.loader.exec_module(L)
nb = R.nb
sys.path.insert(0, os.path.join(D, "ledger")); import netbudget_suite as SU
REAL_SCANS = dict(R.SCANS)
FAILS, PASSES = [], []


def check(name, cond, detail=""):
    (PASSES if cond else FAILS).append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(detail)[:600]) if detail and not cond else ""), flush=True)


SHAPE = (1100, 1100, 1100)
NAMES = ["PHerc0009B", "PHerc0125", "PHerc0175A", "PHerc0343P", "PHerc1545"]
KIND = {"PHerc0009B": "bright", "PHerc0125": "near", "PHerc0175A": "bright", "PHerc0343P": "near", "PHerc1545": "dark"}
PARAM = {"bright": (140.0, 34.0), "near": (88.0, 80.0), "dark": (40.0, 30.0)}
LEVEL = {"PHerc0009B": 2, "PHerc0125": 0, "PHerc0175A": 0, "PHerc0343P": 2, "PHerc1545": 0}
VOL = {s: f"2025{i}000000-synthetic-{s}.zarr" for i, s in enumerate(NAMES)}
SYN_SCANS = {s: (VOL[s], LEVEL[s]) for s in NAMES}
GAIN = 4.0
XCUT = float(np.log(0.2 / 0.8)) / GAIN
BLOSC = numcodecs.Blosc(cname="zstd", clevel=1, shuffle=1)
PRED_BYTES = {}


class Bucket:
    def __init__(self, trend=False, bad_identity=(), resolution_as_int=False):
        self.trend, self.bad, self.res_int = trend, set(bad_identity), resolution_as_int; self.cache = {}

    def ct_chunk(self, scroll, idx):
        key = (scroll, idx, self.trend)
        if key not in self.cache:
            base, hw = PARAM[KIND[scroll]]
            rng = np.random.default_rng(int(hashlib.sha256(repr((scroll, idx)).encode()).hexdigest()[:8], 16))
            v = base + rng.uniform(-hw, hw, (128,) * 3)
            if self.trend:
                z = idx[0] * 128 + np.arange(128); v = v + (25.0 * ((z // 192) % 2) - 12.5)[:, None, None]
            self.cache[key] = np.clip(v, 1, 255).astype(np.uint8)
        return self.cache[key]

    def ct_box(self, scroll, lo, hi):
        out = np.empty([h - l for l, h in zip(lo, hi)], np.uint8)
        for cz in range(lo[0] // 128, (hi[0] - 1) // 128 + 1):
            for cy in range(lo[1] // 128, (hi[1] - 1) // 128 + 1):
                for cx in range(lo[2] // 128, (hi[2] - 1) // 128 + 1):
                    idx = (cz, cy, cx); a = self.ct_chunk(scroll, idx); src, dst = [], []
                    for i in range(3):
                        c0 = idx[i] * 128; s0, s1 = max(lo[i], c0), min(hi[i], c0 + 128)
                        src.append(slice(s0 - c0, s1 - c0)); dst.append(slice(s0 - lo[i], s1 - lo[i]))
                    out[tuple(dst)] = a[tuple(src)]
        return out

    def expected(self, scroll, x):
        x = x.astype(np.float32); base, hw = PARAM[KIND[scroll]]; n = 2.0 * hw
        return (x - (base - 0.5)) / np.sqrt((n * n - 1.0) / 12.0) > XCUT

    def pred_chunk(self, scroll, idx):
        key = (scroll, idx, self.trend)
        if key not in PRED_BYTES:
            lo = [i * 192 for i in idx]; hi = [l + 192 for l in lo]
            m = self.expected(scroll, self.ct_box(scroll, lo, hi))
            PRED_BYTES[key] = bytes(BLOSC.encode(np.ascontiguousarray(np.where(m, 255, 0).astype(np.uint8))))
        return PRED_BYTES[key]

    def serve(self, key, srv):
        parts = key.split("/"); scroll = parts[0]
        if scroll not in KIND:
            return None
        zarray = lambda chunks, comp: json.dumps(dict(shape=list(SHAPE), chunks=[chunks] * 3, dtype="|u1", fill_value=0, order="C", filters=None,
                                                      dimension_separator="/", compressor=comp, zarr_format=2)).encode()
        lev = LEVEL[scroll]
        if key.endswith("metadata.json"):
            md = dict(generated_at="2026-05-06T00:00:00Z", model=dict(disable_tta=True), post_processing=dict(threshold_value=0.2, topo_postprocess=False),
                      source=dict(volume_name=VOL[scroll] + ("X" if scroll in self.bad else ""), resolution=(lev if self.res_int else str(lev))))
            return json.dumps(md).encode()
        if parts[1] == "volumes":
            if parts[4] == ".zarray": return zarray(128, None)
            idx = tuple(int(p) for p in parts[4:7]); body = self.ct_chunk(scroll, idx).tobytes()
            srv.reads[key] = srv.reads.get(key, 0) + 1
            if srv.faults["flip_second"] and srv.reads[key] == 2 and sum(idx) % 8 == 0:
                body = bytes([body[0] ^ 1]) + body[1:]
            return body
        if parts[1] == "representations":
            if parts[-1] == ".zarray": return zarray(192, BLOSC.get_config())
            return self.pred_chunk(scroll, tuple(int(p) for p in parts[-3:]))
        return None


def reset_server(bucket=None, **faults):
    SRV.served = 0; SRV.hits.clear(); SRV.flaky_seen.clear(); SRV.reads.clear(); SRV2.served = 0; SRV2.hits.clear()
    SRV.faults = dict(redirect=[], gzip=[], flaky=[], flip_second=False); SRV.faults.update(faults); SRV.bucket = bucket or Bucket()
    SRV2.bucket = SRV.bucket


class StubDecoder: deep_supervision = True


class StubNet:
    decoder = StubDecoder()
    def load_state_dict(self, sd, strict=True): return None
    def eval(self): return self
    def __call__(self, x): return torch.cat([torch.zeros_like(x), GAIN * x], dim=1)


def make_blocks(path):
    P = R.steps(SHAPE[0]); blocks = []
    for i in range(12):
        sc = NAMES[i % 5]; g = [1 + (i % 7), 1 + ((i * 3) % 7), 1 + ((i * 5) % 7)]
        blocks.append(dict(scroll=sc, grid=g, lo=[P[x] for x in g], hi=[P[x + 1] + 192 for x in g]))
    json.dump(blocks, open(path, "w")); return blocks


def run_case(name, extra=None, bucket=None, faults=None, base=None, standin=True, prep=None, out=None):
    out = out or tempfile.mkdtemp(prefix="s002dry_")
    os.makedirs(out, exist_ok=True)
    ck = os.path.join(out, "c.pth"); open(ck, "wb").write(b"dummy")
    plans = os.path.join(out, "p.json"); json.dump({"foreground_intensity_properties_per_channel": {"0": {
        "mean": 87.54424285888672, "std": 47.74376678466797, "percentile_00_5": 0.0, "percentile_99_5": 212.0}}}, open(plans, "w"))
    bl = os.path.join(out, "blocks.json"); make_blocks(bl)
    R.CKPT_SHA = hashlib.sha256(b"dummy").hexdigest(); R.PLANS_SHA = hashlib.sha256(open(plans, "rb").read()).hexdigest()
    R.build_net = lambda p: StubNet(); R.SCANS = SYN_SCANS
    real_load = torch.load; torch.load = lambda *a, **k: {"network_weights": {}}
    reset_server(bucket, **(faults or {}))
    argv = sys.argv; sys.argv = ["run", "--ckpt", ck, "--plans", plans, "--blocks", bl, "--out", out, "--base", base or BASE] + (["--standin"] if standin else []) + (extra or [])
    if prep: prep(out)
    t = time.time(); err = None
    try: R.main()
    except Exception:
        import traceback; err = traceback.format_exc()
    finally:
        sys.argv = argv; torch.load = real_load
    o = os.path.join(out, "observed.json"); res = json.load(open(o)) if os.path.exists(o) else {}
    print(f"--- case {name}: rows={len(res.get('rows', []))} not_reached={len(res.get('not_reached', []))} dropped={res.get('dropped_scans')} "
          f"ledger={res.get('net', {}).get('bytes')} served={SRV.served} {time.time() - t:.0f}s outcome={json.dumps(res.get('outcome'))[:160]}", flush=True)
    if err: print(err)
    return res, err, out


def ledger_events(res):
    ev = {}
    for v in res.get("net", {}).get("by_note", {}).values():
        for k, n in v.get("events", {}).items(): ev[k] = ev.get(k, 0) + n
    return ev


class V21Adapter:       # the module's own known-answer suite, run through the same module this script imports
    name = "netbudget_v21"; supports_range = True; supports_head = True; supports_concurrency = True; block_bytes = 262_144
    def head(self, url, note): return nb.head(url, note)
    def configure(self, cap, ledger, allowed):
        nb.LEDGER_NAME = "suite"; nb.CAP_BYTES = int(cap); nb.LEDGER = ledger; nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(allowed); nb.BACKOFF = 0.02
    def get(self, url, note, max_bytes=None, retries=0, byte_range=None):
        kw = dict(note=note, max_bytes=max_bytes, retries=retries)
        if byte_range is not None: kw["byte_range"] = byte_range
        return nb.fetch(url, **kw)
    def counted(self): return nb.total()


STUB_CHILD = '''import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledger")); import netbudget_v21 as nb
a = sys.argv; out = a[a.index("--out") + 1]; cap = int(a[a.index("--cap") + 1]); base = a[a.index("--base") + 1]
nb.LEDGER_NAME = "repeat-run"; nb.CAP_BYTES = cap; nb.LEDGER = os.path.join(out, "net_ledger_repeat_run.json")
for i in range(30): nb.fetch(base + "/PHerc0125/volumes/v/0/%d/0/0" % (i % 3), note="stub", max_bytes=3_000_000)
led = json.load(open(nb.LEDGER)); json.dump({"outcome": {"stub": "done"}, "net": {"bytes": led["total_bytes"], "requests": led["requests"]}}, open(os.path.join(out, "observed.json"), "w"))
print("stub done")
'''


def unit_tests():
    # ---- identity on real saved records, pins, geometry, the 12 real blocks
    for sc, (vol, lev) in REAL_SCANS.items():
        check(f"identity real record {sc}", R.identity_ok(SAVED["scans"][sc], vol, lev))
    c = dict(SAVED["scans"]["PHerc0125"]); v, lv = REAL_SCANS["PHerc0125"]
    check("identity rejects wrong volume / level / TTA / shape / threshold / empty",
          not R.identity_ok(dict(c, volume_name="x"), v, lv) and not R.identity_ok(c, v, 2) and not R.identity_ok(dict(c, disable_tta=False), v, lv)
          and not R.identity_ok(dict(c, pred_shape=[1, 2, 3]), v, lv) and not R.identity_ok(dict(c, threshold=0.5), v, lv) and not R.identity_ok({}, v, lv))
    check("pins match this environment", R.env_mismatch(R.env_info()) == {}, R.env_mismatch(R.env_info()))
    keep = dict(R.PINS); R.PINS["numpy"] = "0.0"; check("pins mismatch is detected", "numpy" in R.env_mismatch(R.env_info())); R.PINS.update(keep)
    for sc in REAL_SCANS:
        for n in SAVED["scans"][sc]["ct_shape"]:
            P = R.steps(n); ok = P[0] == 0 and P[-1] == n - R.PATCH and all(0 < b - a <= 96 for a, b in zip(P, P[1:]))
            for g in (1, len(P) // 2, len(P) - 3):
                lo = max(P[g + 1], P[g - 1] + R.PATCH); hi = min(P[g] + R.PATCH, P[g + 2]); ok &= (P[g] <= lo < hi <= P[g + 1] + R.PATCH) and hi - lo >= 80
            if not ok: break
        check(f"geometry {sc}", ok)
    ok, bad = True, []
    for i, b in enumerate(REAL_BLOCKS):
        shape = SAVED["scans"][b["scroll"]]["ct_shape"]; P = [R.steps(n) for n in shape]; g = b["grid"]
        lo = [P[d][g[d]] for d in range(3)]; hi = [P[d][g[d] + 1] + R.PATCH for d in range(3)]
        cl = [max(P[d][g[d] + 1], P[d][g[d] - 1] + R.PATCH) for d in range(3)]; ch = [min(P[d][g[d]] + R.PATCH, P[d][g[d] + 2]) for d in range(3)]
        row = REAL_RESULT["rows"][i]
        if not (lo == b["lo"] and hi == b["hi"] and lo == row["context_lo_zyx"] and hi == row["context_hi_zyx"] and cl == row["cell_lo_zyx"] and ch == row["cell_hi_zyx"]):
            ok = False; bad.append(i)
    check("geometry code reproduces the 12 real blocks, contexts and scored cells of initial reproduction run", ok and len(REAL_BLOCKS) == 12, bad)
    check("real blocks.json and reference rows carry the fields the runner reads",
          all({"scroll", "grid", "lo", "hi"} <= set(b) for b in REAL_BLOCKS) and all(b["scroll"] in REAL_SCANS for b in REAL_BLOCKS)
          and all({"index", "dice_declared_published", "dice_zscore_published", "dice_declared_zscore", "pos"} <= set(r) and {"declared_normalisation", "per_patch_zscore", "published_mask"} <= set(r["pos"]) for r in REAL_RESULT["rows"]))
    rr = R.reproduction_rule(REAL_RESULT["rows"], {r["index"]: r for r in REAL_RESULT["rows"]}, 12)[0]
    check("initial reproduction run result.json reproduces itself under the reproduction rule", rr == "REPRODUCED", rr)
    # ---- decision functions
    def row(i, di, dii, dio, pi=1000, pii=1000, piii=1000, div=None):
        r = dict(index=i, dice_declared_published=di, dice_zscore_published=dii, dice_declared_zscore=dio, pos=dict(declared_normalisation=pi, per_patch_zscore=pii, published_mask=piii))
        if div is not None: r["dice_blockzscore_published"] = div
        return r
    ref = {i: row(i, .90, .9995, .90) for i in range(12)}; same = [row(i, .9004, .9990, .8995) for i in range(12)]
    check("reproduction REPRODUCED", R.reproduction_rule(same, ref, 12)[0] == "REPRODUCED")
    off = [dict(r) for r in same]; off[3]["dice_declared_published"] = .903
    check("reproduction NOT REPRODUCED (Dice off by 0.003)", R.reproduction_rule(off, ref, 12)[0] == "NOT REPRODUCED")
    off = [dict(r, pos=dict(r["pos"])) for r in same]; off[5]["pos"]["per_patch_zscore"] = 1002
    check("reproduction NOT REPRODUCED (count off by 0.2 %)", R.reproduction_rule(off, ref, 12)[0] == "NOT REPRODUCED")
    check("reproduction INCOMPLETE", R.reproduction_rule(same[:11], ref, 12)[0] == "INCOMPLETE")
    spec = [row(i, .9, .9995, .9, div=(.9970 if i < 10 else .9994)) for i in range(12)]
    check("specific SPECIFIC (10 of 12)", R.specific_rule(spec, 12)[0] == "SPECIFIC")
    spec = [row(i, .9, .9995, .9, div=(.9970 if i < 9 else .9994)) for i in range(12)]
    check("specific NOT SPECIFIC (9 of 12)", R.specific_rule(spec, 12)[0] == "NOT SPECIFIC")
    check("specific INCOMPLETE", R.specific_rule(spec[:5], 12)[0] == "INCOMPLETE")
    # ---- expected-output checker
    env = R.env_info()
    obs = dict(chunk_hashes={"a": "1", "b": "2"}, env=env, rows=[dict(index=0, published_sha="p", arm_sha={"declared_normalisation": "x", "per_patch_zscore": "y"}, dice_declared_published=.9, dice_zscore_published=.99, dice_declared_zscore=.9)])
    exp = json.loads(json.dumps(dict(chunk_hashes={"a": "1", "b": "2", "c": "3"}, env=env, rows=obs["rows"])))
    check("expected check passes (subset of chunks)", R.check_expected(obs, exp)["verdict"] == "CHECK PASSED")
    def mut(f):
        e = json.loads(json.dumps(exp)); f(e); return e
    check("expected check fails on input chunk change", R.check_expected(obs, mut(lambda e: e["chunk_hashes"].__setitem__("a", "9")))["verdict"] == "CHECK FAILED")
    check("expected check fails on published cell change", R.check_expected(obs, mut(lambda e: e["rows"][0].__setitem__("published_sha", "q")))["verdict"] == "CHECK FAILED")
    check("arm hash mismatch fails when environments are equal", R.check_expected(obs, mut(lambda e: e["rows"][0]["arm_sha"].__setitem__("declared_normalisation", "z")))["verdict"] == "CHECK FAILED")
    e3 = mut(lambda e: (e["rows"][0]["arm_sha"].__setitem__("declared_normalisation", "z"), e["env"].__setitem__("cpu_model", "other"))); r3 = R.check_expected(obs, e3)
    check("arm hash mismatch is informational when environments differ", r3["verdict"] == "CHECK PASSED" and not r3["arm_hashes_enforced"], r3)
    check("expected check fails on number deviation", R.check_expected(obs, mut(lambda e: e["rows"][0].__setitem__("dice_declared_published", .95)))["verdict"] == "CHECK FAILED")
    check("expected check fails when no chunk could be compared", R.check_expected(obs, mut(lambda e: e.__setitem__("chunk_hashes", {"zz": "1"})))["verdict"] == "CHECK FAILED")
    # ---- the ledger module itself: its known-answer suite, run through this script's copy of the module (restoring the allow-list afterwards)
    saved_hosts = set(nb.ALLOWED_HOSTS); saved_backoff = nb.BACKOFF
    suite = SU.run_suite(V21Adapter(), verbose=False)
    nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(saved_hosts); nb.BACKOFF = saved_backoff
    check(f"ledger module known-answer suite passes on the copied module ({len(suite)} cases)", len(suite) >= 30 and all(r["pass_"] for r in suite), [r["case"] for r in suite if not r["pass_"]])
    check("module identity: version 2.1, file hash is the pinned one", nb.__version__ == "2.1" and hashlib.sha256(open(nb.__file__, "rb").read()).hexdigest().startswith("cef9cd1ddc5c57d9"))
    # ---- chunk re-read through the module
    tmp = tempfile.mkdtemp(); nb.LEDGER_NAME = "u"; nb.CAP_BYTES = 10 ** 9; nb.LEDGER = os.path.join(tmp, "l.json"); R.BASE = BASE
    reset_server(flip_second=True); z = R.ZArr("PHerc0125/volumes/v/0", "ct"); z.chunk((0, 0, 0)); z.chunk((0, 0, 1))
    try: z.recheck(lambda idx: True); ok = False
    except R.ChunkChanged: ok = True
    check("re-read of a changed chunk raises ChunkChanged", ok)
    reset_server(); nb.LEDGER = os.path.join(tmp, "l2.json"); z = R.ZArr("PHerc0125/volumes/v/0", "ct"); z.chunk((0, 0, 0)); z.chunk((1, 0, 0))
    check("re-read of unchanged chunks passes and counts", z.recheck(lambda idx: True) == 2)
    # ---- launcher (stub child in a temporary copy: the real script runs in-process below; here the plumbing is tested)
    ld = tempfile.mkdtemp(prefix="s002launch_"); os.makedirs(os.path.join(ld, "ledger"))
    for f in L.LISTED: shutil.copy(os.path.join(D, f), os.path.join(ld, f))
    open(os.path.join(ld, "reproduce_repeat_run.py"), "w").write(STUB_CHILD)
    man = os.path.join(ld, "REPEAT_RUN_MANIFEST.json")
    try: L.run(os.path.join(ld, "o0"), 10 ** 8, [], standin_port=PORT, iface="lo", manifest=man, d=ld); ok = False
    except SystemExit as e: ok = "no manifest" in str(e)
    check("launcher refuses to run without a manifest", ok)
    json.dump(dict(dryrun_all_pass=False, hashes=L.hashes(ld)), open(man, "w"))
    try: L.run(os.path.join(ld, "o0"), 10 ** 8, [], standin_port=PORT, iface="lo", manifest=man, d=ld); ok = False
    except SystemExit as e: ok = "did not pass" in str(e)
    check("launcher refuses when the dry test did not pass", ok)
    json.dump(dict(dryrun_all_pass=True, hashes=L.hashes(ld), stamp="t"), open(man, "w"))
    reset_server(); out1 = os.path.join(ld, "o1")
    code = L.run(out1, 10 ** 8, [], standin_port=PORT, iface="lo", manifest=man, d=ld)
    rec = json.load(open(os.path.join(out1, "launch_report.json"))); bs = rec["backstop"]
    check("launcher runs the child inside rx_backstop: exit 0, not killed, cap 1.1 x remaining + 50 MB for the same explicit cap",
          code == 0 and not bs["killed"] and bs["backstop_cap"] == int(1.1 * 10 ** 8 + 50_000_000) and rec["cap_bytes"] == 10 ** 8, bs)
    check("launch report carries ledger bytes equal to the server's payload and an interface/ledger ratio >= 1",
          rec["ledger_bytes"] == SRV.served and bs["interface_over_ledger"] is not None and bs["interface_over_ledger"] >= 1.0, (rec["ledger_bytes"], SRV.served, bs.get("interface_over_ledger")))
    check("launch report: hashes of all listed files, IST stamps, pass table", set(rec["manifest_hashes"]) == set(L.LISTED) and rec["started"].endswith("IST") and rec["ended"].endswith("IST") and len(rec["pass_table"]) == 3)
    txt = open(os.path.join(out1, "launch_report.json")).read() + open(os.path.join(out1, "rx_backstop_report.json")).read()
    check("launch and backstop reports hold no absolute paths", "/" + "home/" not in txt and "/" + "tmp/" not in txt and "/" + "opt/" not in txt, [w for w in ("/" + "home/", "/" + "tmp/", "/" + "opt/") if w in txt])
    try: L.run(out1, 10 ** 8, [], standin_port=PORT, iface="lo", manifest=man, d=ld); ok = False
    except SystemExit as e: ok = "one run per directory" in str(e)
    check("launcher refuses a second run in the same directory", ok)
    with open(os.path.join(ld, "launch_repeat_run.py"), "a") as f: f.write("\n# changed\n")
    try: L.run(os.path.join(ld, "o2"), 10 ** 8, [], standin_port=PORT, iface="lo", manifest=man, d=ld); ok = False
    except SystemExit as e: ok = "differs from the manifest" in str(e)
    check("launcher refuses when a listed file differs from the manifest, before anything else (no directory created)", ok and not os.path.exists(os.path.join(ld, "o2")))
    shutil.copy(os.path.join(D, "launch_repeat_run.py"), os.path.join(ld, "launch_repeat_run.py"))
    try: L.run(os.path.join(ld, "o4"), 10 ** 8, [], standin_port=None, iface="lo", manifest=man, d=ld); ok = False
    except RuntimeError as e: ok = "NETBUDGET_TEST_HOSTS" in str(e)
    check("launcher: assert_real_run_env refuses a real-mode launch while NETBUDGET_TEST_HOSTS is set (module's own refusal)", ok)


def e2e():
    full, err, out_full = run_case("full (12 blocks, the declared-normalisation, per-patch z-score and block-level z-score arms)")
    rows = full.get("rows", [])
    check("e2e full runs without error", err is None, err)
    check("e2e 12 blocks scored, none missing", len(rows) == 12 and not full.get("not_reached") and not full.get("dropped_scans"), full.get("not_reached"))
    check("e2e module recorded: netbudget_v21 version 2.1, file hash, effective allow-list", full["module"]["version"] == "2.1" and full["module"]["sha256"].startswith("cef9cd1d")
          and any(h.startswith("127.0.0.1:") for h in full["effective_allow_list"]))
    check("e2e ledger total equals the payload bytes the server wrote (clean run)", full["net"]["bytes"] == SRV.served and full["net"]["requests"] == len(SRV.hits), (full["net"]["bytes"], SRV.served))
    check("e2e ledger notes by kind: ct, pred, meta and both re-read kinds; no refusals or retries", {"ct", "pred", "meta", "ct_recheck", "pred_recheck"} <= set(full["net"]["by_note"])
          and not any(k.startswith(("refused", "retry", "failed", "short")) for k in ledger_events(full)), ledger_events(full))
    check("e2e per-patch z-score arm reproduces the published cell (Dice >= 0.99 on all)", bool(rows) and min(r["dice_zscore_published"] for r in rows) >= 0.99, [round(r["dice_zscore_published"], 4) for r in rows])
    check("e2e block-level z-score arm present and close to ii when patch and context statistics agree", bool(rows) and all("dice_blockzscore_published" in r for r in rows) and min(r["dice_zscore_blockzscore"] for r in rows) >= 0.99)
    check("e2e hashes recorded: chunks, arm masks, published cell; re-read counts positive",
          len(full.get("chunk_hashes", {})) > 100 and all(set(r["arm_sha"]) == {"declared_normalisation", "per_patch_zscore", "block_zscore"} and len(r["published_sha"]) == 64 and r["rechecked_chunks"]["ct"] > 0 and r["rechecked_chunks"]["pred"] > 0 for r in rows))
    check("e2e contrast outcome computed; reproduction not checked without reference", full["outcome"]["specific"] in ("SPECIFIC", "NOT SPECIFIC") and full["outcome"]["reproduction"].startswith("NOT CHECKED"))
    check("e2e bytes within the 1.5 GB cap", full["net"]["bytes"] <= 1_500_000_000, full["net"]["bytes"])
    ref = os.path.join(out_full, "observed.json"); exp = os.path.join(out_full, "expected_candidate.json")
    check("e2e expected_candidate.json written", os.path.exists(exp))
    q, err, _ = run_case("quick + reference + expected", ["--quick", "--reference", ref, "--expected", exp])
    check("e2e quick selects blocks 8, 2, 7 with the declared-normalisation and per-patch arms", err is None and [r["index"] for r in q.get("rows", [])] == [8, 2, 7] and q["arms"] == ["declared_normalisation", "per_patch_zscore"], q.get("arms"))
    check("e2e quick REPRODUCED against the reference", q["outcome"]["reproduction"] == "REPRODUCED", q["outcome"])
    ec = q["outcome"]["expected_check"]
    check("e2e quick passes the expected-output check with exact hashes (same environment)", ec["verdict"] == "CHECK PASSED" and ec["arm_hashes_enforced"] and ec["input_chunks_compared"] > 10 and not ec["arm_hash_mismatch"], ec)
    bad_ref = json.load(open(ref)); bad_ref["rows"][8]["dice_declared_published"] += 0.01; br = os.path.join(out_full, "bad_ref.json"); json.dump(bad_ref, open(br, "w"))
    q2, err, _ = run_case("quick, perturbed reference", ["--quick", "--reference", br])
    check("e2e NOT REPRODUCED against a perturbed reference", q2["outcome"]["reproduction"] == "NOT REPRODUCED", q2.get("outcome"))
    bad_exp = json.load(open(exp)); bad_exp["chunk_hashes"] = {k: "0" * 64 for k in bad_exp["chunk_hashes"]}; be = os.path.join(out_full, "bad_exp.json"); json.dump(bad_exp, open(be, "w"))
    q3, err, _ = run_case("quick, tampered expected", ["--quick", "--expected", be]); ec3 = q3["outcome"]["expected_check"]
    check("e2e tampered expected output gives CHECK FAILED with the chunks named", ec3["verdict"] == "CHECK FAILED" and len(ec3["input_mismatch"]) > 10)
    t, err, _ = run_case("trend bucket, quick, three arms", ["--quick", "--arms", "declared_normalisation,per_patch_zscore,block_zscore"], bucket=Bucket(trend=True))
    check("e2e block-level z-score arm differs from per-patch z-score arm when patch and context statistics differ", err is None and len(t.get("rows", [])) == 3 and min(r["dice_zscore_blockzscore"] for r in t["rows"]) < 0.99 and max(r["dice_zscore_blockzscore"] for r in t["rows"]) < 0.9999)
    c, err, _ = run_case("chunk changes on second read", faults=dict(flip_second=True))
    check("e2e ABORT when an input chunk changes between two reads", err is None and str(c.get("outcome")).startswith("ABORT"), c.get("outcome"))
    bc, err, _ = run_case("byte cap 300 MB", ["--cap", "300000000", "--reference", ref])
    check("e2e byte cap: clean stop, blocks listed, ledger never over the cap (reserve-before-read), reproduction INCOMPLETE",
          err is None and bc["net"]["bytes"] <= 300_000_000 and len(bc["not_reached"]) > 0 and len(bc["rows"]) + len(bc["not_reached"]) == 12 and bc["outcome"]["reproduction"] == "INCOMPLETE" and bc["net"]["bytes"] == SRV.served,
          (bc.get("net", {}).get("bytes"), SRV.served, bc.get("outcome")))
    keep = R.CAP_INFER_S; R.CAP_INFER_S = 1.0
    ic, err, _ = run_case("inference cap", ["--reference", ref]); R.CAP_INFER_S = keep
    check("e2e inference cap: nothing starts, all 12 listed, INCOMPLETE", err is None and not ic["rows"] and len(ic["not_reached"]) == 12 and ic["outcome"]["reproduction"] == "INCOMPLETE")
    # ---- the module's refusals firing on this script
    rd, err, _ = run_case("redirect on one scan's CT chunks", ["--reference", ref], faults=dict(redirect=["PHerc0175A/volumes"]))
    ev = ledger_events(rd)
    check("e2e module refuses the redirect: affected blocks not scored and named, others scored, Location never requested, refused_redirect in the ledger",
          err is None and len(rd["rows"]) == 10 and sum("RedirectRefused" in x["reason"] for x in rd["not_reached"]) == 2 and ev.get("refused_redirect", 0) >= 2 and not any(h.startswith("elsewhere") for h in SRV.hits),
          (len(rd.get("rows", [])), rd.get("not_reached"), ev))
    gz, err, _ = run_case("gzip on one scan's published chunks", faults=dict(gzip=["PHerc0125/representations"]))
    ev = ledger_events(gz)
    check("e2e module refuses Content-Encoding: affected blocks not scored and named, refused_content_encoding in the ledger",
          err is None and len(gz["rows"]) == 9 and sum("ContentEncodingRefused" in x["reason"] for x in gz["not_reached"]) == 3 and ev.get("refused_content_encoding", 0) >= 3, (len(gz.get("rows", [])), ev))
    first_key = "PHerc0009B/volumes/" + VOL["PHerc0009B"] + "/2/.zarray"
    fl, err, _ = run_case("503 then 200 on a CT .zarray", faults=dict(flaky=[first_key]))
    ev = ledger_events(fl)
    check("e2e module retries a 503, every attempt charged: run completes, retry event recorded, ledger equals the server's payload",
          err is None and len(fl["rows"]) == 12 and ev.get("retry_status_503", 0) == 1 and fl["net"]["bytes"] == SRV.served, (ev, fl.get("net", {}).get("bytes"), SRV.served))
    ho, err, _ = run_case("host not on the allow-list", base=f"http://127.0.0.1:{PORT2}")
    check("e2e module refuses a host off the allow-list: every scan dropped with the refusal named, the other server received 0 requests, 0 bytes in the ledger",
          err is None and len(ho["dropped_scans"]) == 5 and all("not an allowed host" in v.get("error", "") for v in ho["scans"].values()) and not SRV2.hits and ho.get("net", {}).get("bytes", 0) == 0, (ho.get("scans"), SRV2.hits))
    rr, err, _ = run_case("real mode while NETBUDGET_TEST_HOSTS is set", standin=False)
    check("e2e assert_real_run_env refuses (NETBUDGET_TEST_HOSTS set), nothing requested, outcome REFUSED", err is None and str(rr["outcome"]["run"]).startswith("REFUSED") and "NETBUDGET_TEST_HOSTS" in rr["outcome"]["run"] and not SRV.hits, rr.get("outcome"))
    same_out = tempfile.mkdtemp(prefix="s002dry_")
    run_case("first run in a directory", ["--quick"], out=same_out)
    s2, err, _ = run_case("second run in the same directory", ["--quick"], out=same_out)
    check("e2e second run in the same output directory is refused", str(s2["outcome"]["run"]).startswith("REFUSED") and "one run per directory" in s2["outcome"]["run"], s2.get("outcome"))
    od = tempfile.mkdtemp(prefix="s002dry_"); env = {k: v for k, v in os.environ.items() if k != "NETBUDGET_TEST_HOSTS"}
    reset_server()
    p = subprocess.run([sys.executable, "-I", os.path.join(D, "reproduce_repeat_run.py"), "--ckpt", os.path.join(od, "none.pth"), "--plans", os.path.join(od, "none.json"),
                        "--blocks", os.path.join(od, "none.json"), "--out", od], env=env, capture_output=True, text=True)
    o = os.path.join(od, "observed.json"); eff = json.load(open(o)).get("effective_allow_list") if os.path.exists(o) else None
    check("real mode in a clean process: assert_real_run_env passes and records exactly the two S3 hosts before anything else runs; no request to the stand-in",
          eff == sorted(nb.REAL_HOSTS) and not SRV.hits, (eff, p.stderr[-200:]))
    keep = dict(R.PINS); R.PINS["scipy"] = "0.0"
    em, err, _ = run_case("environment mismatch, no flag")
    check("e2e environment mismatch refuses to run, no request made", err is None and str(em["outcome"]["run"]).startswith("REFUSED") and not SRV.hits, em.get("outcome"))
    em2, err, _ = run_case("environment mismatch with --allow-env-mismatch", ["--quick", "--allow-env-mismatch"])
    check("e2e --allow-env-mismatch runs and records the mismatch", err is None and len(em2.get("rows", [])) == 3 and "scipy" in em2.get("env_mismatch", {}))
    R.PINS.update(keep)
    idr, err, _ = run_case("identity mismatch on one scan", ["--reference", ref], bucket=Bucket(bad_identity=["PHerc0125"]))
    check("e2e identity mismatch drops that scan only; its blocks listed; INCOMPLETE", err is None and idr["dropped_scans"] == ["PHerc0125"] and all(r["scroll"] != "PHerc0125" for r in idr["rows"])
          and any(x["reason"].startswith("scan dropped") for x in idr["not_reached"]) and idr["outcome"]["reproduction"] == "INCOMPLETE")
    ri, err, _ = run_case("resolution stored as integer", ["--quick"], bucket=Bucket(resolution_as_int=True))
    check("e2e resolution as integer or string both pass identity", err is None and not ri["dropped_scans"] and len(ri["rows"]) == 3)


if __name__ == "__main__":
    t = time.time(); unit_tests(); e2e()
    n_p, n_f = len(PASSES), len(FAILS)
    print(f"\nDRY TEST repeat run: {n_p} passed, {n_f} failed, {time.time() - t:.0f} s")
    for f in FAILS: print("  FAILED:", f)
    json.dump(dict(all_pass=(n_f == 0), passed=n_p, failed=n_f, failed_checks=FAILS, seconds=round(time.time() - t)), open(os.path.join(D, "dry_result.json"), "w"), indent=1)
    sys.exit(1 if FAILS else 0)
