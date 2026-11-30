#!/usr/bin/env python3
"""Independent backstop: runs a command in its own process group and samples the interface receive counter (/proc/net/dev); if the counter's delta since the
start passes the cap, the whole process group is killed. Reports BOTH numbers (interface delta and the shared ledger's growth during the run), their ratio and
whether it is in the expected 1.00-1.10 range. It does not depend on the ledger code; it over-counts (headers, TLS, other traffic on the interface) and is not a strict cap:
the overshoot is download rate x sampling interval.

Settings:
  * interval <= 0.5 s when the cap is >= 100 MB (clamped and reported if a larger value is given);
  * the cap is 1.1 x the ledger's REMAINING budget at launch + 50 MB: pass --ledger PATH --from-ledger (reads cap_bytes - total_bytes from the ledger file at the start,
    so a resume passes what is left, not the original cap), or --remaining-budget N; --cap N sets a literal cap (tests);
  * after every run, report interface delta / ledger growth (expected 1.00-1.10 for large reads; explain any other ratio in the run report).

  rx_backstop.py (--cap N | --remaining-budget N | --ledger PATH --from-ledger) [--iface eth0] [--interval 0.5] [--ledger PATH] [--report out.json] -- command args...
Exit status: the command's, or 97 if the backstop killed it."""
import os, sys, json, time, signal, subprocess, argparse
MARGIN, SLACK = 1.1, 50_000_000
def read_rx(iface, path="/proc/net/dev"):
    for line in open(path):
        name, _, rest = line.partition(":")
        if rest and name.strip() == iface: return int(rest.split()[0])
    raise SystemExit(f"interface {iface} not found in {path}")
def ledger_state(path):
    """(total_bytes, cap_bytes) of the ledger file; (0, None) if a path is given but the ledger does not exist yet (a fresh ledger starts at 0); (None, None) if no path."""
    if path and os.path.exists(path): d = json.load(open(path)); return d.get("total_bytes", 0), d.get("cap_bytes")
    return (0, None) if path else (None, None)
def backstop_cap(remaining): return int(MARGIN * remaining + SLACK)
def main(argv=None, devpath="/proc/net/dev"):
    ap = argparse.ArgumentParser(); ap.add_argument("--cap", type=int); ap.add_argument("--remaining-budget", type=int); ap.add_argument("--from-ledger", action="store_true")
    ap.add_argument("--iface", default="eth0"); ap.add_argument("--interval", type=float, default=0.5); ap.add_argument("--ledger"); ap.add_argument("--report"); ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv); cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    if not cmd: raise SystemExit("no command")
    led0, ledcap = ledger_state(a.ledger)
    if sum(x is not None and x is not False for x in (a.cap, a.remaining_budget, a.from_ledger or None)) != 1: raise SystemExit("give exactly one of --cap, --remaining-budget, --from-ledger")
    if a.from_ledger:
        if led0 is None or ledcap is None: raise SystemExit("--from-ledger needs --ledger PATH of an existing ledger")
        remaining = ledcap - led0; cap = backstop_cap(remaining); basis = f"ledger remaining {remaining}"
    elif a.remaining_budget is not None: cap = backstop_cap(a.remaining_budget); basis = f"remaining budget {a.remaining_budget}"
    else: cap = a.cap; basis = "literal --cap"
    interval = a.interval; clamped = False
    if cap >= 100_000_000 and interval > 0.5: interval = 0.5; clamped = True
    rx0 = read_rx(a.iface, devpath); t0 = time.time(); p = subprocess.Popen(cmd, start_new_session=True); killed = False; peak = 0
    while p.poll() is None:
        d = read_rx(a.iface, devpath) - rx0; peak = max(peak, d)
        if d > cap:
            killed = True
            try: os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError: pass
            time.sleep(1.0)
            if p.poll() is None:
                try: os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError: pass
            p.wait(); break
        time.sleep(interval)
    d_end = read_rx(a.iface, devpath) - rx0; led1, _ = ledger_state(a.ledger); growth = None if led0 is None or led1 is None else led1 - led0
    ratio = (d_end / growth) if growth else None
    rep = dict(iface=a.iface, backstop_cap=cap, cap_basis=basis, interval_s=interval, interval_clamped=clamped, interface_delta_bytes=d_end, peak_delta_seen=peak, ledger_total_start=led0, ledger_total_end=led1,
               ledger_growth_bytes=growth, interface_over_ledger=None if ratio is None else round(ratio, 4), ratio_in_expected_range=None if ratio is None else bool(1.0 <= ratio <= 1.10),
               ratio_note=None if ratio is None or 1.0 <= ratio <= 1.10 else "ratio outside 1.00-1.10: explain in the run report (small runs inflate it; a large ratio on a large read suggests uncounted bytes)",
               killed=killed, rc=p.returncode, seconds=round(time.time() - t0, 2), cmd=cmd)
    if a.report: json.dump(rep, open(a.report, "w"), indent=1)
    print(json.dumps(rep)); return 97 if killed else (p.returncode or 0)
if __name__ == "__main__": sys.exit(main())
