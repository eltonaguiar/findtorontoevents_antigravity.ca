#!/usr/bin/env python3
"""
Auto-shutdown monitor: rolling Sharpe + drawdown + liveness per source system.
Demotes to paper-only, alerts, or hard-stops; retires sources that stopped
emitting picks.

Gates:
  - HARD_STOP: net-negative source whose cumulative path gave back more than
    HARD_STOP_DRAWDOWN_SIGMA of its own total sigma, or net-negative with a
    single pick losing more than HARD_STOP_SINGLE_TRADE_LOSS of notional.
  - DEMOTE_TO_PAPER: rolling Sharpe < 0.5 over the last 30 closes.
  - ALERT: win-rate collapse, last-10 WR < 30% while historical WR > 45%.
  - RETIRED: no new pick in RETIRE_AFTER_DAYS. Never HARD_STOP - a dead source
    has no live risk to stop, and its retired row must not trip the workflow's
    `grep HARD_STOP` gate.

Why the drawdown measure changed (2026-12-24)
---------------------------------------------
The gate used to be the peak-to-trough drawdown of a *100%-allocation*
compounded equity curve: every close was applied to the whole book. That is a
position size nobody runs, and it turns ordinary variance into bankruptcy. In
run 51568755494, 27 of 47 sources were HARD_STOP; the flagged set included
mega_mutation (n=100, WR 81%, rolling Sharpe 12.06, "dd=25%"), genome_mutations
(n=51, WR 53%, Sharpe 9.93, dd=26%) and battleground (n=100, WR 56%, dd=100%)
while the genuinely dead sources were mixed in indistinguishably: bond_scanner
(n=81, WR 9%, Sharpe -13.55), kimi_riseoftheclaw_equity_breakout (n=100, WR 9%,
Sharpe -26.99), cta_replicator (n=100, WR 10%, Sharpe -7.06). A 25% give-back on
a high-Sharpe wide-dispersion source is not a reason to shut it down; a 10%
win rate is.

So the gate is now scale-free. Let d be the worst peak-to-trough give-back of
the cumulative (uncompounded) return path, sd the per-trade standard deviation
of the same closes, and n the sample size:

    drawdown_path_sigma = d / (sd * sqrt(n))

sd * sqrt(n) is the standard deviation of the whole path, i.e. the total noise
the source generates over the sample, so the ratio says "how much of this
source's own noise did its worst run give back". It is independent of position
size and of sample length, which is what makes one threshold usable across
n=10..100. The un-normalised version d / sd (reported as drawdown_sd_units)
grows like sqrt(n) - its median under a driftless null rises from 2.6 at n=10
to 4.1 at n=20 and 10.3 at n=100 - so it cannot carry a fixed threshold; it is
reported as evidence only.

HARD_STOP additionally requires the sample to be net-negative. Giving back 3+
sigma while still profitable is a sizing/volatility problem (demote territory),
not grounds for shutting a source down; every dead reconstruction below is
net-negative by a wide margin.

Threshold calibration: no DB credentials are reachable from the development
environment, so HARD_STOP_DRAWDOWN_SIGMA = 3.0 comes from a Monte-Carlo null of
the *driftless* random walk (6000-10000 draws per cell, shapes normal,
lognormal, Student-t(2) and uniform, n = 10, 15, 20, 30, 53, 63, 81, 100; pure
stdlib, seed fixed). False-positive rate of the composite rule per cell ranges
0.0%-0.98%, i.e. below 1% everywhere, and under 0.8% for every cell at n >= 20.
Two-point (win/loss) reconstructions of the sources in the run above, solved
from their reported WR and Sharpe, land at sigma 1.45 (genome_mutations), 2.01 (Mercury2),
2.03 (QuanEngine), 2.47 (mega_mutation), 4.13 (kimi_signal_tracking, still
profitable -> not stopped by the net-negative clause) versus 6.23 (alpha_engine,
Sharpe -3.76), 6.47 (etf_all_strategies), 6.59 (genome, -5.50), 6.97
(cta_replicator), 9.72 (bond_scanner) and 18.24 (kimi_riseoftheclaw). Detection
probability against a permanent per-trade Sharpe of -13.55 is 100% at n >= 50;
-5.50 gives 74% at n=100, -3.76 gives 36%, -2.0 gives 8% - the low-Sharpe tail
stays below the noise floor, which is what DEMOTE_TO_PAPER is for. To recalibrate
on real data, dump trading_picks closed rows and rerun the same null comparison;
nothing here depends on the live DB to be correct, only on the null being
driftless.

HARD_STOP_SINGLE_TRADE_LOSS = 0.50 covers the one thing the path metric cannot
see: a single pick that gives back half its notional also inflates the sd used
as the yardstick, so d / (sd*sqrt(n)) self-cancels towards 1.0 no matter how
large the loss. That is a sizing failure, not a bleed, and it is the only
behaviour the old compounded curve had that this one would otherwise lose.

The 0-1 `max_drawdown_pct` key is retained for existing JSON consumers, now as a
fixed-fractional curve: each close moves equity by FIXED_FRACTION_RISK * r / sd,
i.e. 1% of equity per one per-trade sigma. It stays bounded, is comparable
across sources, and is report-only - HARD_STOP is decided by
drawdown_path_sigma.

Retirement window: RETIRE_AFTER_DAYS = 30. The slowest healthy pick emitters in
.github/workflows are weekly (cftc-cot-refresh.yml '35 12 * * 6',
sec-edgar-fetch.yml '6 6 * * 0') plus two monthly jobs
(beta-portfolio-refresh.yml '10 6 1 * *', ml-monthly-retrain.yml '51 4 1 * *'),
so a 7-day window would retire a healthy weekly emitter after one missed run,
and only a 30-day window spans a full monthly cycle. 30 days still tolerates
four missed weekly runs - longer than any transient Actions outage in the
workflow census. Liveness is measured in MySQL (DATEDIFF(NOW(), MAX(created_at)))
so no client-side timezone arithmetic is involved. If the liveness scan fails,
the monitor says so on stderr and gates every source as if it were live; it
never silently retires anything.

Run: python3 tools/auto_shutdown_monitor.py [--source mega_mutation] [--json]
                                            [--retire-after-days 30]

Read-only: SELECTs only, no writes, so --dry-run is a compatibility no-op. The
liveness scan groups the whole trading_picks table, the same order of cost as
the existing source-discovery scan next to it.
"""
from __future__ import annotations
import sys, json, math, argparse
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pymysql


