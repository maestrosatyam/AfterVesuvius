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
"""grid_doctor.py: is a normal-grid directory complete for a box, before you grow on it?

The seed grower accepts a grid directory silently even when it is empty or only has a metadata file (exit status 0, no warning, little or no constraint). This tool checks, offline,
what the grower will not:
  * the directory exists and `metadata.json` is present and readable; its settings equal what you expect (`--expect KEY=VALUE`, `--expect-json FILE`);
  * for the level-0 voxel box, every slice file `<direction>/<index:06d>.grid` exists: `xy` files are indexed by z, `xz` by y, `yz` by x; missing and zero-byte files are counted
    and listed as index ranges;
  * a directory that holds `metadata.json` but no slice file at all (the "metadata-only" trap) is reported as such;
  * with `--pred-zarr DIR` (a local copy of the prediction, level 0 at DIR/0, 192-style chunk files) a zero-byte slice file is classified: EXPLAINED when no prediction chunk file exists
    anywhere in that slice's chunk layer along its axis (nothing to trace there, the tool writes an empty file), UNEXPLAINED otherwise. Without `--pred-zarr` zero-byte files are only counted.

  grid_doctor.py GRID_DIR --box Z0 Y0 X0 Z1 Y1 X1 [--expect grid-step=64 ...] [--expect-json FILE] [--pred-zarr DIR] [--strict-empty] [--json]
Exit status: 0 the directory is complete for the box (zero-byte files are explained or only counted); 1 a problem (folder or metadata missing, metadata-only, missing slice files, settings differ,
unexplained zero-byte files, or any zero-byte file with --strict-empty); 2 usage error. Missing slice files are not inferred from the prediction: they are always a problem."""
import os, sys, json, argparse, re

DIRS = (("xy", 0), ("xz", 1), ("yz", 2))        # direction -> axis of the slice index (z, y, x)


def ranges(idx):
    out = []
    for i in sorted(idx):
        if out and i == out[-1][1] + 1: out[-1][1] = i
        else: out.append([i, i])
    return [f"{a}-{b}" if a != b else str(a) for a, b in out]


def present_chunk_layers(pred_dir):
    """For each axis, the set of chunk indices that have at least one chunk file in the local prediction copy, and the chunk size per axis."""
    zarray = json.load(open(os.path.join(pred_dir, "0", ".zarray"))); chunks = zarray["chunks"]; layers = [set(), set(), set()]; root = os.path.join(pred_dir, "0")
    for r, _, fs in os.walk(root):
        for f in fs:
            if f.startswith("."): continue
            nums = re.findall(r"\d+", os.path.relpath(os.path.join(r, f), root))
            if len(nums) == 3:
                for a in range(3): layers[a].add(int(nums[a]))
    return layers, chunks


def normalise_key(k): return k.strip().replace("_", "-")


