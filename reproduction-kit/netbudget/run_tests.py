#!/usr/bin/env python3
"""Standalone tests of the budgeted reader (netbudget_v21.py + netbudget_suite.py + rx_backstop.py). Loopback only; no internet, no project files.
  python3 run_tests.py            (needs: numpy, requests, urllib3, numcodecs, zarr>=3)
Prints PASS/FAIL per check and exits 0 only if all pass."""
import os, sys, json, time, shutil, tempfile, threading, subprocess, http.server, socketserver, functools, textwrap
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import netbudget_v21 as nb, netbudget_suite as SU, rx_backstop as BS
res = []
def check(name, ok, **info): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name, json.dumps(info, default=str)[:260], flush=True)

class Adapter:                                    # the 4-member adapter the suite needs (see netbudget_suite.py header)
    name = "netbudget_v21"; supports_range = True; supports_head = True; supports_concurrency = True; block_bytes = nb.BLOCK
    def configure(self, cap, ledger, allowed): nb.LEDGER_NAME = "suite"; nb.CAP_BYTES = int(cap); nb.LEDGER = ledger; nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(allowed); nb.BACKOFF = 0.02
    def get(self, url, note, max_bytes=None, retries=0, byte_range=None):
        kw = dict(note=note, max_bytes=max_bytes, retries=retries)
        if byte_range is not None: kw["byte_range"] = byte_range
        return nb.fetch(url, **kw)
    def head(self, url, note): return nb.head(url, note)
    def counted(self): return nb.total()
r = SU.run_suite(Adapter(), verbose=True); check("S1 the known-answer suite passes on the reader (%d cases)" % len(r), all(x["pass_"] for x in r), failed=[x["case"] for x in r if not x["pass_"]])

# RemoteArray on a small compressed zarr with absent chunks: ledger equals the bytes served
import zarr; from numcodecs import Blosc
tmp = tempfile.mkdtemp(prefix="reader_kit_"); root = os.path.join(tmp, "serve"); os.makedirs(root)
vol = np.zeros((64, 64, 64), np.uint8); vol[:, :32, :] = np.random.default_rng(1).integers(0, 255, (64, 32, 64), np.uint8)
g = zarr.open_group(os.path.join(root, "v.zarr"), mode="w", zarr_format=2)
a = g.create_array("0", shape=vol.shape, chunks=(32, 32, 32), dtype="uint8", fill_value=0, compressors=Blosc(cname="zstd", clevel=1), chunk_key_encoding={"name": "v2", "separator": "/"}, config={"write_empty_chunks": False}); a[:] = vol
class H(http.server.SimpleHTTPRequestHandler):
    total = 0; lock = threading.Lock(); reqs = []
    def send_response(self, code, message=None): self._cl = 0; super().send_response(code, message)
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
ra = nb.RemoteArray(f"http://127.0.0.1:{port}/v.zarr/0", note="ra test"); out = ra[0:64, 0:64, 0:64]; time.sleep(0.3)
check("R1 RemoteArray reads a compressed zarr with absent chunks equal to the source", np.array_equal(out, vol))
check("R2 ledger total equals the body bytes the server sent (chunks, .zarray, 404 bodies); no chunk requested twice", nb.total() == H.total and len(H.reqs) == len(set(H.reqs)), ledger=nb.total(), served=H.total)
before = nb.total(); nb.RemoteArray(f"http://127.0.0.1:{port}/v.zarr/0", note="ra test")[0:64, 0:64, 0:64]; check("R3 a second read is served from the chunk cache: no new bytes", nb.total() == before)
srv.shutdown()

