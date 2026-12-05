#!/usr/bin/env python3
"""
Merged strategy: R6_crypto_rp_mom (risk-parity crypto momentum, weekly Fri->Mon)
+ funding-rate overlay (gate / tilt / carry-cost) from cached 8h funding history.

Variants (all paper-only, daily bars, keyless local data):
  BASE   : R6 as-is (price return net of 40bps rt cost)
  CARRY  : BASE minus funding paid during hold (long pays positive funding)
  GATE90 : CARRY but drop picks whose eval-time funding rate > trailing 90th
           percentile of that symbol's own last ~1095 settlements (crowding gate)
  TILT   : CARRY with per-pick weight 1/(1+1000*rate), clipped [0.25,1]
  REGIME : CARRY but skip whole weeks when cross-sectional median funding rate
           > 90th pct of that symbol-pooled trailing weekly medians (contrarian gate)

Data:
  closes : data/cache/ooshunt/CRYPTO/<SYM>.csv (daily OHLCV)
  funding: data/cache/ooshunt/CRYPTO/funding_<SYM>.csv (8h settlements 00/08/16 UTC)

Deterministic; prints + writes results/merged_r6_funding.json and
results/merged_r6_funding_trades.csv.
"""
import json
import os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.normpath(os.path.join(HERE, "..", "..", "data", "cache", "ooshunt", "CRYPTO"))
OUT_DIR = os.path.join(HERE, "results")
UNIV = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
LOOK = 90
COST_RT = 0.0040  # 40 bps round trip, CRYPTO floor
TRAIL_N = 1095    # ~1y of 8h settlements
GATE_PCT = 90.0
TILT_K = 1000.0

def load_closes(sym):
    df = pd.read_csv(os.path.join(CACHE, f"{sym}.csv"), parse_dates=["Date"], index_col="Date")
    return df

