# Quarantine the mega_mutation ledger as unmeasurable

Date: 2026-12-19
Branch: `fix/quarantine-unmeasurable-mega-mutation` (from origin/main `f1ac2828`)
Scope: audit dashboard metric validity + exclusion attribution. No pick is
created, sized or traded by this change.

## What was broken

`genome/data/closed_picks.json` holds 1,420 resolved mega_mutation_* rows:

- **0/1420 carry an `entry_time`** - hold duration and exit-bar replay cannot
  be checked at all (`_pick_hold_duration_seconds` returns None, so the
  micro-hold gate never fires).
- A Binance kline replay found **0/887 TP rows verifiable**; the ledger's
  entry/exit bookkeeping cannot be reproduced from market data.
- 1,419 rows carried **~56% pnl/price mismatches** (earlier ledger audit).

126 of the 1,420 still passed `_is_valid_resolved_pick` and fed the
aggregates: WR 56.4%, PF 1.72, sum +150.5%. That is unverifiable performance
counted as real - and it is what made CRYPTO_ALT look money-ready in the
cost-to-edge analysis.

## What changed

1. `audit_trail/dashboard_generator.py`
   - `_QUARANTINED_LEDGER_PREFIXES = ("mega_mutation",)`, matched against
     `strategy`/`strategy_name` and `source_system`/`system`.
   - `_is_valid_resolved_pick` rejects quarantined rows (checked last, after
     every existing rejection).
   - Escape hatch: `FTE_INCLUDE_QUARANTINED_LEDGERS=1` restores the old
     behaviour for inspection only.
2. `alpha_engine/resolved_closed_view.py`
   - `default_exclusion_reason` names the cause `quarantined_ledger`.
3. `audit_trail/excluded_cohorts.py`
   - `_SUMMARY_REASONS` gains `quarantined_ledger`.

## How it was verified

- New `tests/test_dashboard_generator_quarantined_ledger.py` (12 tests):
  strategy-prefix and source-prefix rejection, case tolerance, opt-in,
  opt-in not rescuing other defects, reason classifier, summary bucket.
- Related suite: 74 passed.
- Real ledger: 126 rows counted before the fix, **0** after (126 with the
  opt-in env var).

## How to lift the quarantine

Regenerate the ledger with real entry timestamps and intrabar-resolvable
exits, re-run the Binance replay verification, and only then remove
`mega_mutation` from the prefix tuple (in both files). Re-including it while
the data is unverifiable just restores phantom performance.
