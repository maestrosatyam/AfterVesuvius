# Reproduce the hosted surface masks (recipe)

Record: `runs/initial_run_attempt3/result.json`. This page is a recipe with its measured limits. It is not a ranking of any output.

## In short
A surface-prediction model has been published (`surface_m7_nnunet`) together with masks it produced. The author ran the model on 12 small blocks under different input normalisations and compared the resulting masks with the hosted ones. Per-patch z-score gives masks that match the hosted ones (Dice 0.9987 to 0.9999); the normalisation declared in the model's `plans.json` gives masks that differ from them (Dice 0.47 to 0.99). This measures agreement between masks, not which is better. The page gives the settings, the commands, the per-block numbers, and a list of what is not verified.

Terms. Block: a cube cut from a public volume (listed in `recipes/m7_surface/BLOCKS.md`). Arm: one way of producing a mask (listed under Arms below). Dice: overlap of two masks, 1 is identical. Normalisation: how voxel values are rescaled before the model sees them; z-score subtracts the mean and divides by the standard deviation. TTA: test-time augmentation, mirrored runs averaged (off for the masks used here).

Sections: Question, Result, Prior work, Arms, Weights, Run it, Recorded run, Per-block table, Not verified, Repeat run and quick check (repeats, contrast block-level z-score arm, quick check mode).

## Question
Do the published `surface-m7` masks in the open bucket agree with a local run of the released `surface_m7_nnunet` checkpoint, and under which input normalisation?

## Result, with its limits
On 12 blocks from 5 scans, the published masks are reproduced by `surface_m7_nnunet` run with per-patch instance z-score and no mirroring: Dice 0.9987 to 0.9999 on the scored cell, on all 12 blocks. They are not reproduced when the normalisation declared in the model's `plans.json` is used: Dice 0.47 to 0.99, below 0.95 on 6 of the 8 blocks with context mean above 120. No labels were used. This is agreement between masks, not accuracy, and it does not show which output is better.

This finding is consistent with the villa#1386 note cited under Prior work (issue #1364 and PR #1386 read as page text and the code at villa ee9198c read directly, 2026-11-30) and can be compared with the Dice range reported by community repository A (created 2026-07-26, MIT): 0.9983 to 1.0000 on forty TTA-off checks; it states no normalisation and no villa commit and was created before villa PR #1386 merged (2026-08-15), so the author does not know which normalisation it used. What the recipe adds is the run under the declared normalisation, block by block, on the same 12 stated blocks.

## Prior work
To the author's knowledge two public repositories cover the nearest ground for this recipe; others touch other parts (list: `docs/RELATED.md`). This recipe is complementary to them.
- community repository A (MIT): regenerates published surface predictions from public inputs for 41 artifacts across 36 scrolls (one 256³ region each, the central 128³ scored) and scores them against the published artifact; it reports Dice 0.9983 to 1.0000 on forty checks with test-time augmentation off, and 0.9999 on PHercParis4 with it on.
- community repository B (MIT): runs surface models, m7 among them, over whole scrolls with test-time augmentation; its README notes that before villa#1386 (merged 2026-08-15) inference ignored the CT normalisation in the model plans and used instance z-score. The author read the issue and the pull request as page text (search-API bodies) on 2026-11-30 and the code directly. Villa issue #1364 (titled "predict normalizes nnU-Net checkpoints with instance z-score regardless of the scheme in their plans.json"; opened 2026-08-07, closed 2026-08-15) reports that `vesuvius.predict` normalised input with per-volume z-score although `plans.json` declares another scheme, and gives recall and precision against labels rising after the change (its body: median recall 0.757 to 0.934, precision 0.442 to 0.739, 16 volumes); PR #1386 ("vesuvius: honor nnU-Net plan normalization in predict"; merged 2026-08-15), which fixes it, cites a 60-volume reproduction (median recall 0.7740 to 0.9109, precision 0.4459 to 0.6680). These figures are author-reported, not verified here, and not about the hosted masks (the two number sets are not combined). Code read directly: at ee9198c `inference.py` maps CTNormalization to 'ct' and ZScoreNormalization to 'instance_zscore', the command-line default is 'instance_zscore', and it logs when the model-declared normalisation is used instead of the default.
This recipe compares, block by block on 12 stated blocks, three arms: a run under the normalisation declared in `plans.json`, a run under per-patch z-score, and the published mask. Its per-patch z-score result can be compared with the range reported by the former (see above). The note in the second repository is a public statement that bears on why the published masks match that arm; the author read villa #1364, PR #1386 and the code at ee9198c (above). This does not show how the hosted masks were made.