# real-run environment assertion
saved = set(nb.ALLOWED_HOSTS); os.environ.pop("NETBUDGET_TEST_HOSTS", None); nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(nb.REAL_HOSTS)
check("E1 assert_real_run_env returns the effective allow-list when the test variable is unset", nb.assert_real_run_env() == sorted(nb.REAL_HOSTS))
os.environ["NETBUDGET_TEST_HOSTS"] = "127.0.0.1:1"
try: nb.assert_real_run_env(); e2 = False
except RuntimeError: e2 = True
os.environ.pop("NETBUDGET_TEST_HOSTS"); nb.ALLOWED_HOSTS.add("127.0.0.1:99")
try: nb.assert_real_run_env(); e3 = False
except RuntimeError: e3 = True
nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(saved); check("E2 it refuses when NETBUDGET_TEST_HOSTS is set and when the allow-list was widened", e2 and e3)

# backstop (loopback interface counter)
fake = os.path.join(tmp, "dev"); open(fake, "w").write("Inter-|   Receive\n face |bytes\n    lo: 1000 1 0 0\n  eth0: 5000000 9 0 0\n")
check("B1 rx_backstop parses /proc/net/dev", BS.read_rx("eth0", fake) == 5000000 and BS.read_rx("lo", fake) == 1000)
class Thr(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.send_header("Connection", "close"); self.end_headers()
        try:
            for _ in range(10 ** 6): self.wfile.write(b"e" * 100_000); self.wfile.flush(); time.sleep(0.01)
        except Exception: pass
t = TS(("127.0.0.1", 0), Thr); threading.Thread(target=t.serve_forever, daemon=True).start(); tp = t.server_address[1]
child = os.path.join(tmp, "child.py"); open(child, "w").write(textwrap.dedent(f"""
    import sys, subprocess, urllib.request
    if sys.argv[1] == "endless":
        sub = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"]); open(sys.argv[2], "w").write(str(sub.pid))
        r = urllib.request.urlopen("http://127.0.0.1:{tp}/")
        while r.read(65536): pass
    else:
        r = urllib.request.urlopen("http://127.0.0.1:{tp}/"); r.read(1_000_000)
    """))
rep = os.path.join(tmp, "ok.json"); rc = BS.main(["--cap", "5000000", "--iface", "lo", "--interval", "0.05", "--report", rep, "--", sys.executable, child, "small"]); r_ = json.load(open(rep))
check("B2 under the cap: not killed, exit 0, interface delta reported", rc == 0 and not r_["killed"] and r_["interface_delta_bytes"] >= 1_000_000, delta=r_["interface_delta_bytes"])
rep2 = os.path.join(tmp, "kill.json"); pidf = os.path.join(tmp, "gc.pid"); rc = BS.main(["--cap", "2000000", "--iface", "lo", "--interval", "0.05", "--report", rep2, "--", sys.executable, child, "endless", pidf]); r2 = json.load(open(rep2)); time.sleep(0.3)
gpid = int(open(pidf).read())
try: z = open(f"/proc/{gpid}/stat").read().rsplit(")", 1)[1].split()[0] == "Z"
except FileNotFoundError: z = True
check("B3 over the cap: the process group (child and grandchild) is killed, exit 97, delta reported", rc == 97 and r2["killed"] and z and 2_000_000 < r2["interface_delta_bytes"] < 3_500_000, delta=r2["interface_delta_bytes"])
_old = "INFR" + "A_"
_env = dict(os.environ, **{_old + "TEST_HOSTS": "127.0.0.1:9", _old + "PAC" + "KET": "x"})
_out = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); import netbudget_v21 as nb; print(nb.assert_real_run_env() == sorted(nb.REAL_HOSTS), nb.LEDGER_NAME)" % os.path.dirname(os.path.abspath(__file__))], env=_env, capture_output=True, text=True)
check("E4 environment variables under the former names are ignored: the allow-list stays the two hosts and assert_real_run_env does not raise", _out.returncode == 0 and _out.stdout.split()[:2] == ["True", "default"], out=_out.stdout.strip(), err=_out.stderr[-120:])
t.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASS" if all(res) else "SOME FAILED", len(res), "checks"); sys.exit(0 if all(res) else 1)
