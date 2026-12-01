#!/usr/bin/env python3
"""Panel keeper: refresh audit2 per-class panel when the ledger is stale.

Runs every 10 minutes from cron (not a while-loop). Flock-guarded by the caller.
Only rebuilds when audit3_ledger.json is older than --max-age-min; writes a JSON
status line. Never edits code or publishes.
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default=str(ROOT/"audit_dashboard/data/audit3_ledger.json"))
    ap.add_argument("--payload", default=str(ROOT/"audit_dashboard/data/dashboard_data.json"))
    ap.add_argument("--rows", default=str(ROOT/"audit_dashboard/data/resolved_closed_picks_net.json"))
    ap.add_argument("--max-age-min", type=int, default=15)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    ledger, payload, rows = Path(a.ledger), Path(a.payload), Path(a.rows)
    age_min = (time.time() - ledger.stat().st_mtime)/60 if ledger.exists() else 10**9
    status = {"ledger": str(ledger), "exists": ledger.exists(), "age_min": round(age_min, 1),
              "max_age_min": a.max_age_min, "action": "none"}
    if a.check:
        print(json.dumps(status)); return 0 if age_min <= a.max_age_min else 2
    if age_min > a.max_age_min:
        cmd = [sys.executable, str(ROOT/"tools/build_audit2_per_class_panel.py"),
               "--ledger", str(ledger), "--payload", str(payload)]
        if rows.exists(): cmd += ["--rows", str(rows)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        status.update(action="rebuilt", returncode=r.returncode,
                      stderr=(r.stderr or "")[-400:], stdout=(r.stdout or "")[-400:])
    else:
        status["action"] = "fresh"
    print(json.dumps(status))
    return 0 if status.get("returncode", 0) == 0 else 1

if __name__ == "__main__":
    raise SystemExit(main())
