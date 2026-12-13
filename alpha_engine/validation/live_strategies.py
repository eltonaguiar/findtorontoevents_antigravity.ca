"""live_strategies.py — strategies that actually have live per-symbol outcomes.

The hierarchical Bayes job used to run a hard-coded list of four strategy ids
(ema_crossover, bollinger_bounce, crypto_momentum_trend, rsi_mean_reversion).
None of those names exists in at_pick_outcomes or trading_picks, so the model
could only ever report "Insufficient assets (0)" (issue #2216). This helper
prints the strategies that do have enough resolved per-symbol picks to be
fittable, so the workflow can iterate over data instead of a stale literal.

One strategy id per line on stdout, richest first. Exit code 1 when nothing
qualifies, so a workflow step can fail loudly instead of fitting nothing.
"""

import argparse
import sys

from alpha_engine.validation.hierarchical_sharpe import (
    PICK_OUTCOMES_DAYS,
    PICK_OUTCOMES_MIN_TRADES,
    get_db_connection,
)

# 'unknown' is the resolver's fallback bucket for picks attributed to no
# strategy; it has rows but carries no strategy semantics.
EXCLUDED = {"unknown"}


def discover(min_trades: int = PICK_OUTCOMES_MIN_TRADES, days: int = PICK_OUTCOMES_DAYS) -> list:
    cnx = get_db_connection()
    cursor = cnx.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT t.strategy, COUNT(*) AS symbols, SUM(t.n) AS total_n
            FROM (
                SELECT strategy, symbol, COUNT(*) AS n
                FROM at_pick_outcomes
                WHERE status IN ('WON', 'LOST')
                  AND symbol IS NOT NULL AND symbol <> ''
                  AND pnl_pct IS NOT NULL
                  AND resolved_at >= (NOW() - INTERVAL %s DAY)
                GROUP BY strategy, symbol
                HAVING COUNT(*) >= %s
            ) t
            GROUP BY t.strategy
            HAVING COUNT(*) >= 2
            ORDER BY total_n DESC
            """,
            (int(days), int(min_trades)),
        )
        rows = cursor.fetchall()
    finally:
        cursor.close()
        cnx.close()

    out = []
    for row in rows:
        name = (row["strategy"] or "").strip()
        if not name or name in EXCLUDED:
            continue
        out.append((name, int(row["symbols"]), int(row["total_n"])))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--min-trades", type=int, default=PICK_OUTCOMES_MIN_TRADES)
    parser.add_argument("--days", type=int, default=PICK_OUTCOMES_DAYS)
    parser.add_argument("--limit", type=int, default=6)
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Also print symbol count / total picks to stderr",
    )
    args = parser.parse_args()

    found = discover(args.min_trades, args.days)
    if not found:
        print(
            f"No strategy has >= 2 symbols with >= {args.min_trades} resolved picks"
            f" in the last {args.days} days",
            file=sys.stderr,
        )
        return 1

    if args.limit and args.limit > 0:
        found = found[: args.limit]

    for name, symbols, total in found:
        print(name)
        if args.verbose:
            print(f"  {symbols} symbols, {total} resolved picks", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
