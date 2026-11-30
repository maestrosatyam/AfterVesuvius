#!/usr/bin/env python3
"""Validation of preflight_bytes.py against one measured grow run (the run with grids of the real-tool byte measurement): predict from HEAD requests the bytes that run downloaded, then compare.

What is compared (pass criteria fixed BEFORE any real run):
  P1 predicted bytes of the 848 grid slice files == 456,315,184 B, the sum of their file sizes in the run's cache (stored as received): exact equality.
  P2 predicted size of the catalogue == 9,387,054 B (the gzip size seen earlier; inferred to be what crossed the network): exact equality of Content-Length with that figure.
  P3 predicted size of the one prediction chunk == 38,454 B (the size of the same chunk file in an earlier local copy): exact equality.
  P4 predicted total with margin is within +-2 % of the interface bytes of that run, 470,739,414 B.
  P5 the sweep itself stays inside its caps: requests <= 1,200; interface bytes of the sweep <= 20,000,000; zero object-body bytes (only the one .zarray GET).
A failed criterion is reported as failed; nothing is tuned afterwards.

  validate_preflight.py --dryrun          loopback stand-in with the same file list (no bucket); writes validation/dryrun_result.json and the hash manifest if it passes
  validate_preflight.py --real            the real HEAD sweep: only on an explicit go; verifies the manifest, refuses test hosts, one run only; interface counter on eth0 with a 20 MB kill cap"""
import os, sys, json, hashlib, subprocess, time, threading, tempfile, socketserver, http.server, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.normpath(os.path.join(HERE, "..")); sys.path.insert(0, KIT)
RUNFILES = json.load(open(os.path.join(HERE, "grid_run_requested_files.json"))); MEAS = dict(grid_bytes=456_315_184, catalogue=9_387_054, chunk=38_454, interface=470_739_414)
BASE = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"; PRED = "PHerc0125/representations/predictions/surfaces/20250821151825-surface-20260413222639-surface-m7-L0-th0.2.zarr"
LISTED = ["validate_preflight.py", "grid_run_requested_files.json", "../preflight_bytes.py", "../../netbudget/netbudget_v21.py", "../../netbudget/rx_backstop.py"]; MANIFEST = os.path.join(HERE, "manifest.json"); REAL_OUT = os.path.join(HERE, "real_result.json")
def sha(p): return hashlib.sha256(open(os.path.join(HERE, p), "rb").read()).hexdigest()
def hashes(): return {f: sha(f) for f in LISTED if os.path.exists(os.path.join(HERE, f))}
def grid_list(path):
    with open(path, "w") as f:
        for d, idx in RUNFILES["grid_indices"].items():
            for i in idx: f.write(f"{d} {i}\n")
def sweep(base, pred, work, iface, cap_iface, allow=None, ledger=None):
    gl = os.path.join(work, "grids.txt"); grid_list(gl); out = os.path.join(work, "manifest_preflight.json"); rep = os.path.join(work, "backstop.json")
    cmd = [sys.executable, os.path.join(KIT, "preflight_bytes.py"), "--base", base, "--prediction", pred, "--chunk", ",".join(RUNFILES["chunks_requested"][0][1:]), "--grid-list", gl, "--out", out, "--max-requests", "1200", "--body-cap", "1000000", "--workers", "8", "--ledger", ledger or os.path.join(work, "ledger.json")]
    for h in allow or []: cmd += ["--allow-host", h]
    bs = [sys.executable, os.path.join(HERE, "..", "..", "netbudget", "rx_backstop.py"), "--cap", str(cap_iface), "--iface", iface, "--interval", "0.5", "--report", rep, "--"] + cmd
    t0 = time.time(); p = subprocess.run(bs, capture_output=True, text=True); wall = time.time() - t0
    return p, (json.load(open(out)) if os.path.exists(out) else None), (json.load(open(rep)) if os.path.exists(rep) else {}), wall
def evaluate(m, rep, expect):
    grid = m["by_kind"]["grid"]["bytes"]; cat = [o for o in m["objects"] if o["kind"] == "catalogue"][0]["size"]; ch = [o for o in m["objects"] if o["kind"] == "chunk"][0]["size"]; tot = m["total_with_margin_bytes"]
    rows = [("P1 grid slice files: predicted bytes equal the cache bytes of the run", grid == expect["grid_bytes"], dict(predicted=grid, measured=expect["grid_bytes"], files=m["by_kind"]["grid"]["present"])),
            ("P2 catalogue Content-Length equals the inferred wire size", cat == expect["catalogue"], dict(predicted=cat, expected=expect["catalogue"])),
            ("P3 prediction chunk stored size equals the earlier local copy's file size", ch == expect["chunk"], dict(predicted=ch, expected=expect["chunk"])),
            ("P4 predicted total with margin is within 2 % of the run's interface bytes", abs(tot - expect["interface"]) <= 0.02 * expect["interface"], dict(predicted_total=m["total_object_bytes"], margin=m["framing_margin_bytes"], with_margin=tot, interface=expect["interface"], ratio=round(tot / expect["interface"], 4))),
            ("P5 the sweep stayed inside its caps (requests <= 1200, interface <= 20 MB, only the .zarray body)", m["preflight_cost"]["requests"] <= 1200 and (rep.get("interface_delta_bytes") or 0) <= 20_000_000 and not rep.get("killed") and m["preflight_cost"]["body_bytes_ledger"] < 1000,
             dict(requests=m["preflight_cost"]["requests"], interface_bytes=rep.get("interface_delta_bytes"), body_bytes=m["preflight_cost"]["body_bytes_ledger"], killed=rep.get("killed")))]
    return [dict(check=n, passed=bool(ok), **d) for n, ok, d in rows]
