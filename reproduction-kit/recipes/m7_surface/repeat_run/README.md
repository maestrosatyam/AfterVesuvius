# Repeat run and quick check (update, 2026-11-30)

The comparison in `docs/01-reproduce-m7-surface.md` was repeated twice on the same 12 blocks with a stricter harness: every input chunk read was hashed, and a quick mode lets anyone with the same software check their own run against the recorded hashes. Outcomes, tables and run facts: `RESULTS.md`. Agreement between masks is measured here, not accuracy; no labels were used.

## Contents
| Path | What |
|---|---|
| `RESULTS.md` | outcomes, the 12-row table, run facts and the quick-mode results |
| `repro/` | the code to run, hash-pinned by `repro/REPEAT_RUN_MANIFEST.json`: `launch_repeat_run.py` (checks hashes, then runs), `reproduce_repeat_run.py`, `dry_test_repeat_run.py`, `ledger/` (copies of the reader files in `../../../netbudget/`, identical hashes, plus the reader's test script, hash-pinned only), `inputs/` (copies of `../../../runs/initial_run_attempt3/blocks.json` and `result.json`, identical hashes), `requirements-pinned.txt` |
| `record/full/` | the full run: `observed.json`, `launch_report.json`, ledger file, backstop report, `expected_candidate.json` (hashes of every input chunk and mask) |
| `record/quick/` | the same files for the initial quick run (files before the comment edits listed below) |
| `record/quick_shipped/` | the same files for a quick run on the published copies in `repro/` |
| `record/full_shipped/` | the same files for the full 12-block run on the published copies in `repro/` |

## Quick mode
1. Build the environment in `repro/requirements-pinned.txt` (Python 3.13.18, CPU only).
2. Fetch the checkpoint and `plans.json` from the model host at the pinned revision and check their hashes (model `scrollprize/surface_m7_nnunet`, revision `cd83ccf7e1d58b70bd9074a9a7e158cd2c894f20`; `fold_0/checkpoint_best.pth` sha256 `17465b77591b794638e671f1a9f79c4cf1e79821f302e6fc235e3725e5da7d7e`; `plans.json` sha256 `5358b6973982815b727384d8ed3d6ef86db047c07ff00d85f8ae390f07c49fbc`). The checkpoint's license is unclear (`../../../LICENSES.md`); it is not included.
3. From `repro/`:

       python launch_repeat_run.py --out <new empty directory> --cap 400000000 -- \
           --ckpt <checkpoint_best.pth> --plans <plans.json> --blocks inputs/blocks.json \
           --reference inputs/initial_run_result.json --quick --expected ../record/full/expected_candidate.json

   Three blocks (numbers 8, 2, 7), the declared-normalisation and per-patch z-score arms. Recorded on 4 CPU cores: about 12 minutes, about 0.27 GB read from the public bucket, about 7.5 GB of memory, no cost. The launcher refuses to run if a listed file differs from `REPEAT_RUN_MANIFEST.json`, if the test-hosts variable is set, or if the output directory was used before. Every request goes through the byte ledger; an independent interface counter stops the run at 1.1 times the cap plus 50 MB.
4. Read `observed.json` (`outcome`) and `launch_report.json`.

## What CHECK PASSED means and does not mean
It means that for the blocks run: every recorded input chunk read again has the same sha256 as in the expected file; the published-mask cells have the same hashes; the Dice values are within 0.001 of the expected ones; and, only if your Python, torch, numpy and scipy versions and CPU model equal those in the expected file, the arm-mask hashes are identical. It does not mean the masks are accurate, that other blocks or scans behave the same, or that the published masks were made with per-patch z-score (inferred from agreement only). With other versions or another CPU the arm-mask hashes are reported but not enforced. A failed check with unchanged input hashes points to a software or hardware difference; with changed input hashes it points to the bucket having changed.

## Which files differ from the originals that produced the records
The full run and the initial quick run used the files before comment and docstring lines were edited for publication (their hashes are in `record/full/launch_report.json` and `record/quick/launch_report.json`, under `manifest_hashes`). `repro/` holds the copies of this repository (labels renamed again for this repository, see `runs/FILE_PROVENANCE.md` for their hashes). First hash: the file before the edits for the first publication; second hash: the file as used in the runs of `record/full_shipped/` and `record/quick_shipped/` (leading 16 hex digits; full values in the launch reports):
- `reproduce_repeat_run.py`: ac6844cdc68d4710 to 5ef4af64dc067767 (comment and docstring lines 13, 15, 26, 36, 456)
- `launch_repeat_run.py`: c97cb573d523b135 to 4ada83d524a77bb2 (docstring line 2)
- `dry_test_repeat_run.py`: 9d8de08c21c2b1f1 to a439f3053fc3929f (two string constants, lines 295 and 345: the expected hash prefix of `netbudget_v21.py`)
- `ledger/netbudget_v21.py`: 0af9314a4e9de062 to e4494d878040e3aa (docstring lines 1, 3, 13, 23)
- `ledger/netbudget_suite.py`: 16e0b04d5d22de10 to d7b247f8b78a6554 (docstring line 12)
- `ledger/rx_backstop.py`: da67c8f9b80c3273 to 592329f3ba711ca2 (docstring line 7)
- `ledger/netbudget_v21_test.py`: a19d7aac9a04ae11, unchanged; it is only hash-pinned, needs files that are not in this kit, and was not run outside the package it came from.
The code of the three scripts and of the three changed reader files is unchanged by these edits (their syntax trees are equal once docstrings are removed), except for the two string constants in `dry_test_repeat_run.py`. The offline dry tests of the repeat run (74 checks) and of the breadth run (106 checks) were run on the files of this repository on 2026-11-30 (Python 3.13.18, CPU only), against a local stand-in server and a stub network, with no use of the public bucket and no model; all checks passed (console output and result files in `recipes/m7_surface/repeat_run/repro/`); they test the scripts, the byte ledger wiring and the decision rules, not the real data, the checkpoint or other machines. The manifests were regenerated for this repository after the label renames, and the dry tests were run on the result. A quick run on the published copies passed (`record/quick_shipped/`), and the full 12-block run was repeated on the published copies (`record/full_shipped/`, 2026-11-30 01:14:40 to 02:31:05 IST): REPRODUCED, NOT SPECIFIC, with every number, hash and byte count identical to the full run made with the pre-edit files (summary in `RESULTS.md`).

## Limits
Single runs on one machine with the recorded software; not a test of other machines or scans.

Hashes quoted in this part are those of the files as used in the recorded runs; the files as published differ in renamed labels and wording (see `runs/FILE_PROVENANCE.md`).
