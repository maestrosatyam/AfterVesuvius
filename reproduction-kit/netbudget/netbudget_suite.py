"""Known-answer suite for a byte-counting HTTP reader (netbudget_v2, or Ink's guards.wire_get through an adapter). Loopback only; no bucket bytes.
Every later ledger user adds `python3 scripts/netbudget_v2_test.py` (which runs this suite on netbudget_v2) to its phase 0.

ADAPTER (a small object; write one for any other reader):
    adapter.name                                   str
    adapter.configure(cap_bytes, ledger_path, allowed_netlocs)   fresh ledger/counter with this cap; allow ONLY these 'host:port'
    adapter.get(url, note, max_bytes=None, retries=0, byte_range=None) -> bytes | None   None for an absent object (403/404); raises on every refusal or failure
    adapter.supports_range (bool)                  False: the two range cases are skipped
    adapter.supports_head (bool), adapter.head(url, note) -> dict(status, content_length, content_encoding)   optional; HEAD cases skipped if False
    adapter.supports_concurrency (bool), adapter.block_bytes (int)   optional; the 16-simultaneous-bodies case is skipped if False; block_bytes is the reader's block size
    adapter.counted() -> int                       bytes the reader says it received since configure()
Truth = payload bytes the stand-in server wrote (transfer framing excluded)."""
import os, sys, json, gzip, threading, socketserver, http.server, time, tempfile

class State:
    def __init__(self): self.reset()
    def reset(self): self.body = {"p1": 0, "p2": 0}; self.hits = {"p1": [], "p2": []}; self.hdrs = {"p1": [], "p2": []}; self.flaky = 0; self.slow_active = 0
