# #2330 — taste-profile-scan no longer does a FULL-SITE FTP deploy

**Date:** 2026-12-15
**Issue:** #2330 — the `taste-profile-scan` workflow passed an unsupported
`--files` flag to `tools/deploy_to_ftp.py`; every weekly scan therefore ran a
full-site FTP deployment, and `taste_profile.json` was never committed.

## What was broken

There were three separate defects on the same path:

1. **`--files` was never dispatched.** `tools/deploy_to_ftp.py`'s `__main__`
   block only knew `--audit-only`, `--favcreators-only`, `--main-index-only`,
   `--live-monitor-only`, `--updates-only`. Anything else — including
   `--files` — fell through the `else` branch into `main()`, which uploads the
   whole site. Measured: **2435 STOR calls per scan**.
2. **Any typo had the same effect.** The fall-through was unconditional, so an
   unrecognised flag silently became the most expensive possible deploy.
3. **No commit step.** The workflow generated `taste_profile.json` and copied
   it to `favcreators/public/taste-profile/`, then uploaded an artifact and
   stopped. Neither file ever reached the repo.

A fourth defect was found while fixing it: the deploy step was gated on
`if: env.FTP_SERVER != ''`, but a step's own `env:` is not in scope for that
step's `if:`. The condition could never see the value it was testing.

## What changed

### `tools/deploy_to_ftp.py`

- `deploy_files_only(files)` — new targeted mode. Resolves each path against
  the workspace, refuses anything outside it, skips missing files, refuses to
  continue if none resolve, and uploads each file to
  `<FTP_REMOTE_PATH>/<repo-relative path>`.
- `__main__` — `--files` is dispatched to it (taking every following non-flag
  argument as a path, so multi-line YAML continuation works).
- `KNOWN_FLAGS` guard — an unrecognised `--flag` now prints the known options
  and exits 2 instead of promoting to the full-site deploy.

### `.github/workflows/taste-profile-scan.yml`

The workflow itself was already corrected on `main` in `2ade5c1c49f97`, so no
further change was needed and none is made here:

- Deploy step passes `--files` with `taste_profile.json` and
  `favcreators/public/taste-profile/taste_profile.json`. (`index.html` is not
  in this directory — it holds only `.gitkeep` — so it is deliberately not
  listed.)
- Commit step uses the repo-standard `.github/scripts/safe_commit_push.sh`
  with `[skip ci]`, gated on `github.ref == 'refs/heads/main'`.
- Job-level `FTP_*` env plus `permissions: contents: write`.

This doc is the one gap that commit left: the fix landed without a written
record, which the workspace rules require.

### `tests/test_2330_files_only_deploy.py` (new)

7 stdlib-only tests, no network: targeted-only upload set, no site assets on a
targeted deploy, missing-file non-zero exit, outside-workspace refusal, missing
credentials, and two source assertions pinning the `--files` dispatch and the
unknown-flag guard.

## Verification

| Check | Command | Result |
|---|---|---|
| Unit tests | `python3 -m pytest tests/test_2330_files_only_deploy.py -q` | **7 passed** |
| Syntax | `python3 -m py_compile tools/deploy_to_ftp.py` | **OK** |
| Workflow YAML | `python3 -c "import yaml; yaml.safe_load(open(...))"` | **OK** |
| RED (pre-fix, `2ade5c1c49f97~1`) | `--files` → full-site fall-through | **2435 files uploaded** |
| GREEN (post-fix) | `--files` with the 2 workflow JSON paths | **2 files uploaded** |
| GREEN (targeted only) | no `events.json` / `.htaccess` / `last_update.json` | **none uploaded** |
| Regression guard | no flag at all still deploys the full site | **2435 files (unchanged)** |

The RED/GREEN pair is the load-bearing evidence: the same `--files` invocation
moves from 2435 uploads to 2, and the no-flag path is unaffected.
