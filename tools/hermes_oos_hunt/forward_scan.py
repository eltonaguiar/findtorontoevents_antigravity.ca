#!/usr/bin/env python3
"""forward_scan.py - OOS-hunt forward signal scanner.

Evaluates the live hunt strategies (R2_best_six_months, R18_crypto_monthly_rp_mom,
R13_meme_rev) on the LATEST CLOSED cached daily bar and emits a FORWARD signal row
per fired signal into forward_book.json.

Conventions (mirror engine/candidates so forward picks are apples-to-apples):
  * signals are computed on FINISHED bars only; entry fills at the NEXT bar open
  * per-class cost floors come from candidates.COST (reported, not applied to signals)
  * idempotent: a (strategy, symbol) pair that already has an OPEN FORWARD row in
    the book is never re-emitted (dedupe); the book is left byte-identical when no
    new non-duplicate signal fires

Real data only - no synthetic fills. entry_px_est is the latest closed bar's close
(the best available proxy for the next bar's open); entry_expected_open is the next
session date estimate.
"""
import os
import sys
import json
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pandas as pd  # noqa: E402
from engine import get_series, sma, rsi  # noqa: E402
from candidates import COST  # noqa: E402

BOOK = os.path.join(HERE, "forward_book.json")

STRATS = {
    "R2_best_six_months": {
        "cls": "EQUITY",
        "syms": ["SPY", "QQQ", "DIA", "IWM", "EFA", "EEM"],
    },
    "R18_crypto_monthly_rp_mom": {
        "cls": "CRYPTO",
        "syms": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"],
        "look": 90,
    },
    "R13_meme_rev": {
        "cls": "MEMECOIN",
        "syms": ["DOGEUSDT", "SHIBUSDT", "PEPEUSDT"],
    },
}

WINDOW_MONTHS = {11, 12, 1, 2, 3, 4}


def next_session_est(d):
    """Next weekday after d (holiday-blind estimate of next session)."""
    d = d + datetime.timedelta(days=1)
    while d.weekday() >= 5:  # Sat=5, Sun=6
        d += datetime.timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def eval_r2(df):
    """Calendar Nov-Apr window active on the latest closed bar -> LONG."""
    if df.index[-1].month in WINDOW_MONTHS:
        return ("LONG", "calendar: Nov-Apr window active")
    return None


def eval_r18(df, look=90):
    """Monthly risk-parity momentum: emit on the LAST closed bar of a month only."""
    idx = df.index
    last = idx[-1]
    # Binance daily bars are dense (all calendar days), so the month's final
    # session is simply the last calendar day of the month. Emit only then.
    if last.day != last.days_in_month:
        return None  # not a month-end bar - no monthly decision today
    c = df["Close"]
    if len(c) < look + 30:
        return None
    mom = c.iloc[-1] / c.iloc[-1 - look] - 1.0
    vol = c.iloc[-31:-1].std()
    if mom > 0 and vol > 0:
        return ("LONG", f"month-end RP momentum score={mom/vol:.3f}")
    return None


def eval_r13(df):
    """RSI14<25 AND close<50dSMA on the latest closed bar -> LONG reversion."""
    c = df["Close"]
    r = rsi(c).iloc[-1]
    s50 = sma(c, 50).iloc[-1]
    if pd.isna(r) or pd.isna(s50):
        return None
    if r < 25 and c.iloc[-1] < s50:
        return ("LONG", f"RSI14={r:.1f}<25 & below50dSMA")
    return None


EVAL = {
    "R2_best_six_months": eval_r2,
    "R18_crypto_monthly_rp_mom": eval_r18,
    "R13_meme_rev": eval_r13,
}


def main():
    fb = json.load(open(BOOK, encoding="utf-8"))
    picks = fb.setdefault("picks", [])

    # open FORWARD positions already in the book (the dedupe key set)
    open_keys = {
        (p.get("strategy"), p.get("symbol"))
        for p in picks
        if p.get("kind") == "FORWARD" and p.get("status") == "OPEN"
    }

    summary = []
    dup = []
    new = []
    new_rows = []

    for strat, spec in STRATS.items():
        cls = spec["cls"]
        cost = COST.get(cls, 0)
        for sym in spec["syms"]:
            df = get_series(cls, sym)
            if df is None:
                summary.append(f"FORWARD {strat} {sym} MISSING_DATA (no cached bars)")
                continue
            sig_date = df.index[-1].strftime("%Y-%m-%d")
            sig = EVAL[strat](df)
            if sig is None:
                summary.append(f"FORWARD {strat} {sym} NO_SIGNAL asof={sig_date}")
                continue
            side, rule = sig
            key = (strat, sym)
            row = {
                "strategy": strat,
                "asset_class": cls,
                "symbol": sym,
                "side": side,
                "status": "OPEN",
                "kind": "FORWARD",
                "entry_bar_date": sig_date,
                "signal_date": sig_date,
                "entry_expected_open": next_session_est(df.index[-1]) + " (approx next session open)",
                "entry_px_est": float(df["Close"].iloc[-1]),
                "rule": rule,
                "signal": rule,
                "cost_bps_rt": cost,
                "source": f"live cached bars as of {sig_date}",
            }
            if key in open_keys:
                dup.append(f"{strat}/{sym}")
                summary.append(f"FORWARD {strat} {sym} {side} DUP (already open) asof={sig_date}")
            else:
                new.append(f"{strat}/{sym}")
                new_rows.append(row)
                summary.append(
                    f"FORWARD {strat} {sym} {side} NEW signal_date={sig_date} "
                    f"entry_open~{row['entry_expected_open']} entry_px_est={row['entry_px_est']:.6g}"
                )

    before = len(picks)
    if new_rows:
        picks.extend(new_rows)
        json.dump(fb, open(BOOK, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    after = len(picks)

    unchanged = (len(new_rows) == 0)
    summary.append(
        f"SCAN_OK strategies={len(STRATS)} new={len(new)} dup={len(dup)} "
        f"book_picks={before}->{after} book_unchanged={unchanged}"
    )
    print("\n".join(summary))

    return {
        "source": "live cached ooshunt daily bars",
        "script_path": os.path.abspath(__file__),
        "ran_ok": True,
        "summary_lines": summary,
        "duplicates_skipped": dup,
        "newly_opened_signals": new,
        "forward_book_picks_after": after,
        "verification": (
            f"evaluated on latest closed bars; book {'unchanged' if unchanged else 'updated with ' + str(len(new_rows)) + ' new row(s)'}; "
            f"rerun idempotent (dup keys stable)"
        ),
    }


if __name__ == "__main__":
    main()
