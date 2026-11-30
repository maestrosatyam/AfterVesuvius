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
"""Offline tests of preflight_bytes.py (against a synthetic bucket on a loopback server) and grid_doctor.py (on synthetic directories). No internet.
  python3 tests/test_tools.py        (needs python3 and `requests`; prints one line per test and a final count; exit 0 only if all pass)"""
import os, sys, io, json, gzip, shutil, tempfile, threading, unittest, contextlib, http.server, socketserver
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.normpath(os.path.join(HERE, "..")); sys.path.insert(0, TOOLS)
import preflight_bytes as PB, grid_doctor as GD

PRED = "pred/p.zarr"; GRIDS = "pred/p.normal-grids"
ZARRAY = json.dumps({"chunks": [192, 192, 192], "shape": [1000, 1000, 1000], "dimension_separator": "/", "dtype": "|u1", "compressor": None, "fill_value": 0, "order": "C", "zarr_format": 2}).encode()
CATALOGUE_RAW = json.dumps({"samples": {"x": list(range(5000))}}).encode(); CATALOGUE_GZ = gzip.compress(CATALOGUE_RAW)
OBJECTS = {  # key -> (body, extra headers)
    f"{PRED}/0/.zarray": (ZARRAY, {}),
    f"{PRED}/0/0/0/0": (b"c" * 1000, {}), f"{PRED}/0/0/0/1": (b"c" * 2000, {}),                       # present chunks; (0,1,0) and (0,1,1) are absent
    f"{PRED}/0/0/2/2": (b"z" * 500, {"Content-Encoding": "gzip"}),                                     # an encoded chunk: must be warned about
    f"{GRIDS}/metadata.json": (b"m" * 268, {}),
    f"{GRIDS}/xy/000010.grid": (b"g" * 250000, {}), f"{GRIDS}/xy/000011.grid": (b"g" * 251000, {}),
    f"{GRIDS}/xz/000004.grid": (b"g" * 600000, {}), f"{GRIDS}/yz/000005.grid": (b"g" * 800000, {}),
    "metadata.json": (CATALOGUE_GZ, {"Content-Encoding": "gzip"}),
    f"{GRIDS}/xy/000020.grid": (b"r", {"REDIRECT": "/elsewhere"}),                                       # a redirect
    f"{GRIDS}/xy/000021.grid": (b"n" * 10, {"NO_LENGTH": "1"}),                                          # HEAD without Content-Length
}


class Bucket(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    def __init__(self, objects=OBJECTS):
        self.log = []; self.objects = objects
        super().__init__(("127.0.0.1", 0), self._handler())
        threading.Thread(target=self.serve_forever, daemon=True).start()
    @property
    def netloc(self): return f"127.0.0.1:{self.server_address[1]}"
    def _handler(self):
        srv = self
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def _go(self, head):
                key = self.path.split("?")[0].lstrip("/"); srv.log.append((self.command, key))
                if key == "elsewhere": body, extra = b"target", {}
                else: body, extra = srv.objects.get(key, (None, {}))
                if body is None: self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
                if "REDIRECT" in extra: self.send_response(302); self.send_header("Location", extra["REDIRECT"]); self.send_header("Content-Length", "0"); self.end_headers(); return
                self.send_response(200)
                for k, v in extra.items():
                    if k not in ("NO_LENGTH",): self.send_header(k, v)
                if "NO_LENGTH" not in extra: self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if not head: self.wfile.write(body)
            def do_GET(self): self._go(False)
            def do_HEAD(self): self._go(True)
        return H


def run_pf(argv):
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err): rc = PB.main(argv)
    return rc, err.getvalue()


class PreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.srv = Bucket(); cls.tmp = tempfile.mkdtemp(prefix="pf_tests_"); cls.base = f"http://{cls.srv.netloc}"
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown(); shutil.rmtree(cls.tmp, ignore_errors=True)
    def go(self, name, *extra, allow=True):
        out = os.path.join(self.tmp, name + ".json"); self.srv.log.clear()
        argv = ["--base", self.base, "--prediction", PRED, "--out", out, "--ledger", os.path.join(self.tmp, name + "_ledger.json")] + ([ "--allow-host", self.srv.netloc] if allow else []) + list(extra)
        rc, err = run_pf(argv); m = json.load(open(out)) if os.path.exists(out) else None; return rc, err, m
    def test_01_totals_and_sources(self):
        rc, err, m = self.go("t1", "--box", "0", "0", "0", "192", "384", "384", "--grid-slices", "xy:10-11,xz:4-4,yz:5-5")      # chunks (0,0,0),(0,0,1),(0,1,0),(0,1,1)
        self.assertEqual(rc, 0, err); by = {o["object"]: o for o in m["objects"]}
        self.assertEqual(by[f"{PRED}/0/0/0/0"]["size"], 1000); self.assertEqual(by[f"{PRED}/0/0/0/0"]["source"], "HEAD Content-Length")
        self.assertEqual(by[f"{PRED}/0/0/1/0"]["size"], 0); self.assertEqual(by[f"{PRED}/0/0/1/0"]["source"], "absent (HTTP 404)")
        expected = len(ZARRAY) + 1000 + 2000 + 268 + 250000 + 251000 + 600000 + 800000 + len(CATALOGUE_GZ)
        self.assertEqual(m["total_object_bytes"], expected); self.assertEqual(m["by_kind"]["chunk"]["bytes"], 3000); self.assertEqual(m["by_kind"]["chunk"]["objects"], 4); self.assertEqual(m["by_kind"]["chunk"]["present"], 2)
    def test_02_catalogue_gzip_is_the_stored_size_and_not_a_warning(self):
        rc, err, m = self.go("t2", "--chunk", "0,0,0")
        cat = [o for o in m["objects"] if o["kind"] == "catalogue"][0]
        self.assertEqual(cat["size"], len(CATALOGUE_GZ)); self.assertLess(cat["size"], len(CATALOGUE_RAW)); self.assertEqual(cat["content_encoding"], "gzip"); self.assertEqual(m["warnings"], [])
        self.assertTrue(any("gzip" in n for n in m["notes"]))
    def test_03_encoded_chunk_is_warned(self):
        rc, err, m = self.go("t3", "--chunk", "0,2,2", "--no-catalogue")
        self.assertEqual(rc, 0, err); self.assertEqual(len(m["warnings"]), 1); self.assertIn("Content-Encoding gzip", m["warnings"][0]); self.assertNotIn("catalogue", {o["kind"] for o in m["objects"]})
    def test_04_margin_is_stated_and_added(self):
        rc, err, m = self.go("t4", "--chunk", "0,0,0", "--chunk", "0,0,1", "--framing-bytes", "1000")
        present = sum(not o["source"].startswith("absent") for o in m["objects"]); self.assertEqual(m["estimated_requests_of_the_run"], present + PB.FIXED_REQUESTS)
        self.assertEqual(m["framing_margin_bytes"], (present + PB.FIXED_REQUESTS) * 1000); self.assertEqual(m["total_with_margin_bytes"], m["total_object_bytes"] + m["framing_margin_bytes"])
    def test_05_only_heads_after_the_zarray_and_ledger_has_no_object_bytes(self):
        rc, err, m = self.go("t5", "--box", "0", "0", "0", "192", "192", "384", "--grid-slices", "xy:10-11")
        gets = [e for e in self.srv.log if e[0] == "GET"]; self.assertEqual(gets, [("GET", f"{PRED}/0/.zarray")])
        self.assertEqual(m["preflight_cost"]["body_bytes_ledger"], len(ZARRAY)); self.assertEqual(m["preflight_cost"]["requests"], len(self.srv.log))
    def test_06_request_cap_refuses_before_any_head(self):
        rc, err, m = self.go("t6", "--box", "0", "0", "0", "192", "192", "384", "--grid-slices", "xy:10-11", "--max-requests", "3")
        self.assertEqual(rc, 1); self.assertIn("request cap", err); self.assertEqual([e for e in self.srv.log if e[0] == "HEAD"], [])
    def test_07_redirect_is_refused_and_not_followed(self):
        rc, err, m = self.go("t7", "--grid-slices", "xy:20-20", "--chunk", "0,0,0")
        self.assertEqual(rc, 1); self.assertIn("Redirect", err); self.assertNotIn(("GET", "elsewhere"), self.srv.log); self.assertNotIn(("HEAD", "elsewhere"), self.srv.log)
    def test_08_head_without_content_length_is_refused(self):
        rc, err, m = self.go("t8", "--chunk", "0,0,0", "--grid-slices", "xy:21-21", "--no-catalogue"); self.assertEqual(rc, 1); self.assertIn("Content-Length", err)
    def test_09_host_not_on_the_allow_list_is_refused_with_no_request(self):
        other = Bucket(); out = os.path.join(self.tmp, "t9.json")
        try:
            rc, err = run_pf(["--base", f"http://{other.netloc}", "--prediction", PRED, "--out", out, "--ledger", os.path.join(self.tmp, "t9l.json"), "--chunk", "0,0,0"])
            self.assertEqual(rc, 1); self.assertIn("HostNotAllowed", err); self.assertEqual(other.log, [])
        finally: other.shutdown()
    def test_10_absent_zarray_is_refused(self):
        out = os.path.join(self.tmp, "t10.json"); rc, err = run_pf(["--base", self.base, "--prediction", "nope/x.zarr", "--out", out, "--ledger", os.path.join(self.tmp, "t10l.json"), "--allow-host", self.srv.netloc, "--chunk", "0,0,0"])
        self.assertEqual(rc, 1); self.assertIn(".zarray", err)
    def test_11_usage_errors_exit_2(self):
        self.assertEqual(run_pf(["--base", self.base, "--prediction", PRED, "--out", os.path.join(self.tmp, "u.json")])[0], 2)                         # neither box nor chunk
        self.assertEqual(self.go("t11b", "--chunk", "0,0,0", "--grid-slices", "xq:1-2")[0], 2)                                                    # bad direction
        self.assertEqual(run_pf(["--bogus"])[0], 2)
    def test_12_grid_box_and_grid_list(self):
        lst = os.path.join(self.tmp, "g.txt"); open(lst, "w").write("# comment\nxy 10\nxy 11\nxz 4\nyz 5\n")
        rc, err, m = self.go("t12", "--chunk", "0,0,0", "--grid-list", lst, "--no-catalogue"); self.assertEqual(rc, 0, err)
        self.assertEqual(m["by_kind"]["grid"]["bytes"], 250000 + 251000 + 600000 + 800000); self.assertEqual(m["by_kind"]["grid_metadata"]["bytes"], 268)
        rc, err, m2 = self.go("t12b", "--box", "10", "4", "5", "12", "5", "6", "--grid-box", "--no-catalogue"); self.assertEqual(rc, 0, err); self.assertEqual(m2["by_kind"]["grid"]["objects"], 2 + 1 + 1)
        self.assertEqual(m2["by_kind"]["grid"]["bytes"], 250000 + 251000 + 600000 + 800000)


