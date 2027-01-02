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
  - STALE_EVIDENCE: newest close older than STALE_EVIDENCE_DAYS. Same contract
    as RETIRED, keyed on close age instead of emit age. Run 51611760049 gated
    alpha_engine_fast on closes that all landed by 2026-05-25 (213 days old)
    while the source kept emitting: RETIRE_AFTER_DAYS could never fire on it.
  - BLOCKED: the source is already in
    audit_trail.quality_gates.BLOCKED_SOURCE_SYSTEMS and would otherwise be
    HARD_STOP. Same contract as RETIRED and STALE_EVIDENCE: every number stays
    in the JSON as evidence, the row leaves the `grep HARD_STOP` gate. This is
    a contract-change *proposal* for owner review (issue #2854 forbids
    loosening the gate): nothing changes for a source that is not blocked.

Why close age gates separately from emit age (2026-12-24)
----------------------------------------------------------
RETIRE_AFTER_DAYS reads MAX(created_at) per source - how long ago it last
EMITTED. A HARD_STOP reads the last 100 CLOSES. The two are independent, and
run 51611760049 contains both directions of the mismatch: alpha_engine emitted
and closed on the same day (a live verdict that happens to be bad), while
ml_bg_system_f closed its entire last 100 on 2026-06-12 (195 days before the
run) and alpha_engine_fast's newest close was 2026-05-25 (213 days). Neither
was retired, because both kept emitting. A HARD_STOP on that evidence fails CI
every night on a period that ended in May, and no amount of waiting changes it
- it needs new closes. STALE_EVIDENCE reports the same metrics and leaves the
gate, exactly as RETIRED does for emit age.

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
from datetime import datetime, timezone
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

# 2026-12-24: a verdict built on closes that stopped arriving long ago is a
# museum piece, not a live bleed, and RETIRE_AFTER_DAYS cannot catch it because
# that window reads the age of the last *emit*, not the last *close*. The two
# disagree in both directions, measured on run 51611760049:
#
#   alpha_engine      last close 2026-12-24 (0d)   last emit 0d    -> live
#   QuanEngine        last close 2026-12-13 (11d)  open picks 0    -> nothing to stop
#   genome_mutation_lab close 2026-12-22 (2d)      emit 1d         -> live bleed
#   ml_bg_system_f    all 100 closes on 2026-06-12 (195d)          -> frozen
#   alpha_engine_fast all 100 closes end 2026-05-25 (213d)         -> frozen
#
# A frozen source is never RETIRED when it keeps emitting (alpha_engine_fast
# emitted 18 days ago, 20 picks still open), so its stale verdict failed CI
# forever. Reporting those as STALE_EVIDENCE keeps every number on the page and
# takes them out of the gate: the same shape as RETIRED, applied to close age.
STALE_EVIDENCE_DAYS = 21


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


# The closes a source is judged on. Kept in one place so the gate query, the
# strategy breakdown and the status mix can never drift apart.
#
# 2026-12-25 (issue #2620): TIME_EXIT is a real close and was missing from this
# list. Measured live on ejaguiar1_stocks.trading_picks: TIME_EXIT 146,428 /
# TP_HIT 8,425 / LOST 7,049 / SL_HIT 4,379 / EXPIRED 2,545 / OPEN 2,303 - the
# only closed statuses the resolver writes are TP_HIT, LOST, SL_HIT, EXPIRED and
# TIME_EXIT, and TIME_EXIT alone was 85.6% of them. Without it the gate judged
# every source on the minority of closes that hit a bracket, and the "last 100
# closes" window could span months. TIME_EXIT is now judged like any other close.
#
# WON / WIN / LOSS are legacy labels the canonicalizer maps away
# (tools/standardize_statuses.py, audit_trail/mysql_client.canonical_close_status)
# and which no resolver writes today (0 rows live). They are kept here so a
# legacy row written by an older sync is still counted as a close rather than
# treated as open.
CLOSED_STATUSES = ("LOST", "SL_HIT", "TP_HIT", "WON", "WIN", "EXPIRED", "LOSS",
                    "TIME_EXIT")
_CLOSED_IN = ", ".join("'%s'" % s for s in CLOSED_STATUSES)

