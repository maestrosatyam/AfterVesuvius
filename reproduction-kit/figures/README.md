# Figures

Three images of one horizontal cross-section (z = 656, pyramid level 4, 16× downsampled, about 150 µm per pixel) of PHerc0125, made by `make_figures.py` (MIT) from the masked CT volume and the published m7 surface prediction, both from the open bucket. They show nothing else: no label, ink output, flattened render, mesh or segment.

Attribution: derived from Vesuvius Challenge open data (Scroll Prize, Inc.), licensed CC BY-NC 4.0 (site statement: https://scrollprize.org, read 2026-11-28). Use non-commercially and attribute the source. The prediction's catalog entry carries no license field of its own; it is treated as CC BY-NC 4.0 until the organizers say otherwise.

Reading cost: `make_figures.py` reads 36 chunk keys with plain `urllib` and no byte cap. The recorded run (`../runs/figures/run_log.json`, the run recorded in runs/figures/run_log.json) downloaded 22,368,487 stored bytes in 17 chunk responses (two chunks requested twice); 19 keys were absent and read as zero. To cap it, route the reads through `../netbudget/netbudget_v21.py` with those sizes.

Environment (pinned as in the recorded run): `requirements.txt`. Pillow 13.0.0 is MIT-CMU (package metadata read on 2026-11-29).
