# cross-aggregator: unmask two writer steps

**Date:** 2026-12-10
**Workflow:** `.github/workflows/cross-aggregator.yml` (Cross-System Signal Aggregator)
**Latest green main run at time of fix:** [48548549132](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48548549132) (success, 2026-12-10T12:43:26Z, sha b58b8c94)

## What was masked

Two steps carried `continue-on-error: true` while being **writers**:

| Step | Writes | Mask |
|---|---|---|
| `Smart Money equity scan` | `smart_money/data/active_picks.json` (committed by the later commit step) | `continue-on-error: true` plus a bare `\|\| echo "... (non-fatal)"` |
| `Push signal aggregator picks to audit trail` | `data/audit_trail.db` (+ MySQL dual-write) | `continue-on-error: true` with no failure tail at all |

A failed writer therefore produced a fully green run with no annotation: the
picks file or audit-trail rows simply did not advance. This is a structural
risk, not an observed failure - run 48548549132 is green with 0 error markers.

## What changed

Minimal fix, per the repo pattern: the `continue-on-error` mask is replaced by
an explicit `::warning` annotation in the step's shell tail, plus a comment
explaining why each step stays non-fatal. Nothing else was touched.

- `Smart Money equity scan`: `python smart_money/scanner.py || echo "::warning title=Smart Money scan failed::..."`
- `Push signal aggregator picks to audit trail`: `python signal_aggregator/audit_push.py || echo "::warning title=audit push failed::..."`

Both steps stay non-fatal by design: the scanner rewrites `active_picks.json`
from scratch on the next run, and `audit_push.py` re-reads the committed pick
files (`signal_aggregator/data/master_picks_tracker.json` /
`consensus_output.json`), so a missed push is retried later; making either step
fatal would block the outcome tracker and the commit step that persists the
other systems' data. No gate was weakened: the pre-existing hard gates in the
file (e.g. the forward-test tracker's `::error` + `exit 1`) are untouched.

## Verification

- `python -c "import yaml; yaml.safe_load(...)"` -> parses; 0 steps left with `continue-on-error`.
- `actionlint .github/workflows/cross-aggregator.yml` -> clean.
- Diff limited to the two steps above; no other step changed.
