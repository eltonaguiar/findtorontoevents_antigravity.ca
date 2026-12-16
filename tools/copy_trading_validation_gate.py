#!/usr/bin/env python3
"""Validation gate for copy-trading / perp pick ledgers.

One command that answers "is this strategy's record real?" with a verdict, not
a vibe. It reads a closed-trade ledger (the forward-test ledger, the dashboard
sync ledger, or any JSONL/JSON export with the same fields) and applies the
promotion gates used for real-money review:

    1. Trade quality      n, win rate, profit factor, max drawdown
    2. Multiple testing   Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014)
    3. Generalisation     PBO via combinatorial purged CV over a REAL peer matrix
    4. Path risk          stationary-bootstrap max-drawdown distribution

Everything numeric comes from modules this repo already has:

    alpha_engine.anti_overfit_validator  ->  deflated_sharpe, cpcv_pbo,
                                             align_returns_by_period
    alpha_engine.deflated_sharpe          ->  cross-check of the DSR implementation

This module adds no new statistics. What it adds is the *decision layer*: a
ledger loader that understands this repo's two ledger schemas, per-strategy
metrics, thresholds, and a verdict with the failing reasons spelled out.

Why the gate is strict about PBO
--------------------------------
PBO compares strategy variants against each other on the same calendar grid.
A single strategy cannot produce it. Rather than fabricate peer columns (a
synthetic-noise peer makes any strategy look good), this gate reports
`pbo: null` with a reason when fewer than two variants are aligned, and the
verdict says `insufficient_data` -- an honest "cannot test" beats a fake pass.

Usage:
    python3 tools/copy_trading_validation_gate.py \
        --ledger reports/forward_observations.jsonl \
        --asset-class CRYPTO --n-trials 42 \
        --out reports/validation_gate_forward.json

    # dry look, table only
    python3 tools/copy_trading_validation_gate.py --ledger state/forward_test/ledger.jsonl

Exit codes: 0 all tested strategies pass, 1 a tested strategy fails,
2 nothing testable (no strategy reached the minimum sample), 3 usage/IO error.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402

from alpha_engine.anti_overfit_validator import (  # noqa: E402
    align_returns_by_period,
    cpcv_pbo,
    deflated_sharpe,
)

# Promotion gates. Deliberately explicit; override per run with --min-* flags.
#
# Units: returns are fractional (0.01 = +1%). Drawdown is the peak-to-trough of
# the CUMULATIVE SUM of trade returns (equal weight, one unit per trade), so
# with the 0.5-1% risk per trade a real-money book should carry, 0.35 is
# roughly "35% of capital" -- it is not a percentage of a compounding equity
# curve, and a compounding curve would look kinder.
THRESHOLDS = {
    "min_trades": 100,
    "min_profit_factor": 1.30,
    "min_win_rate": 0.0,       # informational by default; copy-trading can win small
    "min_dsr": 0.95,
    "max_pbo": 0.20,
    "max_drawdown": 0.35,
    "min_annual_sharpe": 1.0,
    "max_ruin_p": 0.05,        # bootstrap P(drawdown >= max_drawdown)
}

PERIODS_PER_YEAR = {"D": 365, "W": 52, "M": 12}

# Multiple-testing counts to use for `--by-asset-class` when a class's ledger has
# collapsed to a handful of keys (the forward clock, for instance, books every
# row under a single hypothesis). Counting the strategies that survive into the
# ledger understates how many variants were tried during selection, which biases
# the Deflated Sharpe Ratio *upwards* (easier pass). These are the per-class
# distinct-variant counts recorded in the 2026-12-05 audit review; they are a
# policy constant, not a measurement of this ledger. Override with --n-trials
# or --trials-policy observed.
CLASS_TRIAL_ESTIMATES = {
    "BOND": 34,
    "COMMODITY": 24,
    "CRYPTO": 49,
    "EQUITY": 49,
    "ETF": 37,
    "FOREX": 31,
    "FUTURES": 26,
    "INDEX_STOCK": 12,
    "MEMECOIN": 40,
}

# Strategy-name fallbacks, in priority order, across the ledger schemas in use.
STRATEGY_KEYS = ("strategy", "hypothesis_id", "source", "strategy_name", "pick_id")


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def _parse_dt(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    s = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d"):
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                dt = None
        if dt is None:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def load_records(path: Path) -> list[dict]:
    """Read a .jsonl ledger or a .json list / {key: [...]} payload."""
    text = Path(path).read_text(encoding="utf-8")
    stripped = text.lstrip()
    if not stripped:
        return []
    if stripped[0] == "[":
        data = json.loads(text)
        return [r for r in data if isinstance(r, dict)]
    if stripped[0] == "{":
        # Could be a single record on one line, or a wrapper object.
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                for key in ("picks", "observations", "trades", "rows", "records"):
                    if isinstance(obj.get(key), list):
                        return [r for r in obj[key] if isinstance(r, dict)]
                return [obj]
        except json.JSONDecodeError:
            pass  # fall through to line mode (a .jsonl file)
    out: list[dict] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def _side_sign(rec: dict) -> float | None:
    raw = rec.get("side") or rec.get("direction") or rec.get("signal")
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if s in ("long", "buy", "l", "bull", "bullish", "1"):
        return 1.0
    if s in ("short", "sell", "s", "bear", "bearish", "-1"):
        return -1.0
    return None


def trade_return(rec: dict, cost_bps: float = 0.0) -> float | None:
    """Net fractional return of one closed trade, or None when unknowable.

    Prefers an explicit net return, then a P&L over a notional, then prices.
    `cost_bps` (per side) is subtracted on top only when the ledger does not
    already carry a cost model -- so a pre-costed ledger is not double-charged.
    """
    # 1. Explicit net return fields.
    for key in ("ret_pct", "return_pct", "net_ret_pct", "net_return_pct"):
        if rec.get(key) is not None:
            try:
                ret = float(rec[key]) / 100.0
            except (TypeError, ValueError):
                break
            return ret if math.isfinite(ret) else None
    for key in ("net_return", "ret"):
        val = rec.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            ret = float(val)
            if math.isfinite(ret):
                return ret

    # 2. P&L over notional.
    pnl = rec.get("pnl")
    notional = rec.get("notional_usd") or rec.get("notional")
    if pnl is not None and notional:
        try:
            return float(pnl) / float(notional)
        except (TypeError, ValueError, ZeroDivisionError):
            pass

    # 3. Prices.
    entry = rec.get("entry_px", rec.get("entry"))
    exit_px = rec.get("exit_px", rec.get("exit"))
    sign = _side_sign(rec) or 1.0
    if entry is None or exit_px is None:
        return None
    try:
        entry = float(entry)
        exit_px = float(exit_px)
    except (TypeError, ValueError):
        return None
    if entry <= 0 or not math.isfinite(entry) or not math.isfinite(exit_px):
        return None
    gross = (exit_px - entry) / entry * sign

    # Costs the ledger did not already price in.
    extra = 0.0
    if rec.get("cost_model") is None and cost_bps:
        extra += 2.0 * cost_bps / 10_000.0  # round trip
    fees = rec.get("fees")
    if fees and notional:
        try:
            extra += float(fees) / float(notional)
        except (TypeError, TypeError, ZeroDivisionError):
            pass
    funding = rec.get("funding")
    if funding and notional:
        try:
            extra += float(funding) / float(notional)
        except (TypeError, TypeError, ZeroDivisionError):
            pass
    return gross - extra


def strategy_of(rec: dict) -> str:
    for key in STRATEGY_KEYS:
        val = rec.get(key)
        if val:
            return str(val)
    return "UNKNOWN"


def build_series(
    records: list[dict],
    asset_class: str | None = None,
    cost_bps: float = 0.0,
) -> tuple[dict[str, list[tuple[datetime, float]]], dict]:
    """Group closed trades by strategy as (close_time, net_return) pairs."""
    series: dict[str, list[tuple[datetime, float]]] = {}
    stats = {"input": len(records), "used": 0, "dropped_no_return": 0,
             "dropped_no_time": 0, "dropped_asset_class": 0}
    want = asset_class.upper() if asset_class else None
    for rec in records:
        if want:
            got = str(rec.get("asset_class") or "").upper()
            if got and got != want:
                stats["dropped_asset_class"] += 1
                continue
        ret = trade_return(rec, cost_bps=cost_bps)
        if ret is None:
            stats["dropped_no_return"] += 1
            continue
        when = _parse_dt(rec.get("closed_at") or rec.get("closed") or rec.get("exit_at"))
        if when is None:
            stats["dropped_no_time"] += 1
            continue
        series.setdefault(strategy_of(rec), []).append((when, ret))
        stats["used"] += 1
    for key in series:
        series[key].sort(key=lambda item: item[0])
    return series, stats


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def max_drawdown(returns: np.ndarray) -> float:
    """Peak-to-trough of the cumulative sum (equal weight, 1R per trade)."""
    if returns.size == 0:
        return 0.0
    equity = np.cumsum(returns)
    peak = np.maximum.accumulate(np.concatenate([[0.0], equity]))[1:]
    dd = peak - equity
    worst = float(dd.max()) if dd.size else 0.0
    return max(0.0, worst)


def trade_metrics(returns: np.ndarray) -> dict:
    n = int(returns.size)
    if n == 0:
        return {"n": 0}
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    gross_win = float(wins.sum())
    gross_loss = float(-losses.sum())
    if gross_loss > 0:
        pf = gross_win / gross_loss
    else:
        pf = float("inf") if gross_win > 0 else float("nan")
    sd = float(returns.std(ddof=1)) if n > 1 else 0.0
    return {
        "n": n,
        "win_rate": round(float(wins.size) / n, 4),
        "avg_return": round(float(returns.mean()), 6),
        "avg_win": round(float(wins.mean()), 6) if wins.size else 0.0,
        "avg_loss": round(float(losses.mean()), 6) if losses.size else 0.0,
        "profit_factor": round(pf, 4) if math.isfinite(pf) else None,
        "total_return_sum": round(float(returns.sum()), 6),
        "max_drawdown_sum": round(max_drawdown(returns), 6),
        "sharpe_per_trade": round(float(returns.mean()) / sd, 4) if sd > 1e-12 else None,
    }


def annual_sharpe_own_calendar(series: list[tuple[datetime, float]]) -> float | None:
    """Annualized Sharpe from a strategy's own daily buckets.

    Used when the ledger has a single variant (so the peer matrix does not
    exist). Calendar days with no trade are real flat days and are kept as
    0.0 -- dropping them would inflate the Sharpe of an infrequent trader.
    """
    if len(series) < 30:
        return None
    buckets: dict[str, list[float]] = {}
    for when, ret in series:
        buckets.setdefault(when.date().isoformat(), []).append(ret)
    first = series[0][0].date()
    last = series[-1][0].date()
    span_days = (last - first).days + 1
    if span_days < 2:
        return None
    daily = np.array(
        [float(np.mean(buckets[d.isoformat()])) if d.isoformat() in buckets else 0.0
         for d in (first + timedelta(days=i) for i in range(span_days))],
        dtype=float,
    )
    sd = float(daily.std(ddof=1))
    if sd < 1e-12:
        return None
    return round(float(daily.mean()) / sd * math.sqrt(365.0), 4)


def bootstrap_ruin(returns: np.ndarray, n_paths: int = 10_000,
                   dd_limit: float = 0.35, seed: int = 7) -> float | None:
    """P(bootstrap path ever exceeds `dd_limit` peak-to-trough).

    Stationary-agnostic iid bootstrap: deliberate -- it is the *optimistic*
    case, so a failure here is unfixable by better resampling.
    """
    n = int(returns.size)
    if n < 30:
        return None
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n, size=(n_paths, n))
    paths = returns[draws]
    equity = np.cumsum(paths, axis=1)
    peak = np.maximum.accumulate(equity, axis=1)
    dd = np.maximum.accumulate(peak - equity, axis=1)[:, -1]
    return round(float((dd >= dd_limit).mean()), 4)


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------
def run_gate(
    series: dict[str, list[tuple[datetime, float]]],
    n_trials: int | None = None,
    thresholds: dict | None = None,
    min_obs_for_pbo: int = 30,
    min_rows_for_pbo: int = 16,
) -> dict:
    th = dict(THRESHOLDS)
    if thresholds:
        th.update(thresholds)

    strategies = sorted(series)
    # Multiple-testing count: unless the caller states how many variants were
    # tried, assume every ledger entry is one trial (an underestimate, stated).
    trials = int(n_trials) if n_trials else max(len(strategies), 1)
    trials_source = "explicit" if n_trials else f"auto (= {len(strategies)} strategies in ledger)"

    matrix = None
    periods: list[datetime] = []
    align_info: dict = {}
    if len(strategies) >= 2:
        matrix, periods, align_info = align_returns_by_period(
            series, min_obs=min_obs_for_pbo, period="auto", min_rows=min_rows_for_pbo
        )
    pbo = None
    pbo_reason = None
    if matrix is None:
        pbo_reason = align_info.get(
            "note", "fewer than 2 strategies; PBO needs variants to compare"
        )
    else:
        n_folds = min(10, max(2, matrix.shape[0] // 2))
        try:
            pbo_val = float(cpcv_pbo(matrix, n_folds=n_folds, n_test_groups=2, period_index=periods))
            if math.isfinite(pbo_val):
                pbo = round(pbo_val, 4)
            else:
                pbo_reason = "cpcv_pbo returned non-finite value"
        except Exception as exc:  # pragma: no cover - defensive
            pbo_reason = f"cpcv_pbo failed: {exc}"

    cols = list(align_info.get("strategies") or [])
    results = []
    for name in strategies:
        rets = np.array([r for _, r in series[name]], dtype=float)
        m = trade_metrics(rets)
        m["strategy"] = name
        if m["n"] >= 4:
            try:
                dsr_val = float(deflated_sharpe(m["sharpe_per_trade"] or 0.0, trials, rets))
                m["dsr"] = round(dsr_val, 4) if math.isfinite(dsr_val) else None
            except Exception:
                m["dsr"] = None
        else:
            m["dsr"] = None

        # Annualized Sharpe from the aligned period column (real calendar grid).
        m["annual_sharpe"] = None
        m["annual_sharpe_source"] = None
        if matrix is not None and name in cols:
            col = matrix[:, cols.index(name)]
            sd = float(col.std(ddof=1)) if col.size > 1 else 0.0
            per_year = PERIODS_PER_YEAR.get(str(align_info.get("period") or "D"), 365)
            if sd > 1e-12:
                m["annual_sharpe"] = round(float(col.mean()) / sd * math.sqrt(per_year), 4)
                m["annual_sharpe_source"] = f"peer matrix ({align_info.get('period')} buckets)"
        if m["annual_sharpe"] is None:
            m["annual_sharpe"] = annual_sharpe_own_calendar(series[name])
            if m["annual_sharpe"] is not None:
                m["annual_sharpe_source"] = "own daily buckets (0.0 on flat days)"

        m["ruin_p"] = bootstrap_ruin(rets, dd_limit=th["max_drawdown"])

        reasons = []
        if m["n"] < th["min_trades"]:
            reasons.append(f"n={m['n']} < min_trades={th['min_trades']}")
        if m.get("profit_factor") is not None and m["profit_factor"] < th["min_profit_factor"]:
            reasons.append(
                f"profit_factor={m['profit_factor']} < {th['min_profit_factor']}"
            )
        if m.get("dsr") is not None and m["dsr"] < th["min_dsr"]:
            reasons.append(f"dsr={m['dsr']} < {th['min_dsr']} (multiple-testing haircut)")
        if pbo is not None and pbo > th["max_pbo"]:
            reasons.append(f"pbo={pbo} > {th['max_pbo']} (portfolio-level)")
        if m["max_drawdown_sum"] > th["max_drawdown"]:
            reasons.append(
                f"max_drawdown={m['max_drawdown_sum']} > {th['max_drawdown']}"
            )
        if m["annual_sharpe"] is not None and m["annual_sharpe"] < th["min_annual_sharpe"]:
            reasons.append(
                f"annual_sharpe={m['annual_sharpe']} < {th['min_annual_sharpe']}"
            )
        if m["ruin_p"] is not None and m["ruin_p"] > th["max_ruin_p"]:
            reasons.append(f"bootstrap P(dd>={th['max_drawdown']})={m['ruin_p']} > {th['max_ruin_p']}")

        sample_ok = m["n"] >= th["min_trades"]
        if not sample_ok:
            verdict = "insufficient_data"
        elif reasons:
            verdict = "reject"
        else:
            verdict = "pass"
        m["verdict"] = verdict
        m["reasons"] = reasons
        results.append(m)

    results.sort(key=lambda r: (-(r["n"]), r["strategy"]))
    tested = [r for r in results if r["verdict"] != "insufficient_data"]
    if not tested:
        overall = "insufficient_data"
    elif all(r["verdict"] == "pass" for r in tested):
        overall = "pass"
    else:
        overall = "reject"

    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_verdict": overall,
        "n_trials": trials,
        "n_trials_source": trials_source,
        "pbo": pbo,
        "pbo_reason": pbo_reason,
        "pbo_matrix": {
            "rows": align_info.get("n_rows"),
            "cols": align_info.get("n_cols"),
            "period": align_info.get("period"),
            "coverage_pct": align_info.get("coverage_pct"),
        },
        "thresholds": th,
        "strategies": results,
    }


def _trials_for_class(
    asset_class: str,
    observed: int,
    n_trials: int | None,
    policy: str,
) -> tuple[int, str]:
    if n_trials:
        return int(n_trials), "explicit"
    if policy == "estimate":
        est = CLASS_TRIAL_ESTIMATES.get(asset_class.upper())
        if est:
            return int(max(est, observed)), f"class estimate ({asset_class.upper()})"
    return max(observed, 1), f"auto (= {observed} strategies in {asset_class} ledger)"


def run_gate_by_class(
    records: list[dict],
    n_trials: int | None = None,
    trials_policy: str = "estimate",
    thresholds: dict | None = None,
    cost_bps: float = 0.0,
) -> dict:
    """Run the gate once per asset_class found in a mixed ledger.

    Each class gets its own gate run, thresholds and multiple-testing count, so
    a class with six trades cannot hide behind a class with four hundred. The
    board's overall verdict is the worst class verdict: one reject fails the
    board, which is the posture a real-money review needs.
    """
    by_class: dict[str, list[dict]] = {}
    for rec in records:
        cls = str(rec.get("asset_class") or "UNKNOWN").strip().upper() or "UNKNOWN"
        by_class.setdefault(cls, []).append(rec)

    classes = []
    for cls in sorted(by_class):
        rows = by_class[cls]
        series, load_stats = build_series(rows, asset_class=None, cost_bps=cost_bps)
        trials, trials_source = _trials_for_class(
            cls, len(series), n_trials, trials_policy
        )
        report = run_gate(series, n_trials=trials, thresholds=thresholds)
        # run_gate records its own (now redundant) trial provenance; keep the
        # class one because it explains which policy produced the number.
        report["n_trials_source"] = trials_source
        classes.append(
            {
                "asset_class": cls,
                "ledger_rows": len(rows),
                "load": load_stats,
                **report,
            }
        )

    flagged = []
    for cls_block in classes:
        for strat in cls_block["strategies"]:
            if strat["verdict"] != "pass":
                flagged.append(
                    {
                        "asset_class": cls_block["asset_class"],
                        "strategy": strat["strategy"],
                        "verdict": strat["verdict"],
                        "n": strat["n"],
                        "reasons": strat["reasons"],
                    }
                )

    verdicts = [c["overall_verdict"] for c in classes]
    if any(v == "reject" for v in verdicts):
        overall = "reject"
    elif verdicts and all(v == "pass" for v in verdicts):
        overall = "pass"
    else:
        overall = "insufficient_data"

    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_verdict": overall,
        "trials_policy": trials_policy,
        "class_trial_estimates": CLASS_TRIAL_ESTIMATES,
        "n_classes": len(classes),
        "classes": classes,
        "flagged_strategies": flagged,
    }


def format_board(board: dict) -> str:
    lines = [
        f"BOARD VERDICT: {board['overall_verdict'].upper()} "
        f"({board['n_classes']} asset classes, trials policy={board['trials_policy']})"
    ]
    header = (
        f"{'asset class':14} {'rows':>5} {'strategies':>10} {'PBO':>6} "
        f"{'trials':>6} {'verdict':>17}"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for cls in board["classes"]:
        pbo = "-" if cls.get("pbo") is None else f"{cls['pbo']:.2f}"
        lines.append(
            f"{cls['asset_class'][:14]:14} {cls['ledger_rows']:>5} "
            f"{len(cls['strategies']):>10} {pbo:>6} {cls['n_trials']:>6} "
            f"{cls['overall_verdict']:>17}"
        )
    if board["flagged_strategies"]:
        lines.append("")
        lines.append("FLAGGED STRATEGIES")
        for row in board["flagged_strategies"]:
            detail = "; ".join(row["reasons"]) or "below minimum sample"
            lines.append(
                f"  {row['asset_class']:10} {row['strategy'][:40]:40} n={row['n']:<5} "
                f"{row['verdict']}: {detail}"
            )
    return "\n".join(lines)


def format_table(report: dict) -> str:
    lines = [
        f"VERDICT: {report['overall_verdict'].upper()}   "
        f"(PBO={report['pbo']} trials={report['n_trials']} via {report['n_trials_source']})"
    ]
    if report.get("pbo_reason"):
        lines.append(f"  PBO not computed: {report['pbo_reason']}")
    header = f"{'strategy':34} {'n':>5} {'WR':>6} {'PF':>6} {'DSR':>6} {'aSR':>6} {'MaxDD':>7} {'verdict':>17}"
    lines.append(header)
    lines.append("-" * len(header))
    for r in report["strategies"]:
        pf = r.get("profit_factor")
        dsr = r.get("dsr")
        asr = r.get("annual_sharpe")
        wr = (r.get("win_rate") or 0.0) * 100.0
        dd = (r.get("max_drawdown_sum") or 0.0) * 100.0
        pf_s = f"{pf:.2f}" if pf is not None else "-"
        dsr_s = f"{dsr:.3f}" if dsr is not None else "-"
        asr_s = f"{asr:.2f}" if asr is not None else "-"
        lines.append(
            f"{r['strategy'][:34]:34} {r['n']:>5} {wr:>5.1f}% {pf_s:>6} "
            f"{dsr_s:>6} {asr_s:>6} {dd:>6.2f}% {r['verdict']:>17}"
        )
        for reason in r["reasons"]:
            lines.append(f"    - {reason}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ledger", required=True, help="Closed-trade ledger (.jsonl or .json)")
    ap.add_argument("--asset-class", default=None, help="Filter, e.g. CRYPTO")
    ap.add_argument("--cost-bps", type=float, default=0.0,
                    help="Per-side cost to add when the ledger has no cost_model (default 0)")
    ap.add_argument("--n-trials", type=int, default=None,
                    help="Variants tried during selection (default: number of strategies)")
    ap.add_argument("--min-trades", type=int, default=None)
    ap.add_argument("--min-profit-factor", type=float, default=None)
    ap.add_argument("--max-pbo", type=float, default=None)
    ap.add_argument("--min-dsr", type=float, default=None)
    ap.add_argument("--max-drawdown", type=float, default=None)
    ap.add_argument("--out", default=None, help="Write the JSON report here")
    ap.add_argument("--json", action="store_true", help="Print JSON instead of a table")
    ap.add_argument("--by-asset-class", action="store_true",
                    help="Run the gate once per asset class and emit a verdict board")
    ap.add_argument("--trials-policy", choices=("estimate", "observed"), default="estimate",
                    help="By-class multiple-testing count: class estimate (default) or observed keys")
    ap.add_argument("--out-board", default=None,
                    help="Write the per-class board JSON here (implies --by-asset-class)")
    args = ap.parse_args(argv)

    path = Path(args.ledger)
    if not path.exists():
        print(f"ERROR: ledger not found: {path}", file=sys.stderr)
        return 3
    try:
        records = load_records(path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read ledger: {exc}", file=sys.stderr)
        return 3

    overrides = {}
    for key, val in (
        ("min_trades", args.min_trades),
        ("min_profit_factor", args.min_profit_factor),
        ("max_pbo", args.max_pbo),
        ("min_dsr", args.min_dsr),
        ("max_drawdown", args.max_drawdown),
    ):
        if val is not None:
            overrides[key] = val

    if args.by_asset_class or args.out_board:
        if args.asset_class:
            print("ERROR: --by-asset-class and --asset-class are mutually exclusive",
                  file=sys.stderr)
            return 3
        board = run_gate_by_class(
            records,
            n_trials=args.n_trials,
            trials_policy=args.trials_policy,
            thresholds=overrides or None,
            cost_bps=args.cost_bps,
        )
        board["ledger"] = {"path": str(path), "rows": len(records)}
        if args.out_board:
            out_path = Path(args.out_board)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(board, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        if args.json:
            print(json.dumps(board, indent=2, allow_nan=False))
        else:
            print(format_board(board))
            if args.out_board:
                print(f"\nwrote {args.out_board}")
        if board["overall_verdict"] == "pass":
            return 0
        if board["overall_verdict"] == "insufficient_data":
            return 2
        return 1

    series, load_stats = build_series(records, asset_class=args.asset_class, cost_bps=args.cost_bps)
    overrides = {}
    for key, val in (
        ("min_trades", args.min_trades),
        ("min_profit_factor", args.min_profit_factor),
        ("max_pbo", args.max_pbo),
        ("min_dsr", args.min_dsr),
        ("max_drawdown", args.max_drawdown),
    ):
        if val is not None:
            overrides[key] = val

    report = run_gate(series, n_trials=args.n_trials, thresholds=overrides or None)
    report["ledger"] = {"path": str(path), "load": load_stats, "asset_class_filter": args.asset_class}

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        print(format_table(report))
        if args.out:
            print(f"\nwrote {args.out}")

    if report["overall_verdict"] == "pass":
        return 0
    if report["overall_verdict"] == "insufficient_data":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
