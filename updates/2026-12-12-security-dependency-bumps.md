# Dependency security bumps — 2026-12-12

## What was open

164 open Dependabot alerts: 2 critical, 51 high, 72 medium, 39 low. pip 150, npm 14.
Two copies of the same requirements file carried 145 of them:

- `trading_system/requirements.txt` — 71 alerts
- `KIMI_CLAW_RESEARCH_FEB162026/trading_system/requirements.txt` — 74 alerts

## What changed

| package | was | now | alerts cleared |
|---|---|---|---|
| aiohttp | 3.9.0 | 3.14.5 | 110 |
| cryptography | 41.0.0 | 51.0.1 | 22 |
| pytest | 7.4.0 | 9.2.0 | 2 |
| pytest-asyncio | 0.21.0 | 1.5.0 | (needed for pytest 9: requires pytest>=8.4) |
| black | 23.11.0 | 26.12.0 | 4 |
| python-dotenv | 1.0.0 | 1.2.4 | 3 |

`requirements.txt` at the repo root got the python-dotenv bump only.

No GitHub Actions workflow installs either `trading_system/requirements.txt`, checked
with `grep -rl "trading_system/requirements" .github/workflows`. So this change cannot
redden CI on its own.

## What is not fixed

- `python-jose==3.3.0` has no fixed release. It needs a code migration to PyJWT or authlib.
- `extract-zip` (npm, transitive) has no fix. It needs a `package.json` override or a
  dependency swap.
- 14 npm alerts in `package-lock.json` are untouched.

## How to verify

1. `python -m pip install -r trading_system/requirements.txt` in a clean venv.
2. Import check: `python -c "import aiohttp, cryptography, dotenv, black"`.
3. Confirm Dependabot closes the aiohttp and cryptography alerts after merge.
