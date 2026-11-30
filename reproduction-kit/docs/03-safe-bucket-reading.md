# Safe reading of the open bucket

`netbudget_v21` reads HTTP(S) objects and zarr chunks, charges the body bytes it receives to a shared on-disk ledger and stops reading when the budget is spent (limits are listed below). Source and full documentation: [`netbudget/README.md`](../netbudget/README.md). License: MIT.

## Use
Run it from `reproduction-kit/netbudget/` (or put that folder on `PYTHONPATH`). Set `LEDGER_NAME` and `CAP_BYTES` before any call. The ledger is one file that must persist across all runs that share one budget. The host below, example.org, is a sample host and cannot succeed; a real bucket path is shown in `docs/04-walkthrough.md`. A host other than the default bucket host also needs `nb.REAL_HOSTS` set (see `netbudget/README.md`) before a real run.
```python
import netbudget_v21 as nb
nb.LEDGER_NAME = "run1"; nb.CAP_BYTES = 2_000_000; nb.LEDGER = "./run1_ledger.json"
nb.ALLOWED_HOSTS.clear(); nb.ALLOWED_HOSTS.update({"example.org"})        # replace the default public-bucket host with your own
h = nb.head("https://example.org/data/a.bin", note="head a")              # status and headers, no body
body = nb.fetch("https://example.org/data/a.bin", note="get a", max_bytes=h["content_length"])
print(len(body), nb.total(), "of", nb.CAP_BYTES)
```
`netbudget/example_usage.py` is the same example as a script. `netbudget/rx_backstop.py` runs a job under a second, independent counter (the network interface's receive counter) and kills the process group above a cap.

## What it guarantees
Counts the bytes on the wire (identity encoding only; other encodings are refused); reserves each block in the ledger before reading it; refuses redirects and hosts off the allow-list; refuses a declared length over the remaining budget; charges short reads and every retry. Limits are listed in `netbudget/README.md` (a refused response can still have filled kernel buffers; headers and TLS framing are not counted; the backstop overshoots by rate times interval).

## Why a reader like this
An earlier version of this reader counted what the HTTP library returned. Against a loopback server (no network; `runs/netbudget/audit.json`), that version recorded:

| Case | Server body bytes | Earlier version counted | What happened |
|---|---|---|---|
| gzip body | 1,435 | 280,264 | counted the decoded length |
| redirect | 1,324 (1,024 redirect + 300 final) | 300 | the redirect body was not counted |
| redirect to another host | second server contacted 1 time | 300 | a host off the allow-list was followed |
| declared 5,000,000 B, cap 100,000 B | 5,000,000 | 5,000,000 | the whole body was read and counted afterwards |

With 16 simultaneous 400,000-byte bodies (6,400,000 bytes) against a 1,000,000-byte cap (`runs/pitfalls/concurrency_compare.json`): the earlier version counted 6,400,000 in all 5 runs; the intermediate version counted 4,400,000 to 6,400,000 over 10 runs, depending on timing; version 2.1, which reserves each block before reading it, counted exactly 1,000,000 in all 5 runs and refused the surplus. An initial version of the fix that re-checked the cap per block was measured once, at 4,607,872 bytes (named in `runs/netbudget/v21_test.json`). The 16-body case is one of the 32 cases below, so you can check the 2.1 figure yourself; the earlier versions are not shipped.

## Tests
```bash
cd netbudget && python3 run_tests.py     # 10 offline checks: the 32-case suite on the reader, a zarr read, the environment assertion, the backstop
```
Prints PASS or FAIL per check and exits 0 only if all pass. Loopback only; no network is needed. Needs Python 3 (3.13 used), numpy, requests, urllib3, numcodecs, and zarr 3 or later; versions and licenses in `LICENSES.md`. To test a different reader, write an adapter as described at the top of `netbudget/netbudget_suite.py`. Clean-environment run (same container as the build), 2026-11-29: a fresh virtual environment, the 14 pinned wheels in `requirements.txt` downloaded in a separate step, then installed from local files with `--only-binary`, then `run_tests.py`: ALL PASS, 9 checks at that time, 16 s (log: `runs/netbudget_clean_machine/clean_machine_log.txt`; wheel hashes: `netbudget/WHEEL_SHA256.txt`). Caveat: this ran in the same container that built the kit, and the backstop test reads the loopback interface. It is not a run on a separate machine. `example_usage.py` points at a sample host and was not run; `worked_example.py` was run against a loopback stand-in server (output: `runs/netbudget_clean_machine/worked_example_output.txt`).

## One real run
One real run of version 2.1 against the public bucket (`runs/netbudget/first_real_run.json`): the ledger recorded 41,944,081 bytes, equal to the sum of the Content-Length of the 200 responses (41,943,718) plus the 363-byte body of one absent key; the independent interface counter read 42,717,759 bytes, a ratio of 1.0184; the whole run took 13.6 s. Twenty chunks read were byte-equal to copies held earlier.

## Worked example
`python3 netbudget/worked_example.py` starts a loopback server and shows a HEAD, a GET with an equal cap, an object refused for exceeding the cap, a refused redirect, and what the ledger records. No network is used.

## Related work
The author found no reader for this bucket that enforces a cap on bytes received over the network (as of 2026-11-30, to the author's knowledge; searches: villa issues and pull requests for byte budget, max bytes, download cap, bandwidth, disk budget, cache_max_gb; repositories for byte budget, egress, ledger). villa's reader library counts remote fetches and bytes (`stats()` in `vc_reader`, read at commit ee9198c85fc05b42505f98edf6a9703457fcb5d7) and caps its caches (for example cache-max-gb and VC_GRID_CACHE_BYTES); the grow and render tools do not report those counters. Repositories that report bytes or counts but state no cap are listed in `docs/RELATED.md`. Items the author read (received bytes; as read on 2026-11-30):
- villa #2478 (open, 2026-11-07): proposes an estimate command or `--dry-run` from chunk count times size; no bytes counter and no cap.
- PR #2581 (draft, 2026-11-16): `--dry-run` for `vc_render_tifxyz` prints the referenced chunk count and the full decoded chunk bytes (20 chunks, 41,943,040 bytes on a fixture); it states that the compressed download size is not estimated; no cap.
- villa #2663 (open, backlog, 2026-11-23): normal-grid files are fetched whole (0.5 to 2 GB) although under 1 % is read; the author's measured downloads: 165 s and 531 MB on an initial run; a prototype with range reads, 87 s and 709 MB, then 30 s and 97 MB; no cap.
- PR #2709 (open, 2026-11-25, updated 2026-11-30): opt-in HTTP range reads for normal grids (VC_NORMAL_GRID_RANGE_READS=1) with caps on memory (VC_NORMAL_GRID_RANGE_MEMORY_BYTES) and disk (VC_GRID_CACHE_BYTES); it reports bytes and requests per its bot (for example 76,729,058 bytes across 13,713 requests) but no cap on bytes received; its review bot listed three blockers as of the bot's review read on 2026-11-30 08:28 IST (not verified by the author); the PR has since been updated (14 comments).

## Limits
The author's own reader files carry no commit (distributed as hashed files); their hashes are in `netbudget/README.md`. The suite shows that this reader passes these 32 cases. It is not a proof for every server behaviour. It was checked against a loopback stand-in and one public bucket.
