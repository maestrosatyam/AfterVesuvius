#!/usr/bin/env python3
# MIT License
#
# Copyright (c) 2026 Satyam Dwivedi
#
# Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the
# Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the
# Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions: the above copyright notice and this permission
# notice shall be included in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
# HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
# SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""Four small demonstrations of how the volume-cartographer seed grower (vc_grow_seg_from_seed) can mislead. Needs: the built tool, a local copy of a surface-prediction
OME-Zarr (level 0 at <pred>/0) that contains the seed, a normal-grid metadata.json (any, from the same dataset) for demo 2, python3 with numpy and tifffile. Offline.
  python3 tracer_pitfalls_demo.py --tool <vc_grow_seg_from_seed> --pred <pred.zarr> --grid-metadata <metadata.json> --seed X Y Z --out <empty work dir> [--result result.json]
What it does (every grow: --rng-seed 1, params below, "thread_limit" and OMP_NUM_THREADS as stated):
  1. no grid: a grow without normal_grid_path exits 0 (the tool warns nothing about the missing grids);
  2. empty grid directory: a normal_grid_path holding only metadata.json (no slice file) is accepted, exit 0, "Loaded normal grid level 0". Its patch is NOT identical to the
     no-grid patch (it differs by a few voxels; the maximum absolute difference is reported), so do not read the two as the same run;
  3. minimum area: with generations 2 the default min_area_cm (0.3) deletes the patch and exits 0 with no patch directory; min_area_cm 0 keeps it;
  4. repeatability: two single-threaded runs (thread_limit 1, OMP_NUM_THREADS=1) and two 4-thread runs with the same --rng-seed; patches compared coordinate by coordinate.
It does NOT show agreement with the prediction or the scan (that needs a separate checker); see the written results for those numbers."""
import os, sys, json, argparse, subprocess, time, glob, re, shutil
import numpy as np, tifffile
ap = argparse.ArgumentParser(); ap.add_argument("--tool", required=True); ap.add_argument("--pred", required=True); ap.add_argument("--grid-metadata", required=True)
ap.add_argument("--seed", nargs=3, required=True); ap.add_argument("--out", required=True); ap.add_argument("--result", default="result.json"); a = ap.parse_args()
os.makedirs(a.out, exist_ok=False); BASE = {"mode": "seed", "cache_size": 2000000000, "generations": 30, "thread_limit": 1}
def grow(name, params, threads=1):
    d = os.path.join(a.out, name); os.makedirs(d); pj = os.path.join(d, "params.json"); json.dump(params, open(pj, "w")); env = dict(os.environ, OMP_NUM_THREADS=str(threads), HOME=d)
    cmd = [a.tool, "-v", a.pred, "-t", os.path.join(d, "out"), "-p", pj, "--seed", *a.seed, "--rng-seed", "1"]; t = time.time(); p = subprocess.run(cmd, capture_output=True, text=True, env=env); wall = time.time() - t
    os.makedirs(os.path.join(d, "out"), exist_ok=True); patches = sorted(glob.glob(os.path.join(d, "out", "auto_grown_*"))); txt = p.stdout + p.stderr
    keys = re.compile(r"discard|min_area|Loaded normal|warning|error", re.I); msgs = [l.strip().replace(a.out, "<out>") for l in txt.splitlines() if keys.search(l)][:6]
    return dict(name=name, command="OMP_NUM_THREADS=%d <tool> -v <pred> -t <out> -p params.json --seed %s --rng-seed 1" % (threads, " ".join(a.seed)), params={k: ("<empty grid dir>" if k == "normal_grid_path" else v) for k, v in params.items()}, exit_code=p.returncode, wall_s=round(wall, 1), patch_directory_written=bool(patches), messages=msgs), (patches[-1] if patches else None)
def diff(p, q): return max(float(np.nanmax(np.abs(tifffile.imread(os.path.join(p, c + ".tif")) - tifffile.imread(os.path.join(q, c + ".tif"))))) for c in "xyz")
res = {}; empty = os.path.join(a.out, "empty_grids"); os.makedirs(empty); shutil.copy(a.grid_metadata, empty)
r0, p0 = grow("no_grid", dict(BASE)); r1, p1 = grow("empty_grid_dir", dict(BASE, normal_grid_path=empty)); res["1_2_grids"] = dict(no_grid=r0, empty_grid_dir=r1, max_abs_difference_voxels=diff(p0, p1) if p0 and p1 else None, identical=bool(p0 and p1 and diff(p0, p1) == 0))
b0, q0 = grow("small_default_min_area", dict(BASE, generations=2)); b1, q1 = grow("small_min_area_0", dict(BASE, generations=2, min_area_cm=0)); res["3_min_area"] = dict(default=b0, min_area_cm_0=b1)
s1, ps1 = grow("single_thread_run_a", dict(BASE)); s2, ps2 = grow("single_thread_run_b", dict(BASE)); m1, pm1 = grow("four_threads_run_a", dict(BASE, thread_limit=4), 4); m2, pm2 = grow("four_threads_run_b", dict(BASE, thread_limit=4), 4)
res["4_repeatability"] = dict(single_thread=[s1, s2], single_thread_max_abs_difference_voxels=diff(ps1, ps2) if ps1 and ps2 else None, four_threads=[m1, m2], four_threads_max_abs_difference_voxels=diff(pm1, pm2) if pm1 and pm2 else None)
json.dump(res, open(a.result, "w"), indent=1); print(json.dumps({k: (v if not isinstance(v, dict) else {kk: (vv if not isinstance(vv, dict) else vv.get("exit_code")) for kk, vv in v.items()}) for k, v in res.items()}, default=str)[:1500])