def connect():
    from tools.db_env import get_stocks_creds
    creds = get_stocks_creds()
    creds.setdefault("cursorclass", pymysql.cursors.DictCursor)
    return pymysql.connect(**creds)


# An identical-close sample has no dispersion, so every ratio that divides by
# sd must short-circuit instead of dividing by rounding noise. "No dispersion"
# is decided by this tolerance, never by `sd == 0`, because the residual of an
# identical-close sample is not zero and its size is interpreter-dependent:
# CPython 3.12 made sum() use Neumaier compensated summation, which lands on an
# exact mean and an exact 0.0 sd, while 3.11 accumulates ~5e-18. Gating on
# `sd <= 0.0` therefore made the identical-close bleed score 1.2e16-2.0e16
# sigma units on 3.11 and inf on 3.12 - the same input, two gates, depending on
# the interpreter. 1e-12 sits far above any accumulated rounding residual and
# far below any real dispersion (stored pnl_pct is percent-scale, so the
# smallest meaningful per-trade move is ~1e-3 of notional, sd ~1e-3+).
SD_ZERO_TOL = 1e-12


def _mean(returns: list[float]) -> float:
    return sum(returns) / len(returns)


def _stdev(returns: list[float]) -> float:
    """Sample standard deviation (n-1). Exactly 0.0 when every close is identical.

    Returns exactly 0.0 for any sample whose dispersion is below SD_ZERO_TOL, so
    callers can keep testing `sd <= 0.0` and get the same answer on every Python
    version. See SD_ZERO_TOL for why the tolerance is required.
    """
    n = len(returns)
    mean = _mean(returns)
    sd = math.sqrt(sum((x - mean) ** 2 for x in returns) / (n - 1))
    return 0.0 if sd <= SD_ZERO_TOL else sd


def rolling_sharpe(returns: list[float], window: int = 30) -> float:
    """Annualised rolling Sharpe over the last `window` closes.

    Deliberately keeps its own inline kernel rather than calling _stdev: for an
    all-identical window this returns a huge *signed* value, and the dead-source
    verdict in test_dead_live_source_still_hard_stops pins `rolling_sharpe < 0`.
    Routing it through _stdev's tolerance would return 0.0 for a constant bleed
    and turn "certainly losing" into "no skill", which is a semantics change to
    the RETIRED/HARD_STOP reasoning and not part of this fix. Both 3.11 and 3.12
    leave the same nonzero residual here, so the two interpreters already agree
    on this path.
    """
    if len(returns) < window:
        return float("inf")  # not enough data
    recent = returns[-window:]
    n = len(recent)
    mean = sum(recent) / n
    if n < 2:
        return 0.0
    std = math.sqrt(sum((x - mean) ** 2 for x in recent) / (n - 1))
    if std == 0:
        return float("inf") if mean > 0 else 0.0
    return (mean / std) * math.sqrt(252)


