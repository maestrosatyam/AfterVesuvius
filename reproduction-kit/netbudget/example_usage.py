#!/usr/bin/env python3
"""A short example: a byte-budgeted read of two small objects, then a HEAD, then the ledger.
Edit BASE and ALLOWED to your own server; nothing here is specific to any dataset. (The defaults inside netbudget_v21.py name the public bucket of the Vesuvius Challenge;
call nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update({...}) and use your own hosts, as below.)"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netbudget_v21 as nb
BASE = "https://example.org/data"; ALLOWED = {"example.org"}
nb.LEDGER_NAME = "demo"; nb.CAP_BYTES = 2_000_000; nb.LEDGER = "demo_ledger.json"                 # a ledger file, shared by every process of the run
nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update(ALLOWED)
h = nb.head(f"{BASE}/a.bin", note="demo head")                                                   # no body; status, Content-Length, Content-Encoding
body = nb.fetch(f"{BASE}/a.bin", note="demo get", max_bytes=h["content_length"])                  # max_bytes = the HEAD size: an explicit, equal cap
print(len(body), "bytes; ledger", nb.total(), "of", nb.CAP_BYTES)
# Refusals raise: nb.RedirectRefused, nb.ContentEncodingRefused, nb.CapExceeded, nb.HostNotAllowed, nb.UnexpectedStatus, nb.ShortRead.
# A real run's launcher calls nb.assert_real_run_env() first (it refuses NETBUDGET_TEST_HOSTS and a widened allow-list; with your own hosts set nb.REAL_HOSTS first).
