# 2026-12-11 — DB_HOST/USER/NAME_STOCKS are not secrets; move them to repo variables (#2116)

## The measurement that changes the issue

`actions/secrets` for this repo returns **99 secrets**, and none of them is
`DB_HOST_STOCKS`, `DB_USER_STOCKS` or `DB_NAME_STOCKS`. The DB_ entries that exist are
`DB_PASS_STOCKS`, `DB_PASS_{BACKTESTS,BACKUPS}`, `DB_PASSWORDS_JSON`,
`DB_CREDENTIALS_JSON`, `DB_PASS`, `DB_PASSWORD`, `DB_STOCKS_PASSWORD`,
`DB_BACKTESTS_PASSWORD`, `DB_SCRIPT_TOKEN`.

So the 64 references to those three names were resolving to **empty strings**, not to a
secret. This is not "the secret store is at the cap and these are competing for slots" —
two of the three names never existed. The measured split:

| name | refs | files | with `||` fallback | without |
|---|---|---|---|---|
| `DB_HOST_STOCKS` | 19 | 13 | 17 | 2 |
| `DB_USER_STOCKS` | 17 | 11 | 15 | 2 |
| `DB_NAME_STOCKS` | 28 | 15 | 26 | 2 |

The six no-fallback sites are all in `strategy-hub-db-publish.yml`, which is green
because `DB_PASSWORDS_JSON` carries the full connection map for its actual connection.

## What changed

- created repo **variables** `DB_HOST_STOCKS=mysql.50webs.com`,
  `DB_USER_STOCKS=ejaguiar1_stocks`, `DB_NAME_STOCKS=ejaguiar1_stocks` (the same
  literals `tools/db_env.py` uses as `_DEFAULT_HOST` / `_DEFAULT_STOCKS_USER` /
  `_DEFAULT_STOCKS_NAME`)
- replaced all 64 `secrets.DB_*_STOCKS` references with `vars.DB_*_STOCKS` across 17
  workflow files

These values are not secret — they appear as literals in 58 fallbacks and in
`tools/db_env.py` — so a plaintext variable is the correct place for them. Variables do
not count against the 100-secret cap.

## Why this is safe

- Where a `||` fallback existed, the resolved value is byte-identical (variable holds
  the same literal the fallback supplied).
- The six no-fallback sites go from `""` to the real value, which is strictly better.
- `DB_PASS_STOCKS` (124 refs) is untouched: it is a real secret and must stay one.

## Verification

- `git grep` for `secrets.DB_{HOST,USER,NAME}_STOCKS` under `.github/workflows/` → **0**
- `vars.DB_*_STOCKS` → 64, in 17 files
- `git diff --stat` → 64 insertions / 64 deletions, no other content
- PyYAML parse of every changed file → clean; actionlint on the edited files → clean

## What this does NOT do

It does not free three secret slots, because those three names were never occupying
any. The remaining cap pressure is real secrets like `DB_PASS_STOCKS`, and deleting one
is an owner decision that this change deliberately does not make.
