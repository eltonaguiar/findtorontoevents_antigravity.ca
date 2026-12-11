# Issue #2116 secret census (2026-12-11)

**What:** added `scripts/check_missing_secrets.py` (stdlib-only, read-only). It scans `.github/workflows/*.yml` on a git ref (default `origin/main`), skips `GITHUB_TOKEN` and comment lines, and compares to `gh secret list` names.

**Fresh numbers (origin/main 1c856938777):** 423 workflows, 99 secrets in store, 131 distinct referenced, **77 absent**, 117 reference sites. Full table posted on the issue.

**Verification:** ran the script against origin/main; no secrets or workflows changed.

