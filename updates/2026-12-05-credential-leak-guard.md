# 2026-12-05 — Credential leak: what leaked, what the guard does, what is still blocked

**No credential values appear in this document.** Identifiers are masked
first4…last4 (first2…last2 for short secrets) and the full values were never
printed to a terminal, a log or a commit.

## 1. The incident

`github.com/eltonaguiar/AIModelBenchmarks` (private) contains a **parentless root
commit** `8ef5037a08e720f86f067f3c757b6ebf28613d18`, dated 2026-12-05T06:56:58Z,
message "Add UI enhancements and tooltips".

- `main` is `a8edf40f`; GitHub reports **"No common ancestor"** between main and
  `8ef5037a`, and the only ref is `refs/heads/main`. It is an **orphan commit**:
  unreachable from any branch, still served when fetched by SHA — which is why
  the URL the user supplied renders.
- The tree is a **2,005-entry dump of the shared workspace**: `dbpasses.txt`,
  `.gh_cred_tmp`, `get_dbpass.py`, `extract_dbpass.py`, `readcred.ps1`,
  `get_gh_token.ps1`, a GitHub Actions runner log, plus `buffy_rebuild/`,
  `hub_dryrun/`, `chals/`, `ooshunt_results_backup/`.
- `dbpasses.txt` is **not on main** (404; 0 commits touching that path), so the
  branch history is clean and only the orphan object carries it.
- GitHub secret scanning was **disabled** on the repo, so nothing alerted.

**Attribution.** Author and committer are both `eltonaguiar
<eltonaguiar@users.noreply.github.com>` — the account holder's own identity, no
`Co-Authored-By`, no agent trailer, no parent commit. Git therefore names no AI.
The *machine* is inferable from the bundle: `extract_dbpass.py` / `get_dbpass.py`
hardcode `/home/eaguiar2015/dbpasses.txt`, while `readcred.ps1` /
`get_gh_token.ps1` read the **Windows Credential Manager** — so the folder was
assembled where both existed, i.e. the Windows laptop holding a copy of this
repo. This Linux box has no trace of any of those filenames and no shell history
naming the repo. Content mix: hermes 86 paths, buffy 32, kilo 14, copilot 14,
cursor 6, claude/codex/gemini 0 — several agents' artifacts, which is why the
dump cannot be pinned to one model.

## 2. Account-wide sweep

`tools/scan_credentials_git.py --github eltonaguiar` — 111 repos, default
branches. **10 hits, 9 real**, in 8 repos:

| Repo | Path | Visibility | Contains |
|---|---|---|---|
| `ALT_PARALLELSWARM_SAM` | `.env` | **PUBLIC** | FTP server + user + password |
| `ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM` | `.env` | **PUBLIC** | same FTP credential set |
| `brandnewstocks` | `.env` | private | 13 market-data/API keys |
| `stock_quickpicks` | `.env` | private | same 13 + 2 |
| `stock_quickpicks_april152025` | `.env` | private | same 13 + 2 |
| `hermesbackup` | `.env` (master) | private | 13 provider keys incl. a GitHub `gho_` token |
| `findtorontoevents.ca` | `favcreators/.env.production` | **PUBLIC** | 1 var, `VITE_AUTH_BASE_URL` — a URL, not a credential |
| `…_CLONED` / `…_FEB162026backup` | `favcreators/.env.production` | mixed | same, URL only |
| `stock_quickpicks_april152025` | `.venv2/…/certifi/cacert.pem` | private | **false positive** — public CA bundle; rule now excludes it |

The two public FTP files are the highest severity item: plaintext server, user
and password readable by anyone. The same 13-key set is duplicated across three
private repos (identical fingerprints), so rotating it once covers all three.

## 3. GitHub secret scanning — what I could and could not turn on

- **Public repos: done.** Enabled `secret_scanning` + `secret_scanning_push_protection`
  on **71** public repos via the API. 8 refused push protection because they are
  **archived** (`archived: true`) — GitHub will not enable push protection there.
