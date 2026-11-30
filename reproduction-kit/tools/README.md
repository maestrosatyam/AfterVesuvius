# preflight_bytes.py and grid_doctor.py

Layout: this folder is `tools/`, next to `netbudget/` (the byte-budgeted reader and its backstop); `preflight_bytes.py` finds the reader at `../netbudget`. `grid_doctor.py` supersedes `grid_completeness_check.py` (the earlier, simpler script that only counted slice files and zero-byte files); that script is marked superseded.

Two small command-line tools for people who run the seed grower (`vc_grow_seg_from_seed`) against open-data scroll volumes. Licence: MIT (see the header of each file; copyright 2026 Satyam Dwivedi). Python 3, `requests`; no other dependency. Neither tool downloads any volume data.

* **`preflight_bytes.py`** adds up, before you run, the stored sizes of the objects a grow run would download (prediction chunks, normal-grid slice files, the open-data catalogue), by asking the server for headers only.
* **`grid_doctor.py`** checks, offline, that a normal-grid directory is complete for a voxel box, because the grower accepts an empty or metadata-only directory silently (exit status 0) and then grows with little or no constraint.

Both are measured/used on one pilot region of one scroll only; see "Limits" in each section.

## Install and test
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install requests           # the reader's pins are in the reader's requirements.txt
python3 tests/test_tools.py    # from tools/; offline: a synthetic bucket on a loopback server and synthetic directories
```
Expected last line: `ALL PASS 23 tests`. `preflight_bytes.py` imports the byte-budgeted reader `netbudget_v21` (a copy sits next to it, or in `../netbudget/`).

## preflight_bytes.py
```bash
python3 preflight_bytes.py --base https://BUCKET-HOST --prediction PATH/TO/prediction.zarr \
    --box Z0 Y0 X0 Z1 Y1 X1 --grid-box --out manifest.json
