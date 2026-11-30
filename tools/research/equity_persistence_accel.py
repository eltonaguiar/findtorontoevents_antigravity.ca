#!/usr/bin/env python3
"""T250 (persistence) and T251 / T251b (earnings acceleration) — preregistered tests.

Protocol: 60/40 chronological split with a 1-month purge, 12 bp/leg, |t| >= 2.8 in
both halves. See research/prereg_T250_T251_2026-11-30.md and
research/prereg_T251B_nonoverlap_2026-11-30.md (both sealed before their runs).

T251b is the overlap-corrected re-test of T251: cohorts are kept only when their
60-trading-day holding windows are disjoint in calendar time.

Run: /usr/bin/python3 tools/research/equity_persistence_accel.py            # T250 + T251
     /usr/bin/python3 tools/research/equity_persistence_accel.py --t251b    # T251b only
Writes research/T250_PERSISTENCE_2026-11-30.json,
       research/T251_EARN_ACCEL_2026-11-30.json and
       research/T251B_NONOVERLAP_2026-11-30.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
PRICE_DIR = REPO_ROOT / "data/cache/stock_long"
FUND_DIR = REPO_ROOT / "data/cache/fundamentals_q"
OUT_DIR = REPO_ROOT / "research"

COST_ROUND_TRIP = 0.0024      # 24 bp pair
COST_SINGLE_LEG = 0.0012      # 12 bp
LOOKBACK_MONTHS = 36
MIN_NAMES = 20
T_GATE = 2.8
HOLD_DAYS = 60                # T251 / T251b holding period, trading days


def _resample_monthly(s: pd.Series) -> pd.Series:
    try:
        return s.resample("ME").last()
    except ValueError:  # older pandas
        return s.resample("M").last()


def load_daily() -> dict[str, pd.Series]:
    out = {}
    for f in sorted(PRICE_DIR.glob("*_1d.csv")):
        ticker = f.name[: -len("_1d.csv")]
        try:
            df = pd.read_csv(f, usecols=["Date", "Close"])
        except Exception:
            continue
        df["Date"] = pd.to_datetime(df["Date"], utc=True, errors="coerce")
        s = (df.dropna(subset=["Date", "Close"])
               .drop_duplicates("Date")
               .set_index("Date")["Close"]
               .sort_index()
               .astype(float))
        if len(s) > 500:
            out[ticker] = s
    return out


def load_monthly(daily: dict[str, pd.Series]) -> pd.DataFrame:
    cols = {}
    for t, s in daily.items():
        m = _resample_monthly(s).dropna()
        if len(m) >= 72:
            cols[t] = m
    return pd.DataFrame(cols).sort_index()


def clustered_stats(x: np.ndarray) -> dict:
    x = np.asarray([v for v in x if np.isfinite(v)])
    n = len(x)
    if n < 3:
        return {"n": n, "mean": None, "t": None}
    sd = x.std(ddof=1)
    t = float(x.mean() / (sd / np.sqrt(n))) if sd > 0 else 0.0
    return {"n": n, "mean": float(x.mean()), "std": float(sd), "t": round(t, 3)}


def split_halves(idx: pd.Index) -> tuple[pd.Index, pd.Index]:
    n = len(idx)
    cut = int(n * 0.6)
    return idx[: max(cut - 1, 0)], idx[cut:]   # cut-1 purges the boundary month


def quintile_book(signals: pd.Series, fwd: pd.Series, cost: float,
                  n_names_min: int = MIN_NAMES) -> pd.Series:
    s = signals.dropna()
    f = fwd.reindex(s.index).dropna()
    s = s.reindex(f.index)
    if len(f) < n_names_min:
        return pd.Series(dtype=float)
    lo, hi = s.quantile(1 / 3), s.quantile(2 / 3)
    top = f[s >= hi]
    bot = f[s <= lo]
    if len(top) < 3 or len(bot) < 3:
        return pd.Series(dtype=float)
    return pd.Series({"ls": float(top.mean() - bot.mean() - cost),
                      "long": float(top.mean() - COST_SINGLE_LEG),
                      "universe": float(f.mean()),
                      # the only long-only number that can be called skill:
                      # top third minus an equal-weight book of the same names
                      "long_excess": float(top.mean() - f.mean() - COST_SINGLE_LEG),
                      "n_names": int(len(f)),
                      "n_top": int(len(top)), "n_bot": int(len(bot))})


def run_t250(monthly: pd.DataFrame) -> dict:
    rets = monthly.pct_change()
    frac = (rets > 0).rolling(LOOKBACK_MONTHS).mean()
    ir = rets.rolling(LOOKBACK_MONTHS).mean() / rets.rolling(LOOKBACK_MONTHS).std()
    fwd = rets.shift(-1)

    rows = []
    for t in frac.index:
        r = quintile_book(frac.loc[t], fwd.loc[t], COST_ROUND_TRIP)
        if r.empty:
            continue
        irv = ir.loc[t].reindex(frac.loc[t].dropna().index).dropna()
        r["month"] = t
        r["ir36_spearman"] = (float(irv.corr(rets.shift(-1).loc[t].reindex(irv.index),
                                            method="spearman"))
                              if len(irv) > 10 else np.nan)
        rows.append(r)
    book = pd.DataFrame(rows).set_index("month").sort_index()
    if book.empty:
        return {"task": "T250", "verdict": "NO_DATA"}

    is_idx, oos_idx = split_halves(book.index)
    res = _leg_block(book, is_idx, oos_idx)
    long_ok = (res["long_excess"]["oos"]["mean"] is not None
               and res["long_excess"]["oos"]["mean"] > 0)
    verdict = "PASS" if (res["ls"]["pass"] and long_ok) else "REFUTED"
    return {
        "task": "T250",
        "name": "persistence — 36-month hit-rate cross-section",
        "rule": "signal = share of last 36 monthly returns > 0; long top third / short bottom "
                "third, equal weight, hold 1 month; 24 bp pair (12 bp long-only leg)",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "data": {"dir": str(PRICE_DIR.relative_to(REPO_ROOT)),
                 "tickers": int(monthly.shape[1]),
                 "months": int(monthly.shape[0]),
                 "first": str(monthly.index.min())[:10],
                 "last": str(monthly.index.max())[:10]},
        "method": {"lookback_months": LOOKBACK_MONTHS, "cost_pair": COST_ROUND_TRIP,
                   "cost_single_leg": COST_SINGLE_LEG, "min_names": MIN_NAMES,
                   "split": "60/40 by month, boundary month purged",
                   "gate": f"|t|>={T_GATE} both halves, n>=24 each, long leg OOS must beat the "
                f"equal-weight universe (long_excess>0)"},
        "beta_note": "`long` is raw long-only and contains market beta; `long_excess` "
                     "subtracts the equal-weight universe and is the only skill-eligible "
                     "long number",
        "results": res,
        "mean_ir36_spearman_with_next_month": (
            None if book["ir36_spearman"].dropna().empty
            else round(float(book["ir36_spearman"].mean()), 4)),
        "n_months_used": int(len(book)),
        "verdict": verdict,
    }


def _leg_block(book: pd.DataFrame, is_idx: pd.Index, oos_idx: pd.Index,
               min_n: int = 24) -> dict:
    """Per-leg half-split stats. `min_n` is the pre-registered per-half floor."""
    res = {}
    for leg in ("ls", "long", "universe", "long_excess"):
        is_s = clustered_stats(book.loc[is_idx, leg].to_numpy())
        oo_s = clustered_stats(book.loc[oos_idx, leg].to_numpy())
        passed = (is_s["t"] is not None and oo_s["t"] is not None
                  and abs(is_s["t"]) >= T_GATE and abs(oo_s["t"]) >= T_GATE
                  and is_s["n"] >= min_n and oo_s["n"] >= min_n
                  and np.sign(is_s["mean"]) == np.sign(oo_s["mean"]))
        res[leg] = {"is": is_s, "oos": oo_s, "pass": bool(passed)}
    return res


def _price_on_or_after(s: pd.Series, ts: pd.Timestamp) -> tuple[pd.Timestamp, float] | None:
    pos = s.index.searchsorted(ts)
    if pos >= len(s):
        return None
    return s.index[pos], float(s.iloc[pos])


def _t251_events(daily: dict[str, pd.Series]) -> pd.DataFrame:
    """Filing events with accel signal, 60-day forward return, entry/exit dates."""
    events = []
    for f in sorted(FUND_DIR.glob("*.csv")):
        ticker = f.stem
        if ticker not in daily:
            continue
        try:
            df = pd.read_csv(f)
        except Exception:
            continue
        need = {"period_end", "filed_date", "ni_q"}
        if not need.issubset(df.columns):
            continue
        df["period_end"] = pd.to_datetime(df["period_end"], utc=True, errors="coerce")
        df["filed_date"] = pd.to_datetime(df["filed_date"], utc=True, errors="coerce")
        df = (df.dropna(subset=["period_end", "filed_date", "ni_q"])
                .drop_duplicates("period_end")
                .sort_values("period_end"))
        if len(df) < 12:
            continue
        df["g"] = df["ni_q"] / df["ni_q"].shift(4) - 1.0
        df["accel"] = df["g"] - df["g"].shift(4)
        d = daily[ticker]
        for _, row in df.dropna(subset=["accel"]).iterrows():
            entry = _price_on_or_after(d, row["filed_date"])
            if entry is None:
                continue
            pos = d.index.searchsorted(entry[0])
            exit_pos = pos + HOLD_DAYS
            if exit_pos >= len(d):
                continue
            exit_px = float(d.iloc[exit_pos])
            if entry[1] <= 0 or exit_px <= 0:
                continue
            events.append({"ticker": ticker, "filed": row["filed_date"],
                           "cohort": row["filed_date"].strftime("%Y-%m"),
                           "accel": float(row["accel"]),
                           "ret60": exit_px / entry[1] - 1.0,
                           "entry_date": entry[0], "exit_date": d.index[exit_pos]})
    return pd.DataFrame(events)


def _t251_book(ev: pd.DataFrame) -> pd.DataFrame:
    """One row per filing-month cohort, plus the cohort's entry/exit date span."""
    rows = []
    for cohort, g in ev.groupby("cohort"):
        if len(g) < 10:
            continue
        r = quintile_book(g.set_index("ticker")["accel"],
                          g.set_index("ticker")["ret60"], COST_ROUND_TRIP,
                          n_names_min=10)
        if r.empty:
            continue
        r["month"] = pd.Timestamp(cohort + "-01", tz="UTC")
        # conservative span over *every* member of the cohort, not just the traded legs
        r["entry_min"] = g["entry_date"].min()
        r["exit_max"] = g["exit_date"].max()
        rows.append(r)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).set_index("month").sort_index()


