# Breadth check: do the published m7 masks agree with per-patch z-score on more scans? (addendum, 2026-11-30)

What this adds: the initial kit compared the published `surface-m7` masks with the model `surface_m7_nnunet` under two normalisations on 12 blocks of 5 scans. This addendum repeats the comparison on one block in each of 22 further scans (of the 35 scan volumes without a mirrored prediction that the initial kit did not use; the catalogue lists 40 non-mirrored prediction entries across 35 scrolls, 5 volumes were used in the initial kit and 35 remain, and several scrolls have two entries, for example PHerc1203), chosen by a rule written before any data of these scans was read. Results are in `breadth/RESULTS.md`.

Short statement of what was measured: on 22 blocks, one per scan (20 level-0 and 2 level-2 scans), the published masks agree with the model run with per-patch z-score and no mirroring (Dice 0.9984 to 0.9996) and, on the 21 blocks where the two normalisations give different masks, do not agree with the model run with the normalisation declared in `plans.json` (Dice 0.5342 to 0.9179 against the published masks on those blocks; the one remaining block cannot tell the two apart). Stage outcome under the rules fixed before the run: CONSISTENT. 13 of the 35 scan volumes had no bright block and were not examined. No labels were used. These numbers measure agreement between masks, not accuracy and not which normalisation is better.

## Contents
| Path | What |
|---|---|
| `breadth/RESULTS.md` | outcomes, table of the 12 initial-kit blocks and the 22 new blocks, the 13 scans not run, run facts, record hashes |
| `breadth_run_rules.md` | the rules, fixed before the probe |
| `repro/` additions | `launch_breadth_run.py`, `reproduce_breadth_run.py`, `dry_test_breadth_run.py`, `BREADTH_RUN_MANIFEST.json`, `inputs/breadth_scans.json` (the 35 scan volumes), `dry_breadth_run_console.log`, `dry_result_breadth_run.json`. The ledger files are the ones already in `repro/ledger/` (same hashes) |
| `record/breadth_probe/` | probe stage: `blocks_breadth_run.json` (chosen blocks, candidate counts per scan, coarse chunk hashes), `run_budget.json`, `observed.json`, launch report, ledger file, backstop report |
| `record/breadth_run/` | run stage: `observed.json` (per-block rows), launch report, ledger file, backstop report, `expected_candidate.json` (all chunk and mask hashes) |