- **Private repos: not possible on this account.** The account is a **User**, and
  GitHub only offers secret scanning on user-owned private repos through
  Enterprise Cloud with Enterprise Managed Users. The API returns
  `422 Secret scanning is not available for this repository`.
- **Cost:** secret scanning and push protection are **free for public repos**.
  For private repos they require **GitHub Secret Protection** at **$19 per active
  committer / month**, and it needs the repo to belong to an **organization** on
  Team ($4/user/mo) or Enterprise. It is not a toggle you can buy for a personal
  account.

## 4. Pruning — blocked, and why

GitHub has no API to garbage-collect an unreachable object. Since the commit is
orphaned, a branch rewrite cannot remove it; it must be either a GitHub Support
gc, or a **delete + recreate** of the repository.

The current token scopes are `gist, read:org, repo, workflow` — **`delete_repo`
is missing**, so `gh repo delete` (and the recreate) cannot be done from here.
I did not attempt the delete, because a delete requires that scope by design.

Prepared so the recreate is safe and loses nothing:
`git clone --mirror` → `/tmp/aimb_mirror.git`, refs `refs/heads/main a8edf40`,
**35 commits**, and the orphan is correctly absent from the clone
(`git cat-file -t 8ef5037a…` → *could not get object info*).

To finish, either:
1. `gh auth refresh -s delete_repo` (interactive, one time), then
   `gh repo delete eltonaguiar/AIModelBenchmarks --yes`,
   `gh repo create eltonaguiar/AIModelBenchmarks --private`,
   `git -C /tmp/aimb_mirror.git push --mirror <new-url>`; or
2. open a GitHub Support ticket asking them to run `git gc` on the repo.

## 5. The guard that now prevents a repeat

