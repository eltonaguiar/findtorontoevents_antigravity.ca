#!/usr/bin/env python3
"""Pause / restore opencode's short-interval automations.

Why: opencode runs scheduled automations inside its background service. Two of them
(``gha-monitor-extract`` every 30 min, ``gha-review-wakeup`` every 60 min) kept a
session warm and grew ``opencode.db`` with nobody watching — 96 and 48 runs
respectively by 2026-12-10. There is no CLI subcommand for automations
(``opencode --help``: upgrade, uninstall, acp, api, debug, auth, mcp, plugin,
models, stats, mini, run, session, service), so the automation table in
``opencode.db`` is the only control surface.

Runbook: ``updates/2026-12-10-opencode-automations-runbook.md``

SAFETY: stop the service first, otherwise it can write a cached row back over the
update::

    opencode service stop
    python bin/opencode-pause-automations.py --pause
    opencode service start

Usage:
  --pause    record current state, then set status=paused and clear next_due
  --restore  put the recorded status back
  --status   read-only: show the tracked automations and how many are active
"""
import json
import os
import sqlite3
import sys
import time

DB = os.path.expanduser(r"~/.local/share/opencode/opencode.db")
STATE = os.path.expanduser(r"~/.config/opencode/automations-before.json")
TARGETS = ("gha-monitor-extract", "gha-review-wakeup")
COLS = ("id", "name", "status", "run_count", "next_due_at", "last_run_at", "trigger")


def rows(cur, names):
    q = "select %s from automation where name in (%s)" % (",".join(COLS), ",".join("?" * len(names)))
    out = []
    for r in cur.execute(q, names):
        rec = dict(zip(COLS, r))
        trig = rec.get("trigger")
        if trig:
            try:
                rec["interval"] = json.loads(trig).get("every", "")
            except Exception:
                rec["interval"] = ""
        out.append(rec)
    return out


def show(title, cur, names=TARGETS):
    print(f"\n{title}")
    for r in rows(cur, names):
        print(f"  {r['name']:<22} status={str(r['status']):<8} runs={r['run_count']:<4} "
              f"interval={r.get('interval',''):<14} next_due={r['next_due_at']}")
    total = cur.execute("select count(*) from automation where status='active'").fetchone()[0]
    print(f"  active automations total: {total}")


def main() -> int:
    if not os.path.exists(DB):
        print(f"missing db: {DB}")
        return 2
    action = next((a for a in ("--pause", "--restore", "--status") if a in sys.argv), "--status")
    con = sqlite3.connect(DB, timeout=20)
    cur = con.cursor()

    if action == "--status":
        show("TRACKED", cur)
        return 0

    if action == "--restore":
        if not os.path.exists(STATE):
            print(f"no saved state at {STATE} — nothing to restore")
            return 2
        with open(STATE, encoding="utf-8") as f:
            before = json.load(f)
        for rec in before:
            cur.execute("update automation set status=? where id=?", (rec["status"], rec["id"]))
            print(f"restored {rec['name']}: {rec['status']}")
        con.commit()
        show("TRACKED (after restore)", cur)
        return 0

    before = rows(cur, TARGETS)
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(before, f, indent=2)
    print(f"saved pre-change state -> {STATE}")
    show("BEFORE", cur)

    for rec in before:
        cur.execute("update automation set status='paused', next_due_at=null where id=?", (rec["id"],))
        print(f"paused: {rec['name']} (was next_due={rec['next_due_at']})")
    con.commit()

    show(f"AFTER (epoch ms {int(time.time()*1000)})", cur)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
