# H-02 paired-excess wiring — 2026-12-03

## What was broken

The 5-day stock book was the only surviving candidate after the 2026-12-02
hourly lab, but its headline (+1.315% net, n=157, t=+3.18, PF 2.12) was equity
beta. The honest test, paired excess vs the equal-weight universe on identical
entry/exit dates, was only +0.372% (n=76, t=+0.87, p=0.39; 42/76 sign wins,
p=0.42). The hypothesis existed only in a local preregistration artifact and a
COMS note. It was not in `reports/hypothesis_registry.json`, no pod claimed it,
and `audit_dashboard/data/audit2_forward.json` did not list it.

## What changed

- Registered `H-2026-12-02-HOURLY-02` in `reports/hypothesis_registry.json`
  with paired excess as the primary metric and the frozen 20-name universe.
- Added `POD-DEEPSEEK-H02-PAIRED-EXCESS` to
  `reports/audit3_confirmatory.json`, status `unemitted_approved`, so the forward
  clock is visible without claiming promotability and without a new phantom.
  The pod carries the explicit wiring plan: a 16:05 ET emitter writes one
  cohort/day to `trading_picks`.
- Added `reports/2026-12-02_hourly_lab_preregistration.json` as the filed
  artifact the registry points at.
- Regenerated `audit_dashboard/data/audit2_pods.json` (13 pods) and
  `audit_dashboard/data/audit2_forward.json` (470 rows). H-02 now appears in
  `hypotheses_without_rows`; the pod appears in `pods_without_rows`. Neither is
  gate-ready, and the sidecar does not manufacture a row.
- Added regression tests:
  - `tests/test_h02_paired_excess_registration.py`
  - `tests/test_gha_push_and_monitor_contract.py`

## What was deliberately not done

- No emitter, no forward rows, no capital. The pod cannot promote until there
  are 50 forward positions with paired-excess data.
- No relaunch of the hourly cadence; H-2026-12-02-HOURLY-01 remains killed.
- No edits to the generated `updates/index.html` or FTP deploy.

## Verification

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest \
  tests/test_h02_paired_excess_registration.py \
  tests/test_gha_push_and_monitor_contract.py -q
# 15 passed
```

The `pod emission audit` on commit `32a450b25ee4` is **SUCCESS**: the pod
is explicitly `unemitted_approved`, so the audit no longer treats H-02 as a new
phantom while the forward clock stays visible.

Two CI-stability fixes rode with this PR because they were red on the same run:

1. `tests/test_gha_pull_ledger.py::test_recent_surfaces_a_peer_sweep_under_a_different_key`
   called `recent(recs, agent="peer-agent")` without `now`, so it resolved freshness
   against the wall clock. The fixture record is dated `2026-12-02T06:00Z`; by
   `2026-12-03T15:20Z` it is past the `run_logs` TTL and the test flips from
   `fresh` to `stale` without any code change. Passing `now=NOW` makes the test
   deterministic and matches the other `recent` tests.
2. The artifact-inventory pin in `tests/test_reports_json_parseable.py` moved
383 -> **386** because three top-level `reports/*.json` artifacts landed since
the pin commit `d2a56531aadb` (ours plus two peer artifacts) and all 386 parse.
Without the re-measure the 3.11 leg was red on a count assertion, not on a bad
file. Evidence: `git ls-files ':(glob)reports/*.json' | wc -l` = 386.

The GHA test extracts the auth regex from
`.github/scripts/safe_commit_push.sh` and proves a hex SHA containing `403` is
not an auth failure, while `remote: Permission to`, `Permission denied`, and
the "could not read Username ... terminal prompts disabled" cases are. It also
loads `.github/workflows/signal-quality-monitor.yml` and asserts the
`Analyze signal quality trends` step still has `id: monitor-quality`, which the
alert step references.

## Next step

Have the 16:00 ET emitter write real forward observations keyed to H-02 and
attach a paired benchmark leg for every row. Until then the correct audit2 state
is "awaiting rows", not a verdict.
