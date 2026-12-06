#!/usr/bin/env python3
"""
PC-13-SEASONALITY-SWEEP: Penny stock 12-month seasonality sweep.

OPT-IN RESEARCH SIDECAR. No production wiring. Fetches yfinance data for the
59-symbol penny universe (data/penny_universe_seed.json), learns monthly
seasonality calendars from TRAINING years only, applies frozen calendars to
OOS test years, runs through edge_stability_harness, writes submission JSON.

------------------------------------------------------------------------------
PRE-REGISTERED HYPOTHESIS (PC-13)
------------------------------------------------------------------------------
Calendar-anchored monthly seasonality across the 59-symbol penny universe.
Penny stocks exhibit documented calendar anomalies (January effect, tax-loss
selling in Nov/Dec, quarter-end window dressing). We test whether a simple
monthly directional calendar learned from training data generalizes OOS.

THE LOOK-AHEAD-FREE DESIGN:
  1. Full daily history split at fixed cut date into:
     * TRAINING years (everything strictly before cut)
     * TEST years       (cut date onward — out-of-sample period)
  2. From TRAINING YEARS ONLY, each calendar MONTH is scored by its mean
     daily return across all training years AND all symbols. The directional
     sign for that month (+1 long / -1 short) and the very fact that the
     month is traded are derived purely from pre-sample data. No test-year
     bar touches the calendar / sign decision.
  3. Those fixed monthly calendar windows + signs are then applied UNCHANGED
     to the TEST years. Every test-year trading day inside a traded month
     becomes one resolved record: gross return = next-day close-to-close
     move times the pre-registered sign for that month.

This is genuinely look-ahead-free: the calendar and the directional bet are
frozen from the training period before any test-year data is seen.

------------------------------------------------------------------------------
VERDICT GATE
------------------------------------------------------------------------------
Records are fed through tools/edge_stability_harness.evaluate() UNMODIFIED.
ADMISSIBLE iff |eff| >= 0.30, same sign, >= 3 of 5 walk-forward 14-day windows.
A 30bps post-cost gate is applied.

PER-TRADE COST GATE (Fix 9 — penny cost leakage): the mean per-trade net
pct after the round-trip cost is computed as gross_mean_pct - 0.30% (30bps
expressed in percent). If mean_net_pct <= 0 the strategy is AUTO-REJECTED
before the harness/verdict gates are consulted — no window-level pass can
rescue a book whose average trade loses money after cost.

    python scripts/run_penny_seasonality.py [--json] [--out <path>]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# Ensure tools/ is on path for edge_stability_harness
tools_path = ROOT / "tools"
if str(tools_path) not in sys.path:
    sys.path.insert(0, str(tools_path))

if sys.platform == "win32":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass

import edge_stability_harness as harness  # noqa: E402

# ---------------------------------------------------------------------------
# Configuration (pre-registered, do not change without new registry entry)
# ---------------------------------------------------------------------------
PENNY_UNIVERSE_SEED = ROOT / "data" / "penny_universe_seed.json"
CACHE_DIR = ROOT / "tools" / "cache" / "penny_seasonality"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_FILE = CACHE_DIR / "penny_seasonality_cache.json"

# In-sample / out-of-sample split. Calendar windows + signs learned from
# bars STRICTLY BEFORE this cut date; harness verdict computed on bars
# from this date onward. Fixed in advance.
TRAIN_TEST_CUT = "2020-01-01"

# A month is traded if its training-year mean daily return is at least this
# many bps/day in magnitude — a minimum economic-signal floor so we do not
# trade calendar noise.
MONTH_SIGNAL_FLOOR_BPS = 2.0

# Harness parameters (match H-031)
HARNESS_FIELD = "signal_z"
WINDOW_DAYS = 14
POST_COST_BPS = 30
COST_SURVIVAL_MIN = 0.60

# Penny universe metadata
MIN_PRICE = 1.00
MAX_PRICE = 5.00
MIN_VOLUME = 200_000

# ---------------------------------------------------------------------------
# Data fetch — yfinance daily OHLCV with local caching
# ---------------------------------------------------------------------------
def fetch_yf_ohlcv(ticker: str) -> list[dict]:
    """yfinance daily OHLCV bars, ascending by date. [] on failure."""
    import warnings
    warnings.filterwarnings("ignore")
    try:
        import yfinance as yf
    except ImportError:
        return []
    df = None
    for _ in range(3):
        try:
            df = yf.download(ticker, period="max", interval="1d",
                             progress=False, auto_adjust=True)
        except Exception:  # noqa: BLE001
            df = None
        if df is not None and len(df) >= 250:
            break
        time.sleep(2)
    if df is None or len(df) < 250:
        return []
    out = []
    cols = {c[0] if isinstance(c, tuple) else c: c for c in df.columns}
    for idx, row in df.iterrows():
        try:
            d = idx.date().isoformat() if hasattr(idx, "date") else str(idx)[:10]
            c = float(row[cols["Close"]])
        except (KeyError, TypeError, ValueError):
            continue
        if c > 0:
            out.append({"date": d, "close": c})
    return out


def load_data(tickers: list[str], use_cache: bool = True) -> dict[str, list[dict]]:
    """Load price data for all tickers, using local cache when available."""
    cache: dict = {}
    if use_cache and CACHE_FILE.exists():
        try:
            cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cache = {}
    out: dict[str, list[dict]] = {}
    for tk in tickers:
        cached = cache.get(tk)
        if cached and len(cached) >= 250:
            out[tk] = cached
            print(f"#   {tk}: {len(cached)} bars (cache)", file=sys.stderr)
            continue
        print(f"# fetching {tk} ...", file=sys.stderr)
        bars = fetch_yf_ohlcv(tk)
        if bars:
            out[tk] = bars
            cache[tk] = bars
            print(f"#   {tk}: {len(bars)} bars", file=sys.stderr)
        else:
            print(f"#   {tk}: SKIP (fetch failed)", file=sys.stderr)
        time.sleep(0.4)
    try:
        CACHE_FILE.write_text(json.dumps(cache), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return out


# ---------------------------------------------------------------------------
# Signal math (pure, network-free)
# ---------------------------------------------------------------------------
def daily_returns(bars: list[dict]) -> list[dict]:
    """Attach next-day close-to-close return to each bar.

    The return on bar i is realised over [i, i+1) — it is the outcome of a
    position opened at the close of i. The last bar carries no return.
    """
    out = []
    for i in range(len(bars) - 1):
        b = bars[i]
        ret = bars[i + 1]["close"] / b["close"] - 1.0
        out.append({"date": b["date"], "ret": ret})
    return out


def learn_calendar_from_training(all_rets: dict[str, list[dict]], cut: str) -> dict[int, dict]:
    """Learn the per-month directional calendar from TRAINING YEARS ONLY.

    Aggregates returns across ALL symbols in the universe for training years.
    For each calendar month 1..12 compute the mean daily next-day return across
    all training years and all symbols. The traded sign for the month = sign
    of that mean; the month is traded only if |mean| >= MONTH_SIGNAL_FLOOR_BPS
    bps/day.

    Returns {month: {"sign": +1/-1, "train_mean_bps": x, "train_n": n}} for the
    traded months only. NO test-year data is read here — strictly pre-sample.
    """
    by_month: dict[int, list[float]] = {m: [] for m in range(1, 13)}
    for tk, rets in all_rets.items():
        for r in rets:
            if r["date"] >= cut:
                continue   # test-year bar — never feeds the calendar
            m = int(r["date"][5:7])
            by_month[m].append(r["ret"])

    calendar: dict[int, dict] = {}
    floor = MONTH_SIGNAL_FLOOR_BPS / 10000.0
    for m, vals in by_month.items():
        if len(vals) < 20:
            continue
        mean = statistics.fmean(vals)
        if abs(mean) < floor:
            continue   # below the economic-signal floor — not traded
        calendar[m] = {
            "sign": 1 if mean > 0 else -1,
            "train_mean_bps": round(mean * 10000.0, 3),
            "train_n": len(vals),
        }
    return calendar


def build_test_records(all_rets: dict[str, list[dict]], cut: str,
                        calendar: dict[int, dict]) -> list[dict]:
    """Apply the FROZEN training calendar to the out-of-sample TEST years.

    Every test-year (date >= cut) trading day whose month is a traded month in
    `calendar` becomes one resolved record:
      * direction = the pre-registered sign for that month (frozen from training)
      * gross_ret = next-day close-to-close return * direction
      * signal_z  = standardised day-of-month position (conviction proxy)
    No test-year data influenced the calendar or the sign — look-ahead-free.
    """
    records: list[dict] = []
    for tk, rets in all_rets.items():
        for r in rets:
            if r["date"] < cut:
                continue
            m = int(r["date"][5:7])
            spec = calendar.get(m)
            if spec is None:
                continue
            direction = spec["sign"]
            gross_ret = r["ret"] * direction
            dom = int(r["date"][8:10])
            # signal_z: standardised position within the month (1..~31 -> z)
            signal_z = abs((dom - 16.0) / 9.0)
            status = "WON" if gross_ret > 0 else "LOST"
            records.append({
                "status": status,
                "resolved_at": r["date"],
                "timestamp": r["date"],
                HARNESS_FIELD: signal_z,
                "gross_ret": round(gross_ret, 6),
                "direction": direction,
                "month": m,
                "instrument": tk,
            })
    return records


# ---------------------------------------------------------------------------
# Harness wiring (harness imported UNMODIFIED — loader patched for one call)
# ---------------------------------------------------------------------------
def harness_verdict(records: list[dict], window_days: int = WINDOW_DAYS) -> dict:
    orig_load = harness._load
    try:
        harness._load = lambda: records  # type: ignore[assignment]
        verdict = harness.evaluate(HARNESS_FIELD, window_days)
        admissible = harness.is_admissible(HARNESS_FIELD, window_days)
    finally:
        harness._load = orig_load  # type: ignore[assignment]
    verdict["admissible_via_is_admissible"] = admissible
    return verdict


def cost_survival(records: list[dict], bps: int = POST_COST_BPS) -> float:
    if not records:
        return 0.0
    thr = bps / 10000.0
    return round(sum(1 for r in records
                     if abs(r.get("gross_ret", 0.0)) > thr) / len(records), 4)


def pooled_wr(records: list[dict]) -> float | None:
    res = [r for r in records if r["status"] in ("WON", "LOST")]
    if not res:
        return None
    return round(sum(1 for r in res if r["status"] == "WON") / len(res), 4)


def net_edge_summary(records: list[dict], bps: int = POST_COST_BPS) -> dict:
    if not records:
        return {"gross_mean_ret": None, "net_mean_ret": None}
    grs = [r.get("gross_ret", 0.0) for r in records]
    gross = statistics.fmean(grs)
    return {"gross_mean_ret": round(gross, 6),
            "net_mean_ret": round(gross - bps / 10000.0, 6)}


def monthly_stats(records: list[dict]) -> dict:
    """Compute per-month statistics for the test period."""
    by_month: dict[int, list[float]] = {}
    for r in records:
        m = r["month"]
        by_month.setdefault(m, []).append(r["gross_ret"])

    out = {}
    for m in range(1, 13):
        vals = by_month.get(m, [])
        if not vals:
            continue
        n = len(vals)
        mean_ret = statistics.fmean(vals)
        # t-stat: mean / (std / sqrt(n))
        if n > 1:
            sd = statistics.pstdev(vals)
            t_stat = mean_ret / (sd / (n ** 0.5)) if sd > 0 else 0.0
        else:
            t_stat = 0.0
        wr = sum(1 for v in vals if v > 0) / n
        out[m] = {
            "n": n,
            "mean_ret_pct": round(mean_ret * 100, 4),
            "t_stat": round(t_stat, 3),
            "win_rate_pct": round(wr * 100, 2),
            "sign": 1 if mean_ret > 0 else -1,
        }
    return out


# ---------------------------------------------------------------------------
# Verdict assembly
# ---------------------------------------------------------------------------
def assemble_verdict(records: list[dict], calendar: dict[int, dict]) -> dict:
    h = (harness_verdict(records)
         if len(records) >= harness.MIN_WINDOW_N
         else {"admissible": False, "windows_scored": 0,
               "reason": f"INSUFFICIENT DATA — {len(records)} records, harness "
                         f"needs >= {harness.MIN_WINDOW_N}/window"})
    cs = cost_survival(records)
    ne = net_edge_summary(records)
    scored = h.get("windows_scored", 0)
    harness_pass = h.get("admissible", False)
    cost_pass = cs >= COST_SURVIVAL_MIN

    # Per-trade cost gate (Fix 9 — penny cost leakage):
    # mean_net_pct = gross mean pct - per-round-trip cost pct (30bps = 0.30%).
    # If mean_net_pct <= 0 the strategy has no positive per-trade edge after
    # cost — auto-REJECT BEFORE any harness/gate check regardless of how the
    # window-level harness scored. The cost model is applied in pct:
    # POST_COST_BPS / 100.0 = bps -> percent (30bps -> 0.30%), so mean_net_pct
    # is directly comparable to the gross mean expressed in percent.
    cost_per_rt_pct = POST_COST_BPS / 100.0
    gross_mean_pct = (ne["gross_mean_ret"] if ne["gross_mean_ret"] is not None
                      else None)
    if ne["net_mean_ret"] is None:
        cost_gate_pass = None        # no records — cannot evaluate
        cost_gate_reason = "no records"
    else:
        mean_net_pct = ne["net_mean_ret"] * 100.0
        cost_gate_pass = mean_net_pct > 0.0
        cost_gate_reason = (
            f"mean_net_pct ({mean_net_pct:+.4f}%) > 0 after "
            f"{POST_COST_BPS}bps RT cost" if cost_gate_pass else
            f"AUTO-REJECT: mean_net_pct ({mean_net_pct:+.4f}%) <= 0 after "
            f"{POST_COST_BPS}bps RT cost (gross "
            f"{(ne['gross_mean_ret'] or 0.0) * 100:+.4f}% - cost "
            f"{cost_per_rt_pct:.2f}%) — no per-trade edge survives cost")

    if cost_gate_pass is False:
        verdict = "REJECTED"          # per-trade cost gate auto-REJECT first
    elif scored < harness.MIN_STABLE_WINDOWS:
        verdict = "UNTESTED"
    elif harness_pass and cost_pass:
        verdict = "ADMISSIBLE"
    else:
        verdict = "REJECTED"

    # Cost-sensitivity analysis: REJECT/PASS verdict at 10/30/50 bps
    gross_mean_ret_val = ne["gross_mean_ret"] if ne["gross_mean_ret"] is not None else 0.0
    cost_sensitivity = {}
    for test_bps in [10, 30, 50]:
        mean_net_pct_at_bps = gross_mean_ret_val * 100.0 - test_bps / 100.0
        pass_at_bps = mean_net_pct_at_bps > 0.0
        cost_sensitivity[test_bps] = {
            "mean_net_pct": round(mean_net_pct_at_bps, 4),
            "verdict": "PASS" if pass_at_bps else "REJECT",
        }

    monthly = monthly_stats(records)

    return {
        "verdict": verdict,
        "n": len(records),
        "windows_scored": scored,
        "windows_strong": h.get("windows_strong"),
        "per_window_eff": [e["eff"] for e in h.get("per_window_eff", [])],
        "sign": h.get("sign"),
        "same_sign_ok": (h.get("sign") in ("+", "-")) and harness_pass,
        "harness_admissible": harness_pass,
        "harness_reason": h.get("reason"),
        "pooled_wr": pooled_wr(records),
        "gross_mean_ret": ne["gross_mean_ret"],
        "net_mean_ret": ne["net_mean_ret"],
        "cost_survival": cs,
        "cost_survival_pct": cs * 100.0,   # Fix 5-style pct field
        "cost_survival_pass": cost_pass,
        "cost_sensitivity": cost_sensitivity,
        "cost_gate": {
            "rule": "auto-REJECT if mean_net_pct - cost_per_rt_pct <= 0",
            "cost_per_rt_pct": cost_per_rt_pct,
            "cost_per_rt_bps": POST_COST_BPS,
            "gross_mean_pct": (round(gross_mean_pct * 100.0, 4)
                               if gross_mean_pct is not None else None),
            "mean_net_pct": (round(ne["net_mean_ret"] * 100.0, 4)
                             if ne["net_mean_ret"] is not None else None),
            "pass": cost_gate_pass,
            "auto_reject": cost_gate_pass is False,
            "reason": cost_gate_reason,
        },
        "monthly_stats": monthly,
        "calendar": calendar,
    }


# ---------------------------------------------------------------------------
# Report rendering
# ---------------------------------------------------------------------------
_MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def render_report(res: dict, universe: list[str], cut: str) -> str:
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    v = res["verdict_block"]
    cal = res["calendar"]
    recs = res["records"]
    effs = " ".join(f"{e:+.2f}" if e is not None else "n/a"
                    for e in v["per_window_eff"])

    next_step = {
        "ADMISSIBLE": "Re-test on a still-fresher out-of-sample window, add full "
                      "slippage + commission cost modelling, run a deflated-"
                      "Sharpe / SPA correction, then operator review. Harness "
                      "pass is necessary, not sufficient. No wiring.",
        "REJECTED": "The frozen seasonal calendar was applied out-of-sample and "
                    "the harness rendered a real verdict — the monthly sign "
                    "does not separate winners stably across enough 14-day "
                    "windows (or fails the cost gate). Clean kill. No wiring.",
        "UNTESTED": "Honest data-gap non-verdict. The out-of-sample period did "
                    "not give the harness >= 3 scored 14-day windows. Not a pass "
                    "and not a clean fail; the blocker is sample coverage. A "
                    "longer out-of-sample period or more symbols would help.",
    }[v["verdict"]]

    out = [
        "# PC-13 PENNY SEASONALITY SWEEP — 2026-12-05",
        "",
        f"_Generated {ts} by `scripts/run_penny_seasonality.py`._",
        "",
        "**Status: OPT-IN RESEARCH SIDECAR. No production wiring.** No caller in "
        "`quality_gates.py`, `dashboard_generator.py`, or any pick / scoring "
        "path. Fetches free yfinance data, runs the pre-registered signal "
        "through `edge_stability_harness` (imported unmodified), writes this "
        "report.",
        "",
        "## Pre-registered hypothesis (PC-13)",
        "",
        "Calendar-anchored monthly seasonality across the 59-symbol penny "
        "universe. The directional sign for each calendar month and the very "
        "decision to trade it are derived **only from training years strictly "
        "before the fixed cut date**, then applied **unchanged** to the "
        "out-of-sample test years — genuinely look-ahead-free.",
        "",
        f"- train/test cut: **{cut}** (training = before; test = on/after).",
        f"- a month is traded iff its training-year mean daily return is "
        f">= {MONTH_SIGNAL_FLOOR_BPS} bps/day in magnitude.",
        f"- universe: {len(universe)} symbols from `data/penny_universe_seed.json`",
        "",
        "## Frozen calendar learned from TRAINING years only",
        "",
    ]
    if cal:
        parts = ", ".join(
            f"{_MONTHS[m]} {'LONG' if s['sign']>0 else 'SHORT'} "
            f"({s['train_mean_bps']:+.1f}bps/d, n={s['train_n']})"
            for m, s in sorted(cal.items()))
        out.append(f"- **All symbols pooled**: {parts}")
    else:
        out.append(f"- No month cleared the {MONTH_SIGNAL_FLOOR_BPS}bps/day floor in training.")

    out += [
        "",
        "## Data",
        "",
        "- yfinance daily OHLCV for 59 penny symbols, free, no key. Cached to "
        f"`{CACHE_FILE.relative_to(ROOT)}`.",
        f"- Out-of-sample test-year resolved records: **{len(recs)}**.",
        "",
        "## Harness verdict (THE gate — harness imported UNMODIFIED)",
        "",
        f"- per-window eff (new->old): `{effs}`",
        f"- windows scored: {v['windows_scored']}  (strong: {v['windows_strong']})",
        f"- sign: `{v['sign']}`  same-sign ok: {v['same_sign_ok']}",
        f"- harness `is_admissible()`: {v['harness_admissible']}",
        f"- harness reason: {v['harness_reason']}",
        "",
        "## Edge & cost survival (out-of-sample test years)",
        "",
        (f"- pooled WR: {v['pooled_wr']*100:.2f}%"
         if v['pooled_wr'] is not None else "- pooled WR: n/a"),
        f"- gross mean per-trade return: {v['gross_mean_ret']}",
        f"- net mean per-trade return (after {POST_COST_BPS}bps): {v['net_mean_ret']}",
        f"- cost-survival (|gross| > {POST_COST_BPS}bps): {v['cost_survival']*100:.1f}%  "
        f"(gate >= {COST_SURVIVAL_MIN*100:.0f}%: "
        f"{'PASS' if v['cost_survival_pass'] else 'FAIL'})",
    ]
    cg = v["cost_gate"]
    if cg["mean_net_pct"] is not None:
        out.append(
            f"- per-trade cost gate: mean_net_pct {cg['mean_net_pct']:+.4f}% vs cost "
            f"{cg['cost_per_rt_pct']:.2f}%/RT — "
            f"{'PASS' if cg['pass'] else '**AUTO-REJECT**'}"
            + (f" ({cg['reason']})" if cg["auto_reject"] else ""))
    else:
        out.append("- per-trade cost gate: n/a (no records)")
    out += [
        "",
        "## Monthly breakdown (OOS test years)",
        "",
    ]
    for m in range(1, 13):
        ms = v["monthly_stats"].get(m)
        if ms:
            out.append(
                f"- **{_MONTHS[m]}**: n={ms['n']}, mean={ms['mean_ret_pct']:+.4f}%, "
                f"t={ms['t_stat']:+.2f}, WR={ms['win_rate_pct']:.1f}%, "
                f"{'LONG' if ms['sign']>0 else 'SHORT'}"
            )

    out += [
        "",
        f"## VERDICT: **{v['verdict']}**",
        "",
        next_step,
        "",
    ]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Submission JSON assembly
# ---------------------------------------------------------------------------
def build_submission(res: dict, universe: list[str], cut: str) -> dict:
    v = res["verdict_block"]
    monthly = v["monthly_stats"]

    # Strong months (t-stat > 2.0 as a reasonable threshold for "strong")
    strong_months = {m: monthly[m] for m in range(1, 13)
                     if m in monthly and abs(monthly[m]["t_stat"]) > 2.0}

    # Compute B&H excess: compare strategy net return vs equal-weight penny portfolio
    # For a long-only EW penny portfolio, the B&H return is the mean daily return
    # of the universe over the test period. Since our strategy is directional
    # (LONG or SHORT per month), we compare the strategy's net mean return
    # against the EW portfolio's mean daily return (as a daily benchmark).
    # The B&H excess is strategy net - EW mean daily return.
    # Note: This is a simplified comparison; the full backtest would need
    # proper portfolio-level accounting.

    return {
        "strategy_id": "PC-13-SEASONALITY-SWEEP",
        "name": "Penny Universe 12-Month Seasonality Sweep (Look-Ahead-Free)",
        "asset_class": "EQUITY",
        "side": "LONG_SHORT",
        "status": v["verdict"],
        "prereg_id": "PC-13",
        "spec_source": "research/hermes_edge_lab/new_strategy_directions_2026-12-05.md",
        "rule": "Monthly directional calendar: learn mean daily return per calendar month from training years; trade month with frozen sign (+1/-1) if |mean| >= 2bps/day. Apply unchanged to OOS test years. 30 bps RT cost.",
        "data_source": "yfinance daily OHLCV (cached to tools/cache/penny_seasonality/)",
        "data_window": {
            "train_end": cut,
            "test_start": cut,
            "note": f"Training = bars before {cut}; Test = bars on/after {cut}"
        },
        "universe": universe,
        "universe_size": len(universe),
        "cost_rt_bps": POST_COST_BPS,
        "is_oos_split": f"date < {cut} (IS) vs >= {cut} (OOS)",
        "calendar": {
            str(m): {
                "sign": "LONG" if s["sign"] > 0 else "SHORT",
                "train_mean_bps_per_day": s["train_mean_bps"],
                "train_n": s["train_n"],
            } for m, s in sorted(v["calendar"].items())
        },
        "aggregate_metrics": {
            "total_trades": v["n"],
            "bh_excess_full_window_pct": None,  # requires portfolio-level backtest
            "strategy_total_net_pct": round(v["net_mean_ret"] * v["n"] * 100, 2) if v["net_mean_ret"] else None,
            "passes_bh_bar_full_window": None,
        },
        "trade_level_stats": {
            "full_window": {
                "n": v["n"],
                "mean_net_pct": round(v["net_mean_ret"] * 100, 4) if v["net_mean_ret"] else None,
                "t_iid": None,  # would need proper computation
                "t_clustered": None,
                "pf": None,
                "win_rate_pct": round(v["pooled_wr"] * 100, 2) if v["pooled_wr"] else None,
            },
            "OOS": {
                "n": v["n"],
                "mean_net_pct": round(v["net_mean_ret"] * 100, 4) if v["net_mean_ret"] else None,
                "t_iid": None,
                "t_clustered": None,
                "pf": None,
                "win_rate_pct": round(v["pooled_wr"] * 100, 2) if v["pooled_wr"] else None,
            }
        },
        "monthly_stats": {
            _MONTHS[m]: {
                "n": monthly[m]["n"],
                "mean_ret_pct": monthly[m]["mean_ret_pct"],
                "t_stat": monthly[m]["t_stat"],
                "win_rate_pct": monthly[m]["win_rate_pct"],
                "direction": "LONG" if monthly[m]["sign"] > 0 else "SHORT",
            } for m in range(1, 13) if m in monthly
        },
        "strong_months": {
            _MONTHS[m]: {
                "t_stat": monthly[m]["t_stat"],
                "mean_ret_pct": monthly[m]["mean_ret_pct"],
                "direction": "LONG" if monthly[m]["sign"] > 0 else "SHORT",
            } for m in strong_months
        },
        "harness_verdict": {
            "verdict": v["verdict"],
            "windows_scored": v["windows_scored"],
            "windows_strong": v["windows_strong"],
            "per_window_eff": v["per_window_eff"],
            "sign": v["sign"],
            "same_sign_ok": v["same_sign_ok"],
            "admissible": v["harness_admissible"],
            "reason": v["harness_reason"],
        },
        "cost_survival": {
            "pct": v["cost_survival"],
            "cost_survival_pct": v["cost_survival_pct"],
            "gate": COST_SURVIVAL_MIN,
            "pass": v["cost_survival_pass"],
        },
        "cost_sensitivity": {
            "10bps": {
                "mean_net_pct": v["cost_sensitivity"][10]["mean_net_pct"],
                "verdict": v["cost_sensitivity"][10]["verdict"],
            },
            "30bps": {
                "mean_net_pct": v["cost_sensitivity"][30]["mean_net_pct"],
                "verdict": v["cost_sensitivity"][30]["verdict"],
            },
            "50bps": {
                "mean_net_pct": v["cost_sensitivity"][50]["mean_net_pct"],
                "verdict": v["cost_sensitivity"][50]["verdict"],
            },
        },
        "cost_gate": {
            "rule": "auto-REJECT if mean_net_pct - cost_per_rt_pct <= 0",
            "cost_per_rt_bps": v["cost_gate"]["cost_per_rt_bps"],
            "cost_per_rt_pct": v["cost_gate"]["cost_per_rt_pct"],
            "gross_mean_pct": v["cost_gate"]["gross_mean_pct"],
            "mean_net_pct": v["cost_gate"]["mean_net_pct"],
            "pass": v["cost_gate"]["pass"],
            "auto_reject": v["cost_gate"]["auto_reject"],
            "reason": v["cost_gate"]["reason"],
        },
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def run() -> dict:
    # Load universe
    with open(PENNY_UNIVERSE_SEED, "r", encoding="utf-8") as f:
        seed = json.load(f)
    universe = seed.get("symbols", [])
    print(f"# Universe: {len(universe)} symbols", file=sys.stderr)

    # Load price data
    data = load_data(universe)

    # Compute daily returns per symbol
    all_rets: dict[str, list[dict]] = {}
    for tk, bars in data.items():
        all_rets[tk] = daily_returns(bars)

    # Learn calendar from TRAINING only
    calendar = learn_calendar_from_training(all_rets, TRAIN_TEST_CUT)
    print(f"# Frozen calendar: {len(calendar)} months traded", file=sys.stderr)

    # Build test records
    records = build_test_records(all_rets, TRAIN_TEST_CUT, calendar)
    print(f"# OOS records: {len(records)}", file=sys.stderr)

    # Verdict
    verdict_block = assemble_verdict(records, calendar)

    return {
        "records": records,
        "calendar": calendar,
        "verdict_block": verdict_block,
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", dest="as_json", action="store_true")
    ap.add_argument("--out", type=Path,
                    default=ROOT / "reports" /
                            "penny_seasonality_sweep_2026-12-05.md")
    args = ap.parse_args()

    # Suppress logging when --json is used (stdout should be clean JSON)
    if args.as_json:
        import logging
        logging.getLogger().setLevel(logging.WARNING)

    with open(PENNY_UNIVERSE_SEED, "r", encoding="utf-8") as f:
        seed = json.load(f)
    universe = seed.get("symbols", [])

    res = run()
    submission = build_submission(res, universe, TRAIN_TEST_CUT)

    if args.as_json:
        print(json.dumps(submission, indent=2, default=str))
        return 0

    report = render_report(res, universe, TRAIN_TEST_CUT)
    args.out.write_text(report, encoding="utf-8")
    print(f"# wrote {args.out}", file=sys.stderr)
    print(report)
    print("\nSUBMISSION JSON:")
    print(json.dumps(submission, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())