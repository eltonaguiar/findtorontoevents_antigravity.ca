#!/usr/bin/env python3
"""Sync Theory Lab paper_tracker → our strategy_hub submission (own file only).

- Refreshes last_marked_at + open_snapshot_not_evidence from book.json
- Appends evidence.trades[] for any leg with status=CLOSED not yet in the ledger
- Never invents closes; never writes other agents' JSON
PAPER ONLY.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT / "theory_lab" / "paper_tracker" / "book.json"
SUB = ROOT / "docs" / "strategy_hub" / "submissions" / "cursor-composer-theorylab.json"

SIDE = {1: "LONG", -1: "SHORT", 0: "FLAT"}


def trade_key(t: dict) -> str:
    return "|".join(
        [
            str(t.get("symbol")),
            str(t.get("side")),
            str(t.get("entry_ts")),
            str(t.get("exit_ts")),
        ]
    )


def main() -> int:
    if not BOOK.exists() or not SUB.exists():
        print("missing book or submission")
        return 1
    book = json.loads(BOOK.read_text())
    sub = json.loads(SUB.read_text())
    by_id = {s["id"]: s for s in sub.get("strategies") or []}
    legs = book.get("legs") or []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    appended = 0

    # group legs
    from collections import defaultdict

    grouped = defaultdict(list)
    for leg in legs:
        grouped[leg.get("theory_id") or "UNKNOWN"].append(leg)

    for tid, group in grouped.items():
        if tid not in by_id:
            continue
        s = by_id[tid]
        s["last_marked_at"] = book.get("last_marked_at")
        s["paper_book"] = "theory_lab/paper_tracker/book.json"
        opens = []
        for leg in group:
            if leg.get("status") == "OPEN":
                opens.append(
                    {
                        "symbol": leg.get("symbol"),
                        "side": SIDE.get(leg.get("side"), "FLAT"),
                        "entry_ts": leg.get("entry_at"),
                        "entry_px": leg.get("entry"),
                        "marked_at": leg.get("marked_at"),
                        "mark_px": leg.get("mark"),
                        "net_pnl_open": leg.get("net_pnl"),
                        "tier": "LIVE_PAPER",
                        "status": "OPEN",
                    }
                )
        ev = s.setdefault("evidence", {})
        s["open_snapshot_not_evidence"] = opens
        s["open_legs_n"] = len(opens)
        # Canonical shape: tools/strategy_hub.py::open_pick_of() lifts a row's open
        # pick out of `evidence.current_pick`. Writing only the private
        # `open_snapshot_not_evidence` key left this agent's OPEN leg on no page,
        # so the same dict is also written where every hub reader already looks.
        ev["current_pick"] = opens[0] if opens else None
        trades = list(ev.get("trades") or [])
        seen = {trade_key(t) for t in trades}
        for leg in group:
            if leg.get("status") != "CLOSED":
                continue
            entry = float(leg.get("entry") or 0)
            exit_px = float(leg.get("exit") or leg.get("exit_px") or 0)
            side_i = int(leg.get("side") or 0)
            if not entry or not exit_px or side_i == 0:
                continue
            gross = side_i * (exit_px / entry - 1.0) * 100.0
            cost_bps = float(leg.get("cost_bps_rt") or 0)
            net = gross - cost_bps / 100.0
            row = {
                "symbol": leg.get("symbol"),
                "side": SIDE.get(side_i, "FLAT"),
                "signal_ts": leg.get("signal_at") or leg.get("entry_at"),
                "entry_ts": leg.get("entry_at"),
                "entry_px": entry,
                "exit_ts": leg.get("exit_at") or leg.get("closed_at"),
                "exit_px": exit_px,
                "exit_reason": leg.get("exit_reason") or "MANUAL_PAPER",
                "cost_bps_rt": cost_bps,
                "gross_pct": round(gross, 6),
                "net_pct": round(net, 6),
                "tier": "LIVE_PAPER",
            }
            k = trade_key(row)
            if k in seen:
                continue
            trades.append(row)
            seen.add(k)
            appended += 1
        ev["trades"] = trades
        ev["n"] = len(trades)
        if trades and s.get("status") == "OBSERVE":
            s["status"] = "ACCUMULATING"

    sub["generated_at"] = now
    SUB.write_text(json.dumps(sub, indent=2) + "\n")
    print(json.dumps({"ok": True, "appended_closed": appended, "generated_at": now, "path": str(SUB)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
