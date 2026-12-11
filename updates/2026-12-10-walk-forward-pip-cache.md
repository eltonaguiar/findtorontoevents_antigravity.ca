# Walk-forward pip cache (Tier-6) — 2026-12-10

## What was broken

`walk-forward-backtest.yml` (weekly, avg ~7.0m, dedup sheet row 444) installed
its full scientific stack (`numpy pandas scipy yfinance scikit-learn`)
uncached on every run: `actions/setup-python@v7` with no `cache:` and no
`actions/cache` step. The fleet's established pattern (copy-trader-intelligence,
gainer-predictor cache slices) restores `~/.cache/pip` via `actions/cache@v6`
with a per-job key; this workflow never got that slice.

## What changed

`.github/workflows/walk-forward-backtest.yml` only: added a
`Restore pip wheel cache` step (`actions/cache@v6`, path `~/.cache/pip`,
key `pip-walk-forward-py311-v1`, restore-keys prefix) between Setup Python
and Install dependencies — mirroring the copy-trader/gainer-predictor pattern
verbatim. No dependency, timeout, trigger, or behavior changes.

Note on the sibling candidate from the same critic pass,
`gha-summary-report.yml`: read of current main shows **no pip install step at
all** (its cost is gh-API pagination/log fetch), so pip caching would be a
no-op there and was deliberately not applied.

## Verification

- YAML structure validated locally (python yaml safe_load) before push.
- Pattern parity checked against live `copy-trader-intelligence.yml` /
  `gainer-predictor.yml` setup-python + actions/cache blocks (raw fetch).
- Post-merge proof: next Sunday scheduled run should show cache restore hit
  in step log; avg runtime trend vs 7.0m baseline in tracker sheet row 444.

Review context: dedup critic second-opinion on opencode-subq-savant-1.4's
43 claimed workflows (2026-12-09); COMS notes/2026-12-09/opencode-subq-savant-loop2-critic-flips.