def _select_nonoverlapping(book: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Keep cohorts whose holding windows are disjoint from the previous kept cohort."""
    keep, last_exit, steps = [], None, []
    prev_month = None
    for month, row in book.iterrows():
        if last_exit is None or row["entry_min"] > last_exit:
            keep.append(month)
            last_exit = row["exit_max"]
            if prev_month is not None:
                steps.append(int((month - prev_month).days))
            prev_month = month
    sel = book.loc[keep]
    diag = {"n_cohorts_all": int(len(book)), "n_cohorts_kept": int(len(sel)),
            "overlapping_pairs": 0,          # by construction; asserted below
            "stride_days_median": int(np.median(steps)) if steps else None,
            "stride_days_min": int(min(steps)) if steps else None,
            "stride_days_max": int(max(steps)) if steps else None,
            "first": str(sel.index.min())[:10] if len(sel) else None,
            "last": str(sel.index.max())[:10] if len(sel) else None}
    # verify the claim rather than asserting it in prose
    prev = None
    for _, row in sel.iterrows():
        if prev is not None and row["entry_min"] <= prev:
            diag["overlapping_pairs"] += 1
        prev = row["exit_max"]
    return sel, diag


def run_t251(daily: dict[str, pd.Series]) -> dict:
    ev = _t251_events(daily)
    if ev.empty:
        return {"task": "T251", "verdict": "NO_DATA"}
    book = _t251_book(ev)
    if book.empty:
        return {"task": "T251", "verdict": "UNDERPOWERED",
                "n_events": int(len(ev)), "n_cohorts": int(ev["cohort"].nunique())}

    is_idx, oos_idx = split_halves(book.index)
    res = _leg_block(book, is_idx, oos_idx)
    long_ok = (res["long_excess"]["oos"]["mean"] is not None
               and res["long_excess"]["oos"]["mean"] > 0)
    return {
        "task": "T251",
        "name": "earnings acceleration — change in YoY net-income growth",
        "rule": "accel = (NI/NI(t-4)-1) - (NI/NI(t-8)-1), point-in-time by filed_date; long top / "
                "short bottom third within filing-month cohort; 60 trading-day hold; 24 bp pair",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "data": {"dir": str(FUND_DIR.relative_to(REPO_ROOT)),
                 "n_events": int(len(ev)), "n_tickers": int(ev["ticker"].nunique()),
                 "n_cohorts": int(ev["cohort"].nunique())},
        "method": {"hold_days": HOLD_DAYS, "cost_pair": COST_ROUND_TRIP,
                   "split": "60/40 by month, boundary month purged",
                   "gate": f"|t|>={T_GATE} both halves, n>=24 each",
                   "limitation": "no consensus estimates in cache — this is growth acceleration, "
                                 "not an earnings surprise"},
        "results": res,
        "verdict": "PASS" if (res["ls"]["pass"] and long_ok) else "REFUTED",
    }


def run_t251b(daily: dict[str, pd.Series]) -> dict:
    """T251 with exactly non-overlapping 60-trading-day cohort windows."""
    ev = _t251_events(daily)
    if ev.empty:
        return {"task": "T251b", "verdict": "NO_DATA"}
    book = _t251_book(ev)
    if book.empty:
        return {"task": "T251b", "verdict": "UNDERPOWERED",
                "n_events": int(len(ev)), "n_cohorts": int(ev["cohort"].nunique())}

    sel, diag = _select_nonoverlapping(book)
    is_idx, oos_idx = split_halves(sel.index)
    res = _leg_block(sel, is_idx, oos_idx, min_n=20)
    long_ok = (res["long_excess"]["oos"]["mean"] is not None
               and res["long_excess"]["oos"]["mean"] > 0)
    overlap_ok = diag["overlapping_pairs"] == 0
    verdict = "PASS" if (res["ls"]["pass"] and long_ok and overlap_ok) else "REFUTED"
    return {
        "task": "T251b",
        "name": "earnings acceleration — non-overlapping cohorts (T251 overlap fix)",
        "rule": "identical to T251; a cohort is kept only if all its entries fall after the "
                "previous kept cohort's latest exit (disjoint holding windows)",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "prereg": "research/prereg_T251B_nonoverlap_2026-11-30.md",
        "data": {"dir": str(FUND_DIR.relative_to(REPO_ROOT)),
                 "n_events": int(len(ev)), "n_tickers": int(ev["ticker"].nunique()),
                 "n_cohorts_all": diag["n_cohorts_all"],
                 "n_cohorts_kept": diag["n_cohorts_kept"]},
        "nonoverlap": diag,
        "method": {"hold_days": HOLD_DAYS, "cost_pair": COST_ROUND_TRIP,
                   "split": "60/40 on kept cohorts, boundary purged",
                   "gate": f"|t|>={T_GATE} both halves, n>=20 each, sign agrees, "
                           "long_excess>0 OOS, zero overlapping cohort pairs"},
        "results": res,
        "verdict": verdict,
    }


def _report(res: dict, filename: str) -> None:
    path = OUT_DIR / filename
    path.write_text(json.dumps(res, indent=2, default=str))
    print(f"{res['task']}: verdict={res.get('verdict')} -> {path.name}", file=sys.stderr)
    for leg in ("ls", "long", "universe", "long_excess"):
        r = res.get("results", {}).get(leg)
        if r and r["is"]["mean"] is not None:
            print(f"  {leg:12s}: IS mean={r['is']['mean']:+.5f} t={r['is']['t']:+.2f} "
                  f"(n={r['is']['n']}) | OOS mean={r['oos']['mean']:+.5f} "
                  f"t={r['oos']['t']:+.2f} (n={r['oos']['n']})", file=sys.stderr)
    if "nonoverlap" in res:
        print(f"  nonoverlap: {res['nonoverlap']}", file=sys.stderr)


def main() -> int:
    daily = load_daily()
    if "--t251b" in sys.argv[1:]:
        _report(run_t251b(daily), "T251B_NONOVERLAP_2026-11-30.json")
        return 0

    monthly = load_monthly(daily)
    if monthly.empty:
        print("no monthly panel", file=sys.stderr)
        return 1
    print(f"panel: {monthly.shape[1]} tickers x {monthly.shape[0]} months "
          f"({monthly.index.min():%Y-%m}..{monthly.index.max():%Y-%m})", file=sys.stderr)

    _report(run_t250(monthly), "T250_PERSISTENCE_2026-11-30.json")
    _report(run_t251(daily), "T251_EARN_ACCEL_2026-11-30.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
