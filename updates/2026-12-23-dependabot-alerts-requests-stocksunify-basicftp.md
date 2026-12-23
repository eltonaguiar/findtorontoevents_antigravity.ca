# 2026-12-23 — Action on open Dependabot alerts (11 open: 3 high, 7 medium, 1 low)

Posted first as a comment on issue #2469
(https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/2469#issuecomment-7973593695).
This note records what was changed and how it was verified.

## Open alerts at 2026-12-23 ~00:35Z

(`gh api repos/eltonaguiar/findtorontoevents_antigravity.ca/dependabot/alerts?state=open&per_page=100`)

| # | Severity | Package | Manifest | Was | Fixed in |
|---|---|---|---|---|---|
| 105 | medium | requests GHSA-gc5v-m9x4-r6x2 | `requirements.txt` | `requests==2.31.0` | 2.33.0 |
| 104 | medium | requests GHSA-9hjg-9r4m-mvj7 | `requirements.txt` | `requests==2.31.0` | 2.32.4 |
| 103 | medium | requests GHSA-9wx4-h78v-vm56 | `requirements.txt` | `requests==2.31.0` | 2.32.0 |
| 92 | high | extract-zip GHSA-7pqw-9j4j-h8q3 | `package-lock.json` | 2.0.1 (transitive via puppeteer, dev) | none |
| 91 | high | extract-zip GHSA-jmr9-qjv8-65gv | `package-lock.json` | 2.0.1 | none |
| 79 | high | mysql-connector-python GHSA-hgjp-83m4-h4fj | `alpha_engine/validation/bayes/requirements.txt` | `==9.1.0` | 9.1.0 |
| 100 | medium | basic-ftp GHSA-5pm8-86m8-9m6r | `package-lock.json` | 5.3.1 (dev, via get-uri) | 6.2.4 |
| 68 | medium | opentelemetry-api GHSA-mf5v-w3w3-f6cg | `KIMI_CLAW_RESEARCH_FEB162026/trading_system/requirements.txt` | `==1.21.0` | 1.45.2 |
| 67 | medium | opentelemetry-api GHSA-xcq7-p3pf-p88h | same file | `==1.21.0` | 1.45.1 |
| 14 | medium | scikit-learn GHSA-jw8x-6495-233v | same file | `==1.3.0` | 1.5.0 |
| 78 | low | esbuild GHSA-g7r4-m6w7-qqqr | `STOCKSUNIFY/package-lock.json` | 0.27.7 | 0.28.1 |

## Changes in this PR

1. **`requirements.txt`: `requests==2.31.0` -> `requests==2.33.0`** (clears #103, #104, #105).
   Verified: `pip download requests==2.33.0` succeeds; `pip install --dry-run --ignore-installed -r requirements.txt`
   resolves with `requests-2.33.0`.
2. **`STOCKSUNIFY/package.json` + lockfile: `tsx` `^4.7.1` -> `^4.23.16`**, which pulls
   `esbuild` 0.28.2 (clears #78). Regenerated with `npm install tsx@^4.23.16 --package-lock-only --ignore-scripts`
   in a scratch copy; verified `npm ci --ignore-scripts` installs esbuild 0.28.2 and `npm run generate:daily`
   runs the daily picks generator successfully. `STOCKSUNIFY/package.json` is LF, lockfile LF (unchanged).
3. **`KIMI_CLAW_RESEARCH_FEB162026/trading_system/requirements.txt`** aligned with its sibling
   `trading_system/requirements.txt` (which is what actually runs):
   `numpy>=2.0.2`, `pandas==3.1.2`, `scikit-learn==1.9.1`, `opentelemetry-api==1.46.1`.
   Clears #14, #67, #68. The two files are now byte-identical; no workflow installs the KIMI_CLAW copy
   (`grep -rl "KIMI_CLAW_RESEARCH_FEB162026/trading_system/requirements" .github/workflows` -> none).
4. **Root `package.json` + `package-lock.json`: `basic-ftp` `^5.2.1` -> `^6.2.4`** and lockfile
   `basic-ftp` 5.3.1 -> 6.2.6, `get-uri` dependency range updated to `^6.2.4` (clears #100).
   `basic-ftp` is only used by `get-uri` (via `pac-proxy-agent`, dev chain of
   `@puppeteer/browsers`/puppeteer); no repo code imports `basic-ftp` directly
   (`rg "basic-ftp" --glob '!package-lock.json'` -> only package.json + notes). Verified `npm ci --ignore-scripts`
   installs basic-ftp 6.2.6, `get-uri` loads, and `basic-ftp` Client still has the methods get-uri uses
   (`access`, `lastMod`, `list`, `downloadTo`, `close`).

## Not changed (and why)

- **#79 mysql-connector-python** (`alpha_engine/validation/bayes/requirements.txt`): the file already pins
  `mysql-connector-python==9.1.0`, which is the patched version. The alert (created 2026-12-05,
  version_requirement `= 8.4.0`) is stale: PR #2204 (`3c170eb516`, 2026-12-12) upgraded 8.4.0 -> 9.1.0
  for this GHSA. No code change needed; dismiss/refresh the alert.
- **#91/#92 extract-zip**: no patched release exists; transitive via puppeteer; accepted-risk rationale in
  `updates/2026-12-12-accepted-risk-npm-no-fix.md` (review date 2027-03-12).

## Verification commands run after the last edit

- `python -m pytest tests/test_combined_book_sleeves.py tests/test_full_suite_timing_workflow.py -q` -> 19 passed
  (the only tests that read `requirements.txt`).
- `pip install --dry-run --ignore-installed -r requirements.txt` -> resolves `requests-2.33.0`.
- `npm ci --ignore-scripts` in a scratch copy of the repo root -> 104 packages, `basic-ftp 6.2.6`.
- `npm ci --ignore-scripts` in a scratch copy of `STOCKSUNIFY` -> 6 packages, `esbuild 0.28.2`, `tsx 4.23.16`.
- `npm run generate:daily` in the scratch STOCKSUNIFY copy -> picks generated successfully.
- `diff KIMI_CLAW_RESEARCH_FEB162026/trading_system/requirements.txt trading_system/requirements.txt` -> identical.
