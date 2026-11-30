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
"""preflight_bytes.py: how many bytes will a grow run download? Ask the server for the STORED SIZES of the objects the run would read (headers only, no object bodies), add them up.

Objects counted (what a run of the seed grower reads from an open-data style bucket):
  * prediction chunks that cover a voxel box (stored size; an absent chunk is 0 bytes),
  * normal-grid slice files (stored size; absent = 0) plus the grid directory's metadata.json,
  * the catalogue `metadata.json` at the bucket root (some tools fetch it on first use),
  * the prediction's `.zarray` (one small GET, needed for the chunk shape and key separator).
The manifest lists every object with its size and where the size came from, then the total, then a stated margin for transport framing.

All network access goes through the byte-budgeted reader `netbudget_v21` (allow-list of hosts, no redirects, identity encoding requested, a ledger with a cap): HEAD requests
cost 0 body bytes; the one GET (`.zarray`) is capped at 100,000 bytes. An explicit request cap refuses the run BEFORE any request when the plan is larger.

  preflight_bytes.py --base URL --prediction KEY --out manifest.json
        [--box Z0 Y0 X0 Z1 Y1 X1]           chunks covering this level-0 voxel box (half-open); zyx order
        [--chunk Z,Y,X ...]                  explicit chunk indices instead of / in addition to the box
        [--grid-dir KEY]                     default: the prediction key without ".zarr" plus ".normal-grids"
        [--grid-box]                         grid slices of the box: xy files by z, xz by y, yz by x
        [--grid-slices xy:A-B,xz:A-B,yz:A-B] explicit inclusive slice index ranges
        [--grid-list FILE]                   text file, one "direction index" per line
        [--catalogue-key metadata.json]      catalogue object (use --no-catalogue to skip)
        [--max-requests 1200] [--body-cap 1000000] [--workers 8] [--allow-host HOST[:PORT] ...] [--ledger FILE] [--framing-bytes 5800]
Exit status: 0 manifest written; 1 refused or failed (redirect, unexpected status, request cap, host not allowed, missing Content-Length ...); 2 usage error."""
import os, sys, json, argparse, tempfile, urllib.parse
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "netbudget"))
FRAMING_BYTES_DEFAULT = 5800          # per request, measured once: about 4.9 MB of headers and TLS framing over about 850 requests through an HTTPS proxy (an estimate, not a guarantee)
FIXED_REQUESTS = 12                   # requests of a run besides the data objects (metadata probes, level probes, catalogue): a round figure, stated, not measured per request


def parse_slices(text):
    out = {}
    for part in text.split(","):
        d, _, rng = part.partition(":")
        if d not in ("xy", "xz", "yz") or not rng: raise ValueError(f"bad --grid-slices part {part!r}")
        a, _, b = rng.partition("-"); out.setdefault(d, []).extend(range(int(a), int(b or a) + 1))
    return out


def chunk_indices(box, chunks, shape):
    lo = [max(0, box[i]) // chunks[i] for i in range(3)]; hi = [(min(box[3 + i], shape[i]) - 1) // chunks[i] for i in range(3)]
    return [(z, y, x) for z in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1) for x in range(lo[2], hi[2] + 1)]


def plan(args, zarray):
    """The list of (kind, key) objects to size, in a stable order."""
    sep = zarray.get("dimension_separator", "."); chunks = zarray["chunks"]; shape = zarray["shape"]; pred = args.prediction.strip("/"); objs = []
    cs = []
    if args.box: cs += chunk_indices(args.box, chunks, shape)
    for c in args.chunk or []: cs.append(tuple(int(v) for v in c.split(",")))
    for c in sorted(set(cs)): objs.append(("chunk", f"{pred}/0/" + sep.join(str(v) for v in c)))
    gdir = (args.grid_dir or (pred[:-5] if pred.endswith(".zarr") else pred) + ".normal-grids").strip("/"); slices = {}
    if args.grid_slices:
        for d, v in parse_slices(args.grid_slices).items(): slices.setdefault(d, []).extend(v)
    if args.grid_box:
        if not args.box: raise ValueError("--grid-box needs --box")
        slices.setdefault("xy", []).extend(range(args.box[0], args.box[3])); slices.setdefault("xz", []).extend(range(args.box[1], args.box[4])); slices.setdefault("yz", []).extend(range(args.box[2], args.box[5]))
    if args.grid_list:
        for line in open(args.grid_list):
            if line.strip() and not line.startswith("#"):
                d, i = line.split(); slices.setdefault(d, []).append(int(i))
    if slices: objs.append(("grid_metadata", f"{gdir}/metadata.json"))
    for d in ("xy", "xz", "yz"):
        for i in sorted(set(slices.get(d, []))): objs.append(("grid", f"{gdir}/{d}/{i:06d}.grid"))
    if not args.no_catalogue: objs.append(("catalogue", args.catalogue_key))
    return objs