# 2026-12-24: see the module docstring for the measured evidence behind these.
MIN_TRADES_FOR_HARD_STOP = 10
HARD_STOP_DRAWDOWN_SIGMA = 3.0
HARD_STOP_SINGLE_TRADE_LOSS = 0.50
FIXED_FRACTION_RISK = 0.01
RETIRE_AFTER_DAYS = 30


def drawdown_depth(returns: list[float]) -> float:
    """Worst peak-to-trough give-back of the cumulative return path.

    Deliberately uncompounded: a sum of closes has no bankruptcy point, so the
    depth depends only on the order and size of the trades, not on a made-up
    position size. Units are the same as `returns` (fractions of notional).
    """
    cum = peak = worst = 0.0
    for r in returns:
        cum += r
        if cum > peak:
            peak = cum
        depth = peak - cum
        if depth > worst:
            worst = depth
    return worst


def drawdown_sd_units(returns: list[float]) -> float:
    """Worst give-back in per-trade sigmas (d / sd). Grows like sqrt(n).

    Reported for evidence only - it is not comparable across sample sizes, so
    it must not carry a fixed threshold. Use drawdown_path_sigma to gate.
    """
    if len(returns) < 2:
        return 0.0
    depth = drawdown_depth(returns)
    if depth <= 0.0:
        return 0.0
    sd = _stdev(returns)
    if sd <= 0.0:
        # Every close identical: no dispersion to measure against. A flat
        # monotone bleed is unbounded in sigma units.
        return float("inf") if _mean(returns) < 0 else 0.0
    return depth / sd


def drawdown_path_sigma(returns: list[float]) -> float:
    """d / (sd * sqrt(n)): worst give-back as a fraction of the path's noise.

    This is the gate. ~1.0 or below is normal churn, >3.0 is a run that gave
    back more than the whole sample's standard deviation three times over and
    happens in under 1% of driftless null samples of the same length.
    """
    if len(returns) < 2:
        return 0.0
    depth = drawdown_depth(returns)
    if depth <= 0.0:
        return 0.0
    sd = _stdev(returns)
    if sd <= 0.0:
        return float("inf") if _mean(returns) < 0 else 0.0
    return depth / (sd * math.sqrt(len(returns)))


def max_drawdown_pct_of_equity(returns: list[float], risk_per_sd: float = FIXED_FRACTION_RISK) -> float:
    """Peak-to-trough drawdown of a fixed-fractional equity curve, in [0, 1].

    Each close moves equity by `risk_per_sd * r / sd`, so a -4 sigma close
    costs 4 * risk_per_sd of equity. At the default 1% that makes a 0.20
    drawdown a 20-sigma give-back rather than the 20% loss the old
    100%-allocation curve implied for the same trades. Bounded: a wipeout
    returns 1.0, never more.
    """
    if len(returns) < 2:
        return 0.0
    sd = _stdev(returns)
    if sd <= 0.0:
        return 1.0 if _mean(returns) < 0 else 0.0
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in returns:
        equity *= (1.0 + risk_per_sd * r / sd)
        if equity <= 0.0:
            return 1.0
        if equity > peak:
            peak = equity
        dd = (peak - equity) / peak
        if dd > max_dd:
            max_dd = dd
    return min(max_dd, 1.0)


# Deprecated alias kept for callers importing the old name. It returns the
# bounded fixed-fractional drawdown, so the old name is a misnomer - use
# max_drawdown_pct_of_equity.
max_drawdown_pct_of_profits = max_drawdown_pct_of_equity


LIVENESS_SQL = """SELECT source_system, DATEDIFF(NOW(), MAX(created_at)) AS days_since_pick
                  FROM trading_picks GROUP BY source_system"""


