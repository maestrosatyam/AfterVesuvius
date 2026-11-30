# Budgeted reader: a byte-counting HTTP/zarr reader with a known-answer test suite and an independent backstop

Three core files, a test runner and an example. Licence: MIT (see `LICENSE`).

| file | what it is |
|---|---|
| `netbudget_v21.py` | the reader: every byte received over HTTP(S) is charged to a shared on-disk ledger; a run stops reading when its cap is spent (body bytes counted) |
| `netbudget_suite.py` | known-answer tests for any byte-counting reader (32 cases, loopback server, adapter interface) |
| `rx_backstop.py` | independent watchdog: samples the network interface's receive counter and kills the process group if it passes a cap; reports interface bytes / ledger bytes |
| `run_tests.py` | runs the suite on the reader, plus a zarr read, the environment assertion and the backstop (10 checks, offline) |
| `example_usage.py` | the short example below |

Pinned sha256 of the published files: `netbudget_v21.py` cef9cd1ddc5c57d9947dcd92a13c8f833b91f895487a3c56adb966698d92a311, `netbudget_suite.py` 9e3771197c7a1a7e2e2fc795f5fa6950cc3f003fc380ec68a9fabc402e715d2e, `rx_backstop.py` 592329f3ba711ca2a8fcfeb021783a948f8da748ebb83e100f7cf04576348019. Check with `sha256sum`. The published copies differ from the files that the recorded tests ran only in docstring lines; see `runs/FILE_PROVENANCE.md`.

Needs Python 3, `numpy`, `requests`, `urllib3`, and for `RemoteArray` / the tests `numcodecs` and `zarr` (>= 3 to run `run_tests.py`; the reader itself reads zarr v2 chunk files with `numcodecs`).
No other file of any project is imported, and no network is needed to run the tests (loopback only).

## Short usage

```python
import netbudget_v21 as nb
nb.LEDGER_NAME = "run1"; nb.CAP_BYTES = 2_000_000; nb.LEDGER = "./run1_ledger.json"    # one ledger file shared by all processes of the run
nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update({"example.org"})                    # the defaults name one public bucket; replace them
h = nb.head("https://example.org/data/a.bin", note="head a")                          # status + headers, no body
body = nb.fetch("https://example.org/data/a.bin", note="get a", max_bytes=h["content_length"])
print(len(body), nb.total(), "of", nb.CAP_BYTES)
# zarr: arr = nb.RemoteArray("https://example.org/vol.zarr/0", note="vol"); block = arr[0:64, 0:64, 0:64]   # absent chunks read as the fill value
```
Run a real job under the backstop (a second, independent counter): 

```
python3 rx_backstop.py --ledger ./run1_ledger.json --from-ledger --iface eth0 --report backstop.json -- python3 my_job.py
```
The report gives the interface delta, the ledger growth, their ratio (expected 1.00-1.10 for large reads) and whether the process was killed (exit 97).
A launcher for a real run should call `nb.assert_real_run_env()` before any request; with your own hosts set `nb.REAL_HOSTS` to them before calling it.

## What it guarantees (each is a case in the suite)

* Bytes counted are the bytes on the wire: `Accept-Encoding: identity` is sent and any other `Content-Encoding` is refused, so a compressed body is not counted at its decoded size.
* Reserve-before-read: each block is reserved in the ledger before it is read, so through `fetch()` the total stayed at the cap in the recorded runs, also with 16 simultaneous bodies (`runs/pitfalls/concurrency_compare.json`).
* All redirects are refused (`RedirectRefused`); the `Location` is never requested; hosts off the allow-list are refused.
* A declared `Content-Length` over the remaining budget or over `max_bytes` is refused before reading; a body without a declared length, or longer than declared, is cut at the bound.
* A connection cut short charges the bytes received (`ShortRead`); every retry attempt is charged, including error bodies; 429/500/502/503/504 are retried with short backoff.
* `byte_range`, a pair of inclusive byte offsets, checks `Content-Range` and never reads past the range. `head()` reads no body.
* Refusals, statuses, retries are recorded per note in the ledger (`by_note[note]["events"]`).

## Limits (read these)

* The docstring of netbudget_v21.py states the design intent ('never exceeds', 'bound: 0 bytes over') and build-time estimates ('about 1.5–1.8 MB'); the evidence shipped is the recorded runs named above.
* A refusal before reading (declared length too large, a 3xx, a Content-Encoding, a bad status) stops *reading*, but the server may already have written up to the receive window (the author estimates 1.5 to 1.8 MB in the author's cases; no shipped log records this) into the kernel buffers. The ledger shows 0 for them; the interface counter sees them. A run with refusals can show interface/ledger above 1.10: explain it from the refusal counts in the ledger events. Size caps with this in mind.
* A refused 3xx or Content-Encoding body is drained and charged only up to one block (256 KiB).
* HTTP headers and TLS framing are not counted; ratios of 1.00-1.10 are normal.
* The ledger can over-count (up to one block per concurrent request) if a process is killed mid-read: conservative by design.
* Multi-range requests are not supported. Connections are not reused across `fetch()` calls.
* The backstop is not a strict cap: it overshoots by download rate x sampling interval (interval is clamped to 0.5 s for caps of 100 MB or more). It counts everything on the interface, so unrelated traffic inflates it. It needs `/proc/net/dev` (Linux).
* `NETBUDGET_TEST_HOSTS` (comma-separated `host:port`) extends the allow-list for offline tests only; `assert_real_run_env()` refuses it. The defaults for `ALLOWED_HOSTS` / `REAL_HOSTS` (lines 43 and 47 of `netbudget_v21.py`) name the public Vesuvius Challenge data bucket; they are the only dataset-specific strings and are meant to be replaced as shown. Defaults for `LEDGER` and `CACHE` are folders relative to the file's parent directory; set them explicitly.
* The suite shows the reader passes *these* 32 cases. It is not a proof of correctness for every server behaviour.

## How the suite is run

```
python3 run_tests.py              # suite on the reader + RemoteArray + environment assertion + backstop; prints PASS/FAIL, exits 0 only if all pass
python3 -c "import netbudget_suite"   # the suite alone needs an adapter: see its header (4 methods) to test another reader
```
Every real run's phase 0 should run `run_tests.py` (or the suite) and `assert_real_run_env()` before any request, and refuse to continue on a failure.
To test a different reader, write an adapter object as described at the top of `netbudget_suite.py` and call `netbudget_suite.run_suite(adapter)` (see `run_tests.py` for a complete adapter).

## Provenance

The v1 reader of this project had seven defects found by the suite (gzip bodies counted decoded, redirect bodies uncounted, an off-list redirect followed, declared length ignored, unbounded body overrun, cut-short bodies uncounted, no range support); v2 fixed them but still counted 4,400,000 to 6,400,000 bytes over 10 runs with 16 simultaneous bodies against a 1,000,000-byte cap (`runs/pitfalls/concurrency_compare.json`); v2.1 added reserve-before-read and counted exactly 1,000,000 in 5 of 5 runs. The initial real use (one run, 41,944,081 B on the ledger, interface/ledger 1.0184) passed. Nothing here was verified against any server other than the loopback stand-in and one public bucket.
