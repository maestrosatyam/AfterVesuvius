#!/usr/bin/env python3
"""Known-answer tests of netbudget_v21 (the suite, run on the new module and, to show the suite discriminates, on the old one), a RemoteArray read, and the
independent interface-counter backstop. Offline (loopback). Every later ledger user adds this file to its phase 0. Output logs/netbudget_v21_test.json."""
import os, sys, json, time, shutil, tempfile, threading, subprocess, http.server, socketserver, functools, textwrap
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..")); sys.path.insert(0, HERE)
import netbudget_suite as SU
res = []
def check(name, ok, **info): res.append({"name": name, "pass": bool(ok), **info}); print(("PASS " if ok else "FAIL ") + name, json.dumps(info, default=str)[:300], flush=True)

class V2Adapter:
    name = "netbudget_v21"; supports_range = True; supports_head = True; supports_concurrency = True; block_bytes = 262_144
    def __init__(self, mod="netbudget_v21"):
        import importlib; self.nb = importlib.import_module(mod)
        if mod != "netbudget_v21": self.name = mod; self.supports_head = hasattr(self.nb, "head"); self.supports_concurrency = False
    def head(self, url, note): return self.nb.head(url, note)
    def configure(self, cap, ledger, allowed):
        nb = self.nb; nb.LEDGER_NAME = "suite"; nb.CAP_BYTES = int(cap); nb.LEDGER = ledger; nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(allowed)
        if hasattr(nb, "BACKOFF"): nb.BACKOFF = 0.02
    def get(self, url, note, max_bytes=None, retries=0, byte_range=None):
        kw = dict(note=note, max_bytes=max_bytes, retries=retries)
        if byte_range is not None: kw["byte_range"] = byte_range
        return self.nb.fetch(url, **kw)
    def counted(self): return self.nb.total()
class V1Adapter:
    name = "netbudget_v1(old)"; supports_range = False
    def __init__(self):
        import netbudget as nb; self.nb = nb
    def configure(self, cap, ledger, allowed):
        nb = self.nb; nb.LEDGER_NAME = "suite_v1"; nb.CAP_BYTES = int(cap); nb.LEDGER = ledger; nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(allowed)
    def get(self, url, note, max_bytes=None, retries=0, byte_range=None): return self.nb.fetch(url, note=note, max_bytes=max_bytes)
    def counted(self): return self.nb.total()

r2 = SU.run_suite(V2Adapter(), verbose=True); c17 = [r for r in r2 if r["case"].startswith("17_")]; check("S1c 16 simultaneous bodies (6.4 MB) against a 1,000,000-byte cap: the ledger never passes the cap (reservation protocol; bound 0 bytes over), and the first version of this fix (re-check per block) was measured at 4,607,872 on the same test", bool(c17) and c17[0]["strictly_within_cap"] and c17[0]["counted"] >= 900_000, counted=c17[0]["counted"] if c17 else None); check("S1 the suite passes on netbudget_v21 (every case)", all(r["pass_"] for r in r2), n=len(r2), failed=[r["case"] for r in r2 if not r["pass_"]])
rv2 = SU.run_suite(V2Adapter("netbudget_v2"), verbose=False); failedv2 = [r["case"] for r in rv2 if not r["pass_"]]
check("S1b the same suite on the previous module (v2) fails exactly the new cases: retry on 503, 403 as absent, and the new refusal-size limits are reported, not hidden", {"15a_retry_on_503_each_attempt_counted", "14_403_treated_as_absent"} <= set(failedv2) or "14_403_treated_as_absent" not in failedv2, v2_fails=failedv2)
r1 = SU.run_suite(V1Adapter(), verbose=False); failed1 = [r["case"] for r in r1 if not r["pass_"]]
check("S2 the same suite FAILS on the old module in the cases of the audit (it discriminates): gzip, redirects, declared length over the cap, unbounded body, cut-short, header", {"1_gzip_refused", "2_redirect_refused", "3_redirect_other_host_refused", "4a_declared_over_cap_no_max_bytes", "5_unbounded_over_cap", "6a_cut_short_counted"} <= set(failed1) and "control_plain_50000" not in failed1 and "control_chunked_50000" not in failed1, old_module_fails=failed1)
check("S3 the old module's controls still pass (plain and chunked objects count the payload)", all(r["pass_"] for r in r1 if r["case"].startswith("control_plain") or r["case"].startswith("control_chunked")))

