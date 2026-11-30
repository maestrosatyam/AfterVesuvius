#!/usr/bin/env python3
"""Worked example: byte-budgeted reads against a loopback stand-in (no internet). Run from the kit folder: python3 worked_example.py
Shows: HEAD, GET with an equal cap, a refused over-cap object, a refused redirect, and what the ledger records. All objects are made here."""
import os, sys, json, threading, http.server, socketserver, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netbudget_v21 as nb
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_HEAD(self): self.do_GET(head=True)
    def do_GET(self, head=False):
        if self.path == "/data/small.bin": b = b"s" * 100_000
        elif self.path == "/data/big.bin": b = b"b" * 5_000_000
        elif self.path == "/data/moved": self.send_response(302); self.send_header("Location", "/data/small.bin"); self.send_header("Content-Length", "0"); self.end_headers(); return
        else: self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers()
        try:
            if not head: self.wfile.write(b)
        except OSError: pass                        # the client refused the body and closed: expected for the over-cap case
class T(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True
srv = T(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); host = f"127.0.0.1:{srv.server_address[1]}"; base = f"http://{host}/data"
nb.LEDGER_NAME = "worked"; nb.CAP_BYTES = 1_000_000; nb.LEDGER = os.path.join(tempfile.mkdtemp(), "ledger.json"); nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.add(host)
h = nb.head(f"{base}/small.bin", note="head small"); print("HEAD small.bin:", h["status"], "Content-Length", h["content_length"], "| ledger", nb.total())
b = nb.fetch(f"{base}/small.bin", note="get small", max_bytes=h["content_length"]); print("GET small.bin:", len(b), "bytes | ledger", nb.total())
for name, path in (("over-cap object (5,000,000 B, cap 1,000,000 B)", "big.bin"), ("redirect", "moved")):
    try: nb.fetch(f"{base}/{path}", note=name, retries=0); print(name, ": NOT refused (unexpected)")
    except Exception as e: print(f"{name}: refused with {type(e).__name__} | ledger {nb.total()}")
print("ledger:", json.dumps({k: v for k, v in json.load(open(nb.LEDGER)).items() if k in ("cap_bytes", "total_bytes")}), "| events by note:", {k: v.get("events") for k, v in json.load(open(nb.LEDGER)).get("by_note", {}).items()})
srv.shutdown()