class Stand(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True
def dryrun():
    gi = RUNFILES["grid_indices"]; n = sum(len(v) for v in gi.values()); base_sz, rem = divmod(MEAS["grid_bytes"], n); sizes = {}; k = 0
    for d, idx in gi.items():
        for i in idx: sizes[f"{d}/{i:06d}.grid"] = base_sz + (1 if k < rem else 0); k += 1
    gdir = PRED[:-5] + ".normal-grids"; objs = {f"{PRED}/0/.zarray": (json.dumps({"chunks": [192, 192, 192], "shape": [20840, 8387, 8387], "dimension_separator": "/"}).encode(), 0, None),
                                             f"{PRED}/0/54/28/17": (None, MEAS["chunk"], None), "metadata.json": (None, MEAS["catalogue"], "gzip"), f"{gdir}/metadata.json": (b"m" * 268, 0, None)}
    for k2, s in sizes.items(): objs[f"{gdir}/{k2}"] = (None, s, None)
    hits = []
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def _go(self, head):
            key = self.path.lstrip("/"); hits.append((self.command, key)); o = objs.get(key)
            if not o: self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
            body, size, enc = o; ln = len(body) if body is not None else size; self.send_response(200); self.send_header("Content-Length", str(ln))
            if enc: self.send_header("Content-Encoding", enc)
            self.end_headers()
            if not head and body is not None: self.wfile.write(body)
        def do_GET(self): self._go(False)
        def do_HEAD(self): self._go(True)
    srv = Stand(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); host = f"127.0.0.1:{srv.server_address[1]}"; work = tempfile.mkdtemp(prefix="pfval_")
    p, m, rep, wall = sweep(f"http://{host}", PRED, work, "lo", 20_000_000, allow=[host]); srv.shutdown(); res = []
    ok_run = p.returncode == 0 and m is not None; res.append(dict(check="D0 the sweep ran on the loopback stand-in (exit 0)", passed=ok_run, wall_s=round(wall, 1), stderr=p.stderr[-200:]))
    if ok_run:
        res += evaluate(m, rep, MEAS); res.append(dict(check="D6 stand-in saw 1 GET (.zarray) and one HEAD per object, no repeats", passed=sum(1 for c, _ in hits if c == "GET") == 1 and len(hits) == 1 + 848 + 1 + 1 + 1 and len({k for _, k in hits}) == len(hits), gets=sum(1 for c, _ in hits if c == "GET"), requests=len(hits)))
    allp = all(r["passed"] for r in res); out = dict(kind="dry run on a loopback stand-in (no bucket): mechanics and arithmetic only, the stand-in serves the sizes the criteria expect", results=res, all_pass=allp)
    json.dump(out, open(os.path.join(HERE, "dryrun_result.json"), "w"), indent=1)
    if allp: json.dump(dict(dryrun_all_pass=True, hashes=hashes(), written=time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())), open(MANIFEST, "w"), indent=1)
    shutil.rmtree(work, ignore_errors=True)
    for r in res: print(("PASS " if r["passed"] else "FAIL ") + r["check"], json.dumps({k: v for k, v in r.items() if k not in ("check", "passed")})[:200])
    print("ALL PASS" if allp else "SOME FAILED", len(res), "checks"); return 0 if allp else 1
def real():
    if not os.path.exists(MANIFEST): sys.exit("REFUSED: no manifest (the dry-run has not passed)")
    m = json.load(open(MANIFEST)); cur = hashes()
    if not m.get("dryrun_all_pass") or any(cur.get(f) != h for f, h in m["hashes"].items()): sys.exit("REFUSED: a listed file differs from the manifest or the dry-run did not pass")
    if os.environ.get("NETBUDGET_TEST_HOSTS"): sys.exit("REFUSED: NETBUDGET_TEST_HOSTS is set")
    if os.path.exists(REAL_OUT): sys.exit("REFUSED: the real sweep was already run (one run only)")
    sys.path.insert(0, os.path.join(KIT, "..", "netbudget")); import netbudget_v21 as nb; eff = nb.assert_real_run_env(); work = tempfile.mkdtemp(prefix="pfreal_"); stamp = lambda tz: subprocess.run(["date"], env=dict(os.environ, TZ=tz), capture_output=True, text=True).stdout.strip()
    s0 = dict(ist=stamp("Asia/Kolkata"), pst=stamp("America/Los_Angeles")); p, mf, rep, wall = sweep(BASE, PRED, work, "eth0", 20_000_000); s1 = dict(ist=stamp("Asia/Kolkata"), pst=stamp("America/Los_Angeles"))
    out = dict(stamp_start=s0, stamp_end=s1, allow_list=eff, exit_code=p.returncode, wall_s=round(wall, 1), backstop=rep, stderr_tail=p.stderr[-300:], preflight_manifest_summary=None if not mf else {k: mf[k] for k in ("by_kind", "total_object_bytes", "framing_margin_bytes", "total_with_margin_bytes", "estimated_requests_of_the_run", "preflight_cost", "warnings", "errors")}, hashes=m["hashes"])
    if mf and p.returncode == 0: out["checks"] = evaluate(mf, rep, MEAS); out["all_pass"] = all(r["passed"] for r in out["checks"])
    json.dump(out, open(REAL_OUT, "w"), indent=1, default=str); json.dump(mf, open(os.path.join(HERE, "real_preflight_manifest.json"), "w"), indent=1) if mf else None
    print(json.dumps({k: out.get(k) for k in ("exit_code", "all_pass", "wall_s")})); shutil.rmtree(work, ignore_errors=True)
if __name__ == "__main__":
    if "--dryrun" in sys.argv: sys.exit(dryrun())
    elif "--real" in sys.argv: real()
    else: sys.exit(__doc__)
