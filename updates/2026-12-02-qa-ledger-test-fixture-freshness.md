# 2026-12-02 — QA ledger test fixture needs a real generated_at

#1347 added a snapshot-freshness gate to `tools/qa_ledger.py`: a picks snapshot
with no parsable `generated_at` is a critical `STALE_SNAPSHOT`. The unit fixtures in
`tests/test_qa_ledger_rules.py` wrote only `{"picks": [...]}`, so five tests started
failing with `1 == 0` (the gate added a critical flag to every fixture):

- test_clean_row_passes
- test_out_of_bounds_is_counted_so_the_summary_reconciles
- test_quarantined_row_is_not_unpriced_and_passes
- test_blank_tp_sl_is_a_flag_but_not_critical
- test_forex_priced_by_the_validation_feed_is_counted_not_flagged

A real `picks_now_live_pnl.json` always has `generated_at`; the fixture was modelling
an incomplete snapshot. The fix adds `generated_at` (now, UTC) to the fixture. The
gate stays strict in production. Verified locally against current main:
9 passed.