## How it ran, and how to repeat it
Two stages, each its own launch with its own byte cap, hash-pinned by `BREADTH_RUN_MANIFEST.json` (regenerated for this repository after the label renames, and the dry tests were run on the result). The offline dry tests of the repeat run (74 checks) and of the breadth run (106 checks) were run on the files of this repository on 2026-11-30 (Python 3.13.18, CPU only), against a local stand-in server and a stub network, with no use of the public bucket and no model; all checks passed (console output and result files in `recipes/m7_surface/repeat_run/repro/`); they test the scripts, the byte ledger wiring and the decision rules, not the real data, the checkpoint or other machines.
1. Probe stage (no model, about 4 minutes, 0.8 GB): reads metadata and coarse CT of the 35 scan volumes, picks one block per scan by the fixed rule (the bright candidate whose coarse mean is the lower median of the scan's bright candidates, ties by lowest origin), asks the bucket for the size of every object the run will read (HEAD requests, no body), and writes `blocks_breadth_run.json` and `run_budget.json`.

       python launch_breadth_run.py --stage probe --out <new empty directory> --cap 1000000000

2. Run stage (about 1.6 hours on 4 CPU cores, 1.7 GB read, 7.4 GB memory): the cap must equal the derived run cap in `run_budget.json` (the script refuses any other number), and the blocks and budget files are pinned by sha256 on the command line.

       python launch_breadth_run.py --stage run --out <new empty directory> --cap <run_cap_bytes> -- \
           --ckpt <checkpoint_best.pth> --plans <plans.json> --blocks <probe dir>/blocks_breadth_run.json --blocks-sha256 <hash> \
           --budget <probe dir>/run_budget.json --budget-sha256 <hash>

   Checkpoint and `plans.json` as in the initial kit (model `scrollprize/surface_m7_nnunet`, revision `cd83ccf7e1d58b70bd9074a9a7e158cd2c894f20`; hashes 17465b77591b794638e671f1a9f79c4cf1e79821f302e6fc235e3725e5da7d7e and 5358b6973982815b727384d8ed3d6ef86db047c07ff00d85f8ae390f07c49fbc; the checkpoint is not included, its redistribution is unclear). The software is pinned in `repro/requirements-pinned.txt` (Python 3.13.18, CPU only). The scripts refuse to run if the environment differs from the pins, if a listed file differs from the manifest, if the test hosts variable is set, or if the output directory was used before. This stage has no automatic comparison with an expected file: compare your `observed.json` rows and chunk hashes with `record/breadth_run/expected_candidate.json` by hand.

## What the classes mean, and do not mean
Per block: INDISTINGUISHABLE if Dice(declared,zscore) is at least 0.95 (the two arms give nearly the same mask there); otherwise agrees with per-patch z-score if Dice(zscore,published) is at least 0.99, else agrees with declared normalisation if Dice(declared,published) is at least 0.99, else OTHER. CONSISTENT means every block where the arms differ agreed with per-patch z-score. It does not mean the hosted masks were made with per-patch z-score (that is inferred from agreement only), that the masks are accurate, or that other blocks of the same scans, dark or near regions, or other scans behave the same. The arms differ most on bright blocks, which is why the blocks were chosen from the bright ones; every block here is just above the bright cut (context mean 121.0 to 131.9). The block-level z-score contrast of the initial kit did not separate per-patch from block-level normalisation (NOT SPECIFIC), so "agrees with per-patch z-score" here means "agrees with it at least as well as with the declared normalisation", and a block-level normalisation was not tested on these 22 blocks.

## Related public reports (as reported, not checked here)
Other public discussion concerns which normalisation gives better output. Villa issue #1364 (titled "predict normalizes nnU-Net checkpoints with instance z-score regardless of the scheme in their plans.json"; closed 2026-08-15) reports that `vesuvius.predict` normalised input with per-volume z-score although `plans.json` declares another scheme, and gives recall and precision against labels rising after the change (its body: median recall 0.757 to 0.934, precision 0.442 to 0.739, 16 volumes); PR #1386 ("vesuvius: honor nnU-Net plan normalization in predict"; merged 2026-08-15), which fixes it, cites a 60-volume reproduction (median recall 0.7740 to 0.9109, precision 0.4459 to 0.6680). Read as page text (search-API bodies) on 2026-11-30; the recall and precision figures are author-reported, not verified here, and not about the hosted masks. The community repository community repository B (MIT, created 2026-09-30; its eval/report/comparison.md, read as page text on 2026-11-30) reports that its rerun used the plan's normalisation, as the author's declared-normalisation arm does, with test-time augmentation added (share of its tracer's seeds reproduced, rerun vs hosted mask: 47.9 % [42.3, 53.7] vs 43.0 % [38.3, 48.0], 95 % bootstrap intervals over seeds as its author states; the author calls it consistency, not correctness); the hosted masks agree with the author's per-patch z-score arm. These reports are about quality; this check is about which normalisation the hosted masks agree with. They answer different questions and are stated side by side, not combined. The author does not know why the hosted masks agree with per-patch z-score: no generation log is available to the author.

## Novelty statement (2026-11-30, GitHub only)
The author found no published per-scan table of which normalisation reproduces the hosted masks (GitHub only; READMEs of five repositories and issue and pull request searches for normalisation terms; one README could not be re-read; the author may have missed other places; as of 2026-11-30; community repository A reports per-artifact reproduction without stating the normalisation, see docs/01).

## Not verified
1. That the hosted masks were made with per-patch z-score: inferred from agreement; the metadata records no normalisation.
2. Accuracy of any version: no labels were used.
3. Coverage: 22 blocks in 22 of 35 scan volumes (20 level-0, 2 level-2); one block per scan; 13 scans had no bright candidate and are unexamined (9 of them level-2, so level-2 scans are barely covered); every block just above the bright cut; the mirrored prediction (PHercParis4) not examined; nothing about dark or near regions or volume edges.
4. That the bucket inputs are unchanged since the run: 782 input chunks were hashed and re-read inside the run (71 CT and 80 published chunks read twice, all equal), but nothing is known about other chunks or later changes.
5. Repeatability: one run on one machine, not repeated; the initial kit's numbers were repeated with identical results.
6. One CT object size for the run cap came from the stated fallback, not from the bucket's answer; it is an exact value because the array is uncompressed.
7. Block means used by the rule are float32 means of the coarse voxels; candidates whose means differ below float32 precision would be ordered by that arithmetic.
8. The offline dry test used a stub network and a loopback server.
9. Items 6 and 7 of the initial kit (upstream details, reported facts) stand unchanged.

## Licences
As in the initial kit: CT volumes and published masks CC BY-NC 4.0; checkpoint tagged Apache-2.0 with the card's note that the original authors' terms govern, redistribution unclear, no weights included; torch, numpy, scipy, requests (Apache-2.0), urllib3 (MIT), numcodecs (MIT), dynamic-network-architectures (Apache-2.0); the ledger files carry their own licence terms.

Hashes quoted in this part are those of the files as used in the recorded runs; the files as published differ in renamed labels and wording (see `runs/FILE_PROVENANCE.md`).
