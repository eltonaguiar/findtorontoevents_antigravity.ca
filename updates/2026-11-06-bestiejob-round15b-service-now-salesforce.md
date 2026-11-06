# BESTIEJOB round 15b — ServiceNow/Salesforce partner sweep, and the duplicate-URL guard

Date: 2026-11-06
Repo: `eltonaguiar/BESTIEJOB` (merged to `main` as `7aa615e`, follow-up `3bd8efc`)
Board: <https://eltonaguiar.github.io/BESTIEJOB/>

## What was asked

"Another job hunt round, specific to ServiceNow and Salesforce roles, and update bestiejob,
ensuring your changes are successfully reflected under its GitHub Pages."

## What was broken / missing

Round 15 that morning had searched by **title** (`"ServiceNow"`, `"Salesforce developer"`, …),
which mostly returns the same employer-direct postings the hourly scan already holds. The
partner-firm and staffing-agency req lists — where most Canadian ServiceNow/Salesforce contract
and consulting work is published — were never queried.

Separately, two repo guards were red for reasons unrelated to any single row:

1. `README job-row guard` failed on **duplicate-URL growth**. `scripts/daily_job_scan.mjs`
   rewrites the `<!-- DAILY-SCAN:START -->` block with the newest 12 ServiceNow, 12 Salesforce
   and 10 other postings — rows the merger has often already written into the three main
   tables. Every merge therefore raised the duplicate count (25 → 31, limit is growth of 5).
2. `Inbox submission guard` failed on `inbox/sn-agency-verify--2026-11-03.md`, which does not
   match the required `<model-slug>--<YYYY-MM-DD>--v<N>.md` shape.

## What changed

**Harvest (new rows).** LinkedIn guest search across Toronto/GTA, Ottawa, Montréal, remote-Canada
and Québec French titles, then two veins round 15 skipped:

- partner firms by name — KPMG, Deloitte, Accenture, Cognizant, CGI, Infosys, Capgemini, EY, PwC,
  NeuraFlash, Thirdera, GlideFast, NewRocket, Slalom;
- nine staffing agencies — Raise, Procom, TEKsystems, Akkodis, Insight Global, Randstad,
  Robert Half, S.i. Systems, Alldus.

A Workday (TD, Manulife, BMO, CIBC, Sun Life) and Greenhouse (NeuraFlash) sweep ran too and added
nothing: those boards are already harvested hourly, which is itself a useful confirmation.

**Classification.** `tools/ai_panel.py triage` produced only 1–2 usable votes per row (80 of 121
rows came back with a single `?` verdict, and Groq returned empty content on 40-row chunks), so
it was not a consensus. Replaced with a purpose-built three-voter run — Gemini 2.5 flash-lite,
Llama 3.3 70B on Cloudflare, local Qwen2.5-14B on vLLM :8000 — 25 rows per prompt, a row kept only
on a two-vote majority, with keyword arbitration when the third vote disagreed.

**Merge.** 70 rows submitted as `inbox/buffy-round15b--2026-11-06--v1.md`; 50 net-new after dedup.
Merged in a clean worktree from `origin/main` with `--max-per-table 3000`, because the default 150
and CI's 400 would have truncated the 3 273-row board to 1 200 and silently evicted ~2 000
in-window postings (this repo has done exactly that before).

**Guard fix.** `buildReadmeBlock()` now receives the set of URLs already present outside the
DAILY-SCAN block and skips them, so the block only shows postings that are not yet on the board.
The 34 rows already duplicated in the current block were removed; every posting keeps its main-table
row, so no URL is lost.

**Inbox fix.** Renamed `sn-agency-verify--2026-11-03.md` → `sn-agency-verify--2026-11-03--v1.md`.

## How it was verified

| Check | Result |
|---|---|
| Dedup baseline | union of `origin/main` README links + `jobs.json` URLs + LinkedIn numeric IDs (2 335 known) |
| Dates | every row's date came from the posting's `<time datetime>` or Workday `postedOn`; 0 invented, 0 undated |
| URLs | all 70 fetched individually with ≥2.6 s pacing and 429 retries → **72/72 HTTP 200** before two rows were dropped for scope |
| Classification | 3 voters × 121 rows; 40 SN + 32 SF accepted, 30 rejected, 18 other |
| Removed-URL diff vs `origin/main` | **0 removed, 50 added** |
| `node scripts/check_readme_sort.mjs` | `OK: 7 Posted-column tables are newest-first` |
| `readme_job_row_guard.py --base 57248cf` | `removed: 0 added: 33 net loss: -33`, duplicates 25 → 7 → **PASS** |
| `scripts/check_inbox.py` | `OK: every submission is well-formed` |
| GitHub Actions on `3bd8efc` | README job-row guard **success**, Inbox submission guard **success**, Deploy GitHub Pages **success** |
| Live site | `/` HTTP 200 (1.77 MB), payload holds **2 804** job rows, 63 of 68 of this round's README rows appear directly and the rest via mirror collapse (e.g. the three KPMG ITAM/ITOM cities collapse to one Nexxt mirror) |

## Limitations

- LinkedIn guest search caps at ~25 results per query and 429s in bursts; coverage is per-query,
  not exhaustive. Rows are deduped against the board, not against the employer's full req list.
- The site collapses same-title mirrors and hides applied roles, so a row can be on the board and
  represented by a different URL on the page — verified by title, not only URL.
- Amazon, Microsoft and other employers that publish only through Workday tenants not in the known
  list are still invisible; the tenant list needs rediscovery (rbc/scotiabank/wtw return 404/422).
