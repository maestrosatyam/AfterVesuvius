# AfterVesuvius

Code, documentation and records for working with the public data of the Vesuvius Challenge. Each contribution has its own folder, with its own README, logs, number checker and licence terms. This is research software.

## Background

The Vesuvius Challenge (Scroll Prize, Inc.) publishes X-ray computed tomography (CT) scans of papyrus scrolls from Herculaneum, which were buried by the eruption of Mount Vesuvius in 79 CE. The scrolls are too fragile to unroll, so they have to be read from the scans. That takes three steps: find the papyrus surface in the volume (a surface prediction), follow the surface into a sheet and flatten it (tracing and rendering), and look for ink in the flattened images.

The 9 µm volumes have a voxel (a 3D pixel) of roughly 9 micrometres at full resolution. They are large. They are stored in an open cloud bucket as a pyramid of resolution levels and read in pieces called chunks.

## Why this exists

Someone starting on the public data can lose time to three things: tracing runs that finish normally but leave no usable result, downloads whose size is not known beforehand, and surface predictions whose input scaling is not recorded. The folder `reproduction-kit/` has small checks and tools for each of these, with the commands, logs and numbers behind them, so that a reader can repeat them on public data. The walkthrough, the reader and the recipe run on a CPU. The tracing checks also need a build of the grow tool and inputs that this repository does not ship.

## Where to start

Read `reproduction-kit/README.md`. Its walkthrough (`reproduction-kit/docs/04-walkthrough.md`) runs on public data on a CPU and produces three images made without labels. `reproduction-kit/docs/LIMITS.md` lists what the results do not show: the mask comparisons report agreement, not accuracy, and no label data is used.

The kit redistributes no data, labels or weights, and nothing in this repository claims to read text.

## Folders

| Folder | Contents | Added |
|---|---|---|
| [reproduction-kit/](reproduction-kit/) | For the 9 µm scroll volumes: recorded commands and outputs for five silent tracing failures, a reader for the open bucket that stops when its byte budget is spent, a walkthrough with three label-free images, and a recipe that reproduces the hosted surface masks on 12 blocks. | 2026-11 |

## Releases

Each release is a git tag; the tag name carries the year and month. A folder's own README lists its contents and measured results.

| Tag | Date | Contents |
|---|---|---|
| v0.1.0 | 2026-11-30 | `reproduction-kit/` |

## Contributing

A new contribution goes in a new top-level folder with its own README, logs and checks.

## Licence and citation

Code is MIT, see [LICENSE](LICENSE). Each folder states its own data and image terms. To cite this repository, use [CITATION.cff](CITATION.cff); the folders have no separate citation files. Author: Satyam Dwivedi.
