# Results of the breadth check (22 blocks in 22 scans)

The thresholds were fixed before the run; text in `breadth_run_rules.md`, sha256 e53576bd74389b6f59d71d969bc2e7ed5582209ef596a3126b0da75f2f55fd6c. Arms: declared normalisation (the normalisation declared in the model's plans.json); per-patch z-score; published mask. Scored cell about 95^3 voxels inside a context of about 288^3. No labels were used; Dice measures agreement between masks, not accuracy. Each row is a statement about one block, not about the scan.

## Outcome against the rules written before the run

- Stage outcome: **CONSISTENT**. 22 blocks chosen, 22 scored and counted, none dropped or not reached. 21 blocks agreed with per-patch z-score (Dice(zscore,published) at least 0.99 where the declared-normalisation and per-patch z-score arms differ by Dice(declared,zscore) below 0.95); 1 block was INDISTINGUISHABLE (the two arms agree with each other, Dice(declared,zscore) 0.9563, so that block cannot tell them apart); 0 agreed with declared normalisation and 0 were OTHER. Runner check: every block has Dice at least 0.99 against the published mask for some arm (fraction 1.0; the rule needed 0.8).
- Scans without a block: 13 of the 35 scan volumes had no bright candidate in the probe and were not run (listed below). They are unexamined, not matched.
- Input stability: no abort. 71 CT chunks and 80 published chunks were read a second time inside the run; every hash was equal. 782 chunk hashes are recorded.
- Descriptive, not part of the rules: Dice(zscore,published) ranged 0.9984 to 0.9996 over the 22 blocks; Dice(declared,published) ranged 0.5342 to 0.9563; context mean 121.0 to 131.9 (19 of 22 below 126).
- Of the 12 blocks of the initial kit (rows A0 to A11, classified here with the same rule): 6 agrees with per-patch z-score, 6 INDISTINGUISHABLE, 0 agrees with declared normalisation, 0 OTHER. Those 12 blocks were not chosen by this stage's rule.

## Per-block table (12 blocks of the initial kit, then the 22 blocks of this run)

| # | scan | level | context mean | Dice declared-published | Dice zscore-published | Dice declared-zscore | class | run |
|---|---|---|---|---|---|---|---|---|
| A0 | PHerc0125 | 0 | 121.9 | 0.9444 | 0.9996 | 0.9444 | agrees with per-patch z-score | initial kit (repeated: identical) |
| A1 | PHerc0009B | 2 | 95.7 | 0.9768 | 0.9997 | 0.9767 | INDISTINGUISHABLE | initial kit (repeated: identical) |
| A2 | PHerc0175A | 0 | 121.0 | 0.7416 | 0.9996 | 0.7415 | agrees with per-patch z-score | initial kit (repeated: identical) |
| A3 | PHerc1545 | 0 | 125.1 | 0.9536 | 0.9995 | 0.9536 | INDISTINGUISHABLE | initial kit (repeated: identical) |
| A4 | PHerc0125 | 0 | 121.8 | 0.9143 | 0.9995 | 0.9142 | agrees with per-patch z-score | initial kit (repeated: identical) |
| A5 | PHerc0125 | 0 | 99.0 | 0.9671 | 0.9995 | 0.9671 | INDISTINGUISHABLE | initial kit (repeated: identical) |
| A6 | PHerc0175A | 0 | 120.4 | 0.9397 | 0.9997 | 0.9398 | agrees with per-patch z-score | initial kit (repeated: identical) |
| A7 | PHerc0175A | 0 | 94.6 | 0.9923 | 0.9999 | 0.9922 | INDISTINGUISHABLE | initial kit (repeated: identical) |
| A8 | PHerc1545 | 0 | 125.7 | 0.4722 | 0.9987 | 0.4720 | agrees with per-patch z-score | initial kit (repeated: identical) |
| A9 | PHerc0175A | 0 | 120.3 | 0.9662 | 0.9998 | 0.9662 | INDISTINGUISHABLE | initial kit (repeated: identical) |
| A10 | PHerc1545 | 0 | 125.2 | 0.8393 | 0.9995 | 0.8393 | agrees with per-patch z-score | initial kit (repeated: identical) |
| A11 | PHerc0343P | 2 | 98.9 | 0.9822 | 0.9997 | 0.9823 | INDISTINGUISHABLE | initial kit (repeated: identical) |
| B0 | PHerc0175B 20250521125822 | 0 | 125.0 | 0.8207 | 0.9991 | 0.8206 | agrees with per-patch z-score | breadth run |
| B1 | PHerc0191 20250821151635 | 0 | 126.5 | 0.7828 | 0.9987 | 0.7828 | agrees with per-patch z-score | breadth run |
| B2 | PHerc0211 20250821151803 | 0 | 124.4 | 0.9179 | 0.9994 | 0.9179 | agrees with per-patch z-score | breadth run |
| B3 | PHerc0257 20250821151750 | 0 | 123.2 | 0.7465 | 0.9989 | 0.7465 | agrees with per-patch z-score | breadth run |
| B4 | PHerc0268 20251110183117 | 0 | 127.9 | 0.5842 | 0.9994 | 0.5841 | agrees with per-patch z-score | breadth run |
| B5 | PHerc0306B 20250521133212 | 0 | 122.7 | 0.8466 | 0.9990 | 0.8467 | agrees with per-patch z-score | breadth run |
| B6 | PHerc0343 20250521140437 | 0 | 123.8 | 0.8844 | 0.9993 | 0.8844 | agrees with per-patch z-score | breadth run |
| B7 | PHerc0358 20250821151737 | 0 | 124.0 | 0.8598 | 0.9993 | 0.8597 | agrees with per-patch z-score | breadth run |
| B8 | PHerc0483A 20250521140913 | 0 | 122.6 | 0.7079 | 0.9984 | 0.7081 | agrees with per-patch z-score | breadth run |
| B9 | PHerc0483B 20251124083638 | 0 | 123.1 | 0.5342 | 0.9986 | 0.5341 | agrees with per-patch z-score | breadth run |
| B10 | PHerc0490A 20250521151210 | 0 | 124.0 | 0.6747 | 0.9985 | 0.6749 | agrees with per-patch z-score | breadth run |
| B11 | PHerc0490B 20250521151215 | 0 | 124.7 | 0.5712 | 0.9988 | 0.5711 | agrees with per-patch z-score | breadth run |
| B12 | PHerc0800 20250521135224 | 0 | 121.8 | 0.7958 | 0.9993 | 0.7957 | agrees with per-patch z-score | breadth run |
| B13 | PHerc0813 20250821151723 | 0 | 123.0 | 0.8323 | 0.9993 | 0.8324 | agrees with per-patch z-score | breadth run |
| B14 | PHerc0814 20250804134230 | 0 | 123.1 | 0.8368 | 0.9991 | 0.8368 | agrees with per-patch z-score | breadth run |
| B15 | PHerc0841 20250821151531 | 0 | 121.0 | 0.7958 | 0.9985 | 0.7960 | agrees with per-patch z-score | breadth run |
| B16 | PHerc0846A 20250728152254 | 0 | 131.9 | 0.7793 | 0.9991 | 0.7793 | agrees with per-patch z-score | breadth run |
| B17 | PHerc0846B 20250804142305 | 0 | 123.0 | 0.6567 | 0.9988 | 0.6568 | agrees with per-patch z-score | breadth run |
| B18 | PHerc1203 20250820131727 | 0 | 123.2 | 0.8827 | 0.9994 | 0.8827 | agrees with per-patch z-score | breadth run |
| B19 | PHerc1203 20260319130212 | 2 | 121.7 | 0.7120 | 0.9988 | 0.7118 | agrees with per-patch z-score | breadth run |
| B20 | PHerc1218 20250521120456 | 0 | 123.8 | 0.9563 | 0.9996 | 0.9563 | INDISTINGUISHABLE (run) | breadth run |
| B21 | PHercMAN5 20260311104824 | 2 | 124.4 | 0.7120 | 0.9992 | 0.7122 | agrees with per-patch z-score | breadth run |

Level is the resolution level of the scan's CT. A-rows: 12 blocks in 5 scans, numbers as in the initial kit and identical in its repeat. B-rows: one block per scan, 22 scans; the full per-block record (positive voxels, 26-connected components, hashes) is in `record/breadth_run/observed.json`.

## Scans with no bright candidate (not run)

| scan | level | candidates bright / near / dark | outcome |
|---|---|---|---|
| PHerc0139 20250728140407 | 0 | 0 / 2665 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc0332 20251211183505 | 2 | 0 / 1929 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc0500P2 20250526151718 | 2 | 0 / 253 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc0500P2 20250820143440 | 0 | 0 / 41 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc0814 20260309142202 | 2 | 0 / 1607 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc0826 20250821151701 | 0 | 0 / 1867 / 3 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc0841 20260319124803 | 2 | 0 / 827 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc0846A 20260319102732 | 2 | 0 / 2311 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc1299 20260309130042 | 2 | 0 / 830 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc1447 20250521151220 | 0 | 0 / 1463 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHerc1451 20260319101107 | 2 | 0 / 3469 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHercMANB 20260323091048 | 2 | 0 / 1125 / 147 | INDISTINGUISHABLE (no bright candidate; not run) |
| PHercMANBp 20251216152116 | 2 | 0 / 0 / 0 | INDISTINGUISHABLE (no bright candidate; not run) |

A bright candidate is a block whose context lies inside a probed coarse chunk, with under 1 % zero voxels and a coarse mean above 120. Nine of these 13 scans are level-2 scans.

## Run facts

| Item | Probe stage | Run stage |
|---|---|---|
| Wall time | 218 s | 5585.6 s (inference 5467 s, peak memory 7428 MB) |
| Byte cap (set before the stage) | 1,000,000,000 (fixed in the rules) | 1,885,000,000 = 1.1 x the 1,713,636,328 derived from the probe's object sizes, rounded up to the next million |
| Bytes read (byte ledger) | 803,664,662 in 1,341 requests: coarse CT 803,222,476; metadata 442,186; size queries (HEAD) 0 bytes in 781 requests | 1,711,708,582 in 999 requests: CT 1,472,200,704; CT re-reads 148,897,792; published 45,168,916; published re-reads 45,168,916; metadata 272,254 |
| Ledger events | status 200 x 523, status 404 x 37 (coarse chunks absent from the array); no refusal, retry, short read or failure | status 200 x 999; no refusal, retry, short read or failure |
| Independent interface counter | cap 1,150,000,000; delta 818,323,818; ratio to ledger growth 1.0182; not stopped | cap 2,123,500,000; delta 1,728,595,827; ratio to ledger growth 1.0099; not stopped |
| Object sizes for the run cap | 781 objects by HEAD (all 80 published chunks and 701 of 702 CT chunks), 1 by fallback (a CT chunk: uncompressed, exactly 2,097,152 bytes, so the derived total is unaffected) | derived total 1,713,636,328; actual 1,711,708,582 (0.11 % lower) |
| Machine | Intel(R) Xeon(R) Processor @ 2.30GHz, 4 cores, no GPU; Python 3.13.18, torch 2.15.0+cpu, numpy 2.5.5, scipy 1.18.1 | same |
| Cost | $0 | $0 |

The interface counter reads the network interface of the machine that ran the stage; traffic from anything else on that interface would raise its ratio to the ledger, which stayed between 1.00 and 1.02 in both stages.

## Hashes of the records
| File | sha256 (leading 16 characters) |
|---|---|
| `record/breadth_probe/blocks_breadth_run.json` | 9eb757f9c7852d05 |
| `record/breadth_probe/run_budget.json` | 57ae28a723578e8f |
| `record/breadth_probe/observed.json` | a4cd4b0557b1f6a0 |
| `record/breadth_probe/launch_report.json` | f24fd5d6785092c1 |
| `record/breadth_probe/net_ledger_breadth_probe.json` | 7fd0ec80ded8c935 |
| `record/breadth_probe/rx_backstop_report.json` | f4b0ec8f169ac8e5 |
| `record/breadth_run/observed.json` | 47d71eee8b5aa32c |
| `record/breadth_run/launch_report.json` | b50f169ffb8f7552 |
| `record/breadth_run/net_ledger_breadth_run.json` | 8826d8853e68e307 |
| `record/breadth_run/rx_backstop_report.json` | fe38420f4c88bfdb |
| `record/breadth_run/expected_candidate.json` | b3d987b02a50c541 |
