#!/usr/bin/env python3
"""Forward paper ledger for the gated short-variance trade. Rules registered BEFORE any entry.

WHY THIS EXISTS
---------------
Every result in the VRP work so far is a walk-forward backtest: the "out of sample" window is
2020-2026, which has already happened. That is not forward testing, and it cannot be, because the
outcomes were on disk before the models were written. The only honest forward evidence is a ticket
opened before its outcome exists.

So this file is deliberately almost empty: it holds rules and a ledger, and it will hold nothing else
until the sealed gate fires. Right now the gate is OFF (`gated_v2_trade: false` on the 2026-11-30
month-end ticket), so there are zero tickets and zero outcomes.

RULES (registered 2026-12-01, before any ticket exists - see RULES_REGISTERED_AT)
--------------------------------------------------------------------------------
  instrument   synthetic 1-month SPX variance swap, K = VIX^2, dealer spread 0.75 vol pts,
               vega notional 100,000, capital = 1.5 x K_eff x vega (loss if realised vol doubles).
               This is a MONITORING ledger: no listed product is traded, nothing is sized for real money.
  entry        at the last trading day of a month, only if the sealed V2 gate is on:
               vrp_pct >= 0.5 AND VIX < 30, where vrp = VIX - RV20 and vrp_pct is its trailing
               252-day percentile (min 120 observations). Identical to `var_swap_forward.main()`.
  size         13.65% of paper capital per ticket - the fraction from
               `research/VAR_SWAP_SIZING_2026-12-01.md` that holds the additive drawdown at -50%.
  TP           +50% of posted capital, marked daily on expected settlement (see MARKING below).
  SL           -50% of posted capital, same mark. Whichever is breached first closes the ticket at
               the mark; the remainder of the month is not re-entered.
  time stop    settle at expiry on realised variance if neither TP nor SL was hit.
  kill switch  two consecutive closed losses halt the ledger; no new ticket until a human resets it.

MARKING
-------
A variance swap has no exchange price, so the mark is the standard expected-settlement value:

  exp_var = (elapsed/T) * RV_to_date_annualised + (1 - elapsed/T) * VIX_now^2
  mark_per_vega = (K_eff^2 - exp_var) / (2 * K_eff)
  mark_pct_capital = mark_per_vega * vega / capital

`elapsed` counts trading days between entry and the as-of date; T is trading days to expiry. Both legs
of the blend are observable at the as-of date, so the mark is causal.

Usage
  python3 tools/research/varswap_paper_trade.py --check        # open a ticket if the gate is on
  python3 tools/research/varswap_paper_trade.py --mark         # mark open tickets, apply TP/SL
  python3 tools/research/varswap_paper_trade.py --status       # what is open, what closed
  python3 tools/research/varswap_paper_trade.py --mark --asof 2026-12-31

Outputs
  research/paper_trades_varswap.jsonl   append-only ticket and mark records
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import CAPITAL_MULT, SPREAD_BASE, month_ends  # noqa: E402
from vrp_forward import fetch  # noqa: E402

LEDGER = REPO / "research" / "paper_trades_varswap.jsonl"
RULES_REGISTERED_AT = "2026-12-01T03:00:00Z"
RULES_VERSION = "varswap-paper-v1"
VEGA = 100_000.0
SIZE_FRACTION = 0.1365
TP_PCT = 0.50
SL_PCT = -0.50
KILL_AFTER_CONSECUTIVE_LOSSES = 2


def _records() -> list[dict]:
    if not LEDGER.exists():
        return []
    out = []
    for line in LEDGER.read_text().splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def _append(rec: dict) -> None:
    with LEDGER.open("a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


def _state() -> tuple[list[dict], list[dict]]:
    """Tickets with their latest mark, split into open and closed."""
    recs = _records()
    tickets: dict[str, dict] = {}
    for r in recs:
        if r.get("kind") == "ticket":
            tickets[r["id"]] = dict(r, marks=[], status="open")
    for r in recs:
        if r.get("kind") == "mark" and r.get("id") in tickets:
            t = tickets[r["id"]]
            t["marks"].append(r)
            if r.get("closes"):
                t["status"] = "closed"
                t["closed_reason"] = r["closes"]
                t["closed_pct"] = r["mark_pct_capital"]
    open_t = [t for t in tickets.values() if t["status"] == "open"]
    closed_t = [t for t in tickets.values() if t["status"] == "closed"]
    return open_t, closed_t


def _series():
    px, vix = fetch("^GSPC"), fetch("^VIX")
    if px is None or vix is None:
        raise SystemExit("FATAL: ^GSPC or ^VIX unavailable")
    return px, vix


def gate_state(px: pd.Series, vix: pd.Series, asof: pd.Timestamp | None = None) -> dict:
    lr = np.log(px).diff()
    rv20 = lr.rolling(20).std() * math.sqrt(252) * 100
    df = pd.concat([vix.rename("vix"), rv20.rename("rv20")], axis=1, sort=True).dropna()
    df["vrp_past"] = df.vix - df.rv20
    df["vrp_pct"] = df.vrp_past.rolling(252, min_periods=120).rank(pct=True)
    if asof is not None:
        df = df[df.index <= asof]
    if not len(df):
        raise SystemExit("FATAL: no rows at or before the as-of date")
    row = df.iloc[-1]
    on = bool(row.vrp_pct >= 0.5 and row.vix < 30)
    return {"as_of": str(df.index[-1].date()), "vix": round(float(row.vix), 2),
            "rv20": round(float(row.rv20), 2), "vrp_past": round(float(row.vrp_past), 2),
            "vrp_pct": round(float(row.vrp_pct), 4), "gate_on": on}


def mark_ticket(t: dict, px: pd.Series, vix: pd.Series, asof: pd.Timestamp) -> dict | None:
    entry = pd.Timestamp(t["entry_date"])
    expiry = pd.Timestamp(t["expiry"])
    path = px[(px.index > entry) & (px.index <= min(asof, expiry))]
    if not len(path):
        return None
    lr = np.log(path / px.reindex(path.index).shift(1)).dropna()
    # include the entry close in the first return
    first = px[px.index <= entry]
    if len(first):
        lr = pd.concat([pd.Series([math.log(float(path.iloc[0]) / float(first.iloc[-1]))],
                                  index=[path.index[0]]), lr])
    elapsed = int(len(path))
    total = int(len(px[(px.index > entry) & (px.index <= expiry)]))
    if total <= 0:
        return None
    rv_td = float((lr ** 2).sum() * 252.0 / elapsed) if elapsed else float("nan")
    vix_now = float(vix.reindex([min(asof, expiry)]).ffill().iloc[0]) / 100.0
    frac = min(elapsed / total, 1.0)
    exp_var = frac * rv_td + (1 - frac) * (vix_now ** 2)
    k_eff = float(t["effective_variance_strike"]) ** 0.5
    mark_per_vega = (k_eff ** 2 - exp_var) / (2 * k_eff)
    mark_usd = mark_per_vega * VEGA
    mark_pct = mark_usd / float(t["capital_usd"])
    return {"kind": "mark", "id": t["id"], "as_of": str(min(asof, expiry).date()),
            "trading_days_elapsed": elapsed, "trading_days_total": total,
            "rv_to_date_annualised_pct": round(math.sqrt(max(rv_td, 0)) * 100, 2),
            "vix_now": round(vix_now * 100, 2),
            "expected_settlement_var": round(exp_var, 6),
            "mark_usd": round(mark_usd, 2), "mark_pct_capital": round(mark_pct, 4),
            "created_at": datetime.now(timezone.utc).isoformat()}


def cmd_check(asof: pd.Timestamp | None) -> int:
    px, vix = _series()
    g = gate_state(px, vix, asof)
    open_t, closed_t = _state()
    print(json.dumps(g, indent=1))
    if len(closed_t) >= KILL_AFTER_CONSECUTIVE_LOSSES:
        last_two = closed_t[-KILL_AFTER_CONSECUTIVE_LOSSES:]
        if all((t.get("closed_pct") or 0) < 0 for t in last_two):
            print(f"HALTED: {KILL_AFTER_CONSECUTIVE_LOSSES} consecutive losses; no new ticket")
            return 0
    if open_t:
        print(f"no ticket: {len(open_t)} already open ({open_t[0]['id']})")
        return 0
    if not g["gate_on"]:
        print("no ticket: gate is OFF (need vrp_pct >= 0.5 and VIX < 30)")
        return 0
    me = month_ends(px[px.index <= (asof or px.index.max())])
    if not len(me):
        print("no ticket: no month-end in range")
        return 0
    entry = me[-1]
    nxt = px.index[(px.index > entry)]
    if not len(nxt):
        print(f"no ticket: {entry.date()} is the last available close, expiry unknown")
        return 0
    expiry = nxt[min(len(nxt) - 1, 21)]
    k = float(vix.reindex([entry]).ffill().iloc[0]) / 100.0
    k_eff = k - SPREAD_BASE / 100.0
    cap = CAPITAL_MULT * k_eff * VEGA
    ticket = {
        "kind": "ticket", "id": f"PT-VARSWAP-{entry.strftime('%Y%m%d')}",
        "rules_version": RULES_VERSION, "rules_registered_at": RULES_REGISTERED_AT,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "structure": "short 1-month SPX variance swap (V2 gated)",
        "entry_date": str(entry.date()), "expiry": str(expiry.date()),
        "spot_at_signal": round(float(px[entry]), 2), "vix_at_signal": round(k * 100, 2),
        "variance_strike": round(k ** 2, 6),
        "dealer_spread_vol_pts": SPREAD_BASE,
        "effective_variance_strike": round(k_eff ** 2, 6),
        "effective_strike_vol_pct": round(k_eff * 100, 2),
        "vega_notional_usd": VEGA, "capital_usd": round(cap, 2),
        "size_fraction_of_paper_account": SIZE_FRACTION,
        "tp_pct_capital": TP_PCT, "sl_pct_capital": SL_PCT,
        "gate": {k2: g[k2] for k2 in ("vrp_pct", "vrp_past", "vix", "gate_on")},
        "status": "open",
    }
    _append(ticket)
    print(f"OPENED {ticket['id']} entry {ticket['entry_date']} expiry {ticket['expiry']} "
          f"K_eff {ticket['effective_strike_vol_pct']} vol  capital ${ticket['capital_usd']}")
    return 0


def cmd_mark(asof: pd.Timestamp | None) -> int:
    px, vix = _series()
    asof = asof or px.index.max()
    open_t, _ = _state()
    if not open_t:
        print("no open tickets to mark")
        return 0
    for t in open_t:
        m = mark_ticket(t, px, vix, asof)
        if m is None:
            print(f"{t['id']}: no prices since entry yet")
            continue
        if m["mark_pct_capital"] >= TP_PCT:
            m["closes"] = "take_profit"
        elif m["mark_pct_capital"] <= SL_PCT:
            m["closes"] = "stop_loss"
        elif pd.Timestamp(m["as_of"]) >= pd.Timestamp(t["expiry"]):
            m["closes"] = "settled_at_expiry"
        _append(m)
        print(f"{t['id']} {m['as_of']}: mark {m['mark_pct_capital']:+.2%} of capital "
              f"({m['trading_days_elapsed']}/{m['trading_days_total']} days, "
              f"RV {m['rv_to_date_annualised_pct']} vs K_eff {t['effective_strike_vol_pct']})"
              + (f"  -> CLOSED {m['closes']}" if m.get("closes") else ""))
    return 0


def cmd_status() -> int:
    open_t, closed_t = _state()
    print(f"rules {RULES_VERSION} registered {RULES_REGISTERED_AT}")
    print(f"open {len(open_t)}  closed {len(closed_t)}")
    for t in open_t:
        last = t["marks"][-1] if t["marks"] else None
        print(f"  OPEN   {t['id']} entry {t['entry_date']} expiry {t['expiry']} "
              f"K_eff {t['effective_strike_vol_pct']} "
              + (f"mark {last['mark_pct_capital']:+.2%}" if last else "no marks yet"))
    for t in closed_t:
        print(f"  CLOSED {t['id']} {t.get('closed_reason')} {t.get('closed_pct')}")
    if not open_t and not closed_t:
        print("  (empty: no ticket has been opened, so there is no forward evidence yet)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mark", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--asof", default=None)
    a = ap.parse_args()
    asof = pd.Timestamp(a.asof) if a.asof else None
    if a.check:
        return cmd_check(asof)
    if a.mark:
        return cmd_mark(asof)
    return cmd_status()


if __name__ == "__main__":
    raise SystemExit(main())
