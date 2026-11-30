# Walkthrough: a look at a 9 µm scroll volume

A short path through the kit using only public data (the figure script in step 2 reads with plain `urllib`, not with the budgeted reader), on CPU, as text, commands and three images. No ink output, no label, no flattened render and no mesh is shown or used.

## 0. Set up
Python 3.13 and a virtual environment per part. Reader and tests: `pip install -r requirements.txt` (14 pinned packages, versions and licenses in `LICENSES.md`). The surface-mask recipe has its own pinned file, `recipes/m7_surface/requirements-pinned.txt`. The figure script needs numpy, pillow and numcodecs (`figures/requirements.txt`).

## 1. Check the reader (no network)
```bash
cd netbudget && python3 run_tests.py
```
Expected last line: `ALL PASS 10 checks` (the recorded clean-environment run, 16 s, had 9 checks; `runs/netbudget_clean_machine/clean_machine_log.txt`; that run used the same container that built the kit). Then `python3 worked_example.py` shows a HEAD, a capped GET, a refused over-cap object and a refused redirect against a loopback server.

## 2. Look at one coarse cross-section
```bash
cd figures && python -I make_figures.py
```
This reads 36 chunk keys (17 present, 19 absent) of PHerc0125 at pyramid level 4 (16× downsampled, about 150 µm per pixel) from the open bucket and writes the three images below and `run_log.json`. The stored size of the 17 chunk responses listed in the recorded log is 22,368,487 bytes (two chunks are requested twice). The script reads with plain `urllib` and does not use the budgeted reader; to put a cap on it, route its reads through `netbudget_v21` as shown in `docs/03-safe-bucket-reading.md`. Recorded run: `runs/figures/run_log.json`, code sha256 `49cee3b0fa053e2902e9c52ce10b047c04a92ec3e6ef0a0748066bc64918d273`.

Inputs: the masked CT volume `PHerc0125/volumes/20250821151825-9.362um-1.2m-113keV-masked.zarr/` and the published surface prediction `PHerc0125/representations/predictions/surfaces/20250821151825-surface-20260413222639-surface-m7-L0-th0.2.zarr/` (model run 20260413222639, TTA off, threshold 0.2, per its metadata), both from the public bucket. Slice z = 656 at level 4.

Two things to know when reading chunks at level 4: chunk keys use `/` separators (`4/5/2/1`), not dots; and chunks missing from the store read as zero, the zarr fill value.

![PHerc0125, level 4, z = 656: masked CT only](../figures/fig1_ct_slice.png)

*Figure 1. Masked CT, one horizontal cross-section (contrast window 1st to 99th percentile of the non-zero values). Source: Vesuvius Challenge open data, CC BY-NC 4.0; use non-commercially (`figures/README.md`).*

![The same slice with the published surface prediction](../figures/fig2_ct_with_surface_prediction.png)

*Figure 2. The same slice. Red: published m7 surface-prediction positives that lie on CT. Yellow: positives where the CT is zero. Source: Vesuvius Challenge open data, CC BY-NC 4.0; use non-commercially (`figures/README.md`).*

![The same slice, dimmed, positives where the CT is zero](../figures/fig3_prediction_outside_scan.png)

*Figure 3. The same slice dimmed. Magenta: published m7 surface-prediction positives where the CT is zero. Source: Vesuvius Challenge open data, CC BY-NC 4.0; use non-commercially (`figures/README.md`).*

Counts from the same chunks (`runs/figures/run_log.json`):

| Region | Prediction positives | Positives where CT is zero | Share |
|---|---|---|---|
| slice z = 656, level 4 | 24,213 | 10,795 | 44.6 % |
| 32 × 32 × 32 box at level 4 around the pilot seed | 11,541 | 11,335 | 98.2 % (5.15 % of the box has non-zero CT) |

Level 4 is a coarse view: the prediction pyramid uses nearest-neighbour downsampling and the CT pyramid method is not stated here. The counts describe this slice and this box, not the whole scan. Upstream, villa #1114 reports positives where the masked CT is zero and PR #2082 changes this for new runs ("Published predictions are not repaired; this changes new runs only."); both were read by the author as page summaries on 2026-11-30; not verified. See pitfall P4 in `docs/02-tracing-pitfalls.md`.

The images are derived from CC BY-NC 4.0 data (Vesuvius Challenge open bucket); attribute the source and use them non-commercially. The catalog entry of the prediction carries no license field of its own; treat it as CC BY-NC 4.0 until the organizers say otherwise.

## 3. Reproduce the hosted surface masks (recipe)
See `docs/01-reproduce-m7-surface.md`: about 53 min on 4 CPU cores, about 1.04 GB transferred, no cost; weights are fetched by you from the upstream card.

## 4. Check a tracing run
See `docs/02-tracing-pitfalls.md`: recorded commands, outputs and expected results for five behaviours (three with commands, two described), run on a build of the tool you provide.

The code hash quoted above is that of the script as used in the recorded run; the published script differs in wording (see `runs/FILE_PROVENANCE.md`).