## Arms
- Declared-normalisation arm: clip to [0, 212], then (x - 87.54424285888672) / 47.74376678466797, the CTNormalization values in `plans.json`.
- Per-patch z-score arm: per-patch instance z-score: (x - mean(patch)) / max(std(patch), 1e-8) over all 192^3 voxels of each patch, population std.
- Published mask: the published prediction (stamp 20260413222639, threshold 0.2, TTA off per each prediction's `metadata.json`).
Both model arms: patch 192, step 0.5 (nnU-Net rule), Gaussian blend sigma 24 voxels, logits blended, foreground where logit1 - logit0 > ln(0.2/0.8), no mirroring, float32, CPU. Scored region: the cell covered by exactly 8 patches (about 95^3 voxels) inside a context of about 288^3. Full settings: `recipes/m7_surface/CONFIG.json`.

## Weights
Weights are not redistributed. The model card tags Apache-2.0 and adds that the original authors' terms govern if they differ; those terms were not read here, so the redistribution position is unclear. This kit gives the method and configuration and points to the upstream card.
- Checkpoint: `scrollprize/surface_m7_nnunet`, file `fold_0/checkpoint_best.pth` (820,473,701 bytes), revision `cd83ccf7e1d58b70bd9074a9a7e158cd2c894f20`, sha256 `17465b77591b794638e671f1a9f79c4cf1e79821f302e6fc235e3725e5da7d7e`. Card: https://huggingface.co/scrollprize/surface_m7_nnunet.
- `plans.json` at that revision: sha256 `5358b6973982815b727384d8ed3d6ef86db047c07ff00d85f8ae390f07c49fbc`. Normalisation lines quoted in `recipes/m7_surface/CHECKPOINT.md`.
- License text from the card: "Released here under Apache-2.0 to match the other Scroll Prize surface models. If the original authors specify different terms, those govern."

## Run it
Two ways. Both need the environment in `recipes/m7_surface/requirements-pinned.txt` (Python 3.13, CPU torch, install order in that file) and the checkpoint and `plans.json` from the pinned revision, with both sha256 values checked (see Weights).

Quick check, three blocks, the declared-normalisation and per-patch z-score arms: about 12 minutes on 4 CPU cores, about 0.27 GB read from the public bucket, about 7.5 GB peak memory, no cost. It compares your run against recorded input hashes. Commands and what CHECK PASSED does and does not mean: `recipes/m7_surface/repeat_run/README.md` (section "Quick mode").

Full recipe, 12 blocks, both arms:
1. `python -I recipes/m7_surface/code/run_initial_reproduction_v3.py --ckpt <checkpoint_best.pth> --plans <plans.json> --out <dir>`
   Expect about 53 min on 4 CPU cores, about 1.04 GB read from the public bucket, about 7.6 GB peak memory, no cost. The 0.82 GB checkpoint is fetched from another host and is outside the 1.04 GB figure. The script checks the checkpoint hash, loads it with `weights_only=True` and five allow-listed numpy names, checks each scan's identity, chooses 12 blocks by a fixed rule, runs both arms and writes `result.json` and `blocks.json`. It reads only from the open bucket (host allow-list, 2 GB byte cap).
2. `python3 -I recipes/m7_surface/code/make_numbers.py <dir>/result.json` and compare with `recipes/m7_surface/NUMBERS.md`. Block coordinates should equal `runs/initial_run_attempt3/blocks.json`; Dice values should agree to about 1e-3 (expected).

What was and was not re-run. The commands in this full recipe (`run_initial_reproduction_v3.py`) have not been re-run from the published copy of that script; the recorded run used the file described below. The full 12-block comparison was repeated twice with the scripts in `recipes/m7_surface/repeat_run/repro/` (see "Repeat run and quick check"); the second repeat used their published copies.

The published copy of `run_initial_reproduction_v3.py` differs from the file that ran only in its docstring (lines 2 and 10: a reference was removed). The file that ran has sha256 `7466ba8fc4fa994d35b92a8a2f2a294ac19b87d8f1a0d317e40ff62dcc883c15` (recorded in `result.json`); the published copy has sha256 `c013c640ae2aacdb7029acd2ae4b909e4b10600102ec59498e7af956538e27e8`.

## Recorded run
The run recorded in `runs/initial_run_attempt3/result.json`, Sat Nov 28 2026 16:00:27 to 16:53:30 IST. 4 CPU cores (Intel Xeon 2.30 GHz virtual machine), 15 GB RAM, no GPU. Seeds: torch and numpy seed 0; no stochastic step at inference. 3182 s wall, 1,035,267,393 bytes in 586 requests, peak RSS 7566 MB, no cost. Python 3.13.18, torch 2.15.0+cpu, numpy 2.5.5, scipy 1.18.1, numcodecs 0.17.1, dynamic-network-architectures 0.4.4. Logs: `runs/initial_run_attempt3/`.

Two earlier attempts did no inference: attempt 1 stopped when the safe checkpoint load rejected a numpy type that was not on a two-name allow-list; attempt 2 dropped every scan because of a script defect (a string compared with an integer). Their logs are in `runs/initial_run_attempt1/` and `runs/initial_run_attempt2/`.

## Per-block table
Dice between arms on the scored cell. Source: `runs/initial_run_attempt3/result.json`, built by `make_numbers.py`.

| # | scan | level | context mean | context sd | Dice declared-published | Dice zscore-published | Dice declared-zscore | positive voxels declared / z-score / published | 26-cc declared / z-score / published |
|---|---|---|---|---|---|---|---|---|---|
| 0 | PHerc0125 | 0 | 121.9 | 27.2 | 0.9444 | 0.9996 | 0.9444 | 289119 / 290112 / 290137 | 13 / 13 / 13 |
| 1 | PHerc0009B | 2 | 95.7 | 34.4 | 0.9768 | 0.9997 | 0.9767 | 241434 / 240115 / 240153 | 15 / 12 / 12 |
| 2 | PHerc0175A | 0 | 121.0 | 28.4 | 0.7416 | 0.9996 | 0.7415 | 205357 / 189428 / 189439 | 24 / 17 / 17 |
| 3 | PHerc1545 | 0 | 125.1 | 32.1 | 0.9536 | 0.9995 | 0.9536 | 180022 / 182941 / 182913 | 21 / 22 / 22 |
| 4 | PHerc0125 | 0 | 121.8 | 25.8 | 0.9143 | 0.9995 | 0.9142 | 213406 / 216508 / 216495 | 20 / 31 / 31 |
| 5 | PHerc0125 | 0 | 99.0 | 33.5 | 0.9671 | 0.9995 | 0.9671 | 147668 / 148520 / 148510 | 33 / 34 / 34 |
| 6 | PHerc0175A | 0 | 120.4 | 25.4 | 0.9397 | 0.9997 | 0.9398 | 210988 / 220079 / 220089 | 18 / 13 / 14 |
| 7 | PHerc0175A | 0 | 94.6 | 37.2 | 0.9923 | 0.9999 | 0.9922 | 197063 / 199388 / 199387 | 10 / 11 / 11 |
| 8 | PHerc1545 | 0 | 125.7 | 30.8 | 0.4722 | 0.9987 | 0.4720 | 243080 / 281031 / 281085 | 59 / 49 / 48 |
| 9 | PHerc0175A | 0 | 120.3 | 25.4 | 0.9662 | 0.9998 | 0.9662 | 220940 / 218704 / 218702 | 15 / 17 / 17 |
| 10 | PHerc1545 | 0 | 125.2 | 30.0 | 0.8393 | 0.9995 | 0.8393 | 268126 / 245045 / 245035 | 38 / 33 / 34 |
| 11 | PHerc0343P | 2 | 98.9 | 31.6 | 0.9822 | 0.9997 | 0.9823 | 193741 / 193956 / 193965 | 12 / 14 / 14 |

Dice zscore-published: min 0.9987, max 0.9999. Dice declared-published is 0.99 or higher on 1 of 12 blocks and below 0.95 on 6 of the 8 blocks with context mean above 120. The correlation of disagreement with block brightness (about 0.5 on 12 blocks) is exploratory.

Block locations (public bucket paths, level, coordinates): `recipes/m7_surface/BLOCKS.md`, `blocks.csv`.

## Not verified
1. That the hosted masks were made with per-patch z-score: inferred from agreement. A public note in another repository and villa issue #1364 (see Prior work) say earlier villa inference used instance z-score; the author read the issue as page text and the code directly, but there is no generation log for the hosted masks, and the metadata records no normalisation.
2. Quality of either arm: no labels were used. The result is not a ranking.
3. Coverage: 5 of 40 non-mirrored predictions, 5 of 36 scrolls; no block with context mean above 126 or below 94; 2 level-2 blocks, both near; the one mirrored prediction was not examined; no volume edges or sparse regions.
4. That the bucket inputs are unchanged since the runs: in the repeat, 458 input chunks were hashed and none changed between two reads inside the run, and the 12 blocks gave identical results on both runs; nothing is known about the rest of the bucket.
5. Repeatability: two repeats on the same machine and software gave identical numbers (the second on the published copies of the scripts); other machines are untested. Arm-mask hashes were saved in the repeats.
6. Upstream details: patch size and overlap of the original runs are not recorded (current defaults assumed); the compiled z-score in the upstream reader was not read (per-patch z-score arm follows the definition in its tests); upstream float precision is unknown.
7. Upstream issue and pull-request facts and effect sizes are cited as reported upstream and were not checked here; that the declared normalisation is what the model was trained with is not checked.
8. Environment: no wheel hashes and no container image.

## Repeat run and quick check
Files, commands, hashes and every number of the repeats are kept once, in `recipes/m7_surface/repeat_run/README.md` and `recipes/m7_surface/repeat_run/RESULTS.md`. Logs: see `recipes/m7_surface/repeat_run/record/`. Summary:
- Full repeat on the same 12 blocks, twice (the second time on the published copies of the scripts): REPRODUCED. Every Dice value and positive count equals the earlier run in all 12 blocks; every input chunk hash read twice was equal.
- Contrast block-level z-score arm (a block-level z-score over the whole context of about 288³ voxels): NOT SPECIFIC. Dice(zscore,published) exceeded Dice(blockzscore,published) by at least 0.002 on 7 of 12 blocks, and the rule fixed before the run needed 10. The test did not separate per-patch from block-level z-score at that margin.
- Quick check on three blocks (8, 2, 7; the declared-normalisation and per-patch z-score arms): CHECK PASSED on the recorded run files and again on the published copies.
- Breadth run on 22 further scans (2026-11-30 09:51:34 to 11:24:41 IST; rules written before the probe; files in `recipes/m7_surface/repeat_run/breadth/`): stage CONSISTENT. One just-bright block per scan (20 level-0, 2 level-2; context mean 121.0 to 131.9): 21 blocks agree with the per-patch z-score arm (Dice(zscore,published) 0.9984 to 0.9996 over all 22) and, on those 21, do not agree with the declared-normalisation arm (Dice(declared,published) 0.5342 to 0.9179); 1 block (PHerc1218) cannot tell the arms apart (Dice(declared,zscore) 0.9563). 13 of the 35 scans had no bright block and were not run (unexamined, not matched).
- Agreement only: "agrees with", not "was made with". Nothing is shown about dark or near regions, other blocks of these scans, or accuracy; the block-level contrast block-level z-score arm was NOT SPECIFIC in the main run and was not tested on these 22. The author found no published per-scan table of which normalisation reproduces the hosted masks (GitHub only; READMEs of five repositories and issue and pull request searches for normalisation terms; one README could not be re-read; the author may have missed other places; as of 2026-11-30; community repository A reports per-artifact reproduction without stating the normalisation, see above).
- What this does not show: accuracy of either normalisation (no labels were used), behaviour on other machines, other scans or other blocks, or how the hosted masks were made.