def main(argv=None):
    ap = argparse.ArgumentParser(prog="preflight_bytes.py", description="Add up the stored sizes of the objects a grow run would download (HEAD only).")
    ap.add_argument("--base", required=True); ap.add_argument("--prediction", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--box", type=int, nargs=6, metavar=("Z0", "Y0", "X0", "Z1", "Y1", "X1")); ap.add_argument("--chunk", action="append"); ap.add_argument("--grid-dir"); ap.add_argument("--grid-box", action="store_true")
    ap.add_argument("--grid-slices"); ap.add_argument("--grid-list"); ap.add_argument("--catalogue-key", default="metadata.json"); ap.add_argument("--no-catalogue", action="store_true")
    ap.add_argument("--max-requests", type=int, default=1200); ap.add_argument("--body-cap", type=int, default=1_000_000); ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--allow-host", action="append", default=[]); ap.add_argument("--ledger"); ap.add_argument("--framing-bytes", type=int, default=FRAMING_BYTES_DEFAULT)
    try: a = ap.parse_args(argv)
    except SystemExit as e: return 2 if e.code else 0
    if not (a.box or a.chunk): print("usage error: give --box or --chunk", file=sys.stderr); return 2
    import netbudget_v21 as nb
    nb.LEDGER_NAME = "preflight"; nb.CAP_BYTES = a.body_cap; nb.LEDGER = a.ledger or os.path.join(tempfile.mkdtemp(prefix="preflight_"), "ledger.json"); nb.CACHE = os.path.join(os.path.dirname(nb.LEDGER), "cache")
    nb.ALLOWED_HOSTS.update(a.allow_host); base = a.base.rstrip("/"); res = dict(base=base, prediction=a.prediction, allow_list=sorted(nb.ALLOWED_HOSTS), objects=[], warnings=[], errors=[])
    def fail(msg):
        res["errors"].append(msg); json.dump(res, open(a.out, "w"), indent=1); print("REFUSED/FAILED:", msg, file=sys.stderr); return 1
    try:
        body = nb.fetch(f"{base}/{a.prediction.strip('/')}/0/.zarray", note="preflight .zarray", max_bytes=100_000, retries=1)
        if body is None: return fail("the prediction's level-0 .zarray is absent (404): check --base and --prediction")
        zarray = json.loads(body)
    except Exception as e: return fail(f"{type(e).__name__}: {str(e)[:200]}")
    try: objs = plan(a, zarray)
    except ValueError as e: print("usage error:", e, file=sys.stderr); return 2
    if 1 + len(objs) > a.max_requests: return fail(f"plan needs {1 + len(objs)} requests, over the request cap {a.max_requests}: nothing was requested beyond the .zarray")
    res["objects"].append(dict(object=f"{a.prediction.strip('/')}/0/.zarray", kind="array_metadata", size=len(body), source="GET body length", content_encoding=None))
    def one(item):
        kind, key = item; url = f"{base}/{key}"
        try: h = nb.head(url, note=f"preflight {kind}")
        except Exception as e: return dict(object=key, kind=kind, error=f"{type(e).__name__}: {str(e)[:160]}")
        return dict(object=key, kind=kind, status=h["status"], content_length=h["content_length"], content_encoding=h["content_encoding"])
    with ThreadPoolExecutor(max(1, a.workers)) as ex: rows = list(ex.map(one, objs))
    for r in rows:
        if "error" in r: return fail(f"{r['object']}: {r['error']}")
        if r["status"] == 200:
            if r["content_length"] is None: return fail(f"{r['object']}: HEAD answered 200 without a Content-Length: size unknown")
            enc = (r["content_encoding"] or "").strip().lower(); e = dict(object=r["object"], kind=r["kind"], size=r["content_length"], source="HEAD Content-Length", content_encoding=r["content_encoding"])
            if enc not in ("", "identity") and r["kind"] != "catalogue": res["warnings"].append(f"{r['object']}: served with Content-Encoding {enc}; Content-Length is the encoded size")
            res["objects"].append(e)
        elif r["status"] in (403, 404): res["objects"].append(dict(object=r["object"], kind=r["kind"], size=0, source=f"absent (HTTP {r['status']})", content_encoding=None))
        else: return fail(f"{r['object']}: unexpected HTTP status {r['status']}")
    present = [o for o in res["objects"] if not o["source"].startswith("absent")]; by = {}
    for o in res["objects"]: c = by.setdefault(o["kind"], dict(objects=0, present=0, bytes=0)); c["objects"] += 1; c["present"] += (not o["source"].startswith("absent")); c["bytes"] += o["size"]
    total = sum(o["size"] for o in res["objects"]); n_req = len(present) + FIXED_REQUESTS; margin = n_req * a.framing_bytes; led = json.load(open(nb.LEDGER))
    res.update(by_kind=by, total_object_bytes=total, estimated_requests_of_the_run=n_req, framing_bytes_per_request=a.framing_bytes, framing_margin_bytes=margin, total_with_margin_bytes=total + margin,
               preflight_cost=dict(requests=led["requests"], body_bytes_ledger=led["total_bytes"], note="HEAD responses have no body; headers and TLS framing are not in the ledger"),
               notes=["Sizes are STORED sizes as the server reports them. For an object served with Content-Encoding gzip (the catalogue is) Content-Length is the encoded size, which is what crosses the network when the client accepts gzip; the decoded copy on disk is larger.",
                      "A reader that caches DECODED chunks (some tools do) stores more bytes on disk than it receives; this total is a network estimate, not a disk estimate.",
                      f"The margin assumes {a.framing_bytes} bytes of headers and framing per request (measured once through an HTTPS proxy); the run's own request count is estimated as present objects + {FIXED_REQUESTS}."])
    json.dump(res, open(a.out, "w"), indent=1); print(json.dumps(dict(total_object_bytes=total, framing_margin_bytes=margin, total_with_margin_bytes=total + margin, objects=len(res["objects"]), present=len(present), warnings=len(res["warnings"]))))
    return 0


if __name__ == "__main__": sys.exit(main())