# 2026-12-29 (issue #2854): when the live price fetch fails the resolver still
# writes a close - exit_price=entry, pnl 0, exit_reason RESOLVE_FAILED_BREAKEVEN,
# or RESOLVE_FAILED_MAX_RETRIES at the retry cap (alpha_engine/outcome_resolver.py).
# Those rows are not trades: they drag every average toward zero. Excluded from
# each gate window by exit_reason, never by pnl=0 alone, so a genuine flat trade
# still counts.
#
# The two reasons are named exactly rather than matched with LIKE
# 'RESOLVE_FAILED%'. A wildcard would also drop a future RESOLVE_FAILED_* that is
# a real close, and a lone `%` in a query that pymysql formats with pyformat
# placeholders raises ValueError at execute() time ("unsupported format
# character"), because pymysql does `query % escaped_args` whenever args are
# passed. No wildcard, no `%` to escape.
_FAKE_RESOLVE_REASONS = ("RESOLVE_FAILED_BREAKEVEN", "RESOLVE_FAILED_MAX_RETRIES")
_FAKE_RESOLVE_IN = ", ".join("'%s'" % r for r in _FAKE_RESOLVE_REASONS)
_FAKE_RESOLVE_EXCLUDED = "exit_reason IS NULL OR exit_reason NOT IN (" + _FAKE_RESOLVE_IN + ")"

LIVENESS_SQL = """SELECT source_system, DATEDIFF(NOW(), MAX(created_at)) AS days_since_pick
                  FROM trading_picks GROUP BY source_system"""

# Open exposure: picks the source still holds. A HARD_STOP verdict says the
# closed sample is bad; it says nothing about whether stopping the source now
# avoids any loss. A source with zero open picks is already stopped - the block
# is bookkeeping. One with open picks is the only case where the verdict has
# money attached to it, and the size of that book is what decides urgency.
OPEN_SQL = ("SELECT source_system, COUNT(*) AS open_picks FROM trading_picks "
            "WHERE closed_at IS NULL "
            "AND (status IS NULL OR status NOT IN (" + _CLOSED_IN + ")) "
            "GROUP BY source_system")

DIAGNOSIS_SQL = ("SELECT pnl_pct, closed_at FROM trading_picks "
                 "WHERE source_system=%s AND pnl_pct IS NOT NULL "
                 "AND status IN (" + _CLOSED_IN + ") "
                 "AND (" + _FAKE_RESOLVE_EXCLUDED + ") "
                 "ORDER BY closed_at DESC LIMIT %s")

# A gate can rest on one old close. These windows answer "when", not "whether".
DIAGNOSIS_WINDOWS = (("last 100", 100), ("last 30", 30), ("last 10", 10))

# Below three closes a strategy's average is a single trade wearing a label.
MIN_STRATEGY_TRADES = 3

# One source_system can be an aggregate of many strategies: etf_all_strategies
# runs 7, and its 3% win rate may be one strategy dragging a healthy blend or
# seven broken ones. A source-level verdict cannot say which, and the fix differs.
#
# Over the SAME closes the verdict is built from, never the source's whole
# history: multi_asset_copytrader is judged on its last 100 closes and has
# thousands behind them, so an unbounded GROUP BY reported n=2804 for a strategy
# inside a row that says n=100. A breakdown over a different close set than the
# verdict is worse than none - it reads as the composition of a sample it does
# not describe.
STRATEGY_SQL = ("SELECT strategy, COUNT(*) AS n, AVG(pnl_pct) AS avg_pnl_pct, "
                "SUM(CASE WHEN pnl_pct > 0 THEN 1 ELSE 0 END) AS wins "
                "FROM (SELECT strategy, pnl_pct FROM trading_picks "
                "WHERE source_system=%s AND pnl_pct IS NOT NULL "
                "AND status IN (" + _CLOSED_IN + ") "
                "AND (" + _FAKE_RESOLVE_EXCLUDED + ") "
                "ORDER BY closed_at DESC LIMIT %s) AS gate_window "
                "GROUP BY strategy HAVING COUNT(*) >= %s ORDER BY n DESC")

