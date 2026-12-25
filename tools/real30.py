#!/usr/bin/env python3
"""Compare monitor verdicts with and without TIME_EXIT in the closed-status gate.

The finding this script was written for (2026-12-24): adding ``TIME_EXIT`` to
``tools/auto_shutdown_monitor.CLOSED_STATUSES`` changed the verdict of roughly
40 % of sources, measured on the 30 largest sources (12 of 30), and reproduced
on the next sizes down (8 of 20 = 40 %, 2 of 8 = 25 %). Issue #2620 was then
fixed by adding ``TIME_EXIT`` to ``CLOSED_STATUSES``, so the "as shipped" pass
is now the TIME_EXIT-inclusive gate and the comparison pass removes it. With
the shipped tuple the two passes coincide and the script reports 0 moves -
that is the expected result after the fix, not a failure of the script.

The numbers were first measured by a throwaway script that (a) lived outside the
repo, (b) read ``/tmp/w2/top30.txt`` for its source list and (c) hand-extracted
the password from ``~/dbpasses.txt``. None of that survives a fresh checkout, so
this file is the reproducible form of the same measurement:

* the connection comes from the repo's own loader, ``tools.db_env`` (which reads
  ``DB_PASSWORDS_JSON`` or the gitignored ``.env.dbpw``), exactly like
  ``tools/auto_shutdown_monitor.py`` does - no credentials are read from
  ``~`` and none are printed;
* the 30 sources are recorded here in ORDER, so the population is fixed and the
  rate can be compared run to run. ``--derive N`` re-derives the same "largest
  by closed-pick count" selection from the database instead, for anyone who
  wants to check the list still describes the top of the table;
* the two passes call the monitor's real ``check_source()``, the second with
  ``TIME_EXIT`` removed from the module's own ``CLOSED_STATUSES``/``_CLOSED_IN``
  and ``DIAGNOSIS_SQL`` rebuilt from it, so the query is built by the shipped
  shape, not reimplemented here.

Read-only: ``check_source()`` issues one SELECT per source; the only other query
is ``LIVENESS_SQL``. No INSERT/UPDATE/DELETE/DDL, no shutdown, no demotion,
nothing persisted.

Run:
    python3 tools/real30.py              # the 30 recorded sources
    python3 tools/real30.py --n 20       # first 20 of the same list
    python3 tools/real30.py --derive 30  # re-select the largest 30 from the DB
    python3 tools/real30.py --json       # machine-readable summary on stderr

Exit code 0 when the run completed (whatever the counts are), 2 when it could
not run (no credentials, no pymysql, connection refused) - so a caller can tell
"measured 0 moves" from "did not measure".
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

# The 30 sources this measurement was taken on, in the order the 2026-12-24 run
# used (largest first by closed-pick count). Recorded so the population is
# fixed: the rate is only comparable across runs if the inputs are.
SOURCES_30 = """
multi_asset_copytrader
non_crypto_consensus
copy_trader_polymarket
luxalgo_filters
regime_terminal
short_dominant_engine
combined_confidence_strategy
alpha_engine
cta_replicator
alpha_engine_fast
forex_copy_trader
cftc_socrata
etf_all_strategies
prediction_market_agents
ml_crypto_predictor
polymarket_whale_tracker
pm_macro_expansion
ml_strategy_reviver
genome
leveraged_etf_decay
copy_trader_intel
bond_scanner
multi_asset_cot
genome_mutation_lab
polymarket_momentum
ml_strategy_reviver_inverse
mega_mutation
prediction_market_consensus
battleground_luxalgo
kimi_riseoftheclaw_equity_breakout
""".split()

# Sizes used for the two corroborating runs (8 of 20, 2 of 8). Kept here so one
# command reproduces the whole finding rather than one point of it.
SENSITIVITY_SIZES = (8, 20)


def _derive_sources(cursor, n: int) -> list[str]:
    """The n sources with the most closed picks, using the shipped gate tuple."""
    import tools.auto_shutdown_monitor as monitor

    cursor.execute(
        "SELECT source_system, COUNT(*) AS n FROM trading_picks "
        "WHERE pnl_pct IS NOT NULL AND status IN (" + monitor._CLOSED_IN + ") "
        "GROUP BY source_system ORDER BY n DESC LIMIT %s", (n,))
    return [r["source_system"] for r in cursor.fetchall() if r["source_system"]]


def _measure(cursor, sources: list[str], alive: dict) -> tuple[dict, dict]:
    """Run the monitor's real verdict path twice: as shipped, then without TIME_EXIT."""
    import tools.auto_shutdown_monitor as monitor

    # Snapshot the module globals so the next call starts "as shipped" again. The
    # patch below is global by nature (it is how the shipped query gets rebuilt),
    # so without this restore a second call would silently begin with TIME_EXIT
    # already excluded and report 0 moves.
    saved = (monitor.CLOSED_STATUSES, monitor._CLOSED_IN, monitor.DIAGNOSIS_SQL)
    try:
        as_shipped = {s: monitor.check_source(cursor, s, days_since_pick=alive.get(s))
                       for s in sources}

        # Patch the module's own globals so _CLOSED_IN and DIAGNOSIS_SQL are rebuilt
        # exactly as the shipped code builds them, minus TIME_EXIT.
        monitor.CLOSED_STATUSES = tuple(
            s for s in saved[0] if s != "TIME_EXIT")
        monitor._CLOSED_IN = ", ".join("'%s'" % s for s in monitor.CLOSED_STATUSES)
        monitor.DIAGNOSIS_SQL = (
            "SELECT pnl_pct, closed_at FROM trading_picks "
            "WHERE source_system=%s AND pnl_pct IS NOT NULL "
            "AND status IN (" + monitor._CLOSED_IN + ") "
            "ORDER BY closed_at DESC LIMIT %s")

        without_exit = {s: monitor.check_source(cursor, s,
                                               days_since_pick=alive.get(s))
                         for s in sources}
    finally:
        monitor.CLOSED_STATUSES, monitor._CLOSED_IN, monitor.DIAGNOSIS_SQL = saved
    return as_shipped, without_exit


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=30,
                    help="how many of the recorded sources to measure (default 30)")
    ap.add_argument("--derive", type=int, metavar="N",
                    help="ignore the recorded list; select the largest N from the DB")
    ap.add_argument("--json", action="store_true",
                    help="also print a JSON summary on stderr")
    args = ap.parse_args(argv)

    try:
        import tools.auto_shutdown_monitor as monitor
    except Exception as exc:  # pragma: no cover - environment, not logic
        print(f"cannot import tools.auto_shutdown_monitor: {exc}", file=sys.stderr)
        return 2

    try:
        conn = monitor.connect()
    except Exception as exc:  # pragma: no cover - environment, not logic
        print(f"cannot connect (needs DB_PASSWORDS_JSON or .env.dbpw): {exc}",
              file=sys.stderr)
        return 2

    try:
        cursor = conn.cursor()
        cursor.execute(monitor.LIVENESS_SQL)
        alive = {r["source_system"]: r["days_since_pick"] for r in cursor.fetchall()}

        if args.derive:
            sources = _derive_sources(cursor, args.derive)
            print(f"# sources DERIVED from the database (largest {args.derive} by "
                  f"closed-pick count)")
        else:
            sources = SOURCES_30[:args.n]
            print(f"# sources from the recorded 2026-12-24 list (first {len(sources)})")

        print(f"# sources with any picks in the table: {len(alive)}")
        print(f"# gate tuple as shipped : {monitor.CLOSED_STATUSES}")
        if len(sources) < 30:
            print(f"# NOTE: a smaller slice than the 30 the 40% figure is quoted on")

        as_shipped, without_exit = _measure(cursor, sources, alive)
    finally:
        conn.close()

    # The sensitivity runs, on the same fixed list so they are nested slices of
    # the same population rather than three unrelated samples.
    sens = {}
    for size in SENSITIVITY_SIZES:
        if size >= len(sources):
            continue
        sub = sources[:size]
        try:
            conn = monitor.connect()
            try:
                cur = conn.cursor()
                b, w = _measure(cur, sub, alive)
            finally:
                conn.close()
        except Exception as exc:  # pragma: no cover - environment
            print(f"sensitivity {size}: skipped ({exc})", file=sys.stderr)
            continue
        sens[size] = sum(1 for s in sub if b[s]["status"] != w[s]["status"])

    moved = [(s, without_exit[s]["status"], as_shipped[s]["status"],
              without_exit[s]["n"], as_shipped[s]["n"])
             for s in sources if without_exit[s]["status"] != as_shipped[s]["status"]]

    print(f"\nwithout TIME_EXIT : {dict(Counter(v['status'] for v in without_exit.values()))}")
    print(f"as shipped        : {dict(Counter(v['status'] for v in as_shipped.values()))}")
    print(f"\nVERDICT MOVES: {len(moved)} of {len(sources)}"
          f"  ({100.0 * len(moved) / max(1, len(sources)):.1f}%)")
    for s, a, b, na, nb in sorted(moved, key=lambda x: (-x[4], x[0])):
        print(f"   {s:<38} {a:<16} -> {b:<16} n {na} -> {nb}")
    hidden = sum(1 for v in as_shipped.values() if v["n"] == 0)
    print(f"\nsources with n=0 under the shipped gate: {hidden} of {len(sources)}")
    for size, count in sorted(sens.items()):
        print(f"sensitivity: {count} of {size} move "
              f"({100.0 * count / max(1, size):.0f}%)")

    if args.json:
        print(json.dumps({
            "n": len(sources),
            "moves": len(moved),
            "rate_pct": round(100.0 * len(moved) / max(1, len(sources)), 1),
            "shipped_counts": dict(Counter(v["status"] for v in as_shipped.values())),
            "without_time_exit_counts": dict(
                Counter(v["status"] for v in without_exit.values())),
            "moved": [{"source": s, "from": a, "to": b,
                        "n_without_time_exit": na, "n_shipped": nb}
                      for s, a, b, na, nb in moved],
            "sensitivity": {str(k): v for k, v in sorted(sens.items())},
        }, indent=2), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
