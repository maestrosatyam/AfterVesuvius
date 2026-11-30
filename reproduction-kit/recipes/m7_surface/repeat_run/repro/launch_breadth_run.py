#!/usr/bin/env python3
"""Launcher of breadth run (hash-then-run), one launch per stage.

  launch_breadth_run.py --write-manifest                                       after the offline dry test passed: records the sha256 of every listed file
  launch_breadth_run.py --stage probe|run --out DIR --cap N [-- script args]   the real launch; --cap is required (no default)

Order: (1) every listed file must match BREADTH_RUN_MANIFEST.json (written only after the dry test passed), else REFUSED, before anything else;
(2) netbudget_v21.assert_real_run_env() (refuses test hosts) and the effective allow-list is recorded; (3) a second run in the same output
directory is refused; (4) reproduce_breadth_run.py runs inside rx_backstop (cap = 1.1 x the remaining budget + 50 MB, the SAME explicit cap number
as the module's cap, interval 0.5 s, interface eth0) in isolated mode; (5) launch_report.json records launcher and script hashes, IST stamps,
the module's ledger summary, the backstop report (paths reduced to base names) and the pass table.
Stand-in mode for the dry test only: --standin PORT (loopback server; NETBUDGET_TEST_HOSTS must be set by the caller).
"""
import datetime, hashlib, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
LISTED = ["reproduce_breadth_run.py", "launch_breadth_run.py", "dry_test_breadth_run.py", "ledger/netbudget_v21.py", "ledger/netbudget_suite.py",
          "ledger/netbudget_v21_test.py", "ledger/rx_backstop.py"]
MANIFEST = os.path.join(HERE, "BREADTH_RUN_MANIFEST.json")
BASE = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"


def ist():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d %H:%M:%S IST")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def hashes(d=HERE):
    return {f: sha(os.path.join(d, f)) for f in LISTED}


def verify(manifest=MANIFEST, d=HERE):
    if not os.path.exists(manifest):
        sys.exit("REFUSED: no manifest (the dry test has not passed)")
    m = json.load(open(manifest)); cur = hashes(d)
    if not m.get("dryrun_all_pass"):
        sys.exit("REFUSED: the offline dry test did not pass")
    for f, h in m["hashes"].items():
        if cur.get(f) != h:
            sys.exit(f"REFUSED: {f} differs from the manifest")
    return m


def base_names(x):
    if isinstance(x, str):
        return os.path.basename(x) if x.startswith("/") else x
    if isinstance(x, list):
        return [base_names(i) for i in x]
    if isinstance(x, dict):
        return {k: base_names(v) for k, v in x.items()}
    return x


def scrub_paths(t):
    """Absolute paths in captured output are reduced to base names (the backstop prints its report, with the command, to stdout)."""
    return re.sub(r"(?:/[\w.+\-]+){2,}", lambda m: os.path.basename(m.group(0)), t)


def pass_table(obs, rep, cap):
    led = obs.get("net", {}).get("bytes", 0); ratio = rep.get("interface_over_ledger")
    return [dict(check="ledger total within the explicit cap", passed=led <= cap, ledger=led, cap=cap),
            dict(check="backstop did not kill the run", passed=not rep.get("killed")),
            dict(check="interface delta / ledger growth between 1.00 and 1.15 (reported; refusals and small runs inflate it)", passed=ratio is not None and 1.0 <= ratio <= 1.15, ratio=ratio,
                 interface_delta=rep.get("interface_delta_bytes"), ledger_growth=rep.get("ledger_growth_bytes"))]


def run(out, cap, script_args, stage="probe", standin_port=None, iface="eth0", manifest=MANIFEST, d=HERE):
    m = verify(manifest, d)                                            # (1) before anything else
    sys.path.insert(0, os.path.join(d, "ledger")); import netbudget_v21 as nb
    eff = None
    if not standin_port:
        eff = nb.assert_real_run_env()                                 # (2) raises if NETBUDGET_TEST_HOSTS is set or the allow-list was widened
    os.makedirs(out, exist_ok=True)
    ledger = os.path.join(out, f"net_ledger_breadth_{stage}.json"); rep_raw = os.path.join(out, "rx_backstop_raw.json"); rep_out = os.path.join(out, "rx_backstop_report.json")
    launch_path = os.path.join(out, "launch_report.json")
    if os.path.exists(ledger) or os.path.exists(launch_path):
        sys.exit("REFUSED: a ledger or launch report exists in the output directory: one run per directory")   # (3)
    env = dict(os.environ)
    child = [sys.executable, "-I", os.path.join(d, "reproduce_breadth_run.py"), "--stage", stage, "--out", out, "--cap", str(cap)] + script_args
    if standin_port:
        child += ["--standin", "--base", f"http://127.0.0.1:{standin_port}"]
    cmd = [sys.executable, os.path.join(d, "ledger", "rx_backstop.py"), "--remaining-budget", str(cap), "--iface", iface, "--interval", "0.5",
           "--ledger", ledger, "--report", rep_raw, "--"] + child
    t0 = ist(); w0 = time.time(); p = subprocess.run(cmd, env=env, capture_output=True, text=True); wall = time.time() - w0
    rep = json.load(open(rep_raw)) if os.path.exists(rep_raw) else {}
    if os.path.exists(rep_raw):
        os.remove(rep_raw)
    rep = base_names(rep); json.dump(rep, open(rep_out, "w"), indent=1)
    obs_path = os.path.join(out, "observed.json"); obs = json.load(open(obs_path)) if os.path.exists(obs_path) else {}
    rec = dict(stage=stage, launcher_sha256=sha(__file__), manifest_hashes=m["hashes"], manifest_stamp=m.get("stamp"), effective_allow_list=eff, standin=bool(standin_port),
               cap_bytes=cap, started=t0, ended=ist(), wall_s=round(wall, 1), exit_code=p.returncode, backstop=rep,
               script_outcome=obs.get("outcome"), ledger_bytes=obs.get("net", {}).get("bytes"), pass_table=pass_table(obs, rep, cap),
               child_stdout_tail=scrub_paths(p.stdout[-800:]), child_stderr_tail=scrub_paths(p.stderr[-300:]))
    json.dump(rec, open(launch_path, "w"), indent=1, default=str)
    print(json.dumps({"exit_code": p.returncode, "outcome": obs.get("outcome") if not isinstance(obs.get("outcome"), dict) else {k: v for k, v in obs["outcome"].items() if not k.endswith("_info")}}))
    return p.returncode


def main(argv):
    if "--write-manifest" in argv:
        dr = json.load(open(os.path.join(HERE, "dry_result_breadth_run.json")))
        json.dump(dict(dryrun_all_pass=dr["all_pass"], hashes=hashes(), stamp=ist()), open(MANIFEST, "w"), indent=1)
        print("manifest written", dr["all_pass"]); return 0
    rest = []
    if "--" in argv:
        i = argv.index("--"); argv, rest = argv[:i], argv[i + 1:]
    opts = dict(zip(argv[::2], argv[1::2]))
    if "--out" not in opts or "--cap" not in opts or opts.get("--stage") not in ("probe", "run"):
        print(__doc__); return 2
    return run(opts["--out"], int(opts["--cap"]), rest, stage=opts["--stage"], standin_port=opts.get("--standin"), iface=opts.get("--iface", "eth0"))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