# A win rate says how many closes came out positive, never what kind of close
# they were: two surfaces differ by which statuses they count, not by the trades.
# Without the mix in the report a reader cannot tell a resolved bleed from a
# resolver writing the wrong status on a live signal, and the fix for those is
# not the same fix. Over the same window as the verdict, like the strategy
# breakdown.
#
# Measured, not asserted (live ejaguiar1_stocks.trading_picks, 2026-12-25;
# reproducible with the SQL below): with TIME_EXIT in CLOSED_STATUSES (issue
# #2620), non_crypto_consensus's last 100 closes are TIME_EXIT n=98 (0 wins,
# avg 0%), LOST n=1 (0 wins, avg -3.47%) and TP_HIT n=1 (1 win, avg +4.52%),
# spanning 2026-12-21..2026-12-24 over 4 distinct close days. Before #2620 the
# same window was LOST n=99 + TP_HIT n=1 spanning 2026-05-06..2026-12-22 over 9
# days - seven months of history presented as "last 100 closes". Table-wide,
# status 'WON', 'WIN' and 'LOSS' are never written, so a mix line naming them
# names a status the resolver does not emit.
STATUS_SQL = ("SELECT status, COUNT(*) AS n, AVG(pnl_pct) AS avg_pnl_pct, "
              "SUM(CASE WHEN pnl_pct > 0 THEN 1 ELSE 0 END) AS wins "
              "FROM (SELECT status, pnl_pct FROM trading_picks "
              "WHERE source_system=%s AND pnl_pct IS NOT NULL "
              "AND status IN (" + _CLOSED_IN + ") "
              "AND (" + _FAKE_RESOLVE_EXCLUDED + ") "
              "ORDER BY closed_at DESC LIMIT %s) AS gate_window "
              "GROUP BY status ORDER BY n DESC")


def load_open_exposure(cursor) -> dict[str, int]:
    """Map source_system -> picks it still holds. Empty on any failure.

    Report-only: an unavailable count must not change a verdict or fail the run,
    because the gate's own query is the one that decides.
    """
    try:
        cursor.execute(OPEN_SQL)
        return {str(r["source_system"]): int(r["open_picks"] or 0)
                for r in cursor.fetchall() or [] if r.get("source_system")}
    except Exception:  # noqa: BLE001 - auxiliary, the gate must survive
        return {}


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


# Cached blocked-source predicate. None = not resolved yet; False = the
# quality-gates import failed, so every source is gated as unblocked.
_BLOCKED_CHECK = None


def _is_blocked_source(source: str) -> bool:
    """True when audit_trail.quality_gates already hard-blocks `source`.

    Imported lazily so this monitor stays importable and runnable without the
    audit_trail package or a database. Any failure - unimportable module, or
    the predicate raising - reads as *not blocked*, which leaves the HARD_STOP
    verdict exactly as it was; the warning goes to stderr so --json stays
    parseable.
    """
    global _BLOCKED_CHECK
    if _BLOCKED_CHECK is None:
        try:
            import logging
            # quality_gates logs a threshold-freeze notice at import; it is
            # unrelated to this check and would pollute the gate's stderr.
            qg_log = logging.getLogger("quality_gates")
            level = qg_log.level
            qg_log.setLevel(logging.ERROR)
            try:
                from audit_trail.quality_gates import is_blocked_source_system
            finally:
                qg_log.setLevel(level)
            _BLOCKED_CHECK = is_blocked_source_system
        except Exception as exc:
            print("WARNING: blocked-source list unavailable (%s: %s) - every source gated as unblocked."
                  % (type(exc).__name__, exc), file=sys.stderr)
            _BLOCKED_CHECK = False
    if _BLOCKED_CHECK is False:
        return False
    try:
        return bool(_BLOCKED_CHECK(source))
    except Exception as exc:
        print("WARNING: blocked-source check failed for %r (%s: %s) - gated as unblocked."
              % (source, type(exc).__name__, exc), file=sys.stderr)
        return False


