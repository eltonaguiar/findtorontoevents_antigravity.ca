# 2026-12-15 — Restore workflow protections lost in merge wave (#2339/#2336/#2318/#2324)

## Broken
Fast merges #2386, #2382, #2381 and #2379 replaced older workflow code:

- `sec-edgar-fetch.yml` (#2386): `cancel-in-progress: true` came back; the
  conviction-picks step was changed back to `d.get('picks')` (endpoint returns
  `conviction_picks`), wrapped in `continue-on-error: true`, and actionlint
  failed on the new unannotated swallow. Refs #2318.
- `spike-scanner.yml` (#2382): `cancel-in-progress: true` came back. Refs #2324.
- `value_screener_weekly.yml` + `alpha_engine/value_screener_runner.py` (#2381):
  duplicate PR replaced the tested #2336 fix; it removed the freshness guard,
  the checkout token, the report upload path, and `safe_commit_push.sh`.
- `weekly_score_quartile_spread.yml` (#2379): kept `--floor-threshold` but
  replaced #2339's safer `GH_PAT` checkout + `safe_commit_push.sh` with a raw
  `git push origin main`, and the commit step could not run when the floor
  check failed.

## Changed
- Restored `cancel-in-progress: false` in spike-scanner and sec-edgar.
- Restored the pre-merge conviction-picks parsing/failure handling in
  sec-edgar and kept #2318's Form 4 0-ticker failure and 13F annotation.
- Restored the tested #2336 value screener workflow + runner (canonical picks
  file, schema `value_screener.picks.v1`, freshness guard, safe push helper).
- Restored #2339's safe checkout/commit workflow and kept the
  `--floor-threshold 0.10` guard; commit step now runs with `if: always()`.
- Kept #2380 momentum scanner fail-red fix (independent COMS check: NOT duplicate).

## Verified
- YAML parse: ok for all four workflow files.
- `python tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify`: no hard errors.
- `tests/test_value_screener_runner.py`: 15 passed.
- `git diff --check`: clean.