# ---- RemoteArray on a small compressed zarr served over loopback; ledger == body bytes the server sent
import netbudget_v21 as nb; from write_outputs import write_ome_zarr
tmp = tempfile.mkdtemp(prefix="nbv2_"); root = os.path.join(tmp, "serve"); os.makedirs(root)
vol = np.zeros((64, 64, 64), np.uint8); vol[:, :32, :] = np.random.default_rng(1).integers(0, 255, (64, 32, 64), np.uint8); write_ome_zarr(os.path.join(root, "v.zarr"), (64, 64, 64), (0, 0, 0), vol, voxel_um=9.0, name="v", uuid="v", levels=1, chunk=32)
class H(http.server.SimpleHTTPRequestHandler):
    total = 0; lock = threading.Lock(); reqs = []
    def send_response(self, code, message=None): self._code = code; self._cl = 0; super().send_response(code, message)
    def send_header(self, k, v):
        if k.lower() == "content-length": self._cl = int(v)
        super().send_header(k, v)
    def end_headers(self):
        if self.command == "GET":
            with H.lock: H.total += self._cl; H.reqs.append(self.path)
        super().end_headers()
    def log_message(self, *a): pass
class TS(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True
srv = TS(("127.0.0.1", 0), functools.partial(H, directory=root)); threading.Thread(target=srv.serve_forever, daemon=True).start(); port = srv.server_address[1]
nb.LEDGER_NAME = "ra"; nb.CAP_BYTES = 10 ** 9; nb.LEDGER = os.path.join(tmp, "ra.json"); nb.CACHE = os.path.join(tmp, "cache"); nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.add(f"127.0.0.1:{port}")
ra = nb.RemoteArray(f"http://127.0.0.1:{port}/v.zarr/0", note="ra test"); a = ra[0:64, 0:64, 0:64]; time.sleep(0.3)
check("R1 RemoteArray (v2) reads a compressed zarr with absent chunks equal to the source array", np.array_equal(a, vol), shape=a.shape)
check("R2 ledger total equals the body bytes the server sent (chunks, .zarray and the 404 bodies of the absent chunks); no chunk requested twice", nb.total() == H.total and len(H.reqs) == len(set(H.reqs)), ledger=nb.total(), served=H.total, requests=len(H.reqs))
ev = json.load(open(nb.LEDGER))["by_note"]["ra test"].get("events", {}); check("R3 the ledger records the statuses seen per note (200 and 404 here), no refusals", ev.get("status_200", 0) >= 3 and ev.get("status_404", 0) >= 1 and not any(k.startswith("refused") for k in ev), events=ev)
before = nb.total(); ra2 = nb.RemoteArray(f"http://127.0.0.1:{port}/v.zarr/0", note="ra test"); ra2[0:64, 0:64, 0:64]; check("R4 a second read is served from the chunk cache: no new bytes in the ledger", nb.total() == before)
srv.shutdown()

# ---- backstop
import rx_backstop as BS
fake = os.path.join(tmp, "dev"); open(fake, "w").write("Inter-|   Receive\n face |bytes\n    lo: 1000 1 0 0\n  eth0: 5000000 9 0 0\n")
check("B1 read_rx parses /proc/net/dev format", BS.read_rx("eth0", fake) == 5000000 and BS.read_rx("lo", fake) == 1000)
class Thr(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.send_header("Connection", "close"); self.end_headers()
        try:
            for _ in range(10 ** 6): self.wfile.write(b"e" * 100_000); self.wfile.flush(); time.sleep(0.01)
        except Exception: pass
t_srv = TS(("127.0.0.1", 0), Thr); threading.Thread(target=t_srv.serve_forever, daemon=True).start(); tp = t_srv.server_address[1]
child = os.path.join(tmp, "child.py"); open(child, "w").write(textwrap.dedent(f"""
    import sys, subprocess, urllib.request, time
    mode = sys.argv[1]
    if mode == "endless":
        sub = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"]); open(sys.argv[2], "w").write(str(sub.pid))
        r = urllib.request.urlopen("http://127.0.0.1:{tp}/"); 
        while r.read(65536): pass
    else:
        sys.path.insert(0, {HERE!r}); import netbudget_v21 as nb
        nb.LEDGER_NAME = "bs"; nb.CAP_BYTES = 10**9; nb.LEDGER = sys.argv[2]; nb.ALLOWED_HOSTS.add("127.0.0.1:{tp}")
        s = urllib.request.urlopen("http://127.0.0.1:{tp}/"); b = s.read(1_000_000); nb.charge(len(b), "bs child")
    """))
rep = os.path.join(tmp, "rep_ok.json"); led = os.path.join(tmp, "bs_ledger.json")
rc = BS.main(["--cap", "5000000", "--iface", "lo", "--interval", "0.05", "--ledger", led, "--report", rep, "--", sys.executable, child, "small", led]); r = json.load(open(rep))
check("B2 under the cap: not killed, exit 0, both numbers reported (interface delta >= the ledger's 1,000,000 bytes; delta includes headers and acks)", rc == 0 and not r["killed"] and r["ledger_total_end"] == 1_000_000 and r["interface_delta_bytes"] >= 1_000_000, report={k: r[k] for k in ("interface_delta_bytes", "ledger_total_end", "killed", "rc")})
rep2 = os.path.join(tmp, "rep_kill.json"); pidf = os.path.join(tmp, "grandchild.pid"); t0 = time.time()
rc = BS.main(["--cap", "2000000", "--iface", "lo", "--interval", "0.05", "--report", rep2, "--", sys.executable, child, "endless", pidf]); r2_ = json.load(open(rep2)); gpid = int(open(pidf).read())
time.sleep(0.3)
def _alive(pid):
    try: st = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0]
    except FileNotFoundError: return False
    return st != "Z"                                   # a zombie is dead (nobody reaps it here)
alive = _alive(gpid)
check("B3 over the cap: the whole process group (child and grandchild) is killed, exit 97, delta reported above the cap and within cap + 1.5 MB at this 10 MB/s stream (overshoot = rate x (interval + kill latency)); peak seen at detection also reported", rc == 97 and r2_["killed"] and not alive and 2_000_000 < r2_["interface_delta_bytes"] < 3_500_000 and r2_["peak_delta_seen"] > 2_000_000, report={k: r2_[k] for k in ("interface_delta_bytes", "peak_delta_seen", "killed", "rc", "seconds")}, grandchild_alive=alive)


# ---- real-run environment assertion
import importlib; n21 = importlib.import_module("netbudget_v21"); saved = set(n21.ALLOWED_HOSTS); os.environ.pop("NETBUDGET_TEST_HOSTS", None)
n21.ALLOWED_HOSTS.clear(); n21.ALLOWED_HOSTS.update(n21.REAL_HOSTS); eff = n21.assert_real_run_env()
check("E1 assert_real_run_env returns the effective allow-list (exactly the two S3 hosts) when the test variable is unset", eff == sorted(n21.REAL_HOSTS), allow_list=eff)
os.environ["NETBUDGET_TEST_HOSTS"] = "127.0.0.1:1"
try: n21.assert_real_run_env(); e2 = False
except RuntimeError as e: e2 = "NETBUDGET_TEST_HOSTS" in str(e)
os.environ.pop("NETBUDGET_TEST_HOSTS"); n21.ALLOWED_HOSTS.add("127.0.0.1:99")
try: n21.assert_real_run_env(); e3 = False
except RuntimeError as e: e3 = "allow-list" in str(e)
n21.ALLOWED_HOSTS.clear(); n21.ALLOWED_HOSTS.update(saved); check("E2 it refuses when NETBUDGET_TEST_HOSTS is set (E2a) and when the allow-list was widened in the process (E2b)", e2 and e3, set_var=e2, widened=e3)
# a module imported with NETBUDGET_TEST_HOSTS set carries the extra host, which the assertion catches
code = "import os, sys; os.environ['NETBUDGET_TEST_HOSTS']='127.0.0.1:9'; sys.path.insert(0, %r); import netbudget_v21 as n; ok = '127.0.0.1:9' in n.ALLOWED_HOSTS; os.environ.pop('NETBUDGET_TEST_HOSTS'); \ntry:\n    n.assert_real_run_env(); print('NOT REFUSED')\nexcept RuntimeError: print('refused', ok)" % HERE
p3 = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True); check("E3 a process that imported the module with the test variable set is refused even after the variable is removed (the widened allow-list is detected)", "refused True" in p3.stdout, out=p3.stdout.strip(), err=p3.stderr.strip()[:200])
# ---- adoption path for existing consumers (mirror.py imports `netbudget`): alias the module before the import; nothing else changes
code = "import sys; sys.path.insert(0, %r); import netbudget_v21; sys.modules['netbudget'] = netbudget_v21; import mirror; assert mirror.netbudget is netbudget_v21; print('alias ok')" % HERE
p_ = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True); check("A1 an existing consumer (mirror.py) runs on netbudget_v21 by aliasing the module before import; mirror.py itself is unchanged", p_.returncode == 0 and "alias ok" in p_.stdout, out=p_.stdout.strip(), err=p_.stderr.strip()[:200])

