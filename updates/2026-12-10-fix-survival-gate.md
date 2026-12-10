# Fix survival gate: a merged fix that disappears must fail CI

## Why

`AGENTS.md` records a "silent file revert" hazard: a `git add -A`, a `-X theirs` rebase merge, or a hand-edit can drop a
line another agent changed hours earlier. The workflow that carried the fix stays green, because nothing it asserts is
missing - so the loss is invisible until someone re-reads the file.

This session merged seven fixes, each with a validating run. Verifying them by hand at 02:40Z produced the obvious
question: what forces anyone to notice if one of them is reverted tomorrow?

## What this adds

- `fixes/survival_manifest.json` - one entry per merged fix: the file, a string that must still be present, optionally a
  defect string that must be **absent** (so a revert that restores the bug is caught, not just a deleted file), why it
  existed, and the validating run id.
- `tools/check_fix_survivals.py` - textual check over those entries. Exit 0 all present, 1 any missing/regressed, 2 cannot
  evaluate.
- `.github/workflows/fix-survival.yml` - runs the self-test then the check on pushes that touch workflows, the guard, the
  manifest, `copy_trader_intel/` or `claude_gainer_ml/`.

It deliberately does **not** re-review the fix. It asserts only that the change someone proved is still in the tree; the
verdict that it works stays with the run id.

## The seven entries

| fix | file | validating run |
|---|---|---|
| polymarket pushes fail loudly (#1854) | `polymarket-signals.yml` | none - read from the 23:44:10Z failure that recovered at 23:44:22Z |
| genome FTP single retry (#1856) | `genome-daily-pipeline.yml` | `48425268119` |
| scanner explains an empty book (#1857) | `claude_gainer_ml/live_scanner.py` | `48446162076` |
| tracker unmasked (#1859) | `claude-gainer-tracker.yml` | `48451036604` |
| multi-asset pushes fail loudly (#1861) | `multi-asset-scanner.yml` | `48454058935` |
| variation portfolio null confidence (#1862) | `variation_portfolio_builder.py` | `48454058935` |
| zero-job run guard (#1858) | `zero-job-run-guard.yml` | `48448867766` |

The polymarket entry carries `validated_run: null` with the reason recorded rather than a plausible-looking id: that fix
was written from a defect observed in a run whose retry succeeded, so no single run proves the fail-loudly path.

## Verification

- `--self-test` builds four fixtures - intact, reverted (content gone), regressed (defect string returned) and deleted
  (file absent) - and requires `ok`, `lost`, `regressed`, `missing-file` respectively.
- Live run against `main` before merge: **all 7 fixes present**.
- The workflow's own dispatch on `main` is the validation that the CI path executes.

## Maintenance

Adding a fix means adding a manifest entry in the same PR and naming the validating run. Removing one requires deleting
the entry, which is a visible edit - the point is that a fix cannot vanish silently.
