# Workflow action-pin floor v6 — guard test + 9 drifted pins

**Date:** 2026-12-07
**Branch:** `ci/action-pin-v6-guard-2026-12-07`

## What was wrong

The fleet standard is `actions/checkout@v6`, `actions/setup-python@v6` and
`actions/upload-artifact@v6` (Node 24 runner runtime). A 2026-12-07 sweep that
bumped 14 pins to v6 left drift behind: actions pinned on an older major keep
running on the deprecated Node 20 runtime and emit a warning on **every job**,
but only in the workflows that happen to execute — so a stale pin in a
quarterly job stays invisible for months.

Measured on `origin/main` before this change:

| Action | v5 pins | Files |
|---|---|---|
| `actions/checkout` | 3 | `peer-claim-verification.yml` (×2), `verification-tests.yml` |
| `actions/setup-node` | 6 | `audit-drift-telemetry.yml`, `hc-parity.yml`, `sports-smoke-and-e2e.yml`, `stocks-daily-stocksunify.yml`, `stocks-daily.yml`, `stocksunify2-ledger-port.yml` |

`actions/setup-node` had drifted the other way — 2 uses were already on v6, so
the repo was internally inconsistent on the same action.

## What changed

**`tests/test_action_pin_baseline.py`** (new, 7 tests) — the ratchet.

- `MIN_MAJOR` maps an action slug to its lowest acceptable major:
  `checkout`, `setup-python`, `upload-artifact`, `download-artifact`,
  `setup-node` → **6**.
- `parse_pins()` reads `uses: owner/action@vN` in both the mapping form
  (`uses:` at any indent) and the list form (`- uses:`), tolerating quotes,
  tabs and `v4.2.2` / `v6-beta` suffixes.
- `violations()` reports pins below the floor. Anything not in `MIN_MAJOR` is
  left alone.
- `test_no_workflow_pins_a_tracked_action_below_its_floor` walks every
  `.github/workflows/*.yml|yaml` and names `file:line` for each offender.
- `test_workflow_dir_is_actually_scanned` asserts the glob found >100 files, so
  a path change cannot silently turn the ratchet into a no-op.

Deliberately **not** enforced, with reasons in the module docstring:

- `actions/cache@v5` and `actions/deploy-pages@v4` are current on their own
  version lines; a blanket "must be v6" rule would be wrong.
- SHA-pinned third-party actions are incomparable to a major number.
- `docker://` images, local `./` actions and branch refs are skipped.

**9 pin bumps** (`v5` → `v6`) across the 8 files listed above.

## How it was verified

```
python3 -m pytest tests/test_action_pin_baseline.py -q
# 7 passed

python3 -m pytest tests/test_gen_gh_actions_doc_cron.py -q
# 6 passed   (neighbouring generator test, unaffected)

grep -rnE "uses:\s*actions/(checkout|setup-node|setup-python|upload-artifact|download-artifact)@v[0-5](\D|$)" .github/workflows/
# no matches

actionlint <the 8 edited workflows>
# only pre-existing SC2034 warning in sports-smoke-and-e2e.yml:164
```

The guard was confirmed to **fail for the right reason before the fix**: it
named exactly the 9 offending `file:line` pairs above, and passed after the
bumps. The `actionlint` SC2034 warning (`BASE appears unused`) also reproduces
on `origin/main`'s unmodified copy of `sports-smoke-and-e2e.yml`, so it is
pre-existing and unrelated to this change; it was left alone to keep the diff
scoped to pins.

## Not covered

- `actions/github-script@v8` and `actions/cache@v5` are newer majors on their
  own lines and are not comparable to a v6 floor.
- Third-party actions stay SHA-pinned; there is nothing to ratchet.
