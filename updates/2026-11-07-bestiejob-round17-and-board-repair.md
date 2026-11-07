# BESTIEJOB round 17 + repair of the corrupted board (2026-11-07)

## What this session set out to do

Scan for more ServiceNow postings for `eltonaguiar/BESTIEJOB` (the `#servicenow` table on
<https://eltonaguiar.github.io/BESTIEJOB/>). That meant round 17. It turned into a repair job,
because the board was broken when we got there.

---

## Part 1 — The board was broken (found while merging)

Four separate defects, each one enough to lose postings on its own:

| # | Defect | Evidence |
|---|---|---|
| 1 | **`README.md` was committed with unresolved merge-conflict markers** (`<<<<<<< HEAD`, `=======`, `>>>>>>>`). The file held two whole copies of the board: a stale 400-per-table render ("1200 live postings") and the real one ("3347 live postings"). | `grep -c '^<<<<<<<' README.md` → 17; 4,395 dated rows for a 3,347-row board |
| 2 | **`scripts/sync_readme_to_jobs.mjs` also carried a conflict marker** around line 386, so the hourly workflow's "Sync curated README rows into the feed" step died at module load. | `SyntaxError: Unexpected token '<<'` at `sync_readme_to_jobs.mjs:386` |
| 3 | **The hourly merger ran with `--max-per-table 400`**, below the board's real size (738 SN / 850 SF / 2,330 Other). Any run with inbox changes would cut ~1,900 live postings and leave two competing renders — which is exactly how defect 1 was produced. | `.github/workflows/hourly-scan.yml`, merge step |
| 4 | **`pages.yml` had been replaced** with a version triggered only on branch `kilo-2026-11-05-sam-modules`, whose build step copies root `*.html` into `_site` — a stub, not the board in `public/`. GitHub also refuses that branch under the `github-pages` environment rules, so every run failed. | runs 42353041948 / 42352855406: "Branch … is not allowed to deploy"; a scrape job had meanwhile cut `jobs.json` from 3,302 to **145** listings |

Pushing the merger's own output would have "fixed" the markers by deleting the ~580 live
postings that existed only on the stale side of the conflict. That is the trap: the merger reads
one side and renders one table set, so its diff looks like a tidy merge while quietly dropping
rows.

## What was changed

| File | Change |
|---|---|
| `README.md` | Rebuilt from the **union of both conflict sides** + the last good feed: markers removed, 29 rows repaired that had their company cell shifted one to the right (a link had landed inside it), then re-rendered through `tools/jobs_consolidate.render()` |
| `scripts/sync_readme_to_jobs.mjs` | Conflict resolved in favour of the richer log line (keeps `salary-filled` / `arrangement-filled` / `dupes-collapsed` counters, which the variables above it already compute) |
| `.github/workflows/hourly-scan.yml` | `--max-per-table 400` → **4000**, with a comment explaining that the cap is a runaway guard, not a size limit |
| `.github/workflows/pages.yml` | Restored the version that builds the site from the README tables (`tools/build_site.py`), asserts every posting is linked (`scripts/check_site_links.py`), publishes `public/`, and runs on `main` on push + hourly |
| `jobs.json`, `public/*.json`, `public/index.html` | Rebuilt: feed restored from the last good copy (3,302) and unioned with the repaired README |
| `inbox/buffy-round17--2026-11-07--v2.md` | Round-17 submission, version-stamped after merge |

Commits: `1584e8b` (board repair + feed rebuild + hourly cap), `fbc2051` (first Pages attempt — wrong build), `b2152ea` (Pages restore).

## Part 2 — Round 17 scan

Focus: ServiceNow, per the `#servicenow` table. **75 LinkedIn guest queries** over angles the
earlier sixteen rounds never asked:

- **Module names:** Discovery, Service Mapping, ITAM/SAM Pro, hardware/software asset, SPM,
  strategic portfolio, IRM, GRC developer, App Engine, Flow Designer, Virtual Agent, Now Assist,
  ServiceNow AI, CSDM, "Now Platform developer".
- **Roles around a platform team:** product owner, process owner, trainer, instructor, QA, test
  lead, release manager, program manager, delivery manager, practice lead, solution architect,
  presales, sales engineer, platform owner, upgrade, migration, SME, contractor.
- **20 cities no sweep had touched:** Gatineau, Laval, Longueuil, Sherbrooke, Kitchener, Windsor,
  Barrie, Oshawa, Saskatoon, St. John's, Moncton, Burnaby, Surrey, Richmond BC, Kelowna,
  Brampton, Vaughan, Etobicoke, North York, Scarborough — plus a 7-day remote-Canada pass.

Pipeline: 687 raw → 238 in-window Canadian → classified by three voters (Gemini 2.5 flash-lite,
Cloudflare Llama 3.3 70B, local vLLM Qwen2.5-14B, two votes required) → 8 ServiceNow rows, all
re-verified HTTP 200.

| Posted | Role | Company | Location |
|---|---|---|---|
| 2026-11-07 | Analyste d'affaires ServiceNow | CGI | Sherbrooke, QC |
| 2026-11-06 | Enterprise Architect - ServiceNow | LeverageTek Staffing Solutions | Ottawa, ON |
| 2026-10-31 | Senior Consultant, AI - NowAssist (ServiceNow) | Deloitte | Toronto, ON |
| 2026-10-24 | Quality Engineering, Senior Specialist (ServiceNow Platform) | Interac Corp. | Toronto, ON |
| 2026-10-17 | Conseiller.ère principal.e Service Now | KPMG Canada | Montreal, QC |
| 2026-10-16 | Functional Manager - ServiceNow | KPMG Canada | Ottawa, ON |
| 2026-10-16 | Functional Manager - ServiceNow | KPMG Canada | Montreal, QC |
| 2026-10-14 | ServiceNow QA Engineer | Tata Consultancy Services | Toronto, ON |

Two of the eight were recovered by hand: the arbitration keyword list matched `servicenow` but not
`Service Now` (with a space) or `NowAssist`, so KPMG's Montréal consultant and Deloitte's Now
Assist consultant were being thrown out as "classified SN but no keyword in title". Three
`Staff Security Engineer` rows at serviceNow-the-company were correctly rejected — they are
internal security engineering at the vendor, not platform roles.

### Sources tested and rejected (so nobody retries them)

| Source | Verdict |
|---|---|
| `talent.com` | Ignores the location parameter — asking for `l=Toronto` returns Pittsburgh rows — and the only date it publishes is a "last updated" crawl stamp, not a posting date. 0 Canadian rows in 19 cards |
| `jobboom.com` | `keyword=servicenow` returns an unrelated recent feed (kitchen helper, dental assistant, pest control). 0 platform rows in 15 postings. Its detail pages *do* carry `datePosted`, but the search is not usable |
| `eluta.ca`, `careerjet.ca`, `monster.ca`, `ziprecruiter.ca`, `indeed.ca`, `jobillico.com` | 403, 404, or JS-only shells |
| Job Bank (`jobbank.gc.ca`) | Already wired in round 16; not re-harvested this round |

## Verification

| Check | Result |
|---|---|
| Conflict markers in `README.md` | **0** (was 17) |
| Conflict markers in `sync_readme_to_jobs.mjs` | **0**; `node --check` passes and the script runs |
| Previously listed URLs lost | **0** — every URL from either side of the conflict is present (3,705 before → 3,711 after, +6 net-new by URL) |
| README rows | 3,347 → **3,918** |
| `node scripts/check_readme_sort.mjs` | `OK: 7 Posted-column tables are newest-first` |
| `readme_job_row_guard.py` (CI) | **success** on `1584e8b` |
| Feed | 3,302 → **3,627** in `jobs.json` |
| Site build | **3,278 jobs** embedded (SN 688 / SF 726 / Other 1,864), 418 duplicate mirrors collapsed |
| `Deploy GitHub Pages` (CI) | **success** on `b2152ea`; live page 2,062,219 bytes |
| Live rows | all **8/8** round-17 postings present in the served `index.html` |
| `Inbox submission guard` (CI) | **failure — not ours.** Another agent's `inbox/referral-hunt--2026-11-07--v1.md` has no `Posted` column at all (its table is `Role / Company / Source / Patterns / URL`), so 13 of its rows fail the date check on every push |
| `linkedin-sweep.yml` (CI) | **failing since at least `e920837`**, i.e. before this session's commits; log was unavailable from the API ("log not found") so the cause is not diagnosed here |

## Traps worth remembering

1. **A merger diff that removes rows can look like a cleanup.** Before pushing any merge, diff the
   URL set against `origin/main` — "removed 545, added 6" is the signature of reading one side of
   a conflict, not of deduplication.
2. **`jobs_merge_inbox.py --dry-run` prints only the first 15 "will add" rows.** The real count is
   the `+N new` line above it.
3. **`git push HEAD:main` parses `HEAD` as a host** ("ssh: Could not resolve hostname head").
   Always `git push origin HEAD:main`.
4. **Check `gh api repos/<owner>/<repo>/pages` before trusting a green deploy.** Pages reported
   success while publishing an 8 KB stub after `pages.yml` was replaced; only the byte count of
   the served page revealed it.
5. **Two writers hold `jobs.json`**: the hourly scan (from README) and a scrape job (its own 145
   rows). The hourly sync now unions them, so a scrape overwrite self-heals within the hour — but
   between the two, the feed can look truncated.
