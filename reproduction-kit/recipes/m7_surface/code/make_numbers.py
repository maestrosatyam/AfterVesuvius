#!/usr/bin/env python3
"""Build the initial reproduction run numbers table from result.json. Usage: python3 -I make_numbers.py result.json > NUMBERS.md"""
import hashlib, json, sys
raw = open(sys.argv[1], "rb").read(); r = json.loads(raw)
print(f"Source: result.json sha256 {hashlib.sha256(raw).hexdigest()}  (script sha256 {r['script_sha256']})\n")
print("Arms: declared normalisation = CTNormalization from plans.json; per-patch z-score = per-patch instance z-score; published = published prediction. "
      "Scored cell only (about 95^3 voxels covered by exactly 8 patches). No labels used.\n")
print("| # | scan | level | context mean | context sd | Dice declared-published | Dice zscore-published | Dice declared-zscore | positive voxels declared / z-score / published | 26-cc declared / z-score / published |")
print("|---|---|---|---|---|---|---|---|---|---|")
for x in r["rows"]:
    p, c = x["pos"], x["components_26"]
    print(f"| {x['index']} | {x['scroll']} | {x['level']} | {x['context_mean']:.1f} | {x['context_std']:.1f} | {x['dice_declared_published']:.4f} | "
          f"{x['dice_zscore_published']:.4f} | {x['dice_declared_zscore']:.4f} | {p['declared_normalisation']} / {p['per_patch_zscore']} / {p['published_mask']} | {c['declared_normalisation']} / {c['per_patch_zscore']} / {c['published_mask']} |")
rows = r["rows"]; br = [x for x in rows if x["stratum_fullres"] == "bright"]
print(f"\nBlocks {len(rows)} from {len({x['scroll'] for x in rows})} scans. Dice zscore-published: min {min(x['dice_zscore_published'] for x in rows):.4f}, "
      f"max {max(x['dice_zscore_published'] for x in rows):.4f}. Dice declared-published >= 0.99 on {sum(x['dice_declared_published'] >= .99 for x in rows)} of {len(rows)}; "
      f"< 0.95 on {sum(x['dice_declared_published'] < .95 for x in br)} of {len(br)} bright blocks (context mean > 120).")
print(f"Run cost: {r['wall_s']:.0f} s wall, {r['net']['bytes']:,} bytes in {r['net']['requests']} requests, peak RSS {r['peak_rss_mb']:.0f} MB, $0.")
