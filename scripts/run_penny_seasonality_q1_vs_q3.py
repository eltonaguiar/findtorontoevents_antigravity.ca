#!/usr/bin/env python3
"""
PC-14-SEASONALITY-SWEEP: Penny stock Q1 rally vs Q3/Q4 weakness seasonality.

HYPOTHESIS (PC-14): Unlike PC-13 which trades 12 independent monthly calendars,
this strategy tests a focused thesis: LONG Jan/Feb/March rally pattern vs SHORT
Sep/Oct weakness pattern. The calendar is frozen from training years only, then
applied unchanged to OOS test years — genuinely look-ahead-free.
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
tools_path = ROOT / "tools"
if str(tools_path) not in sys.path:
    sys.path.insert(0, str(tools_path))

if sys.platform == "win32":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

import edge_stability_harness as harness  # noqa: E402

# ---------------------------------------------------------------------------
# Configuration (pre-registered, do not change without new registry entry)
# ---------------------------------------------------------------------------
PENNY_UNIVERSE_SEED = ROOT / "data" / "penny_universe_seed.json"
CACHE_DIR = ROOT / "tools" / "cache" / "penny_seasonality_q1_vs_q3"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_FILE = CACHE_DIR / "penny_seasonality_q1_vs_q3_cache.json"

TRAIN_TEST_CUT = "2020-01-01"
MONTH_SIGNAL_FLOOR_BPS = 2.0

HARNESS_FIELD = "signal_z"
WINDOW_DAYS = 14
POST_COST_BPS = 30
COST_SURVIVAL_MIN = 0.60

MIN_PRICE = 1.00
MAX_PRICE = 5.00
MIN_VOLUME = 200_000

# ---------------------------------------------------------------------------
# PC-14 thesis: Q1 (Jan/Feb/March) LONG vs Q3/Q4 (Sep/Oct) SHORT
# ---------------------------------------------------------------------------
Q1_MONTHS = {1, 2, 3}
Q3Q4_MONTHS = {9, 10}
TRADED_MONTHS = Q1_MONTHS | Q3Q4_MONTHS

# ---------------------------------------------------------------------------
# Data fetch
# ---------------------------------------------------------------------------
def fetch_yf_ohlcv(ticker: str) -> list[dict]:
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
        except Exception:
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
    cache: dict = {}
    if use_cache and CACHE_FILE.exists():
        try:
            cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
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
    except Exception:
        pass
    return out


# ---------------------------------------------------------------------------
# Signal math
# ---------------------------------------------------------------------------
def daily_returns(bars: list[dict]) -> list[dict]:
    out = []
    for i in range(len(bars) - 1):
        b = bars[i]
        ret = bars[i + 1]["close"] / b["close"] - 1.0
        out.append({"date": b["date"], "ret": ret})
    return out


def learn_calendar_from_training(all_rets: dict[str, list[dict]], cut: str) -> dict[int, dict]:
    """PC-14: Learn calendar from training years only, per thesis."""
    by_month = {m: [] for m in range(1, 13)}
    for tk, rets in all_rets.items():
        for r in rets:
            if r["date"] >= cut:
                continue
            m = int(r["date"][5:7])
            by_month[m].append(r["ret"])

    calendar = {}
    floor = MONTH_SIGNAL_FLOOR_BPS / 10000.0
    for m, vals in by_month.items():
        if len(vals) < 20:
            continue
        mean = statistics.fmean(vals)
        traded = False
        sign = None
        if m in Q1_MONTHS:
            if mean > 0 and abs(mean) >= floor:
                traded = True
                sign = 1
        elif m in Q3Q4_MONTHS:
            if mean < 0 and abs(mean) >= floor:
                traded = True
                sign = -1
        if not traded:
            continue
        calendar[m] = {
            "sign": sign,
            "train_mean_bps": round(mean * 10000.0, 3),
            "train_n": len(vals),
        }
    return calendar


def build_test_records(all_rets: dict[str, list[dict]], cut: str,
                        calendar: dict[int, dict]) -> list[dict]:
    """Apply frozen PC-14 calendar to OOS test years."""
    records = []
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
# Harness wiring
# ---------------------------------------------------------------------------
def harness_verdict(records: list[dict], window_days: int = WINDOW_DAYS) -> dict:
    orig_load = harness._load
    try:
        harness._load = lambda: records
        verdict = harness.evaluate(HARNESS_FIELD, window_days)
        admissible = harness.is_admissible(HARNESS_FIELD, window_days)
    finally:
        harness._load = orig_load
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
    by_month = {}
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
                         f"needs >= {harness.MIN_WINDOW_N}/window"}
    cs = cost_survival(records)
    ne = net_edge_summary(records)
    scored = h.get("windows_scored", 0)
    harness_pass = h.get("admissible", False)
    cost_pass = cs >= COST_SURVIVAL_MIN

    if scored < harness.MIN_STABLE_WINDOWS:
        verdict = "UNTESTED"
    elif harness_pass and cost_pass:
        verdict = "ADMISSIBLE"
    else:
        verdict = "REJECTED"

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
        "cost_survival_pass": cost_pass,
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
        "# PC-14 PENNY SEASONALITY SWEEP — Q1 Rally vs Q3/Q4 Weakness — 2026-12-05",
        "",
        "_Generated by `scripts/run_penny_seasonality_q1_vs_q3.py`._",
        "",
        "## Pre-registered hypothesis (PC-14)",
        "",
        "Calendar-anchored monthly seasonality across the 59-symbol penny universe, "
        "with a focused directional thesis: Q1 (Jan/Feb/March) LONG vs Q3/Q4 "
        "(Sep/Oct) SHORT. All other months are NOT traded. The directional sign "
        "for each calendar month and the very decision to trade it are derived "
        "**only from training years strictly before the fixed cut date**, then "
        "applied **unchanged** to the out-of-sample test years — genuinely "
        "look-ahead-free.",
        "",
        "- train/test cut: **%s** (training = before; test = on/after).",
        "- a month is traded iff it falls within the PC-14 thesis windows: "
        "Q1 LONG (Jan/Feb/Mar) or Q3/Q4 SHORT (Sep/Oct), "
        "and its training-year mean daily return exceeds the "
        "%s bps/day signal floor in magnitude.",
        "- universe: %d symbols from `data/penny_universe_seed.json`",
        "",
        "## Frozen calendar learned from TRAINING years only (PC-14 thesis)",
        "",
    ] % (cut, MONTH_SIGNAL_FLOOR_BPS, len(universe))

    if cal:
        parts = ", ".join(
            f"{_MONTHS[m]} {'LONG' if s['sign']>0 else 'SHORT'} "
            f"({s['train_mean_bps']:+.1f}bps/d, n={s['train_n']})"
            for m, s in sorted(cal.items()))
        out.append(f"- **All symbols pooled**: {parts}")
    else:
        out.append(f"- No month cleared the {MONTH_SIGNAL_FLOOR_BPS}bps/day floor "
                    "for the PC-14 thesis in training.")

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
        "- per-window eff (new->old): `%s`",
        "- windows scored: %d  (strong: %d)",
        "- sign: `%s`  same-sign ok: %s",
        "- harness `is_admissible()`: %s",
        "- harness reason: %s",
        "",
        "## Edge & cost survival (out-of-sample test years)",
        "",
        "- pooled WR: %s%%" % (v['pooled_wr']*100 if v['pooled_wr'] is not None else "n/a"),
        "- gross mean per-trade return: %s",
        "- net mean per-trade return (after %sbps): %s",
        "- cost-survival (|gross| > %sbps): %.1f%% (gate >= %.0f%%: %s)",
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

    # Strong months (|t-stat| > 2.0)
    strong_months = {m: monthly[m] for m in range(1, 13)
                     if m in monthly and abs(monthly[m]["t_stat"]) > 2.0}

    # Compute B&H excess: strategy net mean return vs equal-weight penny portfolio mean daily return
    all_oos_rets = []
    for tk, rets in res.get("_all_oos_rets", {}).items():
        for r in rets:
            if r["date"] >= cut:
                all_oos_rets.append(r["ret"])
    ew_mean_daily = statistics.fmean(all_oos_rets) if all_oos_rets else 0.0
    bh_excess = v["net_mean_ret"] - ew_mean_daily

    return {
        "strategy_id": "PC-14-SEASONALITY-SWEEP",
        "name": "Penny Universe Q1 Rally vs Q3/Q4 Weakness Seasonality (Look-Ahead-Free)",
        "asset_class": "EQUITY",
        "side": "LONG_SHORT",
        "status": v["verdict"],
        "prereg_id": "PC-14",
        "spec_source": "research/hermes_edge_lab/new_strategy_directions_2026-12-05.md",
        "rule": "Monthly directional calendar (PC-14 thesis): learn mean daily return per calendar month from training years; trade Q1 months (1,2,3) with frozen LONG sign if |mean| >= 2bps/day; trade Q3/Q4 months (9,10) with frozen SHORT sign if |mean| >= 2bps/day; all other months not traded. Apply unchanged to OOS test years. 30 bps RT cost.",
        "data_source": "yfinance daily OHLCV (cached to tools/cache/penny_seasonality_q1_vs_q3/)",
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
            "bh_excess_full_window_pct": round(bh_excess * 10000, 2) if bh_excess is not None else None,
            "strategy_total_net_pct": round(v["net_mean_ret"] * v["n"] * 100, 2) if v["net_mean_ret"] else None,
            "passes_bh_bar_full_window": bh_excess is not None and bh_excess > 0,
        },
        "trade_level_stats": {
            "full_window": {
                "n": v["n"],
                "mean_net_pct": round(v["net_mean_ret"] * 100, 4) if v["net_mean_ret"] else None,
                "t_iid": None,
                "t_clustered": None,
                "pf": None,
                "win_rate_pct": round(v["pooled_wr"] * 100, 2) if v["pooled_wr"] else None,
            },
            "OOS": {
                "n": v["n"],
                "mean_net_pct": round(v["net_mean_ret"] * 100, 4) if v["net_mean_ret"] else None,
                "t_iid": None,
                "t_clustered": None,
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
            "gate": COST_SURVIVAL_MIN,
            "pass": v["cost_survival_pass"],
        },
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def run() -> dict:
    with open(PENNY_UNIVERSE_SEED, "r", encoding="utf-8") as f:
        seed = json.load(f)
    universe = seed.get("symbols", [])
    print(f"# Universe: {len(universe)} symbols", file=sys.stderr)

    data = load_data(universe)

    all_rets: dict[str, list[dict]] = {}
    for tk, bars in data.items():
        all_rets[tk] = daily_returns(bars)

    calendar = learn_calendar_from_training(all_rets, TRAIN_TEST_CUT)
    print(f"# Frozen calendar (PC-14): {len(calendar)} months traded", file=sys.stderr)
    for m, s in sorted(calendar.items()):
        print(f"  Month {m}: {'LONG' if s['sign']>0 else 'SHORT'} "
              f"({s['train_mean_bps']:+.1f}bps/d, n={s['train_n']})", file=sys.stderr)

    records = build_test_records(all_rets, TRAIN_TEST_CUT, calendar)
    print(f"# OOS records: {len(records)}", file=sys.stderr)

    # Collect OOS returns for B&H excess
    all_oos = {}
    for tk, rets in all_rets.items():
        all_oos[tk] = [r for r in rets if r["date"] >= TRAIN_TEST_CUT]
    run._all_oos_rets = all_oos

    verdict_block = assemble_verdict(records, calendar)

    return {
        "records": records,
        "calendar": calendar,
        "verdict_block": verdict_block,
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="PC-14 seasonality sweep", formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", dest="as_json", action="store_true")
    ap.add_argument("--out", type=Path,
                    default=ROOT / "reports" /
                            "penny_seasonality_q1_vs_q3_2026-12-05.md")
    args = ap.parse_args()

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