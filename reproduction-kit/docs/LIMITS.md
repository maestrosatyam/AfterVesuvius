# Limits and negative results

Parts are numbered as in the README: 1 tracing pitfalls, 2 budgeted reader, 3 walkthrough, 4 surface-mask recipe.

- Part 4, surface-mask recipe: 12 blocks from 5 of the 40 non-TTA published predictions (TTA is test-time augmentation); nothing is claimed for the other 35 or for PHercParis4.
- Part 4: no labels were used; agreement is not accuracy.
- Part 1, tracing pitfalls: one pilot region of PHerc0125, one seed, one machine.
- Part 2, budgeted reader: loopback tests and one real run; the clean-environment run was done in the same container as the build.
- Part 3, walkthrough: see its page.

## Tracer attempts that could not be evaluated
Three attempts, on one pilot region of PHerc0125 and one segment of PHerc0841; records not included in this kit.
- Attempt 1: the tools built from the public villa source (commit ee9198c) and every stage exited with success. In the author's check, the grown patch did not follow the predicted sheet: its on-sheet share (0.1858) equals the base rate of its bounding box (0.186; see `runs/tracer_demos/`). Without a normal-grid input the tool has no data terms and still exits 0. In the author's check, complete grids generated locally did not fix it, the patch drifted into zero scan, and the seed itself sat where the scan is zero; it did not meet the pass criterion fixed before the run.
- Attempt 2: on one block of a published segment of PHerc0841, in the author's check the prediction agreed with the segment too weakly to serve as a reference (agreement with a dense prediction does not separate a real sheet from chance at tolerances near the sheet thickness), so it was stopped at the reference check, before any growth.
- Attempt 3: in the author's check, a search over 12 candidate blocks of the same segment found none where agreement was high enough above chance; the candidates cluster in one part of the segment, so nothing follows for other scrolls or regions.

These are results about the reference pair, not a judgement on the tools or the prediction, and they make no claim about reading text.

Nothing here concerns reading text.