```
* `--box` (level-0 voxels, half-open, z y x) selects the prediction chunks that cover it; `--chunk Z,Y,X` adds explicit chunks.
* Normal-grid slice files come from `--grid-box` (xy files are indexed by z, xz by y, yz by x), `--grid-slices xy:A-B,xz:A-B,yz:A-B` (inclusive) or `--grid-list FILE` (lines `direction index`). `--grid-dir KEY` overrides the default `<prediction path without .zarr>.normal-grids`.
* The catalogue (`metadata.json` at the bucket root) is included unless `--no-catalogue`.
* Only the hosts the reader allows are contacted (the two Vesuvius open-data S3 hosts by default); `--allow-host HOST[:PORT]` adds one (tests, mirrors). Redirects are refused, an encoding other than identity is requested. `--max-requests` (default 1,200) refuses a larger plan before any object request; the body cap (default 1,000,000 bytes) covers the one GET the tool makes, the prediction's `.zarray`.

Output: a JSON manifest, and one summary line on standard output. Example (synthetic bucket from the tests; 11 objects, 9 of them present):
```text
{"total_object_bytes": 1915655, "framing_margin_bytes": 121800, "total_with_margin_bytes": 2037455, "objects": 11, "present": 9, "warnings": 0}
```
Manifest entries look like `{"object": "pred/p.normal-grids/xz/000004.grid", "kind": "grid", "size": 600000, "source": "HEAD Content-Length", "content_encoding": null}`; an object the server does not have is `"size": 0, "source": "absent (HTTP 404)"`. The manifest also holds totals by kind, the request count of the planned run, the stated margin (`framing_bytes_per_request` x estimated requests), the cost of the preflight itself (requests, ledger bytes) and notes.

Exit status: 0 manifest written; 1 refused or failed (redirect, unexpected HTTP status, request cap, host not allowed, a 200 answer without Content-Length, `.zarray` absent); 2 usage error.

What the numbers mean:
* A size is the STORED size the server reports. For an object served with `Content-Encoding: gzip` (the catalogue is) `Content-Length` is the encoded size, which is what crosses the network when the client accepts gzip; the decoded copy on disk is larger.
* Some tools cache DECODED chunks, so the disk grows by more than the network carries: the total is a network estimate, not a disk estimate.
* The margin is a constant, 5,800 bytes of headers and framing per request, measured once (about 4.9 MB over about 850 requests through an HTTPS proxy); the run's request count is estimated as the present objects plus 12. Treat the margin as a rough allowance, not a guarantee.

Limits: it sizes the objects you list or derive from a box; it cannot know which chunks and slices one particular grow run will touch (a small patch touches far fewer than a whole box: use the box as an upper bound, or list the slices you expect). Each HEAD opens a new connection, so the preflight costs about 9 KB of network traffic per object (headers and TLS), even though it reads no object body. It does not mediate the grower's own traffic.

Prior art and what is claimed (villa code read in a local clone at ee9198c85fc05b42505f98edf6a9703457fcb5d7; upstream items read as page summaries on GitHub on 2026-11-30 10:40 IST; not tested by the author): counting chunks, listing totals, measured bytes and decoded sizes are already discussed upstream in several issues and pull requests (#2581, #2436, #2298, #2663, #2709, #2295). The villa reader's `stats()` counts bytes after the fact; its normal-grid volume has a cache byte budget and a streaming mode. The author does not claim the idea of a preflight. What this tool adds is a prediction of the COMPRESSED (stored) bytes from header sizes for three kinds of object (prediction chunks, normal-grid slice files, the open-data catalogue), and a predicted-versus-measured table for the one grow run the author measured (grid files 456,315,184 B as stored; 470,739,414 B interface; without grids 9,531,121 B). The table is under "Validation on one measured run" below; it holds for the run the author measured, other runs unchecked.

## Validation on one measured run (done once, 30 Nov 2026)
The tool was pointed at the public bucket with the list of objects that one measured grow run downloaded (848 normal-grid slice files, one prediction chunk, the catalogue): 852 requests in all: 851 HEAD requests plus one GET of the prediction's `.zarray` (402 bytes); every answer was HTTP 200 (no 403, no 404, no redirect, no encoding on the data objects), the request count equals the plan (no retries), the sweep's interface counter read 7,590,003 B (about 8.9 KB per request; limit 20,000,000 B), the ledger body bytes 402. Criteria and result:

| check | predicted by the sweep | measured in the run | kind of check | result |
|---|---|---|---|---|
| normal-grid slice files, stored bytes (848 files) | 456,315,184 B | 456,315,184 B (file sizes in the run's cache, stored as received) | independent | equal |
| prediction chunk, stored bytes | 38,454 B | 38,454 B (size of the same chunk file in an earlier local copy) | independent | equal |
| catalogue, Content-Length (gzip) | 9,387,054 B | 9,387,054 B (the size seen earlier) | stability (the same object read again) | equal |
| total plus margin | 470,752,562 B (465,741,362 B objects plus 5,011,200 B margin) | 470,739,414 B (interface counter of that run) | consistency only | within 0.003 % |

The last row is a consistency check, not a validation of the margin: the margin constant (5,800 B per request) was fitted to that very run, and the 2 % tolerance used is far larger than the margin. The author makes no claim that the margin is validated. The roughly 850 requests behind the constant are ASSUMED from a loopback run of the same grower (872 to 878 requests with the author's local grids), not counted on the wire in the real run. This validation covers the one run the author measured; other runs are unchecked. `validation/` holds the plan (criteria fixed before the sweep), the sweep report, the result JSON (`real_result.json`, paths scrubbed) and the sweep's manifest; `validate_preflight.py` repeats it (a dry run on a loopback stand-in with `--dryrun`; the real sweep refuses a second run while `real_result.json` exists).

## grid_doctor.py
```bash
python3 grid_doctor.py GRID_DIR --box Z0 Y0 X0 Z1 Y1 X1 [--expect grid-step=64 --expect input-level=0] [--expect-json FILE] [--pred-zarr LOCAL_PREDICTION.zarr] [--strict-empty] [--json]
```
Checks: the directory exists; `metadata.json` is present, valid JSON and (if given) equal to your expected settings (keys compare with `_` and `-` alike); every `<direction>/<index:06d>.grid` exists for the box; missing and zero-byte files are counted and listed as index ranges; a directory with `metadata.json` and no slice file is reported as the **metadata-only** trap.

Zero-byte files: the grid generator writes an empty file for a slice with nothing to trace. With `--pred-zarr` (a local copy of the prediction, level 0 at `DIR/0`) a zero-byte file is EXPLAINED when no prediction chunk file exists anywhere in that slice's chunk layer along its axis, and UNEXPLAINED (a problem) otherwise. Without it they are only counted. `--strict-empty` treats any zero-byte file as a problem.

Exit status: 0 complete for the box (zero-byte files explained or only counted); 1 a problem; 2 usage error. A missing slice file is always a problem.

Expected output, on a metadata-only directory:
```text
grid directory: trap   box (z,y,x) [0, 0, 0] to [3, 4, 5]
  xy: expected 3, present 0, missing 3, zero-byte 0
  xz: expected 4, present 0, missing 4, zero-byte 0
  yz: expected 5, present 0, missing 5, zero-byte 0
  PROBLEM: METADATA-ONLY directory: metadata.json is present but no slice file exists. The grower accepts such a directory silently (exit 0) and grows with little or no constraint
  PROBLEM: xy: folder missing
  PROBLEM: xz: folder missing
  PROBLEM: yz: folder missing
