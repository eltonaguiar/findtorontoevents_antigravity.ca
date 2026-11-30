#!/usr/bin/env python3
"""IT-29 — score the live forecast ledger against realised bars.

The ledger (`research/live_forecasts_2026-11-30.jsonl`) is the only forward evidence the
programme produces: each row is a calibrated probability logged *before* the bar closed.
This script resolves every row whose horizon has elapsed in the cached series, writes the
outcome back into a scored file, and reports Brier score and directional hit rate against the
base rate. Unresolved rows stay PENDING — they are not silently dropped.

Writes research/LIVE_FORECAST_SCORES_2026-11-30.json (does not mutate the ledger).
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools/research"))
import predictability_matrix as pm  # noqa: E402

LEDGER = REPO / "research/live_forecasts_2026-11-30.jsonl"
OUT = REPO / "research/LIVE_FORECAST_SCORES_2026-11-30.json"


def _binance_1h(symbol: str) -> pd.DataFrame | None:
    """Yahoo has no BTCUSDT; crypto hourly comes from Binance, forming bar dropped."""
    url = f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}&interval=1h&limit=1000"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            rows = json.loads(r.read().decode())
        return pd.DataFrame({
            "Date": pd.to_datetime([k[0] for k in rows], unit="ms", utc=True),
            "Open": [k[1] for k in rows], "High": [k[2] for k in rows],
            "Low": [k[3] for k in rows], "Close": [k[4] for k in rows],
            "Volume": [k[5] for k in rows]}).astype({"Close": float})
    except Exception as exc:
        print(f"  refresh {symbol}/1h failed: {exc}")
        return None


def _yahoo(symbol: str, interval: str) -> pd.DataFrame | None:
    rng = "1y" if interval == "1d" else "730d"
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
           f"?interval={interval}&range={rng}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        d = json.loads(urllib.request.urlopen(req, timeout=30).read())
        r = d["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        return pd.DataFrame({"Date": pd.to_datetime(r["timestamp"], unit="s", utc=True),
                             "Open": q["open"], "High": q["high"], "Low": q["low"],
                             "Close": q["close"], "Volume": q["volume"]}).dropna(subset=["Close"])
    except Exception as exc:  # network/format problems must not block scoring
        print(f"  refresh {symbol}/{interval} failed: {exc}")
        return None


def refresh(symbol: str, bar: str) -> str:
    """Pull fresh bars for one ledger symbol into the cache the scorer reads."""
    interval = "1d" if bar == "1d" else "1h"
    crypto = str(symbol).upper().endswith("USDT")
    new = _binance_1h(symbol) if (bar != "1d" and crypto) else _yahoo(symbol, interval)
    if new is None or new.empty:
        return "unchanged (fetch failed)"
    if bar == "1d":
        # Yahoo stamps daily bars at the session open (14:30 UTC). The cache labels a
        # trading day at midnight, so an un-normalised append duplicates every day and
        # lets the scorer resolve a forecast on the very bar it was made on.
        new["Date"] = new["Date"].dt.normalize()
    # A forecast is resolved on a CLOSED bar only. Yahoo serves the forming bar, so drop
    # it: today's daily row is final only after the session close, the current hour only
    # at the next hour boundary.
    now = pd.Timestamp.now(tz="UTC")
    cutoff = now.normalize() if bar == "1d" else now.floor("h")
    new = new[new["Date"] < cutoff]
    if new.empty:
        return "unchanged (no closed bar newer than the cache)"
    if bar == "1d":
        folder = pm.ETF if symbol in pm.ETF_NAMES else pm.STOCK
        path = Path(folder) / f"{symbol}_1d.csv"
    else:
        path = pm.INTRA / f"{symbol}_1h.csv"
    if not path.exists():
        return f"unchanged (no cache at {path})"
    old = pd.read_csv(path)
    old["Date"] = pd.to_datetime(old["Date"], utc=True)
    merged = (pd.concat([old, new]).drop_duplicates("Date", keep="last")
              .sort_values("Date"))
    before = len(old)
    merged.to_csv(path, index=False)
    return f"{before} -> {len(merged)} bars, last {merged['Date'].iloc[-1]}"


def series(symbol: str, bar: str) -> pd.Series | None:
    if bar == "1h":
        f = pm.INTRA / f"{symbol}_1h.csv"
    else:
        f = None
        for d in (pm.STOCK, pm.ETF, pm.PANEL):
            cand = d / f"{symbol}_1d.csv"
            if cand.exists():
                f = cand
                break
    if f is None or not Path(f).exists():
        return None
    df = pm.read_ohlcv(Path(f))
    return None if df is None else df["close"]


SCOREBOARD = REPO / "research" / "FORECAST_SCOREBOARD.md"
HISTORY = REPO / "research" / "forecast_scoreboard_history.jsonl"

# A Brier comparison on a handful of rows is arithmetic, not evidence. The claim gate
# matches the rest of the programme: no verdict until 30 resolved rows.
MIN_FOR_VERDICT = 30


def _verdict(summary: dict) -> str:
    n = summary.get("n", 0)
    if not n:
        return "NO_DATA — nothing resolved yet"
    better = summary["brier"] < summary["brier_base_rate"]
    if n < MIN_FOR_VERDICT:
        return (f"INSUFFICIENT (n={n} < {MIN_FOR_VERDICT}) — "
                f"point estimate says the model is {'better' if better else 'WORSE'} "
                "than the base rate, which is not yet a result")
    return ("MODEL_BEATS_BASE_RATE" if better else "MODEL_WORSE_THAN_BASE_RATE") + f" (n={n})"


def publish(out: dict) -> None:
    """Write the human-readable scoreboard and append one history line."""
    s = out.get("summary", {})
    lines = ["# Live forecast scoreboard", "",
             f"_Generated {out['as_of_utc'][:19]}Z by `tools/research/score_forecasts.py --publish`._",
             "",
             f"Ledger `research/live_forecasts_2026-11-30.jsonl`: {out['n_rows']} rows, "
             f"**{out['n_resolved']} resolved**, {out['n_pending']} pending.", ""]
    if s.get("n"):
        lines += ["## Brier vs base rate", "",
                  "| metric | value |", "|---|---|",
                  f"| resolved rows | {s['n']} |",
                  f"| hit rate | {s['hit_rate']:.3f} |",
                  f"| base rate (share of up-bars) | {s['base_rate_up']:.3f} |",
                  f"| **Brier (model)** | **{s['brier']:.4f}** |",
                  f"| **Brier (base rate)** | **{s['brier_base_rate']:.4f}** |",
                  f"| Δ Brier (model − base) | {s['brier'] - s['brier_base_rate']:+.4f} |",
                  f"| mean abs. confidence error | {s['mean_abs_confidence_error']:.3f} |",
                  "", f"**Verdict:** {_verdict(s)}", ""]
        lines += ["## Resolved rows", "",
                  "| symbol | bar | h | logged | dir | p_up | realised | hit | brier |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for r in out["scored"]:
            lines.append(f"| {r['symbol']} | {r['bar']} | {r['horizon_bars']} | "
                         f"{str(r['last_bar_utc'])[:16]} | {r['direction']} | "
                         f"{float(r['p_up_calibrated']):.3f} | "
                         f"{r['realised_logret'] * 1e4:+.1f} bp | {r['hit']} | "
                         f"{r['brier']:.3f} |")
        lines.append("")
    else:
        lines += ["**Verdict:** NO_DATA — nothing resolved yet.", ""]
    if out["pending"]:
        lines += ["## Pending", "", "| symbol | bar | h | entry bar | reason |", "|---|---|---|---|---|"]
        for p in out["pending"]:
            lines.append(f"| {p['symbol']} | {p['bar']} | {p['horizon_bars']} | "
                         f"{str(p.get('last_bar_utc'))[:16]} | {p.get('reason')} |")
        lines.append("")
    lines += ["---",
              "Scored only on closed bars; the forming daily/hourly bar is never used.",
              f"A verdict needs {MIN_FOR_VERDICT}+ resolved rows. The ledger itself is fixed, "
              "so this page cannot grow past 11 observations — new forecasts need a new ledger."]
    SCOREBOARD.write_text("\n".join(lines) + "\n")

    with HISTORY.open("a") as fh:
        fh.write(json.dumps({"as_of_utc": out["as_of_utc"], "n_rows": out["n_rows"],
                             "n_resolved": out["n_resolved"], "n_pending": out["n_pending"],
                             "summary": s, "verdict": _verdict(s)}) + "\n")


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true",
                    help="pull fresh Yahoo bars for every ledger symbol before scoring")
    ap.add_argument("--publish", action="store_true",
                    help="also write research/FORECAST_SCOREBOARD.md and the history log")
    args = ap.parse_args()

    rows = [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()]
    if args.refresh:
        seen = {(r["symbol"], r["bar"]) for r in rows}
        for sym, bar in sorted(seen):
            print(f"  refresh {sym}/{bar}: {refresh(sym, bar)}")
    scored, pending = [], []
    for r in rows:
        s = series(r["symbol"], r["bar"])
        if s is None:
            pending.append({**r, "reason": "no cached series"})
            continue
        entry_ts = pd.Timestamp(r["last_bar_utc"])
        try:
            entry = s.loc[entry_ts]
        except KeyError:
            entry = s.iloc[s.index.get_indexer([entry_ts], method="ffill")[0]] if len(s) else None
            if entry is None:
                pending.append({**r, "reason": "entry bar not in series"})
                continue
        after = s[s.index > entry_ts]
        h = int(r["horizon_bars"])
        if len(after) < h:
            pending.append({**r, "reason": f"only {len(after)}/{h} bars after entry"})
            continue
        exit_px = float(after.iloc[h - 1])
        ret = float(np.log(exit_px / float(entry)))
        y = 1 if ret > 0 else 0
        pred_up = r["direction"] == "UP"
        hit = int((ret > 0) == pred_up)
        scored.append({**r, "resolved_exit_utc": str(after.index[h - 1]), "entry_px": float(entry),
                       "exit_px": exit_px, "realised_logret": ret, "y": y, "hit": hit,
                       "brier": (float(r["p_up_calibrated"]) - y) ** 2})
    out = {"as_of_utc": pd.Timestamp.utcnow().isoformat(), "n_rows": len(rows),
           "n_resolved": len(scored), "n_pending": len(pending), "scored": scored,
           "pending": [{k: p.get(k) for k in ("id", "symbol", "bar", "horizon_bars",
                                              "last_bar_utc", "direction", "reason")}
                       for p in pending]}
    if scored:
        y = np.array([s["y"] for s in scored])
        p = np.array([float(s["p_up_calibrated"]) for s in scored])
        base = y.mean()
        out["summary"] = {
            "hit_rate": float(np.mean([s["hit"] for s in scored])),
            "base_rate_up": float(base),
            "brier": float(np.mean((p - y) ** 2)),
            "brier_base_rate": float(np.mean((base - y) ** 2)),
            "mean_abs_confidence_error": float(np.mean(np.abs(p - y))),
            "n": len(scored),
        }
        print(f"resolved {len(scored)}/{len(rows)}: hit={out['summary']['hit_rate']:.3f} "
              f"base={base:.3f} Brier={out['summary']['brier']:.3f} "
              f"(base-rate Brier {out['summary']['brier_base_rate']:.3f})")
    else:
        out["summary"] = {"note": "nothing resolved yet"}
    print(f"pending {len(pending)}: " + ", ".join(
        f"{p['symbol']}/{p['bar']}h{p['horizon_bars']} ({p['reason']})" for p in pending))
    OUT.write_text(json.dumps(out, indent=1))
    print("wrote", OUT)
    if args.publish:
        publish(out)
        print(f"published {SCOREBOARD.relative_to(REPO)} | verdict: {_verdict(out['summary'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
