# GitHub key + credential leak sweep — 2026-12-05

Follow-up to `updates/2026-12-05-credential-leak-guard.md`. Scope: all **111**
repos under `github.com/eltonaguiar` (32 private / 79 public), every reachable
default branch plus 692 non-default branches, and GitHub's own secret-scanning
alert stream for the public half.

No value is reproduced here. Secrets are identified by a mask
(first 6 + last 4, or first/last 2 for short values) and a 10-char SHA-256
fingerprint where a stable identity is needed.

## 1. Credential filenames

| Sweep | Coverage | `dbpasses*` / `gh_cred*` / `readcred*` hits |
|---|---|---|
| default branches, all repos | 111 / 111 | 8 (all previously known) |
| public non-default branches | 565 branches | **0** |
| private non-default branches | 127 branches | **0** |
| sampled giants (only unexhausted coverage) | 16/418, 51/1157, 28/968, 41/825 | 0 |

Sampled because a per-branch recursive tree call on a 1,157-branch repo is not
worth the quota: selection kept every branch matching
`backup|env|cred|secret|stock|claw|main|archive`. Everything else in those four
repos is unswept — the one honest gap in this report.

`LITELLM-4000/dbpasses.txt.example` is placeholder-only (`your-key-here-replace-me`
on every line) — the pattern we want, not a leak.

## 2. Public exposure of the old FTP credentials

HEAD was already scrubbed on 2026-12-05 for both public repos that carried them.
History is not scrubable the same way:

- `ALT_PARALLELSWARM_SAM` — `.env` present at `bbad5ab` on `main`.
- `ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM` — `.env` present at
  `747edb2` on `main` and `angular-guide`.

Both blobs are fetchable by SHA without authentication. Only rotation retires
them; a filter-repo rewrite plus a GitHub gc request is the alternative.

## 3. GitHub secret scanning: 58 open alerts

All alerts are `google_api_key`, spread over 10 public repos:

| repo | open alerts |
|---|---|
| findtorontoevents_antigravity.ca-archive-2026-05-23 | 11 |
| findtorontoevents_antigravity.ca_FEB162026backup | 10 |
| findtorontoevents.ca | 9 |
| TORONTOEVENTS_ANTIGRAVITY | 7 |
| ZZZ_MOVIESHOWS_SCROLLINGBROKEN | 7 |
| E-findtorontoevents_antigravity.ca---Copy | 7 |
| findtorontoevents_antigravity.ca | 4 |
| STOCKSUNIFY2 | 1 |
| MOVIESHOWS2_CURSORNOSCROLLINGBUG | 1 |
| eltonsstocks-apr24_2025 | 1 |

**7 distinct keys** behind those 58 alerts:

| mask | fingerprint | alerts | where |
|---|---|---|---|
| `AIzaSy…HvZY` | `afffcedf00` | 36 | `Integrate V2 Research and Site.md` (6 mirror repos) |
| `AIzaSy…3ETU` | `dcbe8225fe` | 9 | `scripts/lib/stock-api-keys.ts`, `SCRAPER_API_KEYS_SUMMARY.md`, `test.py` |
| `AIzaSy…bvgs` | `632a347352` | 5 | `scroll-fix.js`, `scrape-youtube-providers.php` |
| `AIzaSy…4laI` | `6016891c4a` | 3 | `MOVIESHOWS3/api/freestyle-search.php` |
| `AIzaSy…qcW8` | `31043aae8b` | 2 | `MOVIESHOWS2/3 api/freestyle-search.php` |
| `AIzaSy…xVzQ` | `f1b4efd597` | 2 | `scrape-youtube-providers.php` |
| `AIzaSy…XaYk` | `e7190251d9` | 1 | `eventbrite_raw.html` (history only) |

15 of the detection sites still contain the key at HEAD. The research markdown
alone holds **six** distinct keys on a single line.

None of these seven is the Gemini key from `dbpasses.txt` (`AIza…UmAo`). This is
a separate, older key population.

## 4. The dbpasses Finnhub key is hardcoded in public PHP

`cvst…0j80` — the Finnhub key listed in `dbpasses.txt` — appears as a **string
literal** in six endpoints on two public repos:

- `findtorontoevents.ca/live-monitor/api/data_enrichment.php:39`
- `findtorontoevents.ca/live-monitor/api/news_sentiment.php:29`
- `findtorontoevents.ca/live-monitor/api/smart_money.php:24`
- same three paths on `findtorontoevents_antigravity.ca_FEB162026backup`

This is the first confirmed case of a `dbpasses.txt` value reaching a public repo
under a filename the name-based scanner would never match. Fix: rotate, then call
the `_lm_cred('FINNHUB_API_KEY', '')` helper that the same file family already
uses elsewhere.

## 5. Cleared (looked like leaks, aren't)

- `favcreators/.env.production` on `findtorontoevents.ca`,
  `…_FEB162026backup` and `…_CLONED`: one key, `VITE_AUTH_BASE_URL`, value is the
  public site URL with no embedded userinfo.
- This repo's `live-monitor/api/db_config.php`: tracked, but every password comes
  from `_lm_cred()`/`getenv()`. Host, user and database names are literal, which
  is not a credential.
- `.ruflo/orchestrator.py`: matches the private-key regex because it contains the
  regex.
- 66 public files mentioning `ALPHA_VANTAGE_KEY`, `POLYGON_KEY`, `TIINGO_KEY`,
  `FINNHUB_KEY`: all `os.getenv`/`_lm_cred` references, no literals.
- `data_fetcher_enhanced.py:58`, `tier1_strategies.py:730`: `self.alpha_vantage_key
  = alpha_vantage_key`, a parameter assignment.

## 6. Still blocked

`AIModelBenchmarks` still holds `dbpasses.txt` on parentless root commit
`8ef5037a08e720f86f067f3c757b6ebf28613d18`, invisible to every API because no ref
reaches it. Deleting and recreating the repo needs the `delete_repo` scope; the
mirror is staged at `/tmp/aimb_mirror.git` (35 commits, `main` = `a8edf40`).
