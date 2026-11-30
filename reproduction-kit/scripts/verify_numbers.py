#!/usr/bin/env python3
"""Check that the numbers quoted in the documents match the recorded logs, and that nothing is left unfilled.

Usage: python3 -I scripts/verify_numbers.py [--allow-unfilled]
Checks:
  1. the per-block table in recipes/m7_surface/NUMBERS.md equals the output of recipes/m7_surface/code/make_numbers.py
     on runs/initial_run_attempt3/result.json;
  2. the Dice range, the tracer demonstration numbers and the figure counts quoted in README.md and docs/ appear in the
     logs they come from (runs/*/);
  3. every value in results/numbers.json appears in some document;
  4. no unfilled marker (an angle-bracket token starting with the two letters P and H and a colon) remains.
Exit status 0 when all checks pass."""
import json, pathlib, re, subprocess, sys
root = pathlib.Path(__file__).resolve().parent.parent
bad = []
def read(p): return (root / p).read_text()
def need(ok, msg):
    if not ok: bad.append(msg)

# 1. NUMBERS.md against its builder
res = root / "runs/initial_run_attempt3/result.json"
out = subprocess.run([sys.executable, "-I", str(root / "recipes/m7_surface/code/make_numbers.py"), str(res)], capture_output=True, text=True).stdout
need(out.split() == read("recipes/m7_surface/NUMBERS.md").split(), "NUMBERS.md differs from make_numbers.py output")

# 2. quoted numbers against logs
r = json.loads(res.read_text())["rows"]
d = [x["dice_zscore_published"] for x in r]
lo, hi = f"{min(d):.4f}", f"{max(d):.4f}"
for f in ("README.md", "docs/01-reproduce-m7-surface.md"):
    need(lo in read(f) and hi in read(f), f"{f}: Dice range {lo} to {hi} not found")
demo = json.loads(read("runs/tracer_demos/tracer_demos.json"))
C = demo["C"]; ng, cg = C["no_grid"], C["complete_grids_run"]
vals = [ng["own_mask_on_sheet_all"], ng["own_mask_base_rate_bbox"], ng["ct_share_at_or_above_1"], ng["ct_base_rate_1"], cg["ct_base_rate_1"],
        f'{demo["A"]["max_abs_difference_voxels_no_grid_vs_empty_grid_dir"]:.2f}']
for v in vals: need(str(v) in read("docs/02-tracing-pitfalls.md"), f"docs/02: {v} not found")
fig = json.loads(read("runs/figures/run_log.json"))
c = fig["counts"]
stored = sum(x["stored_bytes"] for x in fig["chunk_requests"] if x["present"])
for v in (f'{c["slice_positives"]:,}', f'{c["slice_positives_where_ct_zero"]:,}', f'{c["box_positives"]:,}', f'{c["box_positives_where_ct_zero"]:,}',
          f'{c["slice_pct_positives_where_ct_zero"]:.1f}', f'{c["box_pct_positives_where_ct_zero"]:.1f}', f"{stored:,}", f'{fig["counts"]["box_ct_nonzero_fraction"] * 100:.2f}'):
    need(v in read("docs/04-walkthrough.md"), f"docs/04: {v} not found")


# 2b. pitfall and reader numbers against their logs
def jl(p): return json.loads(read(p))
box = jl("runs/pitfalls/box_scan_check.json"); pcs = jl("runs/pitfalls/pilot_patch_checks.json")["patches"]
rep = jl("runs/pitfalls/tracer_pitfalls_result.json")["4_repeatability"]
for v in (box["scan_nonzero_share"], box["prediction_positive_share"], box["share_of_positive_prediction_where_scan_is_zero"], pcs[1]["ct_share_at_or_above"]["1"],
          pcs[1]["own_mask_on_sheet_all"], pcs[2]["ct_base_rate_bbox_at_or_above"]["1"], f'{rep["four_threads_max_abs_difference_voxels"]:.2f}'):
    need(str(v) in read("docs/02-tracing-pitfalls.md"), f"docs/02: {v} not found")
