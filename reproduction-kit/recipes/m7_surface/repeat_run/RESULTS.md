# Results of the full repeat (12 blocks)

Run window 2026-11-29 23:18:33 to 2026-11-30 00:35:07 IST. Arms: declared normalisation (the normalisation declared in the model's plans.json); per-patch z-score; block-level z-score (one alternative: mean and standard deviation of the whole ~288^3 context); published mask. Scored cell about 95^3 voxels. No labels were used; Dice measures agreement between masks, not accuracy.

## Outcomes against the rules written before the run

- Reproduction of the initial run's numbers: **REPRODUCED**. All 12 blocks scored; Dice(declared,published), Dice(zscore,published), Dice(declared,zscore) and the positive counts of the declared-normalisation and per-patch z-score arms and the published mask are identical to the initial run's in every block (largest Dice difference 0, largest count difference 0 voxels; the rule allowed 0.001 and 0.1 %). Same machine, same pinned software, same inputs.
- Contrast with the block-level z-score: **NOT SPECIFIC**. Dice(zscore,published) - Dice(blockzscore,published) was at least 0.002 on 7 of 12 blocks; the rule needed 10. This test did not separate per-patch from block-level z-score at that margin.
- Input stability: no abort. 57 CT chunks and 40 published chunks were read a second time inside the run; every hash was equal.
- Descriptive, not part of the rules: Dice(zscore,published) was above Dice(blockzscore,published) in all 12 blocks (margins +0.0004 to +0.0144). Dice(blockzscore,published) ranged 0.9844 to 0.9994 and Dice(zscore,blockzscore) 0.9846 to 0.9995.

The thresholds were fixed before the run.

## Per-block table

| # | scan | context mean | Dice declared-published | Dice zscore-published | Dice blockzscore-published | Dice(zscore,published) - Dice(blockzscore,published) | Dice declared-zscore | Dice zscore-blockzscore | positive voxels declared / z-score / block z-score / iii | 26-connected components declared / z-score / block z-score / iii |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | PHerc0125 | 121.9 | 0.9444 | 0.9996 | 0.9975 | +0.00206 | 0.9444 | 0.9975 | 289119 / 290112 / 290255 / 290137 | 13 / 13 / 13 / 13 |
| 1 | PHerc0009B | 95.7 | 0.9768 | 0.9997 | 0.9987 | +0.00102 | 0.9767 | 0.9988 | 241434 / 240115 / 240184 / 240153 | 15 / 12 / 14 / 12 |
| 2 | PHerc0175A | 121.0 | 0.7416 | 0.9996 | 0.9915 | +0.00803 | 0.7415 | 0.9915 | 205357 / 189428 / 187834 / 189439 | 24 / 17 / 14 / 17 |
| 3 | PHerc1545 | 125.1 | 0.9536 | 0.9995 | 0.9985 | +0.00101 | 0.9536 | 0.9985 | 180022 / 182941 / 182732 / 182913 | 21 / 22 / 22 / 22 |
| 4 | PHerc0125 | 121.8 | 0.9143 | 0.9995 | 0.9972 | +0.00231 | 0.9142 | 0.9973 | 213406 / 216508 / 216407 / 216495 | 20 / 31 / 29 / 31 |
| 5 | PHerc0125 | 99.0 | 0.9671 | 0.9995 | 0.9941 | +0.00541 | 0.9671 | 0.9942 | 147668 / 148520 / 148914 / 148510 | 33 / 34 / 31 / 34 |
| 6 | PHerc0175A | 120.4 | 0.9397 | 0.9997 | 0.9960 | +0.00365 | 0.9398 | 0.9961 | 210988 / 220079 / 220292 / 220089 | 18 / 13 / 13 / 14 |
| 7 | PHerc0175A | 94.6 | 0.9923 | 0.9999 | 0.9982 | +0.00163 | 0.9922 | 0.9982 | 197063 / 199388 / 199629 / 199387 | 10 / 11 / 10 / 11 |
| 8 | PHerc1545 | 125.7 | 0.4722 | 0.9987 | 0.9844 | +0.01438 | 0.4720 | 0.9846 | 243080 / 281031 / 282184 / 281085 | 59 / 49 / 46 / 48 |
| 9 | PHerc0175A | 120.3 | 0.9662 | 0.9998 | 0.9994 | +0.00039 | 0.9662 | 0.9995 | 220940 / 218704 / 218679 / 218702 | 15 / 17 / 15 / 17 |
| 10 | PHerc1545 | 125.2 | 0.8393 | 0.9995 | 0.9988 | +0.00069 | 0.8393 | 0.9989 | 268126 / 245045 / 244994 / 245035 | 38 / 33 / 35 / 34 |
| 11 | PHerc0343P | 98.9 | 0.9822 | 0.9997 | 0.9943 | +0.00540 | 0.9823 | 0.9944 | 193741 / 193956 / 193462 / 193965 | 12 / 14 / 11 / 14 |

## Run facts

| Item | Value |
|---|---|
| Wall time / inference time / peak memory | 4593.9 s / 4526 s / 7680 MB |
| Machine | Intel(R) Xeon(R) Processor @ 2.30GHz, 4 cores, no GPU; Python 3.13.18, torch 2.15.0+cpu, numpy 2.5.5, scipy 1.18.1 |
| Bytes read from the bucket (byte ledger, cap 1,500,000,000) | 1,028,092,414 in 570 requests: CT 876,609,536; CT re-reads 119,537,664; published masks 15,941,301; published re-reads 15,941,301; metadata 62,612 |
| Ledger events | status 200 x 570; no refusal, retry, short read or failure |
| Independent interface counter (cap 1,700,000,000) | delta 1,038,350,784 bytes; ratio to ledger growth 1.01; run not stopped |
| Input hashes recorded | 458 chunk hashes (CT and published), plus a hash of every arm mask and published cell in `record/full/expected_candidate.json` |
| Cost | $0 |

# Quick mode: blocks 8, 2, 7 with the declared-normalisation and per-patch z-score arms (run 2026-11-30 00:37:12 to 00:49:52 IST)

- Check against the recorded expected output: **CHECK PASSED**. 126 input chunks compared, 0 hash mismatches; 0 published-cell mismatches; 0 Dice deviations beyond 0.001; arm-mask hashes enforced (same software and CPU model as the expected file) and all equal.
- Reproduction of the initial run's numbers: **REPRODUCED** (no deviation).

| # | scan | Dice declared-published | Dice zscore-published | Dice declared-zscore | positive voxels declared / z-score / published |
|---|---|---|---|---|---|
| 8 | PHerc1545 | 0.4722 | 0.9987 | 0.4720 | 243080 / 281031 / 281085 |
| 2 | PHerc0175A | 0.7416 | 0.9996 | 0.7415 | 205357 / 189428 / 189439 |
| 7 | PHerc0175A | 0.9923 | 0.9999 | 0.9922 | 197063 / 199388 / 199387 |

Wall time 760.6 s (inference 738 s), peak memory 7539 MB. Bytes read from the bucket (ledger cap 400,000,000): 274,655,148 in 150 requests (CT 247,463,936; CT re-reads 20,971,520; published masks 3,097,565; published re-reads 3,097,565; metadata 24,562). Ledger events: status 200 x 150; no refusal, retry, short read or failure. Interface counter: delta 277,389,055 bytes, ratio to ledger growth 1.01; not stopped. Cost $0.

# Quick mode on the published copies in `repro/` (run 2026-11-30 01:00:47 to 01:12:52 IST)

Same command and cap as the initial quick run (blocks 8, 2, 7; the declared-normalisation and per-patch z-score arms; cap 400,000,000), run with the published copies of the scripts and ledger files (hashes in `record/quick_shipped/launch_report.json`).

- Check against the recorded expected output: **CHECK PASSED** (126 input chunks compared, 0 mismatches; 0 published-cell mismatches; 0 Dice deviations; arm-mask hashes enforced and equal). Reproduction: **REPRODUCED**.
- Compared with the initial quick run: Dice values, positive counts, arm-mask hashes, published-cell hashes and all 126 input-chunk hashes are identical.
- Wall time 724.3 s (inference 704 s), peak memory 7451 MB. Ledger 274,655,148 bytes in 150 requests (identical to the initial quick run: CT 247,463,936; CT re-reads 20,971,520; published 3,097,565; published re-reads 3,097,565; metadata 24,562); events status 200 x 150, no refusal, retry, short read or failure. Interface counter delta 277,337,665 bytes, ratio to ledger growth 1.0098; not stopped. Cost $0.
- The module recorded in the run is `netbudget_v21` version 2.1 with the file hash as used in the run e4494d878040e3aa… (the initial runs used 0af9314a4e9de062…, which differs only in docstring lines). The hash given here is the hash of the file as it was used in the run; the file of the same name in this repository was renamed and has the hash listed in `runs/FILE_PROVENANCE.md`, and the numbers above do not depend on the difference.

# Full 12-block run on the published copies in `repro/` (run 2026-11-30 01:14:40 to 02:31:05 IST)

Same command as the initial full run (the declared-normalisation, per-patch z-score and block-level z-score arms; cap 1,500,000,000), run with the published copies of the scripts and ledger files (hashes in `record/full_shipped/launch_report.json`).

- Outcomes: reproduction **REPRODUCED** (no deviation from the initial run's numbers); contrast **NOT SPECIFIC** (7 of 12 blocks with a margin of at least 0.002; the rule needs 10); no abort.
- Compared with the full run made with the pre-edit files: all 12 rows identical (Dice values, positive counts, component counts, context statistics, arm-mask hashes, published-cell hashes), all 458 input-chunk hashes identical, the margins identical, and the regenerated `expected_candidate.json` has the same sha256 (`fcc4ee0675fe9045…`).
- Wall time 4585.1 s (inference 4519 s), peak memory 7633 MB. Ledger 1,028,092,414 bytes in 570 requests, identical to the initial full run (CT 876,609,536; CT re-reads 119,537,664; published 15,941,301; published re-reads 15,941,301; metadata 62,612); events status 200 x 570, no refusal, retry, short read or failure. Interface counter delta 1,038,224,174 bytes, ratio to ledger growth 1.0099; not stopped. Cost $0.
- The module recorded in this run is `netbudget_v21` version 2.1 with the file hash as used in the run e4494d878040e3aa… and the script hash is 5ef4af64dc067767…; the initial full run recorded 0af9314a4e9de062… and ac6844cdc68d4710… (docstring and comment edits only). The hash given here is the hash of the file as it was used in the run; the file of the same name in this repository was renamed and has the hash listed in `runs/FILE_PROVENANCE.md`, and the numbers above do not depend on the difference.
