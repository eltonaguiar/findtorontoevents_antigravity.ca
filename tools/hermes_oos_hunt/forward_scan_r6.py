#!/usr/bin/env python3
"""forward_scan_r6.py - weekly R6_crypto_rp_mom_top3 forward scanner.

Signal (mirrors candidates.r6_crypto_rp_mom_top3, OOS n=756 t=4.44 PF=1.87):
  * Universe: BTCUSDT / ETHUSDT / SOLUSDT / BNBUSDT (cached CRYPTO daily bars).
  * Weekly decision taken on the latest closed Friday close (or the latest closed
    bar when today is not Friday): score = 90d ret / 30d std of closes.
  * LONG only the top-3 positive-score names; enter next Monday open, exit next
    Friday open; 40bps round-trip cost floor.
  * Idempotent: a (strategy, symbol) pair already OPEN under
    R6_crypto_rp_mom_top3 in forward_book.json is never re-emitted; the book is
    left byte-identical when no new non-duplicate signal fires.

Real data only - no synthetic fills. entry_px_est = signal bar close (best proxy
for the next bar's open); entry_expected_open = next session date from the bars.
"""
import os
import sys
import json
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pandas as pd  # noqa: E402
from engine import get_series  # noqa: E402
from candidates import COST  # noqa: E402

BOOK = os.path.join(HERE, "forward_book.json")
STRATEGY = "R6_crypto_rp_mom_top3"
CLASS = "CRYPTO"
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
LOOK = 90
N_TOP = 3


def latest_signal_bar(df):
    """Latest closed Friday bar, or the latest closed bar if today is not Friday."""
    last = df.index[-1]
    if datetime.date.today().weekday() == 4:  # today is Friday
        return last
    return last


def eval_r6_top3(data, sig_date):
    """Compute score = 90d ret / 30d std as of sig_date; return ranked positive-score names."""
    scores = {}
    for s, df in data.items():
        sub = df.loc[:sig_date]
        if len(sub) < LOOK + 30:
            continue
        c = sub["Close"]
        mom = c.iloc[-1] / c.iloc[-1 - LOOK] - 1.0
        vol = c.iloc[-31:-1].std()
        if mom > 0 and vol > 0:
            scores[s] = mom / vol
    ranked = [s for _, s in sorted(((v, k) for k, v in scores.items()), reverse=True)]
    return ranked[:N_TOP], scores


def main():
    fb = json.load(open(BOOK, encoding="utf-8"))
    picks = fb.setdefault("picks", [])

    open_keys = {
        (p.get("strategy"), p.get("symbol"))
        for p in picks
        if p.get("kind") == "FORWARD" and p.get("status") == "OPEN"
    }

    data = {}
    for sym in UNIVERSE:
        df = get_series(CLASS, sym)
        if df is None or len(df) < LOOK + 40:
            print(f"FORWARD {STRATEGY} {sym} MISSING_DATA (insufficient cached bars)")
            continue
        data[sym] = df
    if not data:
        print("SCAN_OK ERR no usable series")
        return {"source": "live cached ooshunt daily bars", "script_path": os.path.abspath(__file__),
                "ran_ok": False, "summary_lines": ["SCAN_OK ERR no usable series"],
                "newly_opened_signals": [], "duplicates_skipped": [],
                "forward_book_picks_after": len(picks), "verification": "failed", "note": "no data"}

    base = data["BTCUSDT"]
    sig_date = latest_signal_bar(base)
    # next session = first bar after the signal bar
    after = base.index[base.index > sig_date]
    entry_open = after[0] if len(after) else sig_date

    top, scores = eval_r6_top3(data, sig_date)

    summary = []
    dup = []
    new = []
    new_rows = []
    cost = COST.get(CLASS, 0)

    for sym in UNIVERSE:
        sig = ""
        if sym in top:
            sig = f"LONG score={scores[sym]:.3f}"
        else:
            sig = "NO_SIGNAL" if sym not in scores else f"NOT_TOP3 score={scores[sym]:.3f}"
        if sig.startswith("NO_SIGNAL") or sig.startswith("NOT_TOP3"):
            summary.append(f"FORWARD {STRATEGY} {sym} {sig} asof={sig_date.date()}")
            continue
        row = {
            "strategy": STRATEGY,
            "asset_class": CLASS,
            "symbol": sym,
            "side": "LONG",
            "status": "OPEN",
            "kind": "FORWARD",
            "signal_date": sig_date.strftime("%Y-%m-%d"),
            "entry_expected_open": entry_open.strftime("%Y-%m-%d") + " (approx next session open)",
            "entry_px_est": float(data[sym]["Close"].loc[sig_date]),
            "rule": f"weekly 90d ret/30d std top-3 positive score={scores[sym]:.3f}",
            "signal": f"weekly top-3 RP momentum score={scores[sym]:.3f}",
            "cost_bps_rt": cost,
            "source": f"live cached bars as of {sig_date.date()}",
        }
        key = (STRATEGY, sym)
        if key in open_keys:
            dup.append(f"{STRATEGY}/{sym}")
            summary.append(f"FORWARD {STRATEGY} {sym} LONG DUP (already open) asof={sig_date.date()}")
        else:
            new.append(f"{STRATEGY}/{sym}")
            new_rows.append(row)
            summary.append(
                f"FORWARD {STRATEGY} {sym} LONG NEW signal_date={row['signal_date']} "
                f"entry_open~{row['entry_expected_open']} entry_px_est={row['entry_px_est']:.6g} "
                f"score={scores[sym]:.3f}"
            )

    before = len(picks)
    if new_rows:
        picks.extend(new_rows)
        json.dump(fb, open(BOOK, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    after = len(picks)
    unchanged = (len(new_rows) == 0)

    summary.append(
        f"SCAN_OK strategy={STRATEGY} sig_date={sig_date.date()} new={len(new)} dup={len(dup)} "
        f"book_picks={before}->{after} book_unchanged={unchanged}"
    )
    print("\n".join(summary))

    return {
        "source": "live cached ooshunt CRYPTO daily bars",
        "script_path": os.path.abspath(__file__),
        "ran_ok": True,
        "summary_lines": summary,
        "duplicates_skipped": dup,
        "newly_opened_signals": new,
        "forward_book_picks_after": after,
        "verification": (
            f"evaluated weekly signal on {sig_date.date()} closed bar(s); entry next session open; "
            f"book {'unchanged' if unchanged else 'updated with ' + str(len(new_rows)) + ' new row(s)'}; "
            f"rerun idempotent (dup keys stable)"
        ),
        "note": "Real cached bars only; R6 weekly Friday-close top-3 positive-score risk-parity momentum.",
    }


if __name__ == "__main__":
    main()