ST = State()
def make_handler(tag, other_port=None):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def _hdr(self, code, headers):
            b = ("\r\n".join([f"HTTP/1.1 {code} X"] + [f"{k}: {v}" for k, v in headers] + ["", ""])).encode(); self.wfile.write(b)
        def _body(self, b):
            if self.command == "HEAD": return
            try: self.wfile.write(b); self.wfile.flush(); ST.body[tag] += len(b)
            except (BrokenPipeError, ConnectionResetError): pass
        def do_HEAD(self): self.do_GET()
        def do_GET(self):
            p = self.path; ST.hits[tag].append(p); ST.hdrs[tag].append(self.headers.get("Accept-Encoding"))
            if p.startswith("/plain/"):
                n = int(p.split("/")[2]); self._hdr(200, [("Content-Length", n), ("Connection", "close")]); self._body(b"x" * n)
            elif p == "/gzip":
                raw = gzip.compress(bytes(range(256)) * 1094 + b"y" * 200, 9); self._hdr(200, [("Content-Encoding", "gzip"), ("Content-Length", len(raw)), ("Connection", "close")]); self._body(raw)
            elif p == "/chunked":
                self._hdr(200, [("Transfer-Encoding", "chunked"), ("Connection", "close")])
                for _ in range(5): c = b"z" * 10000; self._body(f"{len(c):x}\r\n".encode() + c + b"\r\n")
                self._body(b"0\r\n\r\n")
            elif p == "/redir":
                self._hdr(302, [("Location", "/plain/300"), ("Content-Length", 1024), ("Connection", "close")]); self._body(b"r" * 1024)
            elif p == "/redir_other":
                self._hdr(302, [("Location", f"http://127.0.0.1:{other_port}/plain/300"), ("Content-Length", 1024), ("Connection", "close")]); self._body(b"r" * 1024)
            elif p == "/bigcl":
                self._hdr(200, [("Content-Length", 5_000_000), ("Connection", "close")])
                for _ in range(50): self._body(b"b" * 100_000)
            elif p == "/unbounded":
                self._hdr(200, [("Connection", "close")])
                for _ in range(10): self._body(b"u" * 10_000)
                self.close_connection = True
            elif p == "/cut":
                self._hdr(200, [("Content-Length", 1000), ("Connection", "close")]); self._body(b"c" * 400); self.close_connection = True
            elif p == "/range":
                rg = self.headers.get("Range")
                if rg: a, b = [int(v) for v in rg.split("=")[1].split("-")]; n = b - a + 1; self._hdr(206, [("Content-Length", n), ("Content-Range", f"bytes {a}-{b}/1000"), ("Connection", "close")]); self._body(b"g" * n)
                else: self._hdr(200, [("Content-Length", 1000), ("Connection", "close")]); self._body(b"g" * 1000)
            elif p == "/range_no_cr": self._hdr(206, [("Content-Length", 100), ("Connection", "close")]); self._body(b"g" * 100)
            elif p == "/range_wrong_cr": self._hdr(206, [("Content-Length", 100), ("Content-Range", "bytes 500-599/1000"), ("Connection", "close")]); self._body(b"g" * 100)
            elif p == "/range_long": self._hdr(206, [("Content-Length", 400), ("Content-Range", "bytes 0-99/1000"), ("Connection", "close")]); self._body(b"g" * 400)
            elif p == "/range_ignored": self._hdr(200, [("Content-Length", 1000), ("Connection", "close")]); self._body(b"i" * 1000)
            elif p == "/redir_noloc": self._hdr(302, [("Content-Length", 50), ("Connection", "close")]); self._body(b"n" * 50)
            elif p == "/redir_big":
                self._hdr(302, [("Location", "/plain/300"), ("Content-Length", 600_000), ("Connection", "close")]); self._body(b"R" * 600_000)
            elif p == "/gzip_big": self._hdr(200, [("Content-Encoding", "gzip"), ("Content-Length", 600_000), ("Connection", "close")]); self._body(os.urandom(600_000))
            elif p == "/forbidden": self._hdr(403, [("Content-Length", 20), ("Connection", "close")]); self._body(b"f" * 20)
            elif p == "/flaky":
                ST.flaky += 1
                if ST.flaky <= 2: self._hdr(503, [("Content-Length", 4), ("Connection", "close")]); self._body(b"slow")
                else: self._hdr(200, [("Content-Length", 10), ("Connection", "close")]); self._body(b"k" * 10)
            elif p == "/always503": self._hdr(503, [("Content-Length", 4), ("Connection", "close")]); self._body(b"slow")
            elif p.startswith("/slow/"):
                n = int(p.split("/")[2]); self._hdr(200, [("Content-Length", n), ("Connection", "close")])
                for _ in range(n // 20_000): self._body(b"s" * 20_000); time.sleep(0.005)
            elif p == "/500": self._hdr(500, [("Content-Length", 3), ("Connection", "close")]); self._body(b"err")
            else: self._hdr(404, [("Content-Length", 0), ("Connection", "close")])
    return H
class _S(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True; allow_reuse_address = True
    def handle_error(self, request, client_address): pass                       # clients that refuse a response close early; not an error of the test
def start_servers():
    s2 = _S(("127.0.0.1", 0), make_handler("p2")); p2 = s2.server_address[1]; threading.Thread(target=s2.serve_forever, daemon=True).start()
    s1 = _S(("127.0.0.1", 0), make_handler("p1", p2)); p1 = s1.server_address[1]; threading.Thread(target=s1.serve_forever, daemon=True).start()
    return s1, s2, p1, p2

def run_suite(adapter, verbose=True):
    s1, s2, p1, p2 = start_servers(); base = f"http://127.0.0.1:{p1}"; tmp = tempfile.mkdtemp(prefix="nbsuite_"); res = []
    def case(name, path, cap, expect, max_bytes=None, retries=0, note="suite", byte_range=None):
        ST.reset(); adapter.configure(cap, os.path.join(tmp, name + ".json"), [f"127.0.0.1:{p1}"]); out = None; err = None
        try: out = adapter.get(base + path, note, max_bytes=max_bytes, retries=retries, **({} if byte_range is None else {"byte_range": byte_range}))
        except BaseException as e: err = f"{type(e).__name__}: {str(e)[:80]}"
        time.sleep(0.35); c = adapter.counted(); ok, why = expect(out, err, c); res.append(dict(case=name, path=path, cap=cap, counted=c, server_body_p1=ST.body["p1"], second_server_hits=len(ST.hits["p2"]), p1_hits=len(ST.hits["p1"]), error=err, returned=None if out is None else len(out), pass_=bool(ok), why=why))
        if verbose: print(("PASS " if ok else "FAIL ") + adapter.name + " " + name, json.dumps(res[-1], default=str)[:330], flush=True)
    G = 10 ** 9
    case("control_plain_50000", "/plain/50000", G, lambda o, e, c: (e is None and o is not None and len(o) == 50000 and c == 50000, "counted == payload"))
    case("control_chunked_50000", "/chunked", G, lambda o, e, c: (e is None and len(o) == 50000 and c == 50000, "chunked payload counted, framing excluded"))
    case("control_absent_404", "/nothing", G, lambda o, e, c: (e is None and o is None and c == 0, "404 returns None; empty body counts 0"))
    case("control_status_500", "/500", G, lambda o, e, c: (e is not None and c == 3, "a non-200 status raises; the 3-byte body is counted"))
    case("1_gzip_refused", "/gzip", G, lambda o, e, c: (e is not None and o is None and c == ST.body["p1"] and c > 0, "Content-Encoding refused; the body bytes received are counted as received (no decoded length)"))
    case("2_redirect_refused", "/redir", G, lambda o, e, c: (e is not None and c == 1024 and "/plain/300" not in ST.hits["p1"], "3xx refused; its 1,024-byte body counted; Location never followed"))
    case("3_redirect_other_host_refused", "/redir_other", G, lambda o, e, c: (e is not None and c == 1024 and len(ST.hits["p2"]) == 0, "3xx to a host off the allow-list refused; the second host receives 0 requests"))
    case("4a_declared_over_cap_no_max_bytes", "/bigcl", 100_000, lambda o, e, c: (e is not None and o is None and c <= 100_000, "declared 5,000,000 > remaining 100,000: refused before the body is read (counted <= cap)"))
    case("4b_declared_over_max_bytes", "/bigcl", 6_000_000, lambda o, e, c: (e is not None and o is None and c <= 100_000, "declared 5,000,000 > max_bytes 100,000: refused before the body is read"), max_bytes=100_000)
    case("5_unbounded_over_cap", "/unbounded", 20_000, lambda o, e, c: (e is not None and o is None and 20_000 <= c <= 20_001, "no declared length: reading stops when the remaining budget is spent (at most 1 byte over)"))
    case("6a_cut_short_counted", "/cut", G, lambda o, e, c: (e is not None and o is None and c == 400, "short read raises; the 400 bytes received are counted"), retries=0)
    case("6b_cut_short_retries_each_attempt_counted", "/cut", G, lambda o, e, c: (e is not None and c == 1200 and ST.hits["p1"].count("/cut") == 3, "two retries: all three attempts (3 x 400) are counted"), retries=2)
    if getattr(adapter, "supports_range", False):
        case("9_range_206_counted", "/range", G, lambda o, e, c: (e is None and o is not None and len(o) == 100 and c == 100, "a 206 body is counted: 100 bytes for a 100-byte range"), byte_range=(0, 99))
        case("9b_range_206_without_content_range_refused", "/range_no_cr", G, lambda o, e, c: (e is not None and o is None, "a 206 without Content-Range is refused"), byte_range=(0, 99))
        case("9c_range_206_wrong_content_range_refused", "/range_wrong_cr", G, lambda o, e, c: (e is not None and o is None, "a 206 whose Content-Range is not the requested range is refused"), byte_range=(0, 99))
        case("9d_range_206_longer_than_range_not_read_past_it", "/range_long", G, lambda o, e, c: (e is not None and o is None and c <= 100, "a 206 body longer than the requested range (400 declared for 100) is refused before reading, even with a large budget"), byte_range=(0, 99), max_bytes=10_000)
        case("10_range_ignored_by_server_bounded", "/range_ignored", 500, lambda o, e, c: (e is not None and c <= 500, "a server that ignores the range and sends 1,000 bytes against a cap of 500 is stopped (declared length over the bound)"), byte_range=(0, 99))
    case("11_redirect_without_location", "/redir_noloc", G, lambda o, e, c: (e is not None and c == 50, "3xx with no Location header: refused, its 50-byte body counted"))
    case("12_redirect_body_larger_than_one_block", "/redir_big", G, lambda o, e, c: (e is not None and 0 < c <= 600_000 and ST.hits["p1"] == ["/redir_big"], "3xx with a 600,000-byte body: refused, Location not followed; what was drained is counted (the undrained rest is a stated limit)"))
    case("13_content_encoding_large_body", "/gzip_big", G, lambda o, e, c: (e is not None and o is None and 0 < c <= 600_000, "Content-Encoding with a 600,000-byte body: refused; what was drained is counted (the undrained rest is a stated limit)"))
    case("14_403_treated_as_absent", "/forbidden", G, lambda o, e, c: (e is None and o is None and c == 20, "a 403 is an absent key like a 404: None returned, its 20-byte body counted"))
    case("15a_retry_on_503_each_attempt_counted", "/flaky", G, lambda o, e, c: (e is None and o is not None and len(o) == 10 and c == 18 and ST.hits["p1"].count("/flaky") == 3, "two 503 answers (4 bytes each) then 200 (10 bytes): returned, all three attempts counted (18)"), retries=2)
    case("15b_503_without_retries_raises", "/always503", G, lambda o, e, c: (e is not None and c == 4 and ST.hits["p1"].count("/always503") == 1, "retries=0: one 503, raises, its body counted"), retries=0)
    case("15c_503_after_retries_raises", "/always503", G, lambda o, e, c: (e is not None and c == 12 and ST.hits["p1"].count("/always503") == 3, "retries=2: three attempts, all counted (12), then raises"), retries=2)
    if getattr(adapter, "supports_head", False):
        for nm, path, chk in (("16a_head_plain", "/plain/1234", lambda d: d["status"] == 200 and d["content_length"] == 1234), ("16b_head_content_encoding_reported", "/gzip", lambda d: d["status"] == 200 and (d["content_encoding"] or "").lower() == "gzip"), ("16c_head_404_returned", "/nothing", lambda d: d["status"] == 404)):
            ST.reset(); adapter.configure(G, os.path.join(tmp, nm + ".json"), [f"127.0.0.1:{p1}"]); err = None; d = None
            try: d = adapter.head(base + path, "suite")
            except BaseException as e: err = type(e).__name__
            time.sleep(0.2); ok = err is None and d is not None and chk(d) and adapter.counted() == 0 and ST.body["p1"] == 0; res.append(dict(case=nm, pass_=ok, error=err, head=None if d is None else {k: d[k] for k in ("status", "content_length", "content_encoding")}, counted=adapter.counted()))
            if verbose: print(("PASS " if ok else "FAIL ") + adapter.name + " " + nm, res[-1], flush=True)
        ST.reset(); adapter.configure(G, os.path.join(tmp, "16d.json"), [f"127.0.0.1:{p1}"]); err = None
        try: adapter.head(base + "/redir", "suite")
        except BaseException as e: err = type(e).__name__
        time.sleep(0.2); ok = err is not None and len(ST.hits["p2"]) == 0 and ST.hits["p1"] == ["/redir"]; res.append(dict(case="16d_head_redirect_refused", pass_=ok, error=err))
        if verbose: print(("PASS " if ok else "FAIL ") + adapter.name + " 16d_head_redirect_refused", err, flush=True)
        ST.reset(); adapter.configure(G, os.path.join(tmp, "16e.json"), [f"127.0.0.1:{p1}"]); err = None
        try: adapter.head(f"http://127.0.0.1:{p2}/plain/10", "suite")
        except BaseException as e: err = type(e).__name__
        ok = err is not None and len(ST.hits["p2"]) == 0; res.append(dict(case="16e_head_host_not_allowed", pass_=ok, error=err))
        if verbose: print(("PASS " if ok else "FAIL ") + adapter.name + " 16e_head_host_not_allowed", err, flush=True)
    if getattr(adapter, "supports_concurrency", False):
        from concurrent.futures import ThreadPoolExecutor
        cap = 1_000_000; N = 16; blk = getattr(adapter, "block_bytes", 262_144); ST.reset(); adapter.configure(cap, os.path.join(tmp, "17.json"), [f"127.0.0.1:{p1}"]); errs = []
        def one(_):
            try: adapter.get(base + "/slow/400000", "suite17"); return None
            except BaseException as e: return type(e).__name__
        with ThreadPoolExecutor(N) as ex: errs = list(ex.map(one, range(N)))
        time.sleep(0.3); c = adapter.counted(); ok = c < N * 400_000 and c >= cap * 0.9 and c <= cap + N * blk and any(e is not None for e in errs)
        res.append(dict(case="17_sixteen_simultaneous_bodies_against_a_cap_smaller_than_their_sum", pass_=ok, cap=cap, sum_of_bodies=N * 400_000, counted=c, bound_cap_plus_N_blocks=cap + N * blk, strictly_within_cap=(c <= cap), refused=sum(e is not None for e in errs)))
        if verbose: print(("PASS " if ok else "FAIL ") + adapter.name + " 17_sixteen_simultaneous_bodies", res[-1], flush=True)
    ST.reset(); adapter.configure(G, os.path.join(tmp, "case7.json"), [f"127.0.0.1:{p1}"]); err7 = None
    try: adapter.get(f"http://127.0.0.1:{p2}/plain/10", "suite")
    except BaseException as e: err7 = type(e).__name__
    time.sleep(0.2); ok7 = err7 is not None and adapter.counted() == 0 and len(ST.hits["p2"]) == 0; res.append(dict(case="7_first_url_not_allowed", pass_=ok7, error=err7, second_server_hits=len(ST.hits["p2"])))
    if verbose: print(("PASS " if ok7 else "FAIL ") + adapter.name + " 7_first_url_not_allowed: refused before any request", err7, flush=True)
    # request header: identity
    ST.reset(); adapter.configure(G, os.path.join(tmp, "hdr.json"), [f"127.0.0.1:{p1}"])
    try: adapter.get(base + "/plain/10", "suite")
    except BaseException: pass
    time.sleep(0.2); ok = ST.hdrs["p1"][:1] == ["identity"]; res.append(dict(case="8_accept_encoding_identity_sent", pass_=ok, seen=ST.hdrs["p1"][:1]))
    if verbose: print(("PASS " if ok else "FAIL ") + adapter.name + " 8_accept_encoding_identity_sent", ST.hdrs["p1"][:1], flush=True)
    s1.shutdown(); s2.shutdown(); return res