def run_gd(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out): rc = GD.main(argv)
    return rc, out.getvalue()


def make_grids(root, box, meta=None, skip=(), zero=()):
    os.makedirs(root, exist_ok=True)
    if meta is not False: json.dump(meta or {"grid-step": 64, "input-level": 0, "spiral-step": 20.0}, open(os.path.join(root, "metadata.json"), "w"))
    for d, ax in GD.DIRS:
        os.makedirs(os.path.join(root, d), exist_ok=True)
        for i in range(box[ax], box[3 + ax]):
            if (d, i) in skip: continue
            open(os.path.join(root, d, f"{i:06d}.grid"), "wb").write(b"" if (d, i) in zero else b"grid-bytes")


def make_pred(root, chunks=(2, 2, 2), present=((0, 0, 0), (0, 1, 0), (0, 0, 1))):
    os.makedirs(os.path.join(root, "0"), exist_ok=True); json.dump({"chunks": list(chunks), "shape": [10, 10, 10], "dimension_separator": "/"}, open(os.path.join(root, "0", ".zarray"), "w"))
    for c in present:
        os.makedirs(os.path.join(root, "0", *map(str, c[:2])), exist_ok=True); open(os.path.join(root, "0", *map(str, c)), "wb").write(b"c")


class DoctorTests(unittest.TestCase):
    BOX = [0, 0, 0, 3, 8, 5]
    def setUp(self): self.tmp = tempfile.mkdtemp(prefix="gd_tests_")
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)
    def d(self, name): return os.path.join(self.tmp, name)
    def box(self): return [str(v) for v in self.BOX]
    def test_01_complete_directory_is_ok(self):
        make_grids(self.d("g"), self.BOX); rc, out = run_gd([self.d("g"), "--box", *self.box()]); self.assertEqual(rc, 0, out); self.assertIn("OK: complete", out); self.assertIn("xz: expected 8, present 8", out)
    def test_02_folder_missing(self):
        make_grids(self.d("g"), self.BOX); shutil.rmtree(self.d("g") + "/xz"); rc, out = run_gd([self.d("g"), "--box", *self.box()]); self.assertEqual(rc, 1); self.assertIn("xz: folder missing", out)
    def test_03_missing_files_are_listed_as_ranges(self):
        make_grids(self.d("g"), self.BOX, skip={("xz", 2), ("xz", 3), ("xz", 4), ("xz", 7)}); rc, out = run_gd([self.d("g"), "--box", *self.box(), "--json"]); res = json.loads(out)
        self.assertEqual(rc, 1); self.assertEqual(res["directions"]["xz"]["missing"], 4); self.assertEqual(res["directions"]["xz"]["missing_ranges"], ["2-4", "7"])
    def test_04_metadata_only_directory_is_the_trap(self):
        os.makedirs(self.d("g")); json.dump({"grid-step": 64}, open(self.d("g") + "/metadata.json", "w")); rc, out = run_gd([self.d("g"), "--box", *self.box()])
        self.assertEqual(rc, 1); self.assertIn("METADATA-ONLY", out); self.assertIn("silently", out)
    def test_05_zero_byte_without_prediction_is_counted_only(self):
        make_grids(self.d("g"), self.BOX, zero={("xz", 6), ("xz", 7)}); rc, out = run_gd([self.d("g"), "--box", *self.box()]); self.assertEqual(rc, 0, out); self.assertIn("zero-byte 2", out); self.assertIn("only counted", out)
        rc, out = run_gd([self.d("g"), "--box", *self.box(), "--strict-empty"]); self.assertEqual(rc, 1); self.assertIn("--strict-empty", out)
    def test_06_zero_byte_explained_by_absent_prediction_chunks(self):
        make_grids(self.d("g"), self.BOX, zero={("xz", 6), ("xz", 7)}); make_pred(self.d("p"))                  # y chunk layers present: 0 and 1 (y 0..3); y 6, 7 are layer 3: absent
        rc, out = run_gd([self.d("g"), "--box", *self.box(), "--pred-zarr", self.d("p")]); self.assertEqual(rc, 0, out); self.assertIn("explained 2, unexplained 0", out)
    def test_07_zero_byte_unexplained_when_chunks_exist(self):
        make_grids(self.d("g"), self.BOX, zero={("xz", 1), ("xz", 7)}); make_pred(self.d("p"))
        rc, out = run_gd([self.d("g"), "--box", *self.box(), "--pred-zarr", self.d("p")]); self.assertEqual(rc, 1); self.assertIn("unexplained 1", out); self.assertIn("(unexplained)", out)
    def test_08_settings_must_match(self):
        make_grids(self.d("g"), self.BOX); self.assertEqual(run_gd([self.d("g"), "--box", *self.box(), "--expect", "grid-step=64", "--expect", "input_level=0"])[0], 0)
        rc, out = run_gd([self.d("g"), "--box", *self.box(), "--expect", "grid-step=32"]); self.assertEqual(rc, 1); self.assertIn("expected 32, found 64", out)
        ej = self.d("e.json"); json.dump({"spiral-step": 20}, open(ej, "w")); self.assertEqual(run_gd([self.d("g"), "--box", *self.box(), "--expect-json", ej])[0], 0)
    def test_09_missing_directory_and_missing_metadata(self):
        rc, out = run_gd([self.d("none"), "--box", *self.box()]); self.assertEqual(rc, 1); self.assertIn("does not exist", out)
        make_grids(self.d("g"), self.BOX, meta=False); rc, out = run_gd([self.d("g"), "--box", *self.box()]); self.assertEqual(rc, 1); self.assertIn("metadata.json is missing", out)
    def test_10_usage_errors_exit_2(self):
        self.assertEqual(run_gd([])[0], 2); self.assertEqual(run_gd([self.d("g"), "--box", "0", "0", "0", "0", "5", "5"])[0], 2); self.assertEqual(run_gd([self.d("g"), "--box", *self.box(), "--expect", "novalue"])[0], 2)
    def test_11_box_slices_outside_the_box_are_ignored(self):
        make_grids(self.d("g"), [0, 0, 0, 20, 20, 20]); rc, out = run_gd([self.d("g"), "--box", *self.box()]); self.assertEqual(rc, 0, out); self.assertIn("xy: expected 3, present 3", out)


if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    print(f"{'ALL PASS' if r.wasSuccessful() else 'SOME FAILED'} {r.testsRun} tests"); sys.exit(0 if r.wasSuccessful() else 1)
