# Key rotation runbook — 2026-12-05

Everything here is the part of the credential incident that **cannot be done
from this host**: the values were removed from every public HEAD today, but a
key that has been public is compromised until the provider reissues it.
Removing it from code only stops future leakage.

Inventory masks follow the house rule: first six … last four.

## Order matters

1. Google keys first — 50 open secret-scanning alerts hang off them, and
   GitHub only closes an alert when the secret is revoked.
2. Finnhub second — its key is still hardcoded in the public PHP entry points
   until PR #1451 lands.
3. The remaining nine are hygiene: none has a live public copy after today.

## 1. Google — seven `AIzaSy…` keys

Console: <https://console.cloud.google.com/apis/credentials>

Per key, in this table order:

| Mask | Where it was served | Alerts seen |
|---|---|---|
| `AIzaSy…HvZY` | `STOCKSUNIFY*/scripts/lib/stock-api-keys.ts`, docs | 36 |
| `AIzaSy…3ETU` | `STOCKSUNIFY*/scripts/lib/stock-api-keys.ts` | 9 |
| `AIzaSy…bvgs` | `MOVIESHOWS2/scroll-fix.js` | 5 |
| `AIzaSy…4laI` | `MOVIESHOWS3/api/freestyle-search.php` | 3 |
| `AIzaSy…qcW8` | `MOVIESHOWS2/api/freestyle-search.php` | 2 |
| `AIzaSy…xVzQ` | research docs | 2 |
| `AIzaSy…XaYk` | `.env.example` (commented-out real key) | 1 |
| `AIzaSy…O6ck` | `.env.example`, both repos | not alerted |

Steps per key: **Delete** (not just restrict) → create a replacement restricted
to the calling referrer or server IP → put the replacement only in the server
`.env` / Actions secret.

Restriction alone is not enough for the five that were in a browser-served
file (`scroll-fix.js`, the two `freestyle-search.php`): those were fetchable by
anyone, so treat them as disclosed regardless of HTTP-referrer settings.

The per-key counts above come from the 58-alert inventory taken on the
morning of 2026-12-05; 50 of those were still open after the HEAD strips.
Once revoked, close the remaining ones:

```bash
gh api repos/eltonaguiar/<repo>/secret-scanning/alerts \
  --paginate --jq '.[] | select(.state=="open") | .number' \
  | xargs -I{} gh api -X PATCH \
      repos/eltonaguiar/<repo>/secret-scanning/alerts/{} \
      -f state=resolved -f resolution=revoked
```

## 2. Finnhub — `cvstlk…0j80`

Dashboard: <https://finnhub.io/account/api-key> (rotate; there is no API).

After rotating, update **both** places or the site breaks:

- `live-monitor/api/.env` on the server → `FINNHUB_API_KEY=<new>`
- GitHub → Settings → Secrets → `FINNHUB_API_KEY`, if any workflow reads it
  (`grep -rn FINNHUB .github/workflows`)

The PHP comes through `_lm_cred('FINNHUB_API_KEY')`, which resolves
getenv → `live-monitor/api/.env`, so no code change is needed for the update.

## 3. The nine other live keys

| Provider | Mask | Rotation page |
|---|---|---|
| Alpha Vantage | `SKYZQA…BKDL` | alphavantage.co/support/#api-key |
| FRED | `d113a9…14c6` | fred.stlouisfed.org → My Account → API Keys |
| Marketstack | `f4a2dd…2cfc` | marketstack.com/dashboard |
| Polygon | `2xiTaF…MUWC` | polygon.io/dashboard/keys |
| Tiingo | `2247aa…694d` | tiingo.com/account/api/token |
| OpenAI | `sk-pro…yOcA` | platform.openai.com/api-keys (revoke, not just delete) |
| Gemini | `AIzaSy…UmAo` | same Cloud console as §1 |
| Groq | `gsk_zF…nfXu` | console.groq.com/keys |
| Mistral | `ENUpYS…7dkq` | console.mistral.ai/api-keys |
| FreeCrypto | `qb8ddi…lz4w` | freecryptoapi.com dashboard |
| CurrencyLayer | `d7ea1a…b341` | currencylayer.com/dashboard |

Quandl `GCRzsL…M6u3` returned 401 on 2026-12-05 — already dead, delete at
leisure.

## 4. Where the new values go

Do **not** put them back in any tracked file. The three sinks are:

1. `live-monitor/api/.env` on 50webs (PHP side, read via `_lm_cred()`).
2. GitHub → Settings → Secrets and variables → Actions, for the workflow-read
   names (verified present: `FRED_API_KEY`, `FMP_API_KEY`, plus the DB/FTP set).
3. The build environment for the two `stock-api-keys.ts` files — their literals
   are now `''`, so a missing env var silently falls back to Yahoo quotes.

## 5. Verify after rotating

```bash
python3 tools/scan_credentials_git.py --staged          # guard still runs
gh api repos/eltonaguiar/findtorontoevents_antigravity.ca/secret-scanning/alerts \
  --jq '[.[]|select(.state=="open")]|length'            # expect 0 once revoked
```

Then re-run the HEAD triage in §10 of `2026-12-05-credential-leak-guard.md`;
it should report no real-format token in any public repo.

## 6. Deliberately not covered

- History rewrites. The keys remain in old commits on every public repo, so
  revocation — not history surgery — is what makes them safe. Rewriting 368k
  commits across a dozen public forks is not worth the breakage.
- The private repos listed in §10 of the guard doc still hold live values at
  HEAD; they need an owner decision, not a runbook step.
