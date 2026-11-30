# Reproduction kit for 9 µm scroll volumes

Goal: save newcomers on 9 µm Herculaneum scroll volumes from three costly surprises: tracing runs that end with exit code 0 and no usable output, bucket reads with no byte accounting, and a surface-prediction step whose input normalisation is not recorded for the hosted masks. Recorded commands, outputs and expected results, on CPU, with every number traced to a log. Status: research software. License: MIT (code). No data, labels or weights are redistributed. This is usage guidance and checks people can run, not a new method.

## Start here
- Avoid a silent tracing failure: [docs/02](docs/02-tracing-pitfalls.md) (start with P1 and P4).
- Read the open bucket within a byte budget: [docs/03](docs/03-safe-bucket-reading.md), then `cd netbudget && python3 run_tests.py`.
- Reproduce the hosted surface masks: [docs/01](docs/01-reproduce-m7-surface.md) (quick check about 12 minutes, 0.27 GB).

What it costs. Part 4 (the recipe) reads about 1.04 GB from the public bucket plus an 820 MB checkpoint from another host, needs about 8 GB of memory and about 53 minutes on 4 CPU cores (its quick check: about 12 minutes, 0.27 GB). The reader tests take about 15 seconds. Growth with the real tool: a cold run downloads the open-data catalogue (about 9.4 MB, inferred); with the published normal grids a small seed run received about 0.47 GB in all, 0.46 GB of it grid files (measured once, one seed, one build; see [docs/02](docs/02-tracing-pitfalls.md)).

Words used. Dice: overlap of two masks, 1 is identical. z-score: subtract the mean, divide by the standard deviation. Normalisation: how voxel values are rescaled before the model sees them. TTA: test-time augmentation (mirrored runs averaged). Block: a cube cut from a public volume.

Limits. Not shown or not verified: [docs/LIMITS.md](docs/LIMITS.md). This kit shows no ink output and makes no claim about reading text.

One pair of images from the walkthrough (public CT volume PHerc0125, level 4, slice z = 656 (log: runs/figures/run_log.json); 36 chunk requests, 17 present and 19 absent, 22,368,487 stored bytes in the 17 present responses). Left: masked CT only. Right: the same slice with the published surface prediction drawn on it (red: positives on CT; yellow: positives where the CT is zero, 44.6 % of the 24,213 positives on this slice). A third image is in [docs/04](docs/04-walkthrough.md). Images are derived from CC BY-NC 4.0 data; attribute the source and use them non-commercially.

<img src="figures/fig1_ct_slice.png" width="45%"> <img src="figures/fig2_ct_with_surface_prediction.png" width="45%">

Related work, listed without judgement: [docs/RELATED.md](docs/RELATED.md).

One negative result: in the surface-mask recipe, a contrast arm (a variant added only to test whether the result depends on the choice of normalisation: here a block-level z-score, with the mean and standard deviation of the whole context instead of each patch) was NOT SPECIFIC: 7 of 12 blocks reached the 0.002 margin fixed before the run, and 10 were needed (file: `recipes/m7_surface/repeat_run/record/full/observed.json`).

## What is inside

| Part | What it gives you | Docs |
|---|---|---|
| 1. Tracing pitfalls | recorded commands, outputs and expected results for five behaviours of the grow tool (three with commands, two described), run on a build of the tool you provide; each with its upstream status | [docs/02](docs/02-tracing-pitfalls.md) |
| 2. Budgeted reader | `netbudget_v21`: a reader that stops reading when its byte budget is spent (body bytes counted; limits listed); 32-case suite, 10 offline checks, an independent interface-counter backstop | [docs/03](docs/03-safe-bucket-reading.md) |
| 3. Walkthrough | commands and three label-free images of a public volume and a published surface prediction | [docs/04](docs/04-walkthrough.md) |
| 4. Surface-mask recipe | run the released `surface_m7_nnunet` under two normalisations and compare with the hosted masks on 12 stated blocks; repeated twice with hashed inputs and a quick check mode (`recipes/m7_surface/repeat_run/`), and a 22-block breadth run on further scans (`recipes/m7_surface/repeat_run/breadth/`); the range reported by community repository A is discussed in docs/01 | [docs/01](docs/01-reproduce-m7-surface.md) |
| 5. Preflight tools | two small tools that make a run safer to start: `tools/preflight_bytes.py` adds up the stored sizes of the objects a grow run would download (headers only; compared with one measured run), and `tools/grid_doctor.py` checks that a normal-grid directory is complete for a box; both used on one pilot region only; the author found no tool that does either (GitHub only, as of 2026-11-30) | [tools/README.md](tools/README.md) |

## Problem and approach

Newcomers on 9 µm volumes lose time to reads of the open bucket with no byte accounting, to tracing runs that end with exit code 0 and no usable output, and to a surface-prediction step whose input normalisation is not recorded for the hosted masks. Approach: a reader with a ledger, a check with expected output for each tracing behaviour, a documented recipe for the surface step. Demonstration: the walkthrough. Usage examples: each docs page.

## Formats

