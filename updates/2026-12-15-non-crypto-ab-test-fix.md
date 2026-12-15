# 2026-12-15 — Fix non-crypto A/B portfolio tracker NAV frozen at $10,000 (#2309)

## What was broken

1. **NAV could never move.** `alpha_engine/non_crypto_ab_tester.py`
   `compute_portfolio_value()` derived `shares = (start_capital * weight) / price`
   from the *current* price and then valued `shares * price`, which always
   equals the initial allocation. Every one of the 267 snapshots in
   `alpha_engine/data/non_crypto_ab_history.json` has `nav == 10000.0`;
   total return, Sharpe, Sortino, drawdown and win rate were all 0.0.
   History stored no share counts, so no snapshot carried a position forward.
2. **Off-hours runs rewrote the report.** Three of the four crons ran outside
   NYSE hours (the `1 13` cron was 08:01 EST, not 09:30 ET). On a
   `market_closed` run, `main()` still called `generate_report()`, which
   updated `generated_at` and produced a one-line commit every run.
3. **No failure signal.** A flat NAV series stayed green forever.

## What changed

- `alpha_engine/non_crypto_ab_tester.py`
  - `compute_portfolio_value()` accepts carried `shares` + `fallback_prices`.
    With carried shares, NAV = sum(shares * current price), so it moves with
    the market. Missing quotes fall back to the last known price (still listed
    in `missing_symbols`) instead of zeroing that holding. On the first run
    (`shares=None`) it seeds initial share counts from `start_capital * weight`.
    Returns raw `positions` (symbol -> shares).
  - `run_ab_comparison()` persists `positions_a` / `positions_b` and
    `last_prices` in the history, sets `tracking_started_at` when positions are
    first seeded, and reuses carried shares on every later snapshot. Metrics
    and report now use only snapshots at/after `tracking_started_at`, so the
    267 legacy flat points do not dilute returns with fake zero periods.
  - `main()` only calls `generate_report()` when a snapshot was actually
    appended (`status == "ok"`). Off-hours runs print a notice and rewrite
    nothing.
  - Added `check_nav_variation()`: after a successful snapshot, if more than 5
    tracked snapshots all share one NAV value, `main()` prints an error and
    exits 1.
  - Sharpe/Sortino annualisation adjusted from 4 to 2 snapshots per day.
- `.github/workflows/non-crypto-ab-test.yml`
  - Replaced crons with two market-hours crons: `14 15 * * 1-5`
    (10:14 ET EST / 11:14 ET EDT) and `14 19 * * 1-5`
    (14:14 ET EST / 15:14 ET EDT). Removed the two off-hours crons and the
    wrong `1 13` (pre-open) cron, and corrected the comments.
- `tests/test_non_crypto_ab_tester.py` — new focused tests.

## Verification

- `python -m py_compile alpha_engine/non_crypto_ab_tester.py`
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_non_crypto_ab_tester.py -q -p no:cacheprovider`
- YAML parse of `.github/workflows/non-crypto-ab-test.yml`

Note: existing production history/report data files were not modified. On the
next in-hours scheduled run, positions will be seeded from that day's prices;
legacy flat snapshots remain in the file but are excluded from metrics.