cc = jl("runs/pitfalls/concurrency_compare.json"); au = {c["case"]: c for c in jl("runs/netbudget/audit.json")["cases"]}; fr = jl("runs/netbudget/first_real_run.json")
for v in (f'{cc[0]["min_counted"]:,}', f'{cc[1]["min_counted"]:,}', f'{cc[2]["min_counted"]:,}', f'{au["1_gzip"]["ledger_counted"]:,}', f'{au["1_gzip"]["server_body_bytes_p1"]:,}',
          f'{fr["result"]["ledger_total"]:,}', f'{fr["result"]["sum_content_length_200_gets"]:,}', f'{fr["backstop"]["interface_delta_bytes"]:,}', str(fr["backstop"]["interface_over_ledger"])):
    need(v in read("docs/03-safe-bucket-reading.md"), f"docs/03: {v} not found")


# 2c. repeat run: numbers against the recorded outputs, and copies against their originals
import hashlib
R = "recipes/m7_surface/repeat_run/"
obs = jl(R + "record/full/observed.json"); qs = jl(R + "record/quick_shipped/observed.json"); lr = jl(R + "record/full/launch_report.json"); bk = jl(R + "record/full/rx_backstop_report.json")
res_txt = read(R + "RESULTS.md")
for x in obs["rows"]:
    for k in ("dice_declared_published", "dice_zscore_published", "dice_blockzscore_published", "dice_declared_zscore", "dice_zscore_blockzscore"):
        need(f"{x[k]:.4f}" in res_txt, f"RESULTS.md: block {x['index']} {k} {x[k]:.4f} not found")
need(obs["outcome"]["reproduction"] in res_txt and obs["outcome"]["specific"] in res_txt, "RESULTS.md: outcomes not found")
need(obs["outcome"]["specific_info"]["blocks_with_margin"] == 7, "contrast outcome differs from the text (7 of 12)")
for v in (f'{obs["net"]["bytes"]:,}', f'{bk["interface_delta_bytes"]:,}', f'{obs["net"]["requests"]}', f'{obs["wall_s"]:.1f}', f'{round(obs["peak_rss_mb"])}'):
    need(v in res_txt, f"RESULTS.md: {v} not found")
need(qs["outcome"]["expected_check"]["verdict"] == "CHECK PASSED" and "CHECK PASSED" in read("docs/01-reproduce-m7-surface.md"), "quick check verdict differs from the text")

def orig(p):
    for line in read("runs/FILE_PROVENANCE.md").splitlines():
        cells = [c.strip(" `") for c in line.split("|")]
        if len(cells) > 4 and cells[1] == p: return cells[3]
    return None
def h(p): return hashlib.sha256((root / p).read_bytes()).hexdigest()
for m in ("netbudget_v21.py", "netbudget_suite.py", "rx_backstop.py"):
    need(h("netbudget/" + m) == h(R + "repro/ledger/" + m), f"copy of {m} differs from netbudget/{m}")
need(h(R + "repro/inputs/initial_run_result.json") == h("runs/initial_run_attempt3/result.json") and h(R + "repro/inputs/blocks.json") == h("runs/initial_run_attempt3/blocks.json"), "repeat_run inputs differ from runs/initial_run_attempt3")
man = jl(R + "repro/REPEAT_RUN_MANIFEST.json")["hashes"]
for f, hx in man.items():
    need(h(R + "repro/" + f) == hx, f"REPEAT_RUN_MANIFEST.json: {f} hash differs")


# 2d. full run on the published copies: identical to the full run, and the quoted numbers
fs = jl(R + "record/full_shipped/observed.json"); fl = jl(R + "record/full_shipped/launch_report.json"); fb = jl(R + "record/full_shipped/rx_backstop_report.json")
for k in ("dice_declared_published", "dice_zscore_published", "dice_blockzscore_published", "dice_declared_zscore", "dice_zscore_blockzscore", "pos", "components_26", "arm_sha", "published_sha"):
    need([x[k] for x in fs["rows"]] == [x[k] for x in obs["rows"]], f"full_shipped rows differ from full in {k}")