def check(grid_dir, box, expect=None, pred_dir=None, strict_empty=False):
    res = dict(grid_dir=os.path.basename(os.path.normpath(grid_dir)), box_zyx_half_open=[box[:3], box[3:]], problems=[], notes=[], directions={}, metadata=None)
    if not os.path.isdir(grid_dir): res["problems"].append("the grid directory does not exist"); return res
    mp = os.path.join(grid_dir, "metadata.json"); meta = None
    if not os.path.isfile(mp): res["problems"].append("metadata.json is missing")
    else:
        try: meta = json.load(open(mp)); res["metadata"] = meta
        except ValueError: res["problems"].append("metadata.json is not valid JSON")
    for k, v in (expect or {}).items():
        have = None if meta is None else {normalise_key(a): b for a, b in meta.items()}.get(normalise_key(k))
        if meta is not None and str(have) != str(v) and not (isinstance(have, (int, float)) and not isinstance(have, bool) and str(v).replace(".", "", 1).lstrip("-").isdigit() and float(v) == float(have)):
            res["problems"].append(f"setting {k}: expected {v}, found {have}")
    layers = chunks = None
    if pred_dir:
        try: layers, chunks = present_chunk_layers(pred_dir)
        except (OSError, ValueError, KeyError) as e: res["notes"].append(f"--pred-zarr could not be read ({type(e).__name__}): zero-byte files are only counted")
    total_files = 0
    for d, ax in DIRS:
        lo, hi = box[ax], box[3 + ax]; exp = list(range(lo, hi)); dp = os.path.join(grid_dir, d); present = zero = 0; missing = []; zeros = []
        folder = os.path.isdir(dp)
        for i in exp:
            p = os.path.join(dp, f"{i:06d}.grid")
            if not os.path.isfile(p): missing.append(i)
            else:
                present += 1; total_files += 1
                if os.path.getsize(p) == 0: zeros.append(i)
        e = dict(folder_present=folder, expected=len(exp), present=present, missing=len(missing), missing_ranges=ranges(missing)[:20], zero_byte=len(zeros), zero_byte_ranges=ranges(zeros)[:20])
        if zeros and layers is not None:
            unexpl = [i for i in zeros if (i // chunks[ax]) in layers[ax]]; e["zero_byte_explained"] = len(zeros) - len(unexpl); e["zero_byte_unexplained"] = len(unexpl); e["zero_byte_unexplained_ranges"] = ranges(unexpl)[:20]
            if unexpl: res["problems"].append(f"{d}: {len(unexpl)} zero-byte slice files lie in chunk layers that HAVE prediction chunks (unexplained)")
        if not folder: res["problems"].append(f"{d}: folder missing")
        elif missing: res["problems"].append(f"{d}: {len(missing)} of {len(exp)} slice files missing ({', '.join(ranges(missing)[:5])})")
        if zeros and strict_empty: res["problems"].append(f"{d}: {len(zeros)} zero-byte slice files (--strict-empty)")
        res["directions"][d] = e
    if meta is not None and total_files == 0 and not any(os.path.isdir(os.path.join(grid_dir, d)) and os.listdir(os.path.join(grid_dir, d)) for d, _ in DIRS):
        res["problems"].insert(0, "METADATA-ONLY directory: metadata.json is present but no slice file exists. The grower accepts such a directory silently (exit 0) and grows with little or no constraint")
    if any(e["zero_byte"] for e in res["directions"].values()) and layers is None: res["notes"].append("zero-byte files were only counted (no --pred-zarr): an empty file is what the tool writes for a slice with nothing to trace, but without the prediction this cannot be confirmed")
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(prog="grid_doctor.py", description="Check a normal-grid directory for a voxel box.")
    ap.add_argument("grid_dir"); ap.add_argument("--box", type=int, nargs=6, required=True, metavar=("Z0", "Y0", "X0", "Z1", "Y1", "X1")); ap.add_argument("--expect", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--expect-json"); ap.add_argument("--pred-zarr"); ap.add_argument("--strict-empty", action="store_true"); ap.add_argument("--json", action="store_true")
    try: a = ap.parse_args(argv)
    except SystemExit as e: return 2 if e.code else 0
    expect = {}
    try:
        for kv in a.expect:
            k, _, v = kv.partition("=")
            if not k or not _: raise ValueError(f"bad --expect {kv!r}")
            expect[k] = v
        if a.expect_json: expect.update({k: v for k, v in json.load(open(a.expect_json)).items()})
    except (ValueError, OSError) as e: print("usage error:", e, file=sys.stderr); return 2
    if any(a.box[i] >= a.box[3 + i] for i in range(3)): print("usage error: box must satisfy lo < hi on every axis", file=sys.stderr); return 2
    res = check(a.grid_dir, a.box, expect, a.pred_zarr, a.strict_empty); ok = not res["problems"]
    if a.json: print(json.dumps(res, indent=1))
    else:
        print(f"grid directory: {res['grid_dir']}   box (z,y,x) {res['box_zyx_half_open'][0]} to {res['box_zyx_half_open'][1]}")
        for d, e in res["directions"].items():
            line = f"  {d}: expected {e['expected']}, present {e['present']}, missing {e['missing']}, zero-byte {e['zero_byte']}"
            if "zero_byte_explained" in e: line += f" (explained {e['zero_byte_explained']}, unexplained {e['zero_byte_unexplained']})"
            print(line)
        for n in res["notes"]: print("  note:", n)
        for p in res["problems"]: print("  PROBLEM:", p)
        print("RESULT:", "OK: complete for the box" if ok else "NOT OK")
    return 0 if ok else 1


if __name__ == "__main__": sys.exit(main())