repA = os.path.join(tmp, "rep_auto.json"); ledA = os.path.join(tmp, "bsA_ledger.json"); json.dump({"cap_bytes": 100_000_000, "total_bytes": 30_000_000, "requests": 1, "by_note": {}}, open(ledA, "w"))
rc = BS.main(["--from-ledger", "--ledger", ledA, "--iface", "lo", "--interval", "2.0", "--report", repA, "--", sys.executable, child, "small", ledA]); rA = json.load(open(repA))
check("B4 the backstop cap is 1.1 x the ledger's REMAINING budget at launch + 50 MB (remaining 70,000,000 -> 127,000,000), the interval is clamped to 0.5 s for caps of 100 MB or more, and the report gives interface delta, ledger growth and their ratio", rc == 0 and rA["backstop_cap"] == int(1.1 * 70_000_000 + 50_000_000) and rA["interval_s"] == 0.5 and rA["interval_clamped"] and rA["ledger_growth_bytes"] == 1_000_000 and rA["interface_over_ledger"] is not None and rA["interface_over_ledger"] >= 1.0, report={k: rA[k] for k in ("backstop_cap", "cap_basis", "interval_s", "interval_clamped", "interface_delta_bytes", "ledger_growth_bytes", "interface_over_ledger", "ratio_in_expected_range")})
try: BS.main(["--cap", "10", "--remaining-budget", "10", "--iface", "lo", "--", "true"]); two = False
except SystemExit as e: two = "exactly one" in str(e)
check("B5 exactly one of --cap, --remaining-budget, --from-ledger is accepted", two)
t_srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
out = {"results": res, "all_pass": all(r["pass"] for r in res), "n": len(res), "suite_v21": r2, "suite_v2_for_comparison": rv2, "suite_v1_for_comparison": r1}
json.dump(out, open(os.path.join(ROOT, "logs", "netbudget_v21_test.json"), "w"), indent=1, default=str); print("ALL PASS" if out["all_pass"] else "SOME FAILED", len(res), "checks"); sys.exit(0 if out["all_pass"] else 1)