def load_source_liveness(cursor) -> tuple[dict[str, int], str | None]:
    """Map source_system -> days since its newest pick, plus a warning string.

    Age is computed in MySQL so no naive-datetime timezone bug can retire a
    live source. Sources with no created_at row are omitted (treated as live).
    Returns ({}, warning) when the scan cannot run, so the caller can gate every
    source as live instead of failing the whole monitor.
    """
    try:
        cursor.execute(LIVENESS_SQL)
        rows = cursor.fetchall()
    except Exception as exc:  # noqa: BLE001 - auxiliary data, the gate must survive
        return {}, "Liveness unavailable (%s: %s) - RETIRED not evaluated, every source gated as if live." % (
            type(exc).__name__, exc)
    out: dict[str, int] = {}
    for row in rows or []:
        source = row.get("source_system")
        days = row.get("days_since_pick")
        if source and days is not None:
            out[str(source)] = int(days)
    if not out:
        return {}, ("Liveness unavailable (MAX(created_at) scan returned no rows) - "
                    "RETIRED not evaluated, every source gated as if live.")
    return out, None


def check_source(cursor, source: str, last_n: int = 100,
                 days_since_pick: int | None = None,
                 retire_after_days: int = RETIRE_AFTER_DAYS) -> dict:
    cursor.execute(
        """SELECT pnl_pct, closed_at FROM trading_picks
           WHERE source_system=%s AND pnl_pct IS NOT NULL
           AND status IN ('LOST','SL_HIT','TP_HIT','WON','WIN','EXPIRED','LOSS')
           ORDER BY closed_at DESC LIMIT %s""",
        (source, last_n),
    )
    rows = cursor.fetchall()
    if not rows:
        return {"source": source, "status": "NO_DATA", "n": 0,
                "wr": 0.0, "last10_wr": 0.0, "rolling_sharpe": 0.0,
                "max_drawdown_pct": 0.0, "mdd_pct_of_profits": 0.0,
                "drawdown_sd_units": 0.0, "drawdown_path_sigma": 0.0,
                "days_since_pick": days_since_pick, "reasons": []}

    # pnl_pct is stored as percentage (11.13 = 11.13%), convert to fraction
    returns = [float(r["pnl_pct"]) / 100.0 for r in reversed(rows)]
    n = len(returns)
    wr = sum(1 for r in returns if r > 0) / n

    sharpe = rolling_sharpe(returns)

    last10 = returns[-10:] if len(returns) >= 10 else returns
    last10_wr = sum(1 for r in last10 if r > 0) / len(last10)

    mdd = max_drawdown_pct_of_equity(returns)
    sd_units = drawdown_sd_units(returns)
    path_sigma = drawdown_path_sigma(returns)
    net = _mean(returns)
    worst_trade = min(returns)

    # 2026-12-12: HARD_STOP was unreachable. max_drawdown_pct_of_profits() was
    # defined but never called and mdd_pct_of_profits was hardcoded None, so
    # check_source() could only return OK / DEMOTE_TO_PAPER / ALERT / NO_DATA.
    # The workflow's "Fail CI if any HARD_STOP sources detected" grep therefore
    # could never fire - the strongest gate in this file was dead code.
    # 2026-12-24: also require MIN_TRADES_FOR_HARD_STOP closes. A 3-5 trade
    # sample can drop 20% from peak on noise alone (leveraged_etf_decay, n=3,
    # academic_tsmom_volscaled, n=5); failing CI on that is a false alarm, not
    # a risk signal. The metric is now drawdown_path_sigma (see docstring) and
    # requires a net-negative sample: a profitable source giving back several
    # sigma is a sizing problem, not a shutdown.
    retired = days_since_pick is not None and days_since_pick >= retire_after_days
    verdict = "OK"
    reasons = []
    if retired:
        # Retirement *is* the shutdown for a dead source: its metrics stay in
        # the JSON as evidence, but the row must never read HARD_STOP or the
        # workflow gate would fail CI over a source that no longer trades.
        verdict = "RETIRED"
        reasons.append("no new pick in %d days (window %d)" % (days_since_pick, retire_after_days))
    else:
        if n >= MIN_TRADES_FOR_HARD_STOP and net < 0:
            if path_sigma > HARD_STOP_DRAWDOWN_SIGMA:
                verdict = "HARD_STOP"
                reasons.append("drawdown=%.1f path-sigma>%.1f (dd=%.1f sd, n=%d, net=%+.2f%%/trade)"
                               % (path_sigma, HARD_STOP_DRAWDOWN_SIGMA, sd_units, n, net * 100))
            elif worst_trade <= -HARD_STOP_SINGLE_TRADE_LOSS:
                verdict = "HARD_STOP"
                reasons.append("worst trade=%.0f%% of notional (n=%d, net=%+.2f%%/trade)"
                               % (worst_trade * 100, n, net * 100))
        if sharpe < 0.5 and n >= 30 and verdict != "HARD_STOP":
            verdict = "DEMOTE_TO_PAPER"
            reasons.append("rolling_sharpe=%.2f<0.5" % sharpe)
        if last10_wr < 0.30 and wr > 0.45 and len(last10) >= 10:
            if verdict == "OK":
                verdict = "ALERT"
            reasons.append("wr_collapse last10=%.0f%% vs hist=%.0f%%" % (last10_wr * 100, wr * 100))

    return {
        "source": source,
        "status": verdict,
        "n": n,
        "wr": round(wr, 3),
        "last10_wr": round(last10_wr, 3),
        "rolling_sharpe": round(sharpe, 3),
        # Fixed-fractional (1% of equity per per-trade sigma) drawdown, kept
        # bounded to [0, 1] for existing JSON consumers. Report-only.
        "max_drawdown_pct": round(mdd, 3),
        # Deprecated key, retained so existing JSON consumers keep working. It
        # carries the same bounded fixed-fractional drawdown as max_drawdown_pct.
        "mdd_pct_of_profits": round(mdd, 3),
        "drawdown_sd_units": round(sd_units, 2),
        "drawdown_path_sigma": round(path_sigma, 2),
        "days_since_pick": days_since_pick,
        "reasons": reasons,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=None,
                    help="Single source to check (default: all sources with >=50 closed picks)")
    ap.add_argument("--dry-run", action="store_true",
                    help="Accepted for compatibility; the monitor is read-only, so this is a no-op")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--retire-after-days", type=int, default=RETIRE_AFTER_DAYS,
                    help="Retire (never HARD_STOP) a source with no new pick in this many days")
    args = ap.parse_args()

    conn = connect()
    cur = conn.cursor()

    if args.source:
        sources = [args.source]
    else:
        cur.execute(
            """SELECT DISTINCT source_system FROM trading_picks
               WHERE pnl_pct IS NOT NULL AND status NOT IN ('OPEN','ABANDONED','ACTIVE')
               GROUP BY source_system HAVING COUNT(*)>=50"""
        )
        sources = [r["source_system"] for r in cur.fetchall()]

    liveness, liveness_warning = load_source_liveness(cur)
    if liveness_warning:
        # stderr keeps --json output parseable; the workflow tees 2>&1 so the
        # warning still lands in /tmp/monitor_report.txt for humans.
        print("WARNING: %s" % liveness_warning, file=sys.stderr)

    results = [check_source(cur, s, days_since_pick=liveness.get(s),
                            retire_after_days=args.retire_after_days) for s in sources]
    results.sort(key=lambda x: {"HARD_STOP": 0, "DEMOTE_TO_PAPER": 1, "ALERT": 2, "OK": 3, "NO_DATA": 4, "RETIRED": 5}.get(x["status"], 5))

    if args.json:
        print(json.dumps(results, indent=2, default=str))
    else:
        live = [r for r in results if r["status"] != "RETIRED"]
        retired = [r for r in results if r["status"] == "RETIRED"]
        problems = [r for r in live if r["status"] != "OK"]
        print(f"\nAuto-Shutdown Monitor — {len(sources)} sources checked")
        print(f"Problems: {len(problems)}  Retired: {len(retired)}\n")
        for r in live:
            icon = {"HARD_STOP": "🔴", "DEMOTE_TO_PAPER": "🟡", "ALERT": "🟠", "OK": "✅", "NO_DATA": "⚪"}.get(r["status"], "?")
            reasons_str = "; ".join(r.get("reasons", []))
            print(f"  {icon} {r['source']:<35} n={r['n']:>4} WR={r['wr']:.0%} last10_WR={r['last10_wr']:.0%} Sharpe={r['rolling_sharpe']:.2f} dd={r['max_drawdown_pct']:.1%} path_sigma={r['drawdown_path_sigma']:.2f} [{r['status']}]{' | '+reasons_str if reasons_str else ''}")
        if retired:
            # Kept out of the gated block above on purpose: a retired source is
            # a shutdown decision, not a live risk, and printing it inside the
            # main loop would make the workflow's grep gate fire on dead code.
            print(f"\nRetired — no new pick in {args.retire_after_days}+ days, not gated:")
            for r in retired:
                print(f"  ⚫ {r['source']:<35} n={r['n']:>4} last={r['days_since_pick']}d ago "
                      f"WR={r['wr']:.0%} Sharpe={r['rolling_sharpe']:.2f} [RETIRED]")

    conn.close()
    return results


if __name__ == "__main__":
    main()