| | Format | Notes |
|---|---|---|
| Input | OME-Zarr volumes and surface-prediction OME-Zarr from the open bucket (zarr v2 chunk files) | resolution level and axis order stated in each docs page |
| Output | JSON only (ledger, result.json); PNG figures in the walkthrough | no volume or mesh is written |

## Quick start

```bash
# clone or download this repository, then work inside reproduction-kit/
cd reproduction-kit
python3 -m venv .venv && source .venv/bin/activate
python3 -m pip install -r requirements.txt
cd netbudget && python3 run_tests.py
```

Expected last line of output:

```text
ALL PASS 10 checks
```

Linux only (the backstop reads `/proc/net/dev`; the tracing commands use `unshare`). Tested on Python 3.13 only. Clean environment (same container as the build, fresh virtual environment, from the archive only): Python 3.13, `requirements.txt` pinned, no container image, no private data; the tests use loopback only. Seeds: torch and numpy seed 0 in the recipe (no stochastic inference step); the other parts are deterministic. The recorded clean-environment run was done in the same container that built the kit (`runs/netbudget_clean_machine/`).

## Results

Every number below comes from `results/` and `runs/`; `python scripts/verify_numbers.py` checks this page against them.

| Test (public data) | Metric | Value | Log |
|---|---|---|---|
| reader tests, clean environment | checks passed | 9 of 9 in the recorded run (a tenth check was added afterwards; 32-case suite included) | runs/netbudget_clean_machine/ |
| 12 blocks from 5 of the 40 non-TTA published surface-m7 predictions: published masks vs the author's re-run under per-patch z-score | Dice, range | 0.9987 to 0.9999 | runs/initial_run_attempt3/result.json |
| the same blocks, the author's re-run under the normalisation declared in the model's `plans.json` | Dice, range | 0.47 to 0.99 | runs/initial_run_attempt3/result.json |
| the same 12 blocks, repeated twice (second time on the published copies of the scripts) | Dice values, positive counts, chunk hashes | identical to the earlier run: REPRODUCED | recipes/m7_surface/repeat_run/record/full/observed.json, record/full_shipped/observed.json |
| contrast block-level z-score arm (block-level z-score) against per-patch z-score | blocks where Dice(zscore,published) exceeds Dice(blockzscore,published) by 0.002 or more | 7 of 12 (10 needed): NOT SPECIFIC | recipes/m7_surface/repeat_run/record/full/observed.json, record/full_shipped/observed.json |

The two Dice rows measure agreement between two normalisations and the hosted masks. No labels were used, so they do not show which output is better, and they say nothing about the other 35 predictions or any other scroll.

## Pitfalls

| Id | What happens | Exit code | Measured effect | Reported upstream (as read on 2026-11-30 08:28 IST; not verified here) | Observed |
|---|---|---|---|---|---|
| P1 | no grid, an empty grid directory, or partial grids: the run grows a patch with little or no constraint | 0 | no grid and an empty grid directory both exit 0 and grow a patch; the two patches differ by up to 9.16 voxels | villa #2080 (closed by its author 2026-11-14, no stated resolution), PR #2081 (closed unmerged 2026-11-11) | in the author's tracer runs |
| P2 | `min_area_cm` default 0.3 removes small patches | 0 | a 2-generation patch of 0.000351551 cm² is discarded under the default, exit 0, no patch directory; saved with `min_area_cm` 0 | villa #1603 (fixed by #1737; an earlier cause of the same silent ending, P2 is current behaviour) | in the author's tracer runs |
| P3 | growth without grids does not use the volume | 0 | no-grid patch: own mask 0.1858 vs base rate 0.186; CT-only 0.253 vs 0.2471 | villa #2080, PR #2081 | in the author's tracer runs |
| P4 | a region or seed chosen from the prediction alone | 0 | in one 512³ box 0.9408 of positive prediction voxels lie where the scan is zero; the seed's scan value is 0; the patch grown from it had CT-only share 0.0 inside the gridded box (base rate 0.3197); on a coarse slice 44.6 % of positives lie where the CT is zero | villa #1114 (closed 2026-11-01), PR #2082 (merged 2026-10-30; new runs only) | in the author's tracer runs and coarse slice |
| P5 | `--rng-seed` does not repeat with several threads | 0 | single-thread runs differ by 0.0 voxels; two 4-thread runs differ by up to 130.44 voxels; the tool prints a warning | PR #2145, PR #1416 (not read; docs/02) | in the author's tracer runs |

All upstream items are reported upstream and were not verified here.

## Limits and negative results

See [docs/LIMITS.md](docs/LIMITS.md). This kit makes no claim about reading text and shows no ink output.

## Licenses and credit

Code: MIT (`LICENSE`). Dependencies, datasets and checkpoints: `LICENSES.md`. Credit to upstream authors: `ACKNOWLEDGEMENTS.md`. Images in `figures/` are derived from CC BY-NC 4.0 data: attribute the source and use them non-commercially. The hosted surface prediction has no license field of its own; the author treats it as the scan's (CC BY-NC 4.0).

## Citation

Cite through the repository root `CITATION.cff`. Author: Satyam Dwivedi.

Paths in recorded logs are abbreviated (`<root>/`, `<kit>/`, `<tmp>/`); these are redactions of local paths, not fill-in slots.