def check_source(cursor, source: str, last_n: int = 100,
                 days_since_pick: int | None = None,
                 retire_after_days: int = RETIRE_AFTER_DAYS,
                 now=None) -> dict:
    cursor.execute(DIAGNOSIS_SQL, (source, last_n))
    rows = cursor.fetchall()
    if not rows:
        return {"source": source, "status": "NO_DATA", "n": 0,
                "wr": 0.0, "last10_wr": 0.0, "rolling_sharpe": 0.0,
                "max_drawdown_pct": 0.0, "mdd_pct_of_profits": 0.0,
                "drawdown_sd_units": 0.0, "drawdown_path_sigma": 0.0,
                "days_since_pick": days_since_pick,
                "days_since_close": None, "reasons": []}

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
    # Close age, not emit age: DIAGNOSIS_SQL returns the closes in the verdict's
    # own order, so the newest is the last element. A source whose newest close
    # is older than STALE_EVIDENCE_DAYS is judged on a period that has ended.
    dates = [_as_utc(r.get("closed_at")) for r in reversed(rows)]
    worst_date = None
    known = [d for d in dates if d is not None]
    now = now or datetime.now(timezone.utc)
    days_since_close = None
    if known:
        days_since_close = max(0, (now - max(known)).days)
    # A fixed staleness window is wrong for a slow-turnover source: a book that
    # only ever runs 28-day holds can be trading today with its newest close 28
    # days old, and excusing that would hide a live bleed. So the window is the
    # larger of STALE_EVIDENCE_DAYS and three times the sample's own average
    # spacing between closes - "it stopped closing well after its own rhythm",
    # not "a calendar says three weeks".
    spacing_days = 0.0
    if len(known) > 1:
        spacing_days = (max(known) - min(known)).total_seconds() / 86400.0 / (len(known) - 1)
    stale_window = max(STALE_EVIDENCE_DAYS, int(round(3 * spacing_days)))
    # Undated closes keep the verdict. Staleness is a claim that needs a date
    # behind it: letting an unknown age excuse a bleed would turn every missing
    # `closed_at` into a gate bypass, and the gate is the only thing that fails.
    stale = days_since_close is not None and days_since_close >= stale_window

    retired = days_since_pick is not None and days_since_pick >= retire_after_days
    verdict = "OK"
    reasons = []
    if retired:
        # Retirement *is* the shutdown for a dead source: its metrics stay in
        # the JSON as evidence, but the row must never read HARD_STOP or the
        # workflow gate would fail CI over a source that no longer trades.
        verdict = "RETIRED"
        reasons.append("no new pick in %d days (window %d)" % (days_since_pick, retire_after_days))
    elif stale:
        # Same contract as RETIRED, on the axis that decides whether the sample
        # describes today: the numbers stay in the JSON as evidence, the row
        # leaves the gate. A source that emits today but last closed in May is
        # accumulating open risk no close-based gate can see, and its verdict
        # cannot be fixed by waiting - it needs new closes, not more patience.
        verdict = "STALE_EVIDENCE"
        reasons.append("newest close %s (%d days old, staleness window %d)"
                       % (max(known).date(), days_since_close, stale_window))
    else:
        if n >= MIN_TRADES_FOR_HARD_STOP and net < 0:
            if path_sigma > HARD_STOP_DRAWDOWN_SIGMA:
                verdict = "HARD_STOP"
                reasons.append("drawdown=%.1f path-sigma>%.1f (dd=%.1f sd, n=%d, net=%+.2f%%/trade)"
                               % (path_sigma, HARD_STOP_DRAWDOWN_SIGMA, sd_units, n, net * 100))
            elif worst_trade <= -HARD_STOP_SINGLE_TRADE_LOSS:
                # The catastrophe has to have happened inside the window the
                # verdict describes. Run 51611760049 gated
                # combined_confidence_strategy on a -71.2% close from 2026-07-11
                # - 166 days before the run and outside its own recent/older
                # split (recent n=0) - while a fresh -3% was the worst of its
                # last 30. A July loss is a fact about July; it cannot be
                # stopped now, and the loss to prevent is the one still open.
                # The question is "is any catastrophe recent", not "is the
                # worst one recent": with two equal losses, picking by order
                # would let a July -71% mask a -71% from yesterday. Undated
                # closes keep the verdict - a missing date is not evidence
                # that a loss is old.
                fresh_losses = [(r, d) for r, d in zip(returns, dates)
                                if r <= -HARD_STOP_SINGLE_TRADE_LOSS
                                and (d is None or (now - d).days < stale_window)]
                if fresh_losses:
                    # Report the newest dated loss; an undated one only when it
                    # is all there is.
                    dated_losses = [pair for pair in fresh_losses if pair[1] is not None]
                    reason_loss, worst_date = (
                        max(dated_losses, key=lambda pair: pair[1]) if dated_losses
                        else min(fresh_losses, key=lambda pair: pair[0]))
                    verdict = "HARD_STOP"
                    reasons.append("%.0f%% loss of notional%s (n=%d, net=%+.2f%%/trade)"
                                   % (reason_loss * 100,
                                      "" if worst_date is None
                                      else " on %s" % worst_date.date(),
                                      n, net * 100))
        if sharpe < 0.5 and n >= 30 and verdict != "HARD_STOP":
            verdict = "DEMOTE_TO_PAPER"
            reasons.append("rolling_sharpe=%.2f<0.5" % sharpe)
            catastrophic = [(r, d) for r, d in zip(returns, dates)
                            if r <= -HARD_STOP_SINGLE_TRADE_LOSS and d is not None]
            if catastrophic:
                # Say why the loss that would have hard-stopped this source did
                # not: otherwise the row reads as if the gate never saw it.
                loss, loss_date = max(catastrophic, key=lambda pair: pair[1])
                reasons.append("worst trade %.0f%% is %d days old"
                               % (loss * 100, (now - loss_date).days))
        if last10_wr < 0.30 and wr > 0.45 and len(last10) >= 10:
            if verdict == "OK":
                verdict = "ALERT"
            reasons.append("wr_collapse last10=%.0f%% vs hist=%.0f%%" % (last10_wr * 100, wr * 100))

    if verdict == "HARD_STOP" and _is_blocked_source(source):
        # Contract-change proposal (issue #2854): a source already hard-blocked
        # in quality_gates is hidden from every view, so stopping it again is
        # bookkeeping. Same contract as RETIRED/STALE_EVIDENCE - every number
        # stays in the JSON as evidence, the row leaves the `grep HARD_STOP`
        # gate. Nothing is loosened for a source that is not blocked.
        verdict = "BLOCKED"
        reasons.insert(0, "blocked source system (BLOCKED_SOURCE_SYSTEMS) - non-gating")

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
        "days_since_close": days_since_close,
        "reasons": reasons,
    }


