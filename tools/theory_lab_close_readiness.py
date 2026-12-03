#!/usr/bin/env python3
"""Close-path readiness for theory_lab/paper_tracker (PAPER ONLY).

Exit 0 if no OPEN legs, or every OPEN leg has stop+target+hold_hours.
Exit 1 if any OPEN leg is missing exit brackets (cannot auto-resolve).
Exit 2 if book/submission unreadable.
Never closes positions. Never invents trades.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT / "theory_lab" / "paper_tracker" / "book.json"
SUB = ROOT / "docs" / "strategy_hub" / "submissions" / "cursor-composer-theorylab.json"
BRACKET_KEYS = ("stop", "target", "hold_hours")


def evidence_n(s):
    """A submission's closed-trade count from whichever shape it was written in.

    `evidence.n` is the field the protocol names, but a submission that only
    appended `evidence.trades[]` (and never recomputed `n`) would otherwise read
    as zero closed trades. Read the ledger length too, so a row is not counted as
    empty because of the shape it happens to use.
    """
    ev = s.get("evidence") or {}
    n = ev.get("n")
    if n is None:
        n = len(ev.get("trades") or []) or None
    if n is None:
        n = s.get("n")
    return int(n or 0)


def main() -> int:
    if not BOOK.exists():
        print("ERROR missing", BOOK)
        return 2
    book = json.loads(BOOK.read_text())
    legs = book.get("legs") or []
    opens = [l for l in legs if l.get("status") == "OPEN"]
    closed = [l for l in legs if l.get("status") == "CLOSED"]
    watch = [l for l in legs if l.get("status") == "WATCH"]

    missing = []
    for leg in opens:
        lack = [k for k in BRACKET_KEYS if leg.get(k) is None]
        if lack:
            missing.append(
                {
                    "theory_id": leg.get("theory_id"),
                    "symbol": leg.get("symbol"),
                    "missing": lack,
                    "entry_at": leg.get("entry_at"),
                }
            )

    hub_n = None
    if SUB.exists():
        sub = json.loads(SUB.read_text())
        hub_n = sum(evidence_n(s) for s in sub.get("strategies") or [])

    report = {
        "book": str(BOOK),
        "last_marked_at": book.get("last_marked_at"),
        "n_open": len(opens),
        "n_closed": len(closed),
        "n_watch": len(watch),
        "hub_evidence_n_sum": hub_n,
        "open_missing_brackets": missing,
        "paper_mark_closes": True,
        "note": "theory_lab_paper_mark.py resolves STOP/TARGET/TIME when brackets present",
    }
    print(json.dumps(report, indent=2))
    if missing:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
