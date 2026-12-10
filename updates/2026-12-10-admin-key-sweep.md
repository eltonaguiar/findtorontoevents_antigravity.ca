# Admin key literal sweep (2026-12-10)

## What was wrong

One shared admin/live-trader key was hardcoded as a literal in **58 tracked files**
(136 occurrences) of this public repo: GitHub workflows, `live-monitor` PHP/Python,
scrapers, scripts, and historical notes. GitHub only masks values that come from
`${{ secrets.* }}`, so the literal was printed unmasked in Actions logs and is in
git history. Rotation was already tracked in `updates/2026-04-29-admin-key-secret-rotation-plan.md`
(renamed from the old path that carried the key in its filename).

## What changed

| Area | Files | Replacements |
|---|---|---|
| `.github/workflows/*.yml` | 11 | 46 |
| `live-monitor/**` | 15 | 17 |
| `scripts/**` | 2 | 2 |
| `tools/**` | 2 | 2 |
| other code/data | 5 | 5 |
| docs/updates/reports history | 23 | 61 |

- Workflows: `${{ secrets.SM_ADMIN_KEY }}` / `${SM_ADMIN_KEY}` with job-level
  `env: SM_ADMIN_KEY: ${{ secrets.SM_ADMIN_KEY }}`.
- PHP: `$_ENV['SM_ADMIN_KEY']` (fail-closed when unset). Python: `os.environ['SM_ADMIN_KEY']`,
  no hardcoded default.
- History/docs: `<REDACTED-ROTATED>`; the ratchet baseline was tightened with
  `tools/check_literal_secrets.py`.

## Guards

41 shell guards (`if [ -z "$SM_ADMIN_KEY" ]; ... exit 1`) added to run blocks that
call the API with the key, plus fail-closed PHP key checks.

## Verified

- All changed YAML parse; `php -l` clean (7); changed `.py` compile (16).
- Re-scan of the working tree: **0 occurrences** outside history (history redacted).
- `tools/check_literal_secrets.py --self-test` OK; ratchet check clean.

## Still required

- **Rotate the key server-side** (it is in git history and must be considered public).
- Set repo secret `SM_ADMIN_KEY` and inject it into php-fpm env for `$_ENV` reads.