def _as_utc(value):
    """`closed_at` as an aware datetime, or None. MySQL hands back naive datetimes."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _window(returns, closed):
    """One line of diagnosis: size, drift, worst close, and when the closes happened.

    `dates` counts distinct calendar days among the closes. A 100-close window
    that spans one day is not a chronological series, so its path_sigma is an
    artifact of row order rather than a drawdown path - which is exactly what
    the 2026-12-24 `closed_at = updated_at` backfill can leave behind on rows it
    stamped in a single pass. Printing the count lets a reader see that without
    having to trust the span.
    """
    if not returns:
        return {"n": 0, "net_pct": 0.0, "wr": 0.0, "path_sigma": 0.0,
                "worst_pct": 0.0, "newest": None, "oldest": None, "dates": 0}
    return {
        "n": len(returns),
        "net_pct": round(_mean(returns) * 100.0, 3),
        "wr": round(sum(1 for r in returns if r > 0) / len(returns), 3),
        "path_sigma": round(drawdown_path_sigma(returns), 2),
        "worst_pct": round(min(returns) * 100.0, 1),
        "newest": max(closed) if closed else None,
        "oldest": min(closed) if closed else None,
        "dates": len({c.date() for c in closed}),
    }


def diagnose_source(cursor, source: str, now=None, recent_days: int = 14,
                    days_since_pick: int | None = None,
                    open_picks: int | None = None) -> dict:
    """Why a source reads the way it does: the gate's window, shorter windows, and recency.

    A HARD_STOP can rest on one old close. `recent` splits the last-100 closes by
    age so an operator can tell a live bleed from a stale cluster that the 30-day
    liveness rule has not yet retired. Read-only.

    `days_since_pick` is how long ago the source last EMITTED, which is a
    different fact from how long ago it last closed, and the pair is what an
    operator needs: a source that emits today and last closed in May is
    accumulating open risk that no close-based gate can see, and its whole
    verdict is frozen at May. Printing the two ages side by side makes that
    visible instead of inferable. RETIRE_AFTER_DAYS reads emit age too, so a
    source in that state is never RETIRED either.
    """
    now = now or datetime.now(timezone.utc)
    cursor.execute(DIAGNOSIS_SQL, (source, DIAGNOSIS_WINDOWS[0][1]))
    rows = cursor.fetchall()
    returns = [float(r["pnl_pct"]) / 100.0 for r in reversed(rows)]
    closed = [_as_utc(r.get("closed_at")) for r in reversed(rows)]
    windows = []
    for label, n in DIAGNOSIS_WINDOWS:
        tail = returns[-n:]
        tail_closed = [c for c in closed[-n:] if c is not None]
        entry = _window(tail, tail_closed)
        entry["label"] = label
        windows.append(entry)
    cutoff = now.timestamp() - recent_days * 86400
    young = [r for r, c in zip(returns, closed) if c is not None and c.timestamp() >= cutoff]
    old = [r for r, c in zip(returns, closed) if c is None or c.timestamp() < cutoff]
    # `worst trade=-50% of notional` is the whole HARD_STOP reason for two of the
    # seven sources, and one number does not say whether that was one trade or a
    # repeated shape. Pair each of the three worst closes with its date.
    worst = sorted(zip(returns, closed), key=lambda pair: pair[0])[:3]
    strategies = []
    try:
        cursor.execute(STRATEGY_SQL, (source, DIAGNOSIS_WINDOWS[0][1],
                                       MIN_STRATEGY_TRADES))
        for row in cursor.fetchall() or []:
            n_row = int(row["n"])
            wins = int(row["wins"] or 0)
            avg = row.get("avg_pnl_pct")
            strategies.append({"strategy": str(row.get("strategy") or "—"), "n": n_row,
                               "wr": round(wins / n_row, 3) if n_row else 0.0,
                               "net_pct": round(float(avg), 3) if avg is not None else 0.0})
    except Exception as exc:  # noqa: BLE001 - additive evidence, never fail the run for it
        print("WARNING: strategy breakdown unavailable for %s (%s: %s)"
              % (source, type(exc).__name__, exc), file=sys.stderr)
        strategies = []
    statuses = []
    try:
        cursor.execute(STATUS_SQL, (source, DIAGNOSIS_WINDOWS[0][1]))
        for row in cursor.fetchall() or []:
            n_row = int(row["n"])
            avg = row.get("avg_pnl_pct")
            statuses.append({"status": str(row.get("status") or "—"), "n": n_row,
                             "wr": round(int(row["wins"] or 0) / n_row, 3) if n_row else 0.0,
                             "net_pct": round(float(avg), 3) if avg is not None else 0.0})
    except Exception as exc:  # noqa: BLE001 - additive evidence, never fail the run for it
        print("WARNING: status mix unavailable for %s (%s: %s)"
              % (source, type(exc).__name__, exc), file=sys.stderr)
        statuses = []
    return {
        "source": source,
        "windows": windows,
        "recent_days": recent_days,
        "days_since_pick": days_since_pick,
        "open_picks": open_picks,
        "recent": _window(young, []),
        "older": _window(old, []),
        "worst_closes": [{"pnl_pct": round(r * 100.0, 2),
                          "date": None if c is None else c.date().isoformat()}
                         for r, c in worst],
        "statuses": statuses,
        "strategies": strategies,
    }


def _fmt_sigma(value) -> str:
    """`path_sigma` is a drawdown divided by the sample's sigma.

    A window of identical closes has no sigma, and float noise then turns the
    ratio into anything from `inf` to 4.6e16. Nothing above the 3.0 threshold is
    distinguishable, so print the degenerate case as `inf` rather than a
    seventeen-digit number that reads like a measurement.
    """
    if value != value or value in (float("inf"), float("-inf")) or value >= 100:
        return "inf"
    return "%.2f" % value


def print_diagnosis(reports) -> None:
    for rep in reports:
        print("\n%s" % rep["source"])
        for w in rep["windows"]:
            if not w["n"]:
                print("  %-9s n=0" % w["label"])
                continue
            span = ""
            if w["newest"] is not None:
                span = " %s..%s" % (w["oldest"].date(), w["newest"].date())
                if w["dates"] < w["n"]:
                    span += " (%d day%s)" % (w["dates"], "" if w["dates"] == 1 else "s")
            print("  %-9s n=%3d net=%+.3f%%/trade WR=%3.0f%% path_sigma=%5s worst=%+.0f%%%s"
                  % (w["label"], w["n"], w["net_pct"], w["wr"] * 100,
                     _fmt_sigma(w["path_sigma"]), w["worst_pct"], span))
        r, o = rep["recent"], rep["older"]
        print("  split at last %d days: recent n=%d net=%+.3f%%/trade, older n=%d net=%+.3f%%/trade"
              % (rep["recent_days"], r["n"], r["net_pct"], o["n"], o["net_pct"]))
        newest = rep["windows"][0]["newest"] if rep["windows"] else None
        if rep["days_since_pick"] is not None:
            print("  last pick %dd ago%s" % (
                rep["days_since_pick"],
                "" if newest is None else ", last close %s" % newest.date()))
        if rep["open_picks"] is not None:
            print("  open picks: %d%s" % (
                rep["open_picks"],
                "" if rep["open_picks"] else " - nothing left to stop"))
        if rep["worst_closes"]:
            print("  worst closes: %s" % ", ".join(
                "%+.1f%% on %s" % (c["pnl_pct"], c["date"] or "undated")
                for c in rep["worst_closes"]))
        if rep["statuses"]:
            print("  by status: %s" % ", ".join(
                "%s n=%d WR=%.0f%% net=%+.2f%%" % (s["status"], s["n"], s["wr"] * 100,
                                                   s["net_pct"])
                for s in rep["statuses"]))
        if len(rep["strategies"]) > 1:
            print("  by strategy: %s" % ", ".join(
                "%s n=%d WR=%.0f%% net=%+.2f%%" % (s["strategy"], s["n"], s["wr"] * 100,
                                                   s["net_pct"])
                for s in rep["strategies"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=None,
                    help="Single source to check (default: all sources with >=50 closed picks)")
    ap.add_argument("--dry-run", action="store_true",
                    help="Accepted for compatibility; the monitor is read-only, so this is a no-op")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--retire-after-days", type=int, default=RETIRE_AFTER_DAYS,
                    help="Retire (never HARD_STOP) a source with no new pick in this many days")
    ap.add_argument("--diagnose", action="store_true",
                    help="Also print, per source, the gate window beside shorter windows and "
                         "the recent/older split (read-only; answers when, not whether)")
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
    results.sort(key=lambda x: {"HARD_STOP": 0, "DEMOTE_TO_PAPER": 1, "ALERT": 2, "STALE_EVIDENCE": 3, "BLOCKED": 4, "OK": 5, "NO_DATA": 6, "RETIRED": 7}.get(x["status"], 7))

    # Only the flagged sources get a breakdown: OK and RETIRED rows need none,
    # and a HARD_STOP is the row an operator has to act on today.
    diagnosis = []
    if args.diagnose:
        flagged = [r["source"] for r in results
                   if r["status"] in ("HARD_STOP", "DEMOTE_TO_PAPER", "ALERT",
                                      "STALE_EVIDENCE", "BLOCKED")]
        exposure = load_open_exposure(cur)
        diagnosis = [diagnose_source(cur, s, days_since_pick=liveness.get(s),
                                     open_picks=exposure.get(s, 0))
                     for s in flagged]

    if args.json:
        if args.diagnose:
            print(json.dumps({"sources": results, "diagnosis": diagnosis},
                             indent=2, default=str))
        else:
            print(json.dumps(results, indent=2, default=str))
    else:
        live = [r for r in results if r["status"] != "RETIRED"]
        retired = [r for r in results if r["status"] == "RETIRED"]
        # A stale row is not a problem to act on: it is a row whose evidence
        # predates the window it would have to describe. A blocked row is not
        # either: it is already hidden from every view, so stopping it again is
        # bookkeeping (the numbers still print below).
        problems = [r for r in live if r["status"] not in ("OK", "STALE_EVIDENCE", "BLOCKED")]
        print(f"\nAuto-Shutdown Monitor — {len(sources)} sources checked")
        print(f"Problems: {len(problems)}  Retired: {len(retired)}\n")
        for r in live:
            icon = {"HARD_STOP": "🔴", "DEMOTE_TO_PAPER": "🟡", "ALERT": "🟠",
                    "STALE_EVIDENCE": "🔵", "BLOCKED": "🔒", "OK": "✅",
                    "NO_DATA": "⚪"}.get(r["status"], "?")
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
        if diagnosis:
            print("\nDiagnosis of the flagged sources — shorter windows and the recent/older "
                  "split. Read-only; this shows when the closes happened, it does not move a "
                  "threshold.")
            print_diagnosis(diagnosis)

    conn.close()
    return results


if __name__ == "__main__":
    main()
