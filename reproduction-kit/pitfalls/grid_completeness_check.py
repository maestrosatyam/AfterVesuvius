#!/usr/bin/env python3
"""Completeness of a normal-grid directory for a declared box: every slice index in the box must have <direction>/<index:06d>.grid in each direction (xy indexed by z, xz by y, yz by x),
and metadata.json must exist. A zero-byte file is reported separately (the tool writes one for a slice with nothing to trace, e.g. where the mirrored prediction has no chunks; it is not by itself an error, but look at which indices). This is the check the author used before growing (the pilot's box: z 10048-10943, y 4416-6527, x 2304-4415 at level 0). Output: JSON on stdout.
grid_completeness_check.py <grid_dir> <z0> <y0> <x0> <z1> <y1> <x1>   (box half-open, level-0 voxels)"""
import sys, os, json
if len(sys.argv) != 8: sys.exit("usage: grid_completeness_check.py <grid_dir> <z0> <y0> <x0> <z1> <y1> <x1>   (box half-open, level-0 voxels)")
g = sys.argv[1]; z0, y0, x0, z1, y1, x1 = map(int, sys.argv[2:8]); res = {"metadata_json_present": os.path.exists(os.path.join(g, "metadata.json"))}
for d, (lo, hi) in {"xy": (z0, z1), "xz": (y0, y1), "yz": (x0, x1)}.items():
    if not os.path.isdir(os.path.join(g, d)):
        res[d] = {"expected": hi - lo, "missing": hi - lo, "empty_files": 0, "empty_index_range": None, "first_missing": list(range(lo, min(hi, lo + 5))), "total_grid_files_in_dir": 0, "direction_folder_missing": True}; continue
    paths = [os.path.join(g, d, f"{i:06d}.grid") for i in range(lo, hi)]; missing = [i for i, p in zip(range(lo, hi), paths) if not os.path.exists(p)]
    empty = [i for i, p in zip(range(lo, hi), paths) if os.path.exists(p) and os.path.getsize(p) == 0]
    res[d] = {"expected": hi - lo, "missing": len(missing), "empty_files": len(empty), "empty_index_range": [min(empty), max(empty)] if empty else None, "first_missing": missing[:5], "total_grid_files_in_dir": len([f for f in os.listdir(os.path.join(g, d)) if f.endswith('.grid')])}
res["no_slice_file_missing"] = res["metadata_json_present"] and all(res[d]["missing"] == 0 for d in ("xy", "xz", "yz")); print(json.dumps(res, indent=1)); sys.exit(0 if res["no_slice_file_missing"] else 1)
