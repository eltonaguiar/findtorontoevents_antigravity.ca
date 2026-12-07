#!/usr/bin/env python3
"""Mark + resolve theory_lab/paper_tracker/book.json → performance.json.

- MTM open legs
- Ensure stop/target/hold_hours when missing (ATR-based; CONTROL gets long hold)
- Close STOP / TARGET / TIME when hit (PAPER ONLY — not fills)
- Never invents quotes; never writes other agents' hub files
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.cost_readers import (  # noqa: E402
    COST_UNDECLARED, MissingCostError, clear_undeclared, mark_undeclared,
    net_after_cost, resolve_cost,
)

BOOK_NAME = "theory_lab/paper_tracker/book.json"
TRACK = ROOT / "theory_lab" / "paper_tracker"
ELIM = json.loads((ROOT / "theory_lab" / "ELIMINATION_CRITERIA.json").read_text())

# Scanner hold_hint was 3600s; CONTROL is a paired sleeve — do not TIME-churn it hourly.
DEFAULT_HOLD_H = 1.0
CONTROL_HOLD_H = 168.0  # 7d


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_ts(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def quote(symbol: str) -> tuple[float | None, str | None]:
    try:
        h = yf.Ticker(symbol).history(period="1d", interval="1m", auto_adjust=False)
        c = h.Close.dropna()
        if c.empty:
            h = yf.Ticker(symbol).history(period="5d", interval="1d", auto_adjust=False)
            c = h.Close.dropna()
        if c.empty:
            return None, "no_quote"
        return float(c.iloc[-1]), None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def atr_proxy(symbol: str, entry: float) -> float:
    """Simple ATR14 from 1h bars; fallback 1% of entry."""
    try:
        h = yf.Ticker(symbol).history(period="10d", interval="1h", auto_adjust=False)
        if h is None or len(h) < 15:
            return max(entry * 0.01, 1e-9)
        high, low, close = h["High"], h["Low"], h["Close"]
        prev = close.shift(1)
        tr = (high - low).to_frame("a")
        tr["b"] = (high - prev).abs()
        tr["c"] = (low - prev).abs()
        trv = tr.max(axis=1).dropna()
        if len(trv) < 14:
            return max(entry * 0.01, 1e-9)
        return float(trv.iloc[-14:].mean())
    except Exception:
        return max(entry * 0.01, 1e-9)


def ensure_brackets(leg: dict) -> dict:
    row = dict(leg)
    if row.get("status") != "OPEN":
        return row
    entry = float(row.get("entry") or 0)
    side = int(row.get("side") or 0)
    if not entry or side == 0:
        return row
    tid = row.get("theory_id") or ""
    if row.get("hold_hours") is None:
        row["hold_hours"] = CONTROL_HOLD_H if tid == "T-CONTROL-SPY" else DEFAULT_HOLD_H
        row["brackets_source"] = row.get("brackets_source") or "default_hold"
    if row.get("stop") is None or row.get("target") is None:
        atr = atr_proxy(row["symbol"], entry)
        cost_bps = float(row.get("cost_bps_rt") or 20)
        risk = max(2.0 * atr, 3.0 * (cost_bps / 10000.0) * entry)
        if side > 0:
            row["stop"] = entry - risk
            row["target"] = entry + 2.0 * risk
        else:
            row["stop"] = entry + risk
            row["target"] = entry - 2.0 * risk
        row["brackets_source"] = (row.get("brackets_source") or "") + "+atr"
        row["atr_used"] = atr
        row["risk_px"] = risk
    return row


def leg_cost_bps(row: dict, source: str = BOOK_NAME):
    """(cost_bps, provenance) for one book leg, or MissingCostError -- never 0."""
    return resolve_cost(row, source=source, row_id=row.get("theory_id"))


def maybe_close(row: dict, px: float, now: datetime) -> dict:
    if row.get("status") != "OPEN":
        return row
    entry = float(row["entry"])
    side = int(row["side"])
    stop = float(row["stop"])
    target = float(row["target"])
    hold_h = float(row["hold_hours"])
    opened = parse_ts(row.get("entry_at"))
    age_h = (now - opened).total_seconds() / 3600.0 if opened else 0.0
    hit = None
    if side > 0:
        if px <= stop:
            hit = "STOP"
        elif px >= target:
            hit = "TARGET"
    else:
        if px >= stop:
            hit = "STOP"
        elif px <= target:
            hit = "TARGET"
    if hit is None and age_h >= hold_h:
        hit = "TIME"
    if not hit:
        return row
    gross_pct = (px / entry - 1.0) * 100.0 * side
    # Raises MissingCostError when the leg never declared a cost: closing it at
    # zero would book a free round trip. The caller marks the leg and leaves it open.
    cost_bps, _prov = leg_cost_bps(row)
    net_pct = net_after_cost(gross_pct, cost_bps, row_id=row.get("theory_id"),
                             source=BOOK_NAME, where="close")
    notional = float(row.get("notional") or 1000)
    gross = side * (px / entry - 1.0) * notional
    cost = cost_bps * notional / 10000.0
    row.update(
        {
            "status": "CLOSED",
            "exit": px,
            "exit_px": px,
            "exit_reason": hit,
            "closed_at": now.isoformat(),
            "exit_at": now.isoformat(),
            "gross_pct": round(gross_pct, 6),
            "net_pct": round(net_pct, 6),
            "gross_pnl": gross,
            "cost": cost,
            "net_pnl": gross - cost,
            "held_h": round(age_h, 4),
            "mark": px,
            "marked_at": now.isoformat(),
            "tier": "LIVE_PAPER",
        }
    )
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", default=str(TRACK / "book.json"))
    ap.add_argument("--no-resolve", action="store_true", help="MTM only (legacy)")
    ap.add_argument("--no-sync-hub", action="store_true")
    args = ap.parse_args()
    book_path = Path(args.book)
    TRACK.mkdir(parents=True, exist_ok=True)
    if not book_path.exists():
        book = {"generated_at": now_iso(), "legs": [], "money": "PAPER_ONLY"}
        book_path.write_text(json.dumps(book, indent=2) + "\n")
    book = json.loads(book_path.read_text())
    legs = book.get("legs") or []
    now = datetime.now(timezone.utc)
    marked = []
    n_closed_now = 0
    cost_undeclared = []

    for leg in legs:
        st = leg.get("status")
        if st == "CLOSED":
            marked.append(leg)
            continue
        if st not in ("OPEN", "WATCH", None):
            marked.append(leg)
            continue
        row = ensure_brackets(leg) if st == "OPEN" and not args.no_resolve else dict(leg)
        px, err = quote(row["symbol"])
        if px is None:
            row["quote_error"] = err
            marked.append(row)
            continue
        if row.get("entry") is None or int(row.get("side") or 0) == 0 or row.get("status") == "WATCH":
            row["mark"] = px
            row["marked_at"] = now.isoformat()
            row["net_pnl"] = 0
            clear_undeclared(row)   # a WATCH/FLAT leg has no cost-derived number to mark
            marked.append(row)
            continue
        if not args.no_resolve:
            before = row.get("status")
            try:
                row = maybe_close(row, px, now)
            except MissingCostError as exc:
                # A close is a market fact; its net is cost-derived. Without a
                # declared cost the leg stays open and carries the marker.
                row["mark"] = px
                row["marked_at"] = now.isoformat()
                # Gross is a market fact and stays current; only cost/net are withheld.
                row["gross_pnl"] = (float(row.get("side") or 0) * (px / float(row["entry"]) - 1.0)
                                    * float(row.get("notional") or 1000))
                row["net_pnl"] = None
                mark_undeclared(row, exc)
                cost_undeclared.append(str(exc))
                marked.append(row)
                continue
            clear_undeclared(row)
            if before == "OPEN" and row.get("status") == "CLOSED":
                n_closed_now += 1
                marked.append(row)
                continue
        entry = float(row["entry"])
        side = int(row.get("side") or 1)
        notional = float(row.get("notional") or 1000)
        cost_bps = float(
            row.get("cost_bps_rt")
            or ELIM["cost_bps_rt_default"].get(row.get("asset_class", "EQUITY"), 20)
        )
        gross = side * (px / entry - 1.0) * notional
        cost = cost_bps * notional / 10000.0
        row.update(
            {
                "mark": px,
                "gross_pnl": gross,
                "cost": cost,
                "net_pnl": gross - cost,
                "marked_at": now.isoformat(),
            }
        )
        marked.append(row)

    # performance from closed + open
    by_theory: dict = {}
    for row in marked:
        key = (row.get("theory_id") or "UNKNOWN", row.get("mutation") or "base")
        b = by_theory.setdefault(
            key,
            {"n_open": 0, "n_closed": 0, "wins": 0, "gross": 0.0, "cost": 0.0,
             "net": 0.0, "n_cost_undeclared": 0},
        )
        if row.get("cost_status") == COST_UNDECLARED:
            # Gross is a market fact; cost and net are cost-derived. Counting the
            # leg as 0.0 in those sums would report an unpriced leg as free.
            b["n_cost_undeclared"] += 1
            b["gross"] += float(row.get("gross_pnl") or 0)
            if row.get("status") == "OPEN":
                b["n_open"] += 1
            elif row.get("status") == "CLOSED":
                b["n_closed"] += 1
            continue
        if row.get("status") == "OPEN":
            b["n_open"] += 1
            b["gross"] += float(row.get("gross_pnl") or 0)
            b["cost"] += float(row.get("cost") or 0)
            b["net"] += float(row.get("net_pnl") or 0)
            if float(row.get("net_pnl") or 0) > 0:
                b["wins"] += 1
        elif row.get("status") == "CLOSED":
            b["n_closed"] += 1
            b["gross"] += float(row.get("gross_pnl") or 0)
            b["cost"] += float(row.get("cost") or 0)
            b["net"] += float(row.get("net_pnl") or 0)
            if float(row.get("net_pct") or row.get("net_pnl") or 0) > 0:
                b["wins"] += 1

    perf = {
        "updated_at": now.isoformat(),
        "money": "PAPER_ONLY_NOT_MONEY_READY",
        "elimination_ref": "theory_lab/ELIMINATION_CRITERIA.json",
        "theories": [],
        "book_net_pnl": sum(
            float(x["net_pnl"])
            for x in marked
            if x.get("status") in ("OPEN", "CLOSED")
            and isinstance(x.get("net_pnl"), (int, float))
        ),
        "n_closed_this_run": n_closed_now,
        "cost_undeclared": {"n_legs": len(cost_undeclared),
                            "reasons": cost_undeclared},
    }
    for (tid, mut), b in sorted(by_theory.items()):
        status = "PAPER_ACTIVE"
        if b["n_cost_undeclared"]:
            status = COST_UNDECLARED
        elif b["n_closed"] == 0 and b["n_open"] >= 5 and b["net"] < 0:
            status = "HOLD_INSUFFICIENT_N"
        perf["theories"].append(
            {
                "theory_id": tid,
                "mutation": mut,
                "n_open": b["n_open"],
                "n_closed": b["n_closed"],
                "wins": b["wins"],
                "gross_pnl": b["gross"],
                "cost": b["cost"],
                "net_pnl": b["net"],
                "n_cost_undeclared": b["n_cost_undeclared"],
                "status": status,
                "kill_reason": None,
            }
        )

    book["legs"] = marked
    book["last_marked_at"] = perf["updated_at"]
    book_path.write_text(json.dumps(book, indent=2) + "\n")
    (TRACK / "performance.json").write_text(json.dumps(perf, indent=2) + "\n")
    out = {
        "updated_at": perf["updated_at"],
        "n_legs": len(marked),
        "n_closed_this_run": n_closed_now,
        "book_net_pnl": perf["book_net_pnl"],
        "n_cost_undeclared": len(cost_undeclared),
    }
    print(json.dumps(out, indent=2))

    if not args.no_sync_hub and (ROOT / "tools" / "theory_lab_sync_hub_submission.py").exists():
        subprocess.run([sys.executable, str(ROOT / "tools" / "theory_lab_sync_hub_submission.py")], check=False)
        if n_closed_now > 0:
            subprocess.run([sys.executable, str(ROOT / "tools" / "strategy_hub.py"), "--check"], check=False)
            subprocess.run([sys.executable, str(ROOT / "tools" / "strategy_hub.py")], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
