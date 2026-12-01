#!/usr/bin/env python3
"""Is the gated short-variance premium a US/SPX artefact? Repeat it on other index vol markets.

Same structure, same formula, same gate shape as V2 — only the index and its implied-vol index
change. Every market is benchmarked against its OWN buy-and-hold, never against zero, because the
question is whether selling that market's variance beats owning that market.

Metrics are ADDITIVE (mean*12, drawdown of the summed equity), not compounded: a single month of a
short variance swap can lose more than 100% of posted capital, which makes a compounded equity curve
go negative and the drawdown meaningless. This matches the sealed engine's own convention.

Vol indices come from the exchanges' own history files (CBOE CSVs for VIX/VXN/RVX, STOXX for V2TX)
because Yahoo carries only VIX and VXN. Cached under data/cache/vol/ (gitignored).

Outputs
  research/VAR_SWAP_MULTI_INDEX_2026-12-01.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "data" / "cache" / "vol"
OUT = REPO / "research" / "VAR_SWAP_MULTI_INDEX_2026-12-01.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import var_swap_trades  # noqa: E402
from vrp_forward import MAX_STALE_BDAYS, _check_freshness, fetch, nw_t, window  # noqa: E402

MARKETS = [
    ("SPX", "^GSPC", "VIX", "S&P 500"),
    ("NDX", "^NDX", "VXN", "Nasdaq-100"),
    ("RUT", "^RUT", "RVX", "Russell 2000"),
    ("SX5E", "^STOXX50E", "V2TX", "Euro Stoxx 50"),
]


def load_vol(code: str) -> pd.Series | None:
    """CBOE CSV (DATE,OPEN,HIGH,LOW,CLOSE) or STOXX txt (Date;Symbol;Indexvalue).

    These history files are downloaded by hand, not refreshed by `fetch`, so they get the same
    freshness contract: a file that lags the as-of date by more than MAX_STALE_BDAYS warns (it does not
    raise - a closed market or a stale static download must not abort a historical backtest, but it
    must not pass silently either).
    """
    f = CACHE / f"{code}_History.csv"
    if f.exists():
        d = pd.read_csv(f)
        d["DATE"] = pd.to_datetime(d["DATE"], format="%m/%d/%Y", errors="coerce")
        s = d.dropna(subset=["DATE"]).set_index("DATE")["CLOSE"].astype(float).sort_index()
        s = s[s > 0]
        if len(s):
            _check_freshness(s, code, False, MAX_STALE_BDAYS, None)
        return s
    f = CACHE / f"{code}_History.txt"
    if f.exists():
        d = pd.read_csv(f, sep=";", encoding="utf-8-sig")
        d.columns = [c.strip().lstrip("\ufeff") for c in d.columns]
        d["Date"] = pd.to_datetime(d["Date"], format="%d.%m.%Y", errors="coerce")
        s = d.dropna(subset=["Date"]).set_index("Date")["Indexvalue"].astype(float).sort_index()
        s = s[s > 0]
        if len(s):
            _check_freshness(s, code, False, MAX_STALE_BDAYS, None)
        return s
    return None


def build_gate(px: pd.Series, vix: pd.Series) -> pd.Series:
    rv20 = np.log(px).diff().rolling(20).std() * math.sqrt(252) * 100
    reg = pd.concat([vix.rename("vix"), rv20.rename("rv20")], axis=1, sort=True).dropna()
    reg["vrp"] = reg.vix - reg.rv20
    reg["pct"] = reg.vrp.rolling(252, min_periods=120).rank(pct=True)
    return ((reg.pct >= 0.5) & (reg.vix < 30)).astype(float)


def stats(ret: pd.Series, ppy: int = 12) -> dict:
    """Additive metrics — safe when a single period can lose more than 100%."""
    p = pd.Series(ret, dtype=float).dropna()
    if len(p) < 12 or p.std(ddof=1) == 0:
        return {}
    eq = p.cumsum()
    return {"n": int(len(p)), "sharpe": float(p.mean() / p.std(ddof=1) * math.sqrt(ppy)),
            "ann_pct": float(p.mean() * ppy * 100),
            "mdd_pct": float((eq - eq.cummax()).min() * 100),
            "nw_t": nw_t(p.to_numpy(), 3), "hit_rate": float((p > 0).mean())}


def run_market(px: pd.Series, vx: pd.Series) -> dict | None:
    tr = var_swap_trades(px, vx, build_gate(px, vx))
    if not len(tr) or int(tr.traded.sum()) < 24:
        return None
    oos = stats(window(tr.ret_cap))
    full = stats(tr.ret_cap)
    bh = np.log(px).diff().dropna().pipe(lambda s: np.exp(s) - 1)
    bh_oos = stats(bh[(bh.index >= pd.Timestamp(oos.get("first", "2007-01-01")))] if oos else bh, 252)
    return {"n_months": int(len(tr)), "traded": int(tr.traded.sum()),
            "first": str(tr.entry.min().date()), "last": str(tr.entry.max().date()),
            "oos": oos, "full": full, "buy_hold_full_sharpe": bh_oos.get("sharpe")}


def main() -> int:
    out = {"markets": {}, "skipped": {}}
    for code, idx, vol, name in MARKETS:
        px, vx = fetch(idx), load_vol(vol)
        if px is None or vx is None:
            out["skipped"][code] = {"reason": "data unavailable", "index": idx, "vol_index": vol}
            print(f"{code:5s} SKIP (no {vol})")
            continue
        r = run_market(px, vx)
        if r is None:
            out["skipped"][code] = {"reason": "too few gated months"}
            print(f"{code:5s} SKIP (too few months)")
            continue
        r.update({"name": name, "index": idx, "vol_index": vol})
        o, f = r["oos"], r["full"]
        r["beat_own_buy_hold"] = bool(np.isfinite(o["sharpe"]) and np.isfinite(r["buy_hold_full_sharpe"])
                                      and o["sharpe"] > r["buy_hold_full_sharpe"])
        out["markets"][code] = r
        print(f"{code:5s} {r['first']}..{r['last']} n={r['n_months']:3d} | "
              f"OOS SR={o['sharpe']:+.2f} ann={o['ann_pct']:+6.1f}% MDD={o['mdd_pct']:7.1f}% "
              f"t={o['nw_t']:+.2f} | full SR={f['sharpe']:+.2f} | BH={r['buy_hold_full_sharpe']:+.2f} "
              f"beat={r['beat_own_buy_hold']}")

    pos = [k for k, v in out["markets"].items() if v["oos"]["sharpe"] > 0]
    beat = [k for k, v in out["markets"].items() if v["beat_own_buy_hold"]]
    out["summary"] = {"tested": sorted(out["markets"]), "positive_sharpe": pos,
                      "beat_own_buy_hold": beat, "n_beat": len(beat),
                      "premium_is_universal": len(pos) == len(out["markets"]),
                      "beats_benchmark_everywhere": len(beat) == len(out["markets"])}
    out["reading"] = (
        "A US-specific artefact shows SPX beating its own buy-and-hold while other markets fail. A "
        "genuine variance-risk premium shows a POSITIVE Sharpe everywhere, even if it only clears "
        "buy-and-hold in the markets whose implied-vol index runs richest.")
    OUT.write_text(json.dumps(out, indent=1, default=float))
    print(f"\npositive Sharpe: {pos}  |  beats own buy-and-hold: {beat or 'none'}")
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
