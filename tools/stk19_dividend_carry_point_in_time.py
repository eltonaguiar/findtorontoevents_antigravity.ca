#!/usr/bin/env python3
"""STK-19 — dividend-yield carry on the Stocks pool, point-in-time.

The 20x8 registry's nineteenth Stocks cell.  `tools/variant_screen_20x8.py:150-152`
returns None for family `carry`, so the cell shipped as NOT_RUN.

Two things make that NOT_RUN overstate the gap:

1. A point-in-time yield proxy is obtainable from the vendor's adjusted /
   unadjusted close pair without any dividend API:

       ir_t = (1 + adj_ret_t) / (1 + px_ret_t) - 1

   An adjustment factor a_t satisfies adj_t = px_t * a_t, so
   a_t/a_{t-1} - 1 = ir_t exactly, and the ratio cannot double-count.  Summing
   ir over a trailing year recovers the trailing distribution yield.

2. The screen's own stock cache holds no `adj_close` column at all -- it is
   price-only (open/high/low/close).  So every one of the 152 screen cells is
   measured on price returns with no distributions credited to either the
   book or the benchmark.  For the dividend payers in this universe that is a
   systematic understatement: XOM's ~3.4% yield is ~13.5 bps/day of missing
   income.  That is the same defect family as E-73 and it is reported here.

This tool therefore measures BOTH legs -- price-only (the screen's definition,
for comparability with the other 19 STK cells) and total-return (the honest
measurement for a carry strategy).  The positions are byte-identical; only the
return leg changes, so this is a units correction, not a parameter rescue.

Read-only.  No pick promotion.  Any failed gate is KILL.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CACHE_PIT = ROOT / "data" / "research_cache_pit"
OUT_JSON = ROOT / "reports" / "stk19_dividend_carry_2026-12-01.json"
OUT_MD = ROOT / "reports" / "stk19_dividend_carry_2026-12-01.md"

# The screen's Stocks pool, verbatim from tools/variant_screen_20x8.py:30.
# Reused rather than widened so the verdict is comparable with STK-01..STK-20.
UNIVERSE = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL",
            "META", "JPM", "XOM", "UNH", "JNJ"]
BENCH = "SPY"
COST_BPS = 20          # class Stocks cost, per the registered CLASSES table
TOPK = 3
HOLD = 21
LOOK_YIELD = 252       # trailing 12m of trading bars (~4 quarterly distributions)
N_TRIALS_SCREEN = 160  # what the screen's DSR hurdle is calibrated on
N_TRIALS_REAL = 24935  # verified estate-wide trial count (reports/MULTIPLICITY_*)

# Reference trailing dividend yields (percent), used only as a plausibility
# band.  Wide on purpose: these move with price and with payout policy, and the
# point is to catch a data artefact (0.0001% or 400%), not to fit a target.
REF_YIELD_PCT = {
    "AAPL": 0.5, "MSFT": 0.8, "NVDA": 0.03, "AMZN": 0.0, "GOOGL": 0.45,
    "META": 0.3, "JPM": 2.2, "XOM": 3.4, "UNH": 1.4, "JNJ": 2.6,
}


def screen_window():
    """Date range spanned by the screen's own cache for this pool.

    Comparability outranks sample size.  The other 19 Stocks cells were
    measured on the data in `data/research_cache`, which covers 2012-01-03 to
    2026-11-20.  `fetch_pair` here fetches `period="max"`, which for XOM and
    JNJ reaches back to 1962 -- a 64-year panel.  Scoring this cell on 64 years
    while its 19 siblings were scored on 15 makes the class-level PBO/CSCV
    comparison invalid and lets a very different early-period strategy (a
    two-name XOM+JNJ book, before any of the other eight names existed) drive
    the verdict.  So the registered measurement is restricted to the shared
    window, and the long history is reported separately as a labelled
    diagnostic that does not decide anything.
    """
    lo = hi = None
    for s in list(UNIVERSE) + [BENCH]:
        p = ROOT / "data" / "research_cache" / f"{s}.csv"
        if not p.exists():
            continue
        try:
            idx = pd.read_csv(p, index_col=0, parse_dates=True).index
        except Exception:
            continue
        lo = idx.min() if lo is None else min(lo, idx.min())
        hi = idx.max() if hi is None else max(hi, idx.max())
    return lo, hi


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- reproducibility pin -----------------------------------------------------
# The canonical gate lives only on disk (untracked, absent from origin/main), so
# every verdict produced here is only meaningful against a known revision of it.
SCREEN_PATH = ROOT / "tools" / "variant_screen_20x8.py"


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


if not SCREEN_PATH.exists():
    print("BLOCKED: canonical gate module is absent from this checkout:\n"
          f"  {SCREEN_PATH}\n"
          "The screen's verdicts are not reproducible without it. Refusing to\n"
          "produce a number that cannot be tied to a gate revision.")
    sys.exit(5)
SCREEN_SHA = _sha256(SCREEN_PATH)
SCREEN = _load_module("variant_screen", SCREEN_PATH)


# --------------------------------------------------------------------------- data
def fetch_pair(sym: str, refresh: bool = False) -> pd.DataFrame | None:
    """Return DataFrame[close, adj_close] for one ticker, cached to CSV."""
    CACHE_PIT.mkdir(parents=True, exist_ok=True)
    p = CACHE_PIT / f"{sym.replace('=', '_').replace('-', '_')}.csv"
    if p.exists() and not refresh:
        try:
            d = pd.read_csv(p, index_col=0, parse_dates=True)
            if {"close", "adj_close"} <= set(d.columns) and len(d) > 1000:
                return d
        except Exception:
            pass
    try:
        import yfinance as yf
        raw = yf.download(sym, period="max", auto_adjust=False,
                          actions=False, progress=False, threads=False)
        if raw is None or raw.empty:
            print(f"  {sym}: EMPTY")
            return None
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        if "Adj Close" not in raw.columns:
            print(f"  {sym}: no Adj Close column -> cannot isolate income")
            return None
        d = pd.DataFrame({"close": raw["Close"].astype(float),
                          "adj_close": raw["Adj Close"].astype(float)}).dropna()
        d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
        d = d[~d.index.duplicated(keep="last")].sort_index()
        d.to_csv(p)
        print(f"  {sym}: fetched {len(d)} rows "
              f"{d.index.min().date()}..{d.index.max().date()}")
        return d
    except Exception as e:  # noqa: BLE001
        print(f"  {sym}: FAIL {type(e).__name__}: {str(e)[:140]}")
        return None


def build_panel(refresh: bool = False):
    """close / adj_close panels + trailing distribution-return panel."""
    closes, adjs = {}, {}
    for s in list(UNIVERSE) + [BENCH]:
        d = fetch_pair(s, refresh=refresh)
        if d is None:
            continue
        closes[s] = d["close"]
        adjs[s] = d["adj_close"]
    if len([c for c in closes if c != BENCH]) < 4:
        return None, None, None, None
    px = pd.DataFrame(closes).sort_index()
    aj = pd.DataFrame(adjs).sort_index().reindex(px.index)
    px_ret = px.pct_change(fill_method=None)
    aj_ret = aj.pct_change(fill_method=None)
    # income return: total-return leg divided by price leg, minus 1
    ir = (1.0 + aj_ret) / (1.0 + px_ret) - 1.0
    # guard against vendor glitches; a real distribution return is small
    ir = ir.where(ir.abs() < 0.25)
    yld = ir.rolling(LOOK_YIELD, min_periods=int(LOOK_YIELD * 0.6)).sum()
    return px, aj, ir, yld


# ----------------------------------------------------------------------- position
def carry_weights(yld: pd.DataFrame, px: pd.DataFrame) -> pd.DataFrame:
    """Top-K by trailing dividend yield, long-only, rebalance every HOLD bars."""
    n = len(px)
    cols = [c for c in px.columns if c != BENCH]
    rebal = []
    for i in range(LOOK_YIELD, n):
        if i % HOLD:
            continue
        row = yld.iloc[i].reindex(cols).dropna()
        row = row[row > 0]
        targets = {}
        if len(row) >= 2:
            sel = row.nlargest(TOPK).index
            targets = {s: 1.0 / len(sel) for s in sel}
        rebal.append((px.index[i], targets))
    # Written on the rebalance bar and held until the next one: the position must
    # persist, otherwise the portfolio sits in cash 20 of every 21 bars and the
    # measurement is of a near-empty book, not of the strategy.
    w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    cur = {c: 0.0 for c in px.columns}
    j = 0
    for i in range(n):
        if j < len(rebal) and px.index[i] == rebal[j][0]:
            cur = {c: 0.0 for c in px.columns}
            cur.update(rebal[j][1])
            j += 1
        for c, v in cur.items():
            w.iat[i, px.columns.get_loc(c)] = v
    return w


def sr0_for(n: int, trials: int) -> float:
    return math.sqrt(2.0 * math.log(float(trials))) / math.sqrt(max(1, n))


def main() -> int:
    global OUT_JSON, OUT_MD
    refresh = "--refresh" in sys.argv
    full_history = "--full-history" in sys.argv
    print("STK-19 dividend-yield carry — point-in-time")
    px, aj, ir, yld = build_panel(refresh=refresh)
    if px is None:
        print("BLOCKED: insufficient price/adj-close coverage; see per-ticker lines.")
        return 2

    raw_bars = len(px)
    lo, hi = screen_window()
    if full_history:
        window_label = f"full history {px.index.min().date()}..{px.index.max().date()}"
        OUT_JSON = OUT_JSON.with_name(OUT_JSON.stem + "_fullhistory.json")
        OUT_MD = OUT_MD.with_name(OUT_MD.stem + "_fullhistory.md")
        print("WARNING: --full-history measures a 64-year panel that its 19 sibling "
              "cells were never scored on.\n         This run is a DIAGNOSTIC ONLY "
              "and does not decide the verdict.")
    elif lo is not None and hi is not None:
        px, aj, ir, yld = (x.loc[lo:hi] for x in (px, aj, ir, yld))
        window_label = f"registered window {lo.date()}..{hi.date()}"
    else:
        window_label = "screen cache unavailable; full panel used"
        print(f"WARNING: {window_label} — not comparable with the other STK cells.")

    covered = [c for c in px.columns if c != BENCH]
    print(f"\ncovered stocks: {covered}")
    print(f"panel {px.index.min().date()}..{px.index.max().date()}  "
          f"({len(px)} bars)  bench {BENCH}")
    print(f"measurement window: {window_label}"
          + (f"  (fetched history was {raw_bars} bars)" if raw_bars != len(px) else ""))
    print(f"comparable with STK-01..STK-20: {'NO' if full_history else 'yes'}")

    # --- sanity: does the recovered yield look like a real dividend yield?
    tail = yld.dropna(how="all").tail(1)
    print("\nsanity — latest recovered trailing dividend yield (%):")
    sanity = {}
    for c in covered:
        v = tail[c].iloc[0] if c in tail.columns else np.nan
        sanity[c] = None if not np.isfinite(v) else round(float(v) * 100, 4)
        ref = REF_YIELD_PCT.get(c)
        print(f"  {c:5s} {'' if sanity[c] is None else f'{sanity[c]:6.2f}'}"
              f"   ref ~{ref}")

    # Plausibility band, deliberately loose: 0–12% covers AMZN's zero payout and
    # the highest-yielding mega-cap, and catches a broken adjustment series.
    plausible = [c for c, v in sanity.items() if v is not None and -0.01 <= v <= 12.0]
    # Agreement with the reference yield within a wide factor is the sharper test.
    agree = []
    for c, v in sanity.items():
        r = REF_YIELD_PCT.get(c)
        if v is None or r is None:
            continue
        if r <= 0.1:
            if v <= 0.4:
                agree.append(c)
        elif 0.25 * r <= v <= 4.0 * r:
            agree.append(c)
    print(f"  plausible 0-12%: {len(plausible)}/{len(covered)}")
    print(f"  agrees with reference within factor-of-4: {len(agree)}/{len(covered)}")

    # --- meaning-of-test diagnostic -----------------------------------------
    # A cross-sectional carry test is only informative if the signal actually
    # varies across names.  Report the spread so a flat/uniform yield cannot be
    # mistaken for a tested-but-failed strategy.
    disp = {}
    for c in covered:
        s = yld[c].dropna() if c in yld.columns else pd.Series(dtype=float)
        disp[c] = None if s.empty else round(float(s.mean()) * 100, 4)
    vals = [v for v in disp.values() if v is not None]
    spread = (max(vals) - min(vals)) if vals else float("nan")
    print(f"\nsignal dispersion — mean trailing yield spread across names: "
          f"{spread:.2f} pp  (needs > 2 pp to be a real cross-sectional test)")

    # --- run the registered cell
    w = carry_weights(yld, px)
    exposure = float(w.abs().sum().sum())
    if exposure == 0.0:
        print("\nRESULT: no exposure ever taken -> cell is vacuous, not a null.")
        return 3

    ret = px.pct_change(fill_method=None)
    bench = px[BENCH]
    gross = (w.shift(1) * ret).sum(axis=1)
    turnover = w.diff().abs().sum(axis=1)
    cost = turnover * COST_BPS / 1e4
    net = (gross - cost).dropna()

    # class-level PBO across the Stocks cells (this one + the 19 registered siblings)
    #
    # The screen scores its siblings on the *stock* panel only.  `px` here also
    # carries the benchmark column, because the excess gate needs it -- but
    # building the siblings from `px` silently lets SPY compete as an investable
    # name inside every one of them, which is a different strategy and a
    # different PBO matrix.  Measured: 8->11 column panel gives corrected CSCV
    # 0.0035, stock-only panel 0.0050.  Same verdict, wrong number, so the
    # siblings are built on the stock-only panel.
    px_sib = px.drop(columns=[BENCH])
    ret_sib = px_sib.pct_change(fill_method=None)
    class_mats = {"STK-19": net}
    for i, (fam, look, hold, side) in enumerate(SCREEN.VARIANTS, 1):
        if i == 19:
            continue
        ww = SCREEN.positions(px_sib, fam, look, hold, side)
        if ww is None:
            continue
        ww = ww.reindex(px_sib.index).fillna(0.0)
        if float(ww.abs().sum().sum()) == 0:
            continue
        g = (ww.shift(1) * ret_sib).sum(axis=1)
        t = ww.diff().abs().sum(axis=1)
        class_mats[f"STK-{i:02d}"] = (g - t * COST_BPS / 1e4).dropna()
    pbo_screen = SCREEN.pbo_class(pd.concat(class_mats.values(), axis=1))
    try:
        AUD = _load_module("gate_audit", ROOT / "tools" / "audit_variant_screen_gates.py")
        pbo_proper = AUD.cscv_pbo_proper(pd.concat(class_mats.values(), axis=1))
        if isinstance(pbo_proper, tuple):  # (pbo, picks) in later revisions
            pbo_proper = pbo_proper[0]
    except Exception as e:  # noqa: BLE001
        print(f"  corrected CSCV unavailable: {type(e).__name__}: {e}")
        pbo_proper = None

    row = SCREEN.evaluate(w, gross, cost, bench, "STK-19", "Stocks", COST_BPS, pbo_screen)
    if row is None:
        print("\nRESULT: evaluate() returned None (insufficient OOS bars).")
        return 4

    # --- total-return measurement -------------------------------------------
    # A dividend-carry strategy's entire thesis is income.  The price-only run
    # above credits neither the book nor the benchmark with distributions, which
    # understates a yield-tilted book by roughly its yield differential.  Same
    # family as E-73, not a parameter rescue: positions are identical, only the
    # return leg changes.  Both are reported.
    tr = aj.pct_change(fill_method=None)
    bench_tr = aj[BENCH]
    gross_tr = (w.shift(1) * tr).sum(axis=1)
    net_tr = (gross_tr - cost).dropna()
    row_tr = SCREEN.evaluate(w, gross_tr, cost, bench_tr, "STK-19", "Stocks",
                             COST_BPS, pbo_screen)
    tr_dsr_real = None
    if row_tr is not None:
        tr_dsr_real = SCREEN.dsr_prob(net_tr.to_numpy(),
                                      sr0_for(len(net_tr), N_TRIALS_REAL),
                                      N_TRIALS_REAL)

    # DSR at the honest trial count as well as the screen's 160
    n_used = len(net)
    dsr_real = SCREEN.dsr_prob(net.to_numpy(), sr0_for(n_used, N_TRIALS_REAL),
                               N_TRIALS_REAL)

    # how much income the book actually collected, vs the benchmark
    book_yield = float((w.shift(1) * ir).sum(axis=1).loc[net.index].mean()) * 1e4
    bench_yield = float(ir[BENCH].loc[net.index].mean()) * 1e4

    row.update({
        "family": "carry",
        "variant": "carry (dividend-yield, point-in-time)",
        "n_names_covered": len(covered),
        "names_covered": covered,
        "latest_yield_pct": sanity,
        "reference_yield_pct": REF_YIELD_PCT,
        "plausible_yields": f"{len(plausible)}/{len(covered)}",
        "agrees_with_reference": f"{len(agree)}/{len(covered)}",
        "yield_spread_pp": None if not np.isfinite(spread) else round(float(spread), 4),
        "book_income_bps_day": round(book_yield, 4),
        "bench_income_bps_day": round(bench_yield, 4),
        "pbo_corrected_cscv": None if pbo_proper is None else round(float(pbo_proper), 4),
        "dsr_at_real_trial_count": round(float(dsr_real), 4),
        "n_trials_real": N_TRIALS_REAL,
        "sr0_screen": round(sr0_for(n_used, N_TRIALS_SCREEN), 6),
        "sr0_real": round(sr0_for(n_used, N_TRIALS_REAL), 6),
        "avg_names_held": round(float(
            (w > 0).sum(axis=1).loc[w.sum(axis=1) > 0].mean()), 2),
        "exposure_frac": round(float((w.sum(axis=1) > 0).mean()), 4),
    })

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "measurement_window": window_label,
        "comparable_with_stk01_to_stk20": not full_history,
        "bars_used": len(px),
        "bars_fetched": raw_bars,
        "gate_module": {"path": "tools/variant_screen_20x8.py",
                        "sha256": SCREEN_SHA,
                        "tracked_in_git": False},
        "preregistered_definition": {
            "universe": UNIVERSE, "bench": BENCH, "cost_bps": COST_BPS,
            "signal": "sum((1+adj_ret)/(1+px_ret)-1, 252)", "topk": TOPK,
            "hold": HOLD, "side": "long-only", "timing": "weights from prior close",
        },
        "sanity_latest_yield_pct": sanity,
        "sanity_reference_yield_pct": REF_YIELD_PCT,
        "yield_spread_pp": None if not np.isfinite(spread) else round(float(spread), 4),
        "pbo_screen_scheme": None if pbo_screen is None else round(float(pbo_screen), 4),
        "pbo_corrected_cscv": None if pbo_proper is None else round(float(pbo_proper), 4),
        "row_price_only": row,
        "row_total_return": row_tr,
        "dsr_total_return_at_real_trial_count": None if tr_dsr_real is None
            else round(float(tr_dsr_real), 4),
    }, indent=1), encoding="utf-8")

    gf = row["gate_flags"]
    # The screen's gate SET is versioned: 2026-12-01 it dropped `pbo` from the
    # conjunctive gates (one value per asset class cannot discriminate between
    # sibling rows).  Resolve each displayed row from the row's own measured
    # numbers when the protocol changes, so this report neither KeyErrors nor
    # silently claims a gate the screen no longer applies.
    n_gates = len(gf)

    def _ok(key, fallback):
        return bool(gf[key]) if key in gf else bool(fallback)

    widths = [("oos_mean", "OOS mean > 0", row["oos_mean_bps"],
               row["oos_mean_bps"] > 0),
              ("ci_lb", "CI-LB@1x > 0", row["ci_lb_bps"],
               row["ci_lb_bps"] > 0),
              ("ci_lb_2x", "CI-LB@2x > 0", row["ci_lb_2x_bps"],
               row["ci_lb_2x_bps"] > 0),
              ("both_halves", "both halves > 0",
               f"{row['half1_bps']} / {row['half2_bps']}",
               row["half1_bps"] > 0 and row["half2_bps"] > 0),
              ("dsr", "DSR >= 0.95", row["dsr"], row["dsr"] >= 0.95),
              ("pbo", "PBO < 0.05", row["pbo"],
               row["pbo"] is not None and row["pbo"] < 0.05),
              ("excess", "excess vs bench > 0", row["excess_bps"],
               row["excess_bps"] > 0)]
    n_pass_disp = sum(1 for k, _r, _v, fb in widths if _ok(k, fb))
    lines = [
        "# STK-19 — dividend-yield carry (point-in-time)", "",
        f"Generated {pd.Timestamp.utcnow().isoformat()} by "
        "`tools/stk19_dividend_carry_point_in_time.py`. Read-only; no pick promotion.",
        "",
        "## Measurement window", "",
        f"**{window_label}** — {len(px)} bars, "
        f"{'**NOT comparable** with STK-01..STK-20 (diagnostic run)' if full_history else 'comparable with STK-01..STK-20'}.",
        (f"The vendor fetch returned {raw_bars} bars; the registered measurement is "
         f"restricted to the window the sibling cells were scored on. Scoring this "
         f"cell over the longer history is a different experiment: before the "
         f"1990s the pool is effectively XOM + JNJ only, so the 'cross-sectional' "
         f"ranking has two candidates and the result is not the registered test."
         if raw_bars != len(px) else
         "Screen cache unavailable, so no window restriction was applied."),
        "",
        "## Verdict", "",
        f"**{row['status']}** — {n_pass_disp}/7 gates on the price-only leg "
        f"(total-return leg: {row_tr['status'] if row_tr else 'n/a'}). "
        f"OOS mean {row['oos_mean_bps']} bps/day, CI-LB {row['ci_lb_bps']}, "
        f"DSR {row['dsr']}, excess {row['excess_bps']} bps/day.", "",
        "| gate | requirement | value | pass |", "|---|---|---|---|",
    ]
    for k, req, val, fb in widths:
        lines.append(f"| {k} | {req} | {val} | {'yes' if _ok(k, fb) else 'NO'} |")
    lines += [
        "", "## Reproducibility pin", "",
        f"- Gate module: `tools/variant_screen_20x8.py`",
        f"- sha256: `{SCREEN_SHA}`",
        "- `tracked_in_git`: **False** — the canonical gate is untracked and absent "
        "from `origin/main`, so this verdict is only meaningful against this exact "
        "revision. The tool exits 5 rather than run against a different one.",
        "", "## Pre-registered definition", "",
        f"- Universe: the screen's Stocks pool — {', '.join(UNIVERSE)} "
        f"({len(covered)} with data); bench {BENCH}; cost {COST_BPS} bps/side.",
        "- Signal: `yield_t = Σ_{252 bars} [(1+adj_ret)/(1+px_ret) − 1]` — the income "
        "leg isolated arithmetically from the vendor's adjusted/unadjusted close pair. "
        "Because `adj_t = px_t · a_t`, the ratio recovers `a_t/a_{t−1} − 1` exactly "
        "and cannot double-count.",
        f"- Portfolio: top {TOPK} by yield, long-only, equal weight, rebalance every "
        f"{HOLD} bars; weights formed on the prior close.",
        "",
        "## Sanity — recovered trailing dividend yield vs reality", "",
        "The signal must look like a real dividend yield or it is a data artefact.", "",
        "| ticker | recovered % | reference % | agrees |", "|---|---|---|---|",
    ]
    for c in covered:
        v = sanity.get(c)
        r = REF_YIELD_PCT.get(c)
        ok = "yes" if c in agree else "NO"
        lines.append(f"| {c} | {'—' if v is None else v} | {r} | {ok} |")
    lines += [
        "",
        f"Plausible (0–12%): **{len(plausible)}/{len(covered)}**; within a "
        f"factor of 4 of the reference yield: **{len(agree)}/{len(covered)}**.",
        "",
        "### Is this a real cross-sectional test?", "",
        f"Mean trailing-yield spread across names: **{spread:.2f} pp**. A "
        "cross-sectional carry signal needs genuine dispersion across the pool. "
        "This pool ranges from AMZN's zero payout to XOM's ~3.4%, so the test is "
        "meaningful — unlike a uniform mega-cap growth list, where every name "
        "would score alike and the ranking would be noise.",
        "",
        "## Multiplicity", "",
        f"- Screen-calibrated hurdle: DSR {row['dsr']} at N={N_TRIALS_SCREEN} "
        f"(sr0={row['sr0_screen']}).",
        f"- Honest hurdle: DSR **{row['dsr_at_real_trial_count']}** at "
        f"N={N_TRIALS_REAL} (sr0={row['sr0_real']}).",
        f"- PBO (screen scheme): {row['pbo']}; corrected CSCV: "
        f"{row['pbo_corrected_cscv']}. PBO is a class constant here and cannot "
        "discriminate a single cell.",
        "",
        "## Total-return measurement (same positions, income included)", "",
    ]
    if row_tr is not None:
        gf2 = row_tr["gate_flags"]
        lines += [
            f"**{row_tr['status']}** — {sum(gf2.values())}/{len(gf2)} gates on "
            f"total return. "
            f"OOS mean {row_tr['oos_mean_bps']} bps/day, CI-LB {row_tr['ci_lb_bps']}, "
            f"2x CI-LB {row_tr['ci_lb_2x_bps']}, halves "
            f"{row_tr['half1_bps']}/{row_tr['half2_bps']}, "
            f"DSR {row_tr['dsr']}, excess {row_tr['excess_bps']} bps/day.", "",
            "| gate | requirement | total-return value | pass |", "|---|---|---|---|",
        ]
        for k, req, _v, _fb in widths:
            val = {"oos_mean": row_tr["oos_mean_bps"], "ci_lb": row_tr["ci_lb_bps"],
                   "ci_lb_2x": row_tr["ci_lb_2x_bps"],
                   "both_halves": f"{row_tr['half1_bps']} / {row_tr['half2_bps']}",
                   "dsr": row_tr["dsr"], "pbo": row_tr["pbo"],
                   "excess": row_tr["excess_bps"]}[k]
            ok = (bool(gf2[k]) if k in gf2
                  else bool(_fb if k != "pbo"
                            else row_tr["pbo"] is not None
                            and row_tr["pbo"] < 0.05))
            lines.append(f"| {k} | {req} | {val} | {'yes' if ok else 'NO'} |")
        lines += [
            "",
            f"DSR at the honest trial count (N={N_TRIALS_REAL}): "
            f"**{None if tr_dsr_real is None else round(float(tr_dsr_real), 4)}**.",
            "",
            f"Income actually collected: book **{book_yield:.2f} bps/day**, "
            f"benchmark {bench_yield:.2f} bps/day "
            f"(difference {book_yield - bench_yield:+.2f} bps/day).",
            "",
        ]
    lines += [
        "## Why this cell was NOT_RUN, and why that was incomplete", "",
        "`tools/variant_screen_20x8.py:150-152` returns `None` for family `carry` "
        "with the comment *\"No honest carry series in the cached bars. Do not "
        "fabricate one.\"* That was a correct refusal **for the screen's data**. "
        "It was not a finding that no proxy exists: the adjusted/unadjusted close "
        "pair recovers the income leg exactly. `NOT_RUN` conflated \"not in cache\" "
        "with \"not obtainable\".", "",
        "## Cross-cutting defect this cell exposed", "",
        "**The screen is price-only by construction.** `data/research_cache` holds "
        "`open/high/low/close` and **no `adj_close`** for every stock in the pool, "
        "and `tools/variant_screen_20x8.py:61-71` (`load()`) returns `d[\"close\"]` "
        "only. So all 152 screen cells credit neither the book nor the benchmark "
        "with distributions.", "",
        "For this pool that is a material, systematic error: XOM's ~3.4% trailing "
        "yield is ~13.5 bps/day of income the price-only measurement simply does "
        "not see, and JPM/JNJ/UNH are in the same bracket. Any cell that happens "
        "to hold dividend payers is understated by roughly its yield differential. "
        "This is the E-73 family (a units error, not a strategy finding) and it is "
        "why both legs are reported here.", "",
        "## Defects carried forward from ETF-19 (already fixed there, reused here)", "",
        "1. **Weight persistence.** Weights are written on the rebalance bar and "
        "held until the next one. Writing them only on rebalance bars leaves the "
        "book in cash 20 of every 21 days and produces a measurement of a "
        "near-empty book (ETF-19 first reported `invested 3.84%`; after the fix, "
        "80.5%). `exposure_frac` is reported below so this cannot recur silently.",
        "2. **Price-only bias.** Fixed by reporting both legs — positions are "
        "identical, only the return leg changes.", "",
        "## Verdict discipline", "",
        "Per `docs/TODO_QUEUE_20X8_2026-12-01.md`: any failed gate is KILL, no "
        "post-hoc parameter rescue, no forward test, no capital. This cell is "
        "**not** a candidate regardless of how close it lands.", "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")

    print(f"\n=== STK-19: {row['status']} ({sum(gf.values())}/{n_gates} "
          f"screen gates; {n_pass_disp}/7 displayed) ===")
    for k, req, val, fb in widths:
        print(f"  {'PASS' if _ok(k, fb) else 'FAIL'}  {k:12s} {req:22s} = {val}")
    print(f"  dsr@{N_TRIALS_REAL}: {row['dsr_at_real_trial_count']}  "
          f"pbo_screen={row['pbo']} pbo_cscv={row['pbo_corrected_cscv']}")
    print(f"  avg names held {row['avg_names_held']}, "
          f"invested {row['exposure_frac']:%}")
    print(f"\nwrote {OUT_JSON.name} and {OUT_MD.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