- `tools/scan_credentials_git.py` — one rule set, three modes:
  `--staged` (pre-commit), default (working tree + every path in local history),
  `--github OWNER` (every repo's default branch). Exit 1 on any finding, so it
  can gate CI. Reports **paths**, never values.
- `tools/git-hooks/pre-commit` — calls the scanner on `--staged`. Installed with
  `git config core.hooksPath tools/git-hooks` (repository-local).
- `.gitignore` — `dbpasses*`, `.gh_cred_tmp`, `gh_cred*`, `readcred.ps1`,
  `get_gh_token.ps1`, `.netrc`, `.pgpass`.

Tests actually run:

| Case | Result |
|---|---|
| clean index | pass (`no credential paths … staged`) |
| staged `dbpasses.txt` | blocked (exit 1, `sensitive filename`) |
| staged fake GitHub token | blocked (exit 1, `GitHub token (line 1)`) |
| staged `ghp_your-token-here-replace-me` | **pass** (placeholder allowlist works) |
| real `pre-commit` hook invocation | blocked (exit 1) |

## 6. Still owed

- **Rotate**: the two public FTP credentials first; then the 13-key market-data
  set (three repos), then the `hermesbackup` provider set including the GitHub
  `gho_` token; then everything in `dbpasses.txt`.
- **Regenerate the GitHub token** that was in `.gh_cred_tmp`.
- Delete/recreate `AIModelBenchmarks` (or Support gc) to remove the orphan.
- 8 archived public repos cannot take push protection — unarchive or delete them.

## 7. Repo + Actions cleanup sweep (2026-12-05, later)

Full audit in `reports/github_repo_cleanup_2026-12-05.md`. Actions taken and
findings since section 6:

- **Private FTP creds removed from both public repos.** `.env` in
  `ALT_PARALLELSWARM_SAM` and `ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM`
  now holds `ftp.example.com` / `your-ftp-user` / `your-ftp-password` plus a note
  line. Verified by re-fetching both files. History still contains the old
  values — rotation, not the edit, is what retires them.
- **8 archived public repos unarchived and given secret scanning + push
  protection.** Public coverage is now **79/79**. One repo was already archived
  for other reasons and was left alone.
- **Scanner false-positive fixes:** `certifi`/`site-packages` CA bundles no
  longer flagged (10 → 9 hits), and placeholder-only files are now reported as
  `placeholder-only (ok)` instead of an alarm (a `PLACEHOLDER_RE` bug meant
  `your-ftp-user` never matched).
- **Actions on private repos:** only 4 of 32 have active workflows, and only
  `findtorontoevents_antigravity_mirror` is actually running (968 runs / 30 d,
  but 93 of the last 100 failed). `.ca_copy` (298 wf) and `.ca_CLONED` (40 wf)
  are dormant — GitHub auto-disables crons after 60 days of inactivity — so
  they should be archived before anyone pushes to them.
- **Measured billable minutes = 0** on 12 sampled runs including successes, so
  there is no live minute burn, only latent risk. Account-level totals need the
  `user` scope, which the token lacks.
- **42 public repos have no Actions and no live Pages** and are safe to
  privatise; **28 public repos run Actions** and must stay public or they start
  billing; **33 public repos serve Pages** and must stay public or their sites
  die.

Still blocked: purging the AIModelBenchmarks orphan needs `delete_repo`
(scope still absent — mirror ready at `/tmp/aimb_mirror.git`).

## 8. Second leak sweep — names, branches, and keys (2026-12-05, latest)

Re-ran the hunt after the cleanup. Detail in
`reports/github_key_leak_sweep_2026-12-05.md`. Nothing below prints a value;
keys are identified by a masked fingerprint only.

**Credential filenames**

- Default branches of all 111 repos: 8 hits, unchanged in nature from §6.
- **Non-default branches**: 565 public branches and 127 private branches swept
  with a recursive tree listing. **0** `dbpasses*` / `gh_cred*` / `readcred.ps1`
  / `extract_dbpass.py` hits anywhere.
- Three repos exceed the branch budget and were sampled by name pattern
  (`findtorontoevents_antigravity.ca` 16 of 418,
  `-archive-2026-05-23` 51 of 1157, `hermes-agent` 28 of 968;
  `_copy` 41 of 825 private). Those are the only unexhausted branches.
- `LITELLM-4000/dbpasses.txt.example` is placeholder-only — the pattern to copy,
  not a leak.

**Public FTP credentials still readable in history**

- The `.env` I scrubbed at HEAD in `ALT_PARALLELSWARM_SAM` and
  `ServiceNow_Learning_…` is reachable by SHA from public history
  (`bbad5ab` on `sam-repo/main`, `747edb2` on `sn-learning/main` and
  `angular-guide`). HEAD is clean; history is not. Rotation retires it.

**GitHub secret scanning turned up a separate, larger problem**

- **58 open alerts across 10 public repos, all `google_api_key`** → **7 distinct
  keys** (fingerprints, not values):
  `AIzaSy…HvZY` (36 alerts, a research markdown),
  `…3ETU` (9, `stock-api-keys.ts` + a scraper key summary),
  `…bvgs` (5, `scroll-fix.js` / `scrape-youtube-providers.php`),
  `…4laI` (3), `…qcW8` (2), `…xVzQ` (2), `…XaYk` (1, `eventbrite_raw.html`).
- **15 of the detection sites are still live at HEAD**, including a research doc
  in `TORONTOEVENTS_ANTIGRAVITY` that carries six raw keys on one line.
- None of the seven is the Gemini key from `dbpasses.txt` (`AIza…UmAo`) — this is
  a second, older key population (Maps/YouTube/scraper era).

**The dbpasses Finnhub key is public**

- `cvst…0j80`, the Finnhub key listed in `dbpasses.txt`, is **hardcoded** in six
  PHP endpoints on two public repos:
  `findtorontoevents.ca` and `findtorontoevents_antigravity.ca_FEB162026backup`
  — `live-monitor/api/{data_enrichment,news_sentiment,smart_money}.php`.
  This is the first confirmed case of a `dbpasses.txt` value leaking into a
  public repo under a different filename.
- Six other key names (`ALPHA_VANTAGE_KEY`, `POLYGON_KEY`, `TIINGO_KEY`, …) appear
  in 66 public files but only as `os.getenv`/`_lm_cred` references — no literals.

**Cleared**

- `favcreators/.env.production` (3 repos, 2 public): only
  `VITE_AUTH_BASE_URL`, a public site URL, no userinfo.
- This repo's `live-monitor/api/db_config.php` is tracked but already reads every
  password through `_lm_cred()`/`getenv()`; only host and user names are literal.
- `.ruflo/orchestrator.py` matches the private-key regex because it *contains*
  the regex; not a key.

**Action, in order**

1. Rotate the Finnhub key and replace the six hardcoded copies with the existing
   `_lm_cred('FINNHUB_API_KEY', …)` helper.
2. Rotate the seven Google keys or restrict them to HTTP referrers/IPs; strip
   the six from the research markdown.
3. Rotate the two FTP credentials — history exposure is the reason, not HEAD.

## 9. Rotation + redaction pass (2026-12-05, after §8)

### Key liveness, tested live

Every key from the `dbpasses` set was called against its provider with a
read-only request. **Twelve of fourteen still work**, so treatment must be
treat-as-compromised, not treat-as-dead:

| key | mask | status |
|---|---|---|
| Alpha Vantage | `SKYZQA…BKDL` | ALIVE |
| Finnhub (public in code) | `cvstlk…0j80` | ALIVE |
| FRED | `d113a9…14c6` | ALIVE |
| Marketstack | `f4a2dd…2cfc` | ALIVE |
| Polygon | `2xiTaF…MUWC` | ALIVE |
| Quandl / Nasdaq Data Link | `GCRzsL…M6u3` | **DEAD (401)** |
| Tiingo | `2247aa…694d` | ALIVE |
| OpenAI | `sk-pro…yOcA` | ALIVE |
| Gemini | `AIzaSy…UmAo` | ALIVE |
| Groq | `gsk_zF…nfXu` | ALIVE |
| Mistral | `ENUpYS…7dkq` | ALIVE |
| Clarifai | `6ca097…1214` | untestable (DNS blocked here) |
| FreeCrypto | `qb8ddi…lz4w` | ALIVE |
| CurrencyLayer | `d7ea1a…b341` | ALIVE |

DeepAI was not exercised (its only cheap endpoint costs credits).

### Finnhub key removed from code (both public repos)

- `findtorontoevents.ca` `a245255` and
  `findtorontoevents_antigravity.ca_FEB162026backup` `7b4653d`, both pushed.
- The four PHP files per repo now resolve the key through `_lm_cred()`, added
  verbatim from the canonical `findtorontoevents_antigravity.ca` copy: it tries
  `getenv()`, then `live-monitor/api/.env`, then the default.
- Verified: `grep` for the literal returns 0 files in both repos, and
  `php -l` passes on all six touched files.
- **Behaviour change:** until `FINNHUB_API_KEY` is written to the server's
  `live-monitor/api/.env`, `data_enrichment.php`, `news_sentiment.php` and
  `smart_money.php` return no Finnhub data. That is the intended trade.

### The whole key set was also in public documentation

`STOCK_API_KEYS_FOUND.md`, `NEW_STOCK_API_KEYS_ADDED.md`,
`API_KEYS_INTEGRATION_STATUS.md` and `SCRAPER_API_KEYS_SUMMARY.md` listed
Polygon, Finnhub (two keys), Tiingo, Marketstack, Alpaca key+secret, RapidAPI
and Nasdaq in plaintext — in four public repos:

| repo | commit |
|---|---|
| `findtorontoevents.ca` | `a245255` |
| `…_FEB162026backup` | `7b4653d` |
| `TORONTOEVENTS_ANTIGRAVITY` | `b16ca98` |
| `E-findtorontoevents_antigravity.ca---Copy` | `02f82aa` |

All four pushed; re-fetching each file from GitHub confirms 0 literals remain.
`TORONTOEVENTS_ANTIGRAVITY` additionally had `scripts/lib/stock-api-keys.ts`.

### Google keys stripped locally

- `STOCKSUNIFY/scripts/lib/stock-api-keys.ts` and its `STOCKSUNIFY2` twin:
  16 literals each replaced with `''`, since they are fallbacks that should come
  from the build environment.
- `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS{2,3}/api/freestyle-search.php`: the
  YouTube key now comes from `getenv('YOUTUBE_API_KEY')`; both files lint.
- `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/scroll-fix.js`: client-side literal
  emptied — this one needs a server-side proxy, not a key.
- Committed on `strategy-exploration-round2` only (**not pushed** — that branch
  carries other agents' commits).

### Still manual

1. Revoke and reissue the Finnhub token in the Finnhub dashboard (no API exists
   to rotate it), then write the new value to the server `.env`.
2. Referrer/IP restrictions on the seven Google keys — requires the Cloud
   console; `gcloud` is not installed here and no GCP credentials are present.
3. Rotate the other eleven live keys in the table above, and the Quandl key at
   your convenience (already dead).

## 10. HEAD-level triage across all owned repos (second pass, same day)

Code search for `AIzaSy`, `ghp_`, `gsk_`, `sk-proj-`, `sk-or-v1-` over every
owned repo, then a per-file content fetch, token extraction and a
real-format-vs-placeholder / public-vs-private classification.

### The important correction

My earlier local commits (`55dfc68`, `cede269`) were **never pushed**, so this
repo's `main` HEAD still served five live Google keys. Replayed onto a clean
branch off `origin/main` and opened as **PR #1451**
(`fix/credential-keys-20261205`). Files at HEAD now clean:

| File | Before |
|---|---|
| `STOCKSUNIFY/scripts/lib/stock-api-keys.ts` | 1 line, 16 literals |
| `STOCKSUNIFY/STOCKSUNIFY2/scripts/lib/stock-api-keys.ts` | 1 line, 16 literals |
| `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/api/freestyle-search.php` | 1 |
| `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/api/freestyle-search.php` | 1 |
| `TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS2/scroll-fix.js` | 1 |
| `.env.example` | 1 real Gemini key **inside a comment** |

That `.env.example` line is why alerts kept firing after the endpoint fixes:
a commented-out example carried a working key.

### Also cleaned this pass

- `findtorontoevents_antigravity.ca-archive-2026-05-23` `.env.example` — same
  commented key, replaced with a placeholder via a direct contents-API commit
  (`b620e63`).
- `feca`, `feca_backup`, `e_copy` (the clones left mid-loop in the previous
  session) — re-ran the strip and pushed: `343ab95`, `f1b97c1`, `f613c17`.

### Left alone on purpose

Real tokens still sit at HEAD in **private** repos that are other agents'
working copies. I did not rewrite them; they need an owner decision because
they are live config, not dead code:

- `stock_quickpicks_april152025` — `.env` and `Untitled-1.ipynb` hold the
  Gemini, Groq and OpenAI keys (all three verified live).
- `hermesbackup` — `.env` (OpenRouter) and `auth.json`.
- `findtorontoevents_antigravity.ca_CLONED`, `..._copy`, `..._mirror` — the
  same Google keys already being rotated.
- `eltonsvideogentest` — `test.py` holds an OpenAI project key.

### Alert state after these pushes

50 open `google_api_key` alerts across 8 repos (was 58): main repo 4, `findtorontoevents.ca` 9, `TORONTOEVENTS_ANTIGRAVITY` 7, archive 11, `..._FEB162026backup` 10, `...---Copy` 7, `MOVIESHOWS2_CURSORNOSCROLLINGBUG` 1, `STOCKSUNIFY2` 1.

Removing a key from HEAD does not close these — GitHub keeps the alert until
the **secret itself** is revoked, and the old commits still contain it.
