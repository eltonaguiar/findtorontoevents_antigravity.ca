# Rotation inventory — 2026-12-05 (post-purge)

`dbpasses.txt` is gone from `AIModelBenchmarks`: the commit that served it
(`8ef5037a…`) now 404s, `main` is the only branch, and the tree holds 16 files
with no credential filenames. The three private repos that carried a duplicate
`.env` (`stock_quickpicks`, `stock_quickpicks_april152025`, `brandnewstocks`)
had the file deleted from version control the same day.

**Deleting a file does not invalidate a key.** Everything below was live at
the time of the check and must be reissued at the provider.

## Alive — rotate these (12)

| Provider | Mask | Evidence |
|---|---|---|
| Alpha Vantage | `SKYZQA…BKDL` | quote returned 200 |
| Finnhub | `cvstlk…0j80` | quote returned 200 |
| Polygon | `2xiTaF…MUWC` | aggs returned 200 |
| Marketstack | `f4a2dd…2cfc` | eod returned 200 |
| Tiingo | `2247aa…694d` | daily returned 200 |
| FRED | `d113a9…14c6` | series returned 200 |
| OpenAI | `sk-pro…yOcA` | `/v1/models` 200 |
| Gemini | `AIzaSy…UmAo` | models list 200 |
| Mistral | `ENUpYS…7dkq` | models list 200 |
| Groq | `gsk_zF…nfXu` | models list 200 |
| FreeCrypto | `qb8ddi…lz4w` | getData 200 |
| CurrencyLayer | `d7ea1a…b341` | live rates 200 |

## Already dead — nothing to rotate

| Provider | Mask | Evidence |
|---|---|---|
| Quandl / Nasdaq | `GCRzsL…M6u3` | 403 |
| OpenRouter (hermesbackup) | `sk-or-…11e7` | 401 |
| Cerebras (hermesbackup) | `csk-wd…6k23` | 401 |

## Untested

| Provider | Why |
|---|---|
| Clarifai `6ca097…1214` | DNS for api.clarifai.com blocked from this host |
| DeepAI `48247f…aab6` | verification needs a billable call |
| xAI `xai-xL…pyay` | 400 on `/v1/models`; inconclusive, retest in the console |
| Xiaomi, TokenHub, Ollama, OpenCode Zen, KiloCode (hermesbackup) | no known read-only probe |

## Non-API credentials from the same file

These were in `dbpasses.txt` too and are the ones people forget:

- **MySQL** — the `stocks` DB password and the audit-DB password. They are
  reused across `findtorontoevents.ca/live-monitor/api/db_config.php` and the
  Actions secrets (`MYSQL_PASSWORD`, `DB_PASS_STOCKS`, `AUDIT_DB_PASS`).
  Rotate in the hosting panel first, then update both places, or the site
  goes down.
- **FTP** — 50webs and GoDaddy host/user/password. Still fetchable by SHA in
  public history (`bbad5ab`, `747edb2`), so treat as disclosed.
- **GitHub PAT** — `GH_PAT`, referenced by 332 workflow steps. Rotate and
  update the secret in one pass; every workflow that pushes will fail until
  you do.

## Where the new values go

1. Hosting panel → `live-monitor/api/.env` on the server.
2. GitHub → Settings → Secrets and variables → Actions.
3. Build environment for `stock-api-keys.ts` (its literals are now `''`, so a
   missing variable silently falls back to Yahoo).

Step-by-step per provider: `2026-12-05-key-rotation-runbook.md`.
