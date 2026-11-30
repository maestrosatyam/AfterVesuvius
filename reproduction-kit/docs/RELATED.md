# Related work

Public repositories the author read that touch parts of this ground, listed without judgement of quality or priority. GitHub only; Discord and forums were not read; the list is not exhaustive; read on 2026-11-30. Dates are the repository creation dates in UTC where the author recorded them. Columns a to d mark what each README says it covers, from the READMEs only: (a) reproduction of hosted surface masks, (b) tracing pitfalls, (c) reports or counts bytes (none the author found caps bytes received), (d) a walkthrough. "partial" means part of it; "-" means not stated; "not read in full" means the author did not read the whole README.

| Repository | Created | Licence | a | b | c | d | Note |
|---|---|---|---|---|---|---|---|
| community repository A | 2026-07-26 | MIT | partial | - | - | - | regenerates published surface predictions for 41 artifacts across 36 scrolls, one 256³ region each; states no normalisation |
| community repository B | 2026-09-30 | MIT | partial | - | - | - | runs surface models, m7 among them, over whole scrolls with test-time augmentation; notes villa#1386 |
| community repository C | 2026-11-17 | MIT | - | partial | partial | partial | headless CPU-only render and ink pipeline, growth in progress; reports streamed bytes, no cap |
| community repository D | 2026-11-22 | MIT | - | - | partial | - | ink inference; reports about 232 MB of named objects, no cap |
| community repository E | 2026-11-18 | MIT | - | partial | - | - | a sheet-switch measure; notes non-determinism with several threads (the topic of P5) |
| community repository F | 2026-11-22 | none stated | - | - | partial | - | self-declared November submission; counts chunk fetches |
| community repository G | 2026-11-13 | MIT | - | partial | - | partial | REPRODUCE.md; GUI export fix procedure |
| community repository H | 2026-11-07 | none stated | - | partial | - | - | parallel growth on m7; a minimum-area setting is mentioned |
| community repository I | 2026-11-13 | none in the sidebar | not read in full | not read in full | not read in full | not read in full | README states an intended November progress submission |
| community repository J | 2026-11-26 | MIT | not read in full | not read in full | not read in full | not read in full | patch atlas and grow wrapper; README not retrievable at main on 2026-11-30 |

The villa repository itself is the upstream of all of the above; its reader library counts remote fetches and bytes (see `docs/03-safe-bucket-reading.md`).

Upstream items that touch the ground of the two tools in `tools/` (read as page summaries on 2026-11-30; not verified): villa #2478, PR #2581, #2436, #2298, #2663, PR #2709, #1389. The author found no tool that adds up stored object sizes from headers before a run, or that checks a normal-grid directory for completeness against a box, in what the author could read (GitHub only, as of 2026-11-30; some repositories were read through their descriptions only).