need(fs["chunk_hashes"] == obs["chunk_hashes"], "full_shipped chunk hashes differ from full")
need(fs["outcome"]["reproduction"] == "REPRODUCED" and fs["outcome"]["specific"] == "NOT SPECIFIC" and fs["outcome"]["specific_info"]["blocks_with_margin"] == 7, "full_shipped outcome differs from the text")
need(fs["net"]["bytes"] == obs["net"]["bytes"] and fs["net"]["requests"] == obs["net"]["requests"], "full_shipped ledger differs from full")
for v in (f'{fb["interface_delta_bytes"]:,}', f'{fs["wall_s"]:.1f}', f'{round(fs["peak_rss_mb"])}', str(fb["interface_over_ledger"])):
    need(v in res_txt, f"RESULTS.md: {v} not found (full_shipped)")
need(fs["module"]["sha256"] == orig(R + "repro/ledger/netbudget_v21.py"), "full_shipped module hash differs from the manifest")
need(fs["script_sha256"] == orig(R + "repro/reproduce_repeat_run.py"), "full_shipped script hash differs from the manifest")

# 2e. figures quoted in docs/02 from the grid, convention and min-area logs
gc = jl("runs/pitfalls/grid_completeness_check.json"); cv = jl("runs/pitfalls/ct_convention_check.json"); d02 = read("docs/02-tracing-pitfalls.md")
need(gc["xy"]["expected"] == 896 and gc["xz"]["expected"] == 2112 and gc["yz"]["expected"] == 2112 and gc["xz"]["empty_files"] == 768 and gc["no_slice_file_missing"], "grid completeness log differs from the text")
for v_ in ("896", "2,112", "768", "5760-6527"): need(v_ in d02, f"docs/02: {v_} not found (grid completeness)")
for k_ in ("no_grid", "partial_grids", "complete_grids"):
    for lab in ("index_round((c-1.5)/4)", "index_round(c/4)"): need(f"{cv[k_][lab]}" in d02, f"docs/02: {cv[k_][lab]} not found (convention check)")
mm = jl("runs/pitfalls/min_area_minus1.json")
need(mm["result_minus1"]["exit_code"] == 0 and mm["result_minus1"]["patch_directory_written"] and not mm["result_default_same_run"]["patch_directory_written"], "min_area log differs from the text")

# 2g. real-tool byte measurement and mirror extent quoted in docs/02 and README
ra = jl("runs/pitfalls/grid_download_without_grids_report.json"); rb = jl("runs/pitfalls/grid_download_with_grids_report.json"); me = jl("runs/pitfalls/mirror_extent_check.json")
need(ra["exit_code"] == 0 and rb["exit_code"] == 0 and not ra["stop_conditions_hit"] and not rb["stop_conditions_hit"] and rb["marker_honoured"], "real-tool arms differ from the text")
gb = rb["grid_files_in_cache_root"]
for v_ in (f'{ra["backstop"]["interface_delta_bytes"]:,}', f'{rb["backstop"]["interface_delta_bytes"]:,}', f'{gb["grid_bytes_total"] / 1e6:.2f}', f'{(rb["backstop"]["interface_delta_bytes"] - ra["backstop"]["interface_delta_bytes"]) / 1e6:.2f}',
           f'{rb["cache_bytes_total"] / 1e6:.2f}', f'{rb["cache_files_total"]:,}', str(rb["wall_s"]), f'xy {gb["files_per_direction"]["xy"]}, xz {gb["files_per_direction"]["xz"]}, yz {gb["files_per_direction"]["yz"]}', str(gb["grid_files_total"])):
    need(v_ in d02, f"docs/02: {v_} not found (real-tool bytes)")
rd = read("README.md")
need(f'{rb["backstop"]["interface_delta_bytes"] / 1e9:.2f} GB in all' in rd and f'{gb["grid_bytes_total"] / 1e9:.2f} GB of it grid files' in rd, "README: real-tool byte figures differ from the reports")
need(me["present_chunk_files"] == 549 and me["slots_in_that_extent"] == 693 and me["absent_slots_in_extent"] == 144, "mirror extent log differs from the text")
for v_ in ("549 prediction chunk files", "144 of the 693"): need(v_ in d02, f"docs/02: {v_} not found (mirror extent)")

