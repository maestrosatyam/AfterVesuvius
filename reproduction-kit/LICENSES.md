# Licenses

Code in this repository: MIT, see `LICENSE`. Figures and any table derived from the bucket data: CC BY-NC 4.0 (attribution to the data's organizers). Records and logs of the author's own runs: also CC BY-NC 4.0. Third-party parts keep their own licences (table below). Nothing here redistributes scroll data, labels or weights; they are pointers only. Each licence is taken from the component's own metadata or card.

| Component | License | Source | How used |
|---|---|---|---|
| villa (repository root), ee9198c85fc05b42505f98edf6a9703457fcb5d7 | MIT (root LICENSE, "Copyright (c) 2024 Vesuvius Challenge", standard MIT text) | villa repository of the ScrollPrize organisation on GitHub | recipe, pitfalls, walkthrough; not redistributed |
| `surface_m7_nnunet` checkpoint, cd83ccf7e1d58b70bd9074a9a7e158cd2c894f20 | Apache-2.0 per the model card; the card says the original authors' terms govern if different; weights are not redistributed here (model card text quoted below) | `https://huggingface.co/scrollprize/surface_m7_nnunet` | surface-mask recipe; pointer only, not redistributed |
| Hosted surface-m7 predictions, <scan>/representations/predictions/surfaces/<volume>-surface-20260413222639-surface-m7-L<level>-th0.2.zarr | CC BY-NC 4.0 (bucket license file); the prediction has no license field of its own and is treated as the scan's | open bucket | surface-mask recipe; pointer only, not redistributed |
| Scroll CT volumes (open bucket), listed per block in recipes/m7_surface/BLOCKS.md (open bucket vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com) | CC BY-NC 4.0 (Vesuvius Challenge) | scrollprize.org/data | all parts; pointer only, not redistributed |
| dynamic-network-architectures, 0.4.4 (installed with --no-deps) | Apache-2.0 | PyPI | surface-mask recipe; not redistributed |
| torch (CPU build), 2.15.0 | BSD-3-Clause | pytorch.org | surface-mask recipe; not redistributed |
| netbudget modules (copies under `recipes/m7_surface/repeat_run/repro/ledger/`), same file hashes as `netbudget/ | MIT | this repository | surface-mask recipe (repeat run); included in this repository |
| numcodecs, 0.17.1 | MIT (its license files include c-blosc and other components; no Zstandard license file is listed in the wheel, and nothing is claimed about it here) | PyPI | recipe, reader, walkthrough; not redistributed |
| requests, 2.34.2 | Apache-2.0 | PyPI | reader; not redistributed |
| urllib3, 2.8.0 | MIT | PyPI | reader; not redistributed |
| numpy, 2.5.5 (recipe, figure script), 2.5.3 (reader) | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 (installed package metadata for 2.5.5 and wheel metadata for 2.5.3) | PyPI | recipe, reader, walkthrough; not redistributed |
| tifffile, 2026.11.26 (pitfalls demo script) | BSD-3-Clause (installed package metadata; its wheel ships a LICENSE file) | PyPI | pitfalls; not redistributed |
| scipy (recipes), 1.18.1 | BSD-3-Clause | PyPI | surface-mask recipe; not redistributed |
| zarr (reader tests), 3.4.2 | MIT | PyPI | reader; not redistributed |
| certifi, 2026.10.18 | MPL-2.0 (file-level copyleft; installed, not modified or copied into this kit) | PyPI | reader; not redistributed |
| charset-normalizer, 3.5.1 | MIT | PyPI | reader; not redistributed |
| idna, 3.20 | BSD-3-Clause | PyPI | reader; not redistributed |
| donfig, 0.8.1.post1 | MIT | PyPI | reader tests (via zarr); not redistributed |
| google-crc32c, 1.9.0 | Apache-2.0 | PyPI | reader tests (via zarr); not redistributed |
| msgspec, 0.22.0 | BSD-3-Clause | PyPI | reader tests (via zarr); not redistributed |
| packaging, 26.3 | Apache-2.0 OR BSD-2-Clause | PyPI | reader tests (via zarr); not redistributed |
| PyYAML, 6.0.3 | MIT | PyPI | reader tests (via donfig); not redistributed |
| typing_extensions, 4.16.0 | PSF-2.0 | PyPI | reader; not redistributed |
| volume-cartographer, ee9198c85fc05b42505f98edf6a9703457fcb5d7 | GPL-3.0 (its LICENSE file at villa commit ee9198c…; per-file headers not checked) | villa repository of the ScrollPrize organisation on GitHub | pitfalls, walkthrough; built and run only; no source or binary copied; not redistributed |
| Pillow, 13.0.0 (figure script only) | MIT-CMU (package metadata: license file LICENSE; no License classifier) | PyPI | walkthrough; not redistributed |
| Published normal grids for the PHerc0125 m7 surface prediction (`...-surface-m7-L0-th0.2.normal-grids`) | The catalogue entry of this type states no licence of its own; its parent volume entry (20250821151825) states CC BY-NC 4.0; the catalogue does not say whether that extends to the grids. | open bucket | pitfalls; no grid file is redistributed in this kit (sizes and byte counts only); not redistributed |
| Figures in `figures/` | CC BY-NC 4.0 (derived from the bucket data; prediction license not stated, treated the same) | open bucket | walkthrough; included in this repository (3 PNG files) |
| make_figures.py, sha256 49cee3b0… | MIT | this repository | walkthrough; included in this repository |
| netbudget_v21 | MIT | this repository | reader; included in this repository |
| tools/ (preflight_bytes.py, grid_doctor.py, tests/test_tools.py, validation/validate_preflight.py) | MIT, Copyright (c) 2026 Satyam Dwivedi; Python standard library plus `requests` (Apache-2.0, already listed for the reader); the preflight uses the reader in `netbudget/` (MIT) | this repository | preflight tools; included in this repository |

Model-card license text for the m7 checkpoint, quoted verbatim: `"Released here under Apache-2.0 to match the other Scroll Prize surface models. If the original authors specify different terms, those govern."`.

Rules applied: nothing of volume-cartographer or of the villa repository is redistributed in this kit; nothing with a no-redistribution term is used; items with no license field of their own (the hosted predictions and the published normal grids) are read from the open bucket under the bucket's CC BY-NC 4.0 terms as stated above and are not redistributed; no checkpoint without a license tag is used; no label-derived artefact or restricted data is included; weights are not redistributed.

Reader environment licenses are taken from each wheel's own metadata; wheel hashes in `netbudget/WHEEL_SHA256.txt`. Recipe environment: `recipes/m7_surface/requirements-pinned.txt`.

The breadth run (`recipes/m7_surface/repeat_run/breadth/`) uses the same checkpoint, data and software as the repeat run, under the same terms: the checkpoint is tagged Apache-2.0 with the card's note that the original authors' terms govern, so redistribution is unclear and no weights are included.