def load_funding(sym):
    p = os.path.join(CACHE, f"funding_{sym}.csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, parse_dates=["Date"], index_col="Date")
    return df["fundingRate"].sort_index()

def build_picks():
    """R6 rule, standalone. Returns list of pick dicts with funding context."""
    data = {s: load_closes(s) for s in UNIV}
    fund = {s: load_funding(s) for s in UNIV}
    base = data["BTCUSDT"]
    picks = []
    fridays = [d for d in base.index if d.dayofweek == 4]
    for f in fridays[:-1]:
        after = base.index[base.index > f]
        if len(after) < 6:
            continue
        mon_in, mon_out = after[0], after[5]
        scores = {}
        for s, df in data.items():
            sub = df.loc[:f]
            if len(sub) < LOOK + 30:
                continue
            c = sub["Close"]
            mom = c.iloc[-1] / c.iloc[-1 - LOOK] - 1
            vol = c.iloc[-31:-1].std()
            if mom > 0 and vol > 0:
                scores[s] = mom / vol
        if not scores:
            continue
        for s in scores:
            df = data[s]
            try:
                ep = float(df.loc[mon_in, "Open"]); xp = float(df.loc[mon_out, "Open"])
            except KeyError:
                continue
            fr = fund.get(s)
            rate_f = trail_p90 = carry = None
            if fr is not None:
                hist = fr.loc[:f + pd.Timedelta(hours=23, minutes=59)]
                if len(hist) > 0:
                    rate_f = float(hist.iloc[-1])
                    trail = hist.iloc[-TRAIL_N:]
                    if len(trail) >= 200:
                        trail_p90 = float(np.percentile(trail.values, GATE_PCT))
                    w = fr.loc[(fr.index > mon_in) & (fr.index <= mon_out)]
                    carry = float(w.sum())  # fraction of notional paid by long
            picks.append(dict(
                symbol=s, eval_friday=str(f.date()), mon_in=str(mon_in.date()),
                mon_out=str(mon_out.date()), ep=ep, xp=xp,
                rate_f=rate_f, trail_p90=trail_p90, carry=carry,
            ))
    return picks

def price_net_pct(ep, xp):
    return (xp / ep - 1) - COST_RT

def metrics(rows, ret_col="net_pct", weight_col=None):
    n = len(rows)
    if n == 0:
        return dict(n=0)
    r = np.array([x[ret_col] for x in rows], dtype=float)
    w = np.ones(n) if weight_col is None else np.array([x[weight_col] for x in rows], dtype=float)
    w = w / w.sum()
    mean = float(r.mean())
    sd = float(r.std(ddof=1)) if n > 1 else 0.0
    t = mean / (sd / np.sqrt(n)) if sd > 0 else 0.0
    wins = r[r > 0].sum(); losses = -r[r <= 0].sum()
    pf = float(wins / losses) if losses > 0 else float("inf") if wins > 0 else 0.0
    eq = np.cumsum(r * w * n)  # per-week equal-budget equity proxy
    dd = float((eq - np.maximum.accumulate(eq)).min()) if len(eq) else 0.0
    wmean = float((r * w).sum())
    return dict(n=n, mean_net_pct=round(mean * 100, 4),
                t_stat=round(t, 3), pf=round(pf, 3) if np.isfinite(pf) else "inf",
                win_pct=round(float((r > 0).mean() * 100), 1),
                max_dd_pct=round(dd * 100, 3),
                weekly_wmean_pct=round(wmean * 100, 4))

def main():
    picks = build_picks()
    out = {"generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
           "strategy": "merged_R6_funding_overlay", "paper_only": True,
           "universe": UNIV, "look": LOOK, "cost_rt": 0.0040,
           "trail_settlements": TRAIL_N, "gate_pct": GATE_PCT, "tilt_k": TILT_K}
    # BASE
    base_rows = [dict(p, net_pct=price_net_pct(p["ep"], p["xp"])) for p in picks]
    out["BASE"] = metrics(base_rows)
    # CARRY (only picks with funding data)
    carry_rows, skipped_no_funding = [], 0
    for p in picks:
        if p["carry"] is None:
            skipped_no_funding += 1
            continue
        carry_rows.append(dict(p, net_pct=price_net_pct(p["ep"], p["xp"]) - p["carry"]))
    out["CARRY"] = metrics(carry_rows)
    out["CARRY"]["skipped_no_funding"] = skipped_no_funding
    out["CARRY"]["total_funding_paid_pct"] = round(
        sum(p["carry"] for p in carry_rows) * 100 / max(len(carry_rows), 1), 4)
    # GATE90
    gate_rows = [p for p in carry_rows
                 if p["trail_p90"] is None or p["rate_f"] is None
                 or p["rate_f"] <= p["trail_p90"]]
    out["GATE90"] = metrics(gate_rows)
    out["GATE90"]["dropped_crowded"] = len(carry_rows) - len(gate_rows)
    # TILT
    tilt_rows = []
    for p in carry_rows:
        wt = 1.0 if p["rate_f"] is None else min(max(1.0 / (1.0 + TILT_K * abs(p["rate_f"])), 0.25), 1.0)
        tilt_rows.append(dict(p, net_pct=p["net_pct"], weight=wt))
    out["TILT"] = metrics(tilt_rows, weight_col="weight")
    # REGIME: skip weeks where median eval-time rate across symbols with data
    # exceeds 90th pct of the pooled trailing weekly medians
    wk = {}
    for p in carry_rows:
        wk.setdefault(p["eval_friday"], []).append(p)
    med_hist = []
    for f, ps in sorted(wk.items()):
        rates = [q["rate_f"] for q in ps if q["rate_f"] is not None]
        if rates:
            med_hist.append(np.median(rates))
    med_p90 = float(np.percentile(med_hist, 90)) if len(med_hist) >= 40 else None
    regime_rows = []
    skipped_weeks = 0
    for f, ps in sorted(wk.items()):
        rates = [q["rate_f"] for q in ps if q["rate_f"] is not None]
        if med_p90 is not None and rates and np.median(rates) > med_p90:
            skipped_weeks += 1
            continue
        regime_rows.extend(ps)
    out["REGIME"] = metrics(regime_rows)
    out["REGIME"]["skipped_weeks"] = skipped_weeks
    out["REGIME"]["median_gate_p90"] = round(med_p90, 6) if med_p90 is not None else None
    # trades csv (audit)
    cols = ["eval_friday", "mon_in", "mon_out", "symbol", "ep", "xp",
            "rate_f", "trail_p90", "carry", "net_pct"]
    with open(os.path.join(OUT_DIR, "merged_r6_funding_trades.csv"), "w", newline="") as fh:
        fh.write(",".join(cols) + "\n")
        for p in carry_rows:
            fh.write(",".join("" if p[c] is None else str(p[c]) for c in cols) + "\n")
    with open(os.path.join(OUT_DIR, "merged_r6_funding.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    print(json.dumps(out, indent=2))
    print(f"\npicks total={len(picks)}  with_funding={len(carry_rows)}")

if __name__ == "__main__":
    main()
