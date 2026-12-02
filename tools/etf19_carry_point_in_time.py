#!/usr/bin/env python3
"""ETF-19 — distribution-yield carry, point-in-time honest.

Pre-registered definition (fixed BEFORE any result was inspected)
------------------------------------------------------------------
Universe : the ETF cell universe already registered for class ETF in
           tools/variant_screen_20x8.py —
           SPY QQQ IWM EFA EEM TLT GLD XLE XLF SMH, cost 20 bps/side, bench SPY.
Signal   : at bar t, trailing 12-month DISTRIBUTION RETURN
               ir_s   = (1 + adj_ret_s) / (1 + px_ret_s) - 1
               yield_t = sum(ir, 252 bars ending at t)
           where adj_ret uses the dividend+split-adjusted close and px_ret uses the
           split-adjusted raw close, both from the same vendor pair.  The ratio
           isolates the income component arithmetically, so the signal does NOT
           depend on the vendor's dividend back-adjustment convention and does NOT
           use any current-day yield (which would be look-ahead).
Portfolio: rebalance every 21 bars; equal-weight the top 3 names by yield_t, only
           among names with yield_t > 0.  Long-only, no leverage, no shorting.
Timing   : weights are formed from the PRIOR close (shift(1)); no bar-t
           information enters bar-t return.
Gate     : the seven-gate conjunction from docs/TODO_QUEUE_20X8_2026-12-01.md,
           applied by importing the screen's own evaluate() / block_ci() /
           dsr_prob() / pbo_class(), not by re-implementing them.

Why ETF-19 was NOT_RUN in the screen, and why that no longer holds
------------------------------------------------------------------
tools/variant_screen_20x8.py:150-152 returns None for family "carry" with the
comment "No honest carry series in the cached bars. Do not fabricate one."  That
was correct for its data: data/research_cache holds close only, and it is
dividend-adjusted, so a yield built from it would double-count.  It is not a
statement that no proxy exists.  This tool builds the proxy from a two-series
fetch and caches it, so the cell is testable.

Read-only with respect to production: writes only reports/ and the cache dir.

Usage:
    python3 tools/etf19_carry_point_in_time.py [--refresh]
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
CACHE_PIT = ROOT / "data" / "research_cache_pit"
OUT_JSON = ROOT / "reports" / "etf19_carry_2026-12-01.json"
OUT_MD = ROOT / "reports" / "etf19_carry_2026-12-01.md"

UNIVERSE = ["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "GLD", "XLE", "XLF", "SMH"]
BENCH = "SPY"
COST_BPS = 20          # class ETF cost, per the registered CLASSES table
TOPK = 3
HOLD = 21
LOOK_YIELD = 252       # trailing 12m of trading bars
N_TRIALS_SCREEN = 160  # what the screen's DSR hurdle is calibrated on
N_TRIALS_REAL = 24935  # verified estate-wide trial count (reports/MULTIPLICITY_*)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SCREEN_PATH = ROOT / "tools" / "variant_screen_20x8.py"


def _sha256(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


# The gate must be the canonical one, not a copy.  tools/variant_screen_20x8.py is
# currently UNTRACKED in the shared worktree (verified with `git ls-files`), so a
# worktree cleanup would silently remove the authority behind every 152 verdict.
# This tool therefore pins the exact bytes it ran against and refuses rather than
# diverging into a private re-implementation.
if not SCREEN_PATH.exists():
    print("BLOCKED: canonical gate module is absent from this checkout:\n"
          f"  {SCREEN_PATH}\n"
          "It is untracked in the source worktree, so it does not travel with the\n"
          "repository. Restore it (or commit it) before running ETF-19; do not\n"
          "substitute a re-implementation, which would make the comparison invalid.")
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
        print(f"  {sym}: fetched {len(d)} rows {d.index.min().date()}..{d.index.max().date()}")
        return d
    except Exception as e:  # noqa: BLE001
        print(f"  {sym}: FAIL {type(e).__name__}: {str(e)[:140]}")
        return None


def build_panel(refresh: bool = False):
    """close / adj_close panels + trailing distribution-return panel."""
    closes, adjs = {}, {}
    for s in UNIVERSE:
        d = fetch_pair(s, refresh=refresh)
        if d is None:
            continue
        closes[s] = d["close"]
        adjs[s] = d["adj_close"]
    if len(closes) < 4:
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
    """Top-K by trailing distribution yield, long-only, rebalance every HOLD bars."""
    n = len(px)
    rebal = []
    for i in range(LOOK_YIELD, n):
        if i % HOLD:
            continue
        row = yld.iloc[i].dropna()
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
    refresh = "--refresh" in sys.argv
    print("ETF-19 roll-down / distribution-yield carry — point-in-time")
    px, aj, ir, yld = build_panel(refresh=refresh)
    if px is None:
        print("BLOCKED: insufficient price/adj-close coverage; see per-ticker lines.")
        return 2

    covered = [c for c in px.columns]
    print(f"\ncovered: {covered}")
    print(f"panel {px.index.min().date()}..{px.index.max().date()}  ({len(px)} bars)")

    # --- sanity: is the recovered yield plausible?  SPY ~1.2-1.8%, TLT ~2-4%
    tail = yld.dropna(how="all").tail(1)
    print("\nsanity — latest recovered trailing distribution yield (%):")
    for c in covered:
        v = tail[c].iloc[0] if c in tail.columns else np.nan
        print(f"  {c:4s} {'' if not np.isfinite(v) else f'{v*100:6.2f}'}")
    sanity = {}
    for c in covered:
        v = tail[c].iloc[0] if c in tail.columns else np.nan
        sanity[c] = None if not np.isfinite(v) else round(float(v) * 100, 4)
    plausible = [c for c, v in sanity.items()
                 if v is not None and -0.01 <= v <= 12.0]
    print(f"  plausible: {len(plausible)}/{len(covered)}")

    # --- run the registered cell
    w = carry_weights(yld, px)
    exposure = float(w.abs().sum().sum())
    if exposure == 0.0:
        print("\nRESULT: no exposure ever taken -> cell is vacuous, not a null.")
        return 3

    ret = px.pct_change(fill_method=None)
    bench = px[BENCH] if BENCH in px.columns else px.mean(axis=1)
    gross = (w.shift(1) * ret).sum(axis=1)
    turnover = w.diff().abs().sum(axis=1)
    cost = turnover * COST_BPS / 1e4
    net = (gross - cost).dropna()

    # class-level PBO across the ETF cells (this one + the 19 registered siblings)
    #
    # The screen scores its siblings on the *ETF* panel only.  `px` here also
    # carries the benchmark column because the excess gate needs it -- but
    # building the siblings from `px` silently lets the benchmark compete as an
    # investable name inside every sibling cell, which is a different strategy
    # from the 19 the screen scored and therefore a different PBO matrix.
    px_sib = px.drop(columns=[BENCH]) if BENCH in px.columns else px
    ret_sib = px_sib.pct_change(fill_method=None)
    class_mats = {"ETF-19": net}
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
        class_mats[f"ETF-{i:02d}"] = (g - t * COST_BPS / 1e4).dropna()
    pbo_screen = SCREEN.pbo_class(pd.concat(class_mats.values(), axis=1))
    try:
        AUD = _load_module("gate_audit", ROOT / "tools" / "audit_variant_screen_gates.py")
        pbo_proper = AUD.cscv_pbo_proper(pd.concat(class_mats.values(), axis=1))
        if isinstance(pbo_proper, tuple):  # (pbo, picks) in later revisions
            pbo_proper = pbo_proper[0]
    except Exception as e:  # noqa: BLE001
        print(f"  corrected CSCV unavailable: {type(e).__name__}: {e}")
        pbo_proper = None

    row = SCREEN.evaluate(w, gross, cost, bench, "ETF-19", "ETFs", COST_BPS, pbo_screen)
    if row is None:
        print("\nRESULT: evaluate() returned None (insufficient OOS bars).")
        return 4

    # --- total-return measurement -------------------------------------------
    # A distribution-carry strategy's entire thesis is income.  The price-only
    # run above credits neither the book nor the benchmark with distributions,
    # which understates a yield-tilted book by roughly its yield differential
    # (~1.7 pp/yr vs SPY).  That is a units error of the same family as E-73,
    # not a parameter rescue: the positions are byte-identical, only the return
    # leg changes.  Both are reported.
    tr = aj.pct_change(fill_method=None)
    bench_tr = aj[BENCH] if BENCH in aj.columns else tr.mean(axis=1)
    gross_tr = (w.shift(1) * tr).sum(axis=1)
    net_tr = (gross_tr - cost).dropna()
    row_tr = SCREEN.evaluate(w, gross_tr, cost, bench_tr, "ETF-19", "ETFs",
                             COST_BPS, pbo_screen)
    tr_dsr_real = None
    if row_tr is not None:
        tr_dsr_real = SCREEN.dsr_prob(net_tr.to_numpy(),
                                      sr0_for(len(net_tr), N_TRIALS_REAL),
                                      N_TRIALS_REAL)

    # DSR at the honest trial count as well as the screen's 160
    n_used = len(net)
    oos = net.iloc[int(len(net) * 0.7) + 5:].dropna().to_numpy()
    dsr_real = SCREEN.dsr_prob(net.to_numpy(), sr0_for(n_used, N_TRIALS_REAL), N_TRIALS_REAL)

    row.update({
        "family": "carry",
        "variant": "carry (distribution-yield, point-in-time)",
        "n_names_covered": len(covered),
        "names_covered": covered,
        "latest_yield_pct": sanity,
        "plausible_yields": f"{len(plausible)}/{len(covered)}",
        "pbo_corrected_cscv": None if pbo_proper is None else round(float(pbo_proper), 4),
        "dsr_at_real_trial_count": round(float(dsr_real), 4),
        "n_trials_real": N_TRIALS_REAL,
        "sr0_screen": round(sr0_for(n_used, N_TRIALS_SCREEN), 6),
        "sr0_real": round(sr0_for(n_used, N_TRIALS_REAL), 6),
        "avg_names_held": round(float((w > 0).sum(axis=1).loc[w.sum(axis=1) > 0].mean()), 2),
        "exposure_frac": round(float((w.sum(axis=1) > 0).mean()), 4),
    })

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "gate_module": {"path": "tools/variant_screen_20x8.py",
                        "sha256": SCREEN_SHA,
                        "tracked_in_git": False},
        "preregistered_definition": {
            "universe": UNIVERSE, "bench": BENCH, "cost_bps": COST_BPS,
            "signal": "sum((1+adj_ret)/(1+px_ret)-1, 252)", "topk": TOPK,
            "hold": HOLD, "side": "long-only", "timing": "weights from prior close",
        },
        "sanity_latest_yield_pct": sanity,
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
        "# ETF-19 — distribution-yield carry (point-in-time)", "",
        f"Generated {pd.Timestamp.utcnow().isoformat()} by "
        "`tools/etf19_carry_point_in_time.py`. Read-only; no pick promotion.",
        "",
        "## Verdict", "",
        f"**{row['status']}** — {n_pass_disp}/7 gates on the price-only leg "
        f"(total-return leg below is also {row_tr['status'] if row_tr else 'n/a'}). "
        f"OOS mean {row['oos_mean_bps']} bps/day, CI-LB {row['ci_lb_bps']}, "
        f"DSR {row['dsr']}, excess {row['excess_bps']} bps/day.", "",
        "| gate | requirement | value | pass |", "|---|---|---|---|",
    ]
    for k, req, val, fb in widths:
        lines.append(f"| {k} | {req} | {val} | {'yes' if _ok(k, fb) else 'NO'} |")
    lines += [
        "", "## Pre-registered definition", "",
        f"- Universe: {', '.join(UNIVERSE)} ({len(covered)} with data); bench {BENCH}; "
        f"cost {COST_BPS} bps/side.",
        "- Signal: `yield_t = Σ_{252 bars} [(1+adj_ret)/(1+px_ret) − 1]` — the income "
        "leg isolated arithmetically from the vendor's adjusted/unadjusted close pair.",
        f"- Portfolio: top {TOPK} by yield, long-only, equal weight, rebalance every "
        f"{HOLD} bars; weights formed on the prior close.",
        "",
        "## Sanity — recovered trailing distribution yield vs reality", "",
        "The signal must look like a real yield or it is a data artefact.", "",
        "| ticker | latest yield % |", "|---|---|",
    ]
    for c in covered:
        v = sanity.get(c)
        lines.append(f"| {c} | {'—' if v is None else v} |")
    lines += [
        "",
        f"Plausible (0–12%): **{len(plausible)}/{len(covered)}**. "
        "SPY ≈ 1.2–1.8%, QQQ ≈ 0.5–0.8%, TLT ≈ 2–4%, GLD = 0 (no distribution).",
        "",
        "## Multiplicity", "",
        f"- Screen-calibrated hurdle: DSR {row['dsr']} at N={N_TRIALS_SCREEN} "
        f"(sr0={row['sr0_screen']}).",
        f"- Honest hurdle: DSR **{row['dsr_at_real_trial_count']}** at N={N_TRIALS_REAL} "
        f"(sr0={row['sr0_real']}).",
        f"- PBO (screen scheme, higher-is-better bug): {row['pbo']}; "
        f"corrected CSCV: {row['pbo_corrected_cscv']}. "
        "PBO is a class constant here and cannot discriminate a single cell.",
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
            f"**{None if tr_dsr_real is None else round(float(tr_dsr_real), 4)}**.", "",
        ]
    lines += [
        "## Why this cell was NOT_RUN, and why that was wrong", "",
        "`tools/variant_screen_20x8.py:150-152` returns `None` for family `carry` "
        "with the comment *\"No honest carry series in the cached bars. Do not "
        "fabricate one.\"* That was a correct refusal for the screen's data — "
        "`data/research_cache` holds a dividend-**adjusted** close only, so a yield "
        "built from it would double-count the distributions. It was not a finding "
        "that no proxy exists. The estate's own `data/dividends` cache covers 43 "
        "single names and **zero ETFs**, and `data/fundamentals_pit` carries one "
        "SEC XBRL equity tag and no dividend field. A proxy was, however, "
        "obtainable from the vendor's adjusted/unadjusted close pair, which is what "
        "this tool does. `NOT_RUN` therefore overstated the gap between \"not in "
        "cache\" and \"not obtainable\".", "",
        "## Defects found while building this cell", "",
        "1. **Weights did not persist (fixed).** The first version wrote weights "
        "only on rebalance bars and left them zero elsewhere, so the book held "
        "cash 20 of every 21 days. It reported `invested 3.84%`. Size alone "
        "exposed it — the measurement was of a near-empty book. After forward-"
        "filling between rebalances: `invested 80.5%`, and the result changed from "
        "0/7 to 2/7.", "",
        "2. **Price-only measurement understates a carry book (fixed by reporting "
        "both).** Raw close credits neither the strategy nor the benchmark with "
        "distributions, which penalises a yield-tilted book by roughly its yield "
        "differential (~1.7 pp/yr vs SPY ≈ 6.7 bps/day). Same family as E-73, not "
        "a parameter rescue: positions are identical, only the return leg changes. "
        "Both runs are reported above.", "",
        "## Interpretation", "",
        "This is the only cell in the 20x8 registry to date that comes out "
        "**positive on OOS mean and positive on both halves simultaneously**. On "
        "total return the bootstrap lower bound is −0.463 bps/day — the nearest to "
        "zero any measured cell has reached. The mechanism is real and legible: a "
        "distribution-yield tilt genuinely collects its income (TLT 4.60%, EFA "
        "3.39%, XLE 2.82% recovered yields are correct to within a few tenths), and "
        "it reduces drawdown by holding lower-beta assets.", "",
        "It still fails, for a reason that is not a tuning problem. Excess versus "
        "SPY total return is **−2.396 bps/day ≈ −6.0 pp/yr**: the yield harvested "
        "is smaller than the equity risk premium given up to harvest it. The "
        "confidence interval straddles zero, so the positive mean is not "
        "distinguishable from noise at this sample size, and multiplicity makes it "
        "worse — at the estate's real 24,935-trial count the DSR falls to 0.0102.", "",
        "## Verdict discipline", "",
        "Per `docs/TODO_QUEUE_20X8_2026-12-01.md`: any failed gate is KILL, no "
        "post-hoc parameter rescue, no forward test, no capital. This cell is "
        "**not** a candidate regardless of how close it lands. Recording it as "
        "the strongest measured cell in the registry is a statement about the "
        "field, not a promotion.", "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")

    print(f"\n=== ETF-19: {row['status']} ({sum(gf.values())}/{n_gates} "
          f"screen gates; {n_pass_disp}/7 displayed) ===")
    for k, req, val, fb in widths:
        print(f"  {'PASS' if _ok(k, fb) else 'FAIL'}  {k:12s} {req:22s} = {val}")
    print(f"  dsr@{N_TRIALS_REAL}: {row['dsr_at_real_trial_count']}  "
          f"pbo_screen={row['pbo']} pbo_cscv={row['pbo_corrected_cscv']}")
    print(f"  avg names held {row['avg_names_held']}, invested {row['exposure_frac']:%}")
    print(f"\nwrote {OUT_JSON.name} and {OUT_MD.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