# 2h. preflight validation sweep quoted in tools/README.md
sw = jl("tools/validation/real_result.json"); tr = read("tools/README.md")
need(sw["all_pass"] and sw["exit_code"] == 0 and all(c["passed"] for c in sw["checks"]), "validation sweep differs from the text")
ms = sw["preflight_manifest_summary"]
for v_ in (f'{ms["by_kind"]["grid"]["bytes"]:,}', f'{ms["by_kind"]["chunk"]["bytes"]:,}', f'{ms["by_kind"]["catalogue"]["bytes"]:,}', f'{ms["total_object_bytes"]:,}', f'{ms["framing_margin_bytes"]:,}', f'{ms["total_with_margin_bytes"]:,}',
           f'{sw["backstop"]["interface_delta_bytes"]:,}', f'{ms["preflight_cost"]["requests"]}', f'{ms["preflight_cost"]["body_bytes_ledger"]}', f'{rb["backstop"]["interface_delta_bytes"]:,}'):
    need(v_ in tr, f"tools/README.md: {v_} not found (validation sweep)")
need("ALL PASS 23 tests" in read("tools/tests/test_log.txt") and "ALL PASS 23 tests" in tr, "tools test log differs from the text")
need(sw["preflight_manifest_summary"]["by_kind"]["grid"]["bytes"] == rb["grid_files_in_cache_root"]["grid_bytes_total"], "sweep grid bytes differ from the measured run")

# 2i. breadth run quoted in RESULTS.md and docs/01
bo = jl(R + "record/breadth_run/observed.json"); bb = jl(R + "record/breadth_run/rx_backstop_report.json"); bm = jl(R + "repro/BREADTH_RUN_MANIFEST.json"); br_txt = read(R + "breadth/RESULTS.md")
for x in bo["rows"]:
    for k in ("dice_declared_published", "dice_zscore_published", "dice_declared_zscore"): need(f"{x[k]:.4f}" in br_txt, f"breadth/RESULTS.md: block {x['index']} {k} {x[k]:.4f} not found")
    need(f"{x['context_mean']:.1f}" in br_txt, f"breadth/RESULTS.md: block {x['index']} context mean not found")
oc = bo["outcome"]; need(oc["stage"] == "CONSISTENT" and oc["stage_info"]["classes"] == {"agrees with per-patch z-score": 21, "INDISTINGUISHABLE (run)": 1} and oc["no_bright_scans"] == 13 and oc["blocks_scored"] == 22, "breadth outcome differs from the text")
need(len(bo["chunk_hashes"]) == 782, "breadth chunk hash count differs from the text (782)")
for v_ in (f'{bo["net"]["bytes"]:,}', str(bo["net"]["requests"]), str(bb["interface_over_ledger"])): need(v_ in br_txt, f"breadth/RESULTS.md: {v_} not found")
d01 = read("docs/01-reproduce-m7-surface.md")
dr = [x["dice_zscore_published"] for x in bo["rows"]]; di = [x["dice_declared_published"] for x in bo["rows"]]
need(f"{min(dr):.4f} to {max(dr):.4f}" in d01 and f"{min(di):.4f} to " in d01, "docs/01: breadth Dice ranges differ from the record")
for k_, v_ in bm["hashes"].items(): need(h(R + "repro/" + k_) == v_, f"breadth manifest: {k_} differs from BREADTH_RUN_MANIFEST.json")

# 3. recorded values are cited
docs = {p: p.read_text() for p in root.rglob("*.md")}
for k, v in json.loads(read("results/numbers.json")).items():
    need(any(str(v) in t for t in docs.values()), f"numbers.json: {k} not cited")

# 4. unfilled markers
mark = re.compile("<" + "P" + "H:[a-z0-9_]+>")
if "--allow-unfilled" not in sys.argv:
    for p in root.rglob("*"):
        if p.is_file() and p.suffix in {".md", ".cff", ".txt"} and p.name != "verify_numbers.py":
            n = len(mark.findall(p.read_text()))
            need(n == 0, f"{p.relative_to(root)}: {n} unfilled marker(s)")
for m in bad: print(m)
print("VERIFIED" if not bad else f"{len(bad)} problem(s)")
sys.exit(1 if bad else 0)