RESULT: NOT OK
```
and on a complete directory with absent-prediction slices (the author's pilot region; 2,112 xz slices of which 768 lie past the last present prediction chunk row):
```text
grid directory: normal_grids   box (z,y,x) [10048, 4416, 2304] to [10944, 6528, 4416]
  xy: expected 896, present 896, missing 0, zero-byte 0
  xz: expected 2112, present 2112, missing 0, zero-byte 768 (explained 768, unexplained 0)
  yz: expected 2112, present 2112, missing 0, zero-byte 0
RESULT: OK: complete for the box
```
Limits: it checks that files exist and are non-empty; it does not read or validate the grid contents. The "explained" rule looks only at which prediction chunk files are present locally.

Prior art and what is claimed (villa code read in a local clone at commit ee9198c85fc05b42505f98edf6a9703457fcb5d7: `NormalGridVolume.cpp` about lines 222-225, 478-483 and 770-775, `GridStore.cpp` about line 474, `vc_grow_seg_from_seed.cpp` about line 1995; upstream items read as page summaries on 2026-11-30 10:40 IST; not tested by the author beyond the metadata-only case): the normal-grid volume throws only when `metadata.json` is missing; a missing slice file is returned as null and cached without an error or warning; a zero-byte file loads as an empty grid; `hasNormalGridFiles()` checks only that `metadata.json` and the xy, xz and yz directories exist; the grower loads grids only when `normal_grid_path` is given; no completeness check was found in the parts read (not the whole of the grid generator's source). Related upstream items: PR #1389 (exit codes for the generator's convert command, closed unmerged), PR #1344, #1588. What this tool adds is a standalone completeness check of the expected slice set for a region's box that names missing and zero-byte files by index and returns an exit code, and the finding that 768 of the 2,112 xz slice files of the author's pilot box are zero-byte where the prediction has no chunks. It checks the PRESENCE and size of files only, not the grid contents.

Hashes quoted in this part are those of the files as used in the recorded runs; the files as published differ in renamed labels and wording (see `runs/FILE_PROVENANCE.md`).

`validation/real_result.json` keeps the file name as recorded when the sweep ran (`arm_b_requested_files.json`, now `validation/grid_run_requested_files.json`). Paths in recorded logs are abbreviated (`<root>/`, `<kit>/`, `<tmp>/`).
