# BESTIEJOB round 16 (wider SN/SF search) + Service Graph Lab positioning

Date: 2026-11-07
Repos: `eltonaguiar/BESTIEJOB` (merged as `de875f6`), `eltonaguiar/ServiceNow_ServiceGraph_Lab` (`20c52fb`)

## Part 1 — Job hunt round 16: search more

Round 15 searched titles and employer ATS boards. Both had hit diminishing returns: a Workday
sweep (TD, Manulife, BMO, CIBC, Sun Life) and a Greenhouse sweep (NeuraFlash) added **zero**
rows, because the hourly scan already harvests those tenants. So this round changed the search
space instead of repeating it.

### What changed

**56 keyword variants instead of 8 titles**, crossed with 16 Canadian cities plus a two-week
remote-Canada pass — 126 LinkedIn guest queries, 1,205 raw rows:

- ServiceNow: ITSM, ITOM, CMDB, Discovery, Service Mapping, HRSD, CSM, GRC/IRM, SecOps, ITAM,
  SPM, Now Assist, Integration Hub, Service Graph, "SNOW developer", ITIL/ITSM analyst
- Salesforce: CPQ, Revenue Cloud, Marketing Cloud, Data Cloud, Commerce Cloud, FSC, OmniStudio,
  Vlocity, nCino, Apex, LWC, MuleSoft, Agentforce, Copado, Account Engagement/Pardot, SFMC
- French-language titles (analyste/architecte/développeur/administrateur ServiceNow & Salesforce),
  which is where most Montréal and Québec City reqs live

**Job Bank Canada (`jobbank.gc.ca`) as a new source** — the first government source in the
pipeline. 14 search terms, 189 postings. Job Bank titles are stripped to a single word
("architect", "cloud developer"), so every detail page was fetched and the platform confirmed
against the posting's own `<span property="description">` before the row was allowed into the
pool. Six survive, and they are the most interesting rows in the round: CloudKettle Revenue
Cloud and Industries Cloud architects, plus four Astra North Infoteck Revenue/Communications
Cloud architect and developer roles, none of which appear on LinkedIn. Their titles were rebuilt
from the ad's own headline, not from Job Bank's one-word label.

### Numbers

| Stage | Count |
|---|---|
| LinkedIn guest rows harvested | 1,205 |
| Job Bank postings fetched and description-checked | 189 |
| Deduped, in-window Canadian pool | 330 |
| Two-vote-majority SN/SF | 46 |
| Job Bank rows recovered on description evidence | 6 |
| URLs re-verified HTTP 200 | **52 / 52** |
| Merged as net-new rows | **51** (1 rejected by the merger's remit filter) |
| Board after merge | 3,347 README rows · 2,826 in the site payload |

### Classification

`tools/ai_panel.py triage` is unusable for this (rounds 15 and 16: 1–2 votes per row, 80 rows of
"?"), so the same purpose-built three-voter pass ran: Gemini 2.5 flash-lite, Llama 3.3 70B on
Cloudflare, Qwen2.5-14B on the local vLLM, 25 rows per prompt, two votes required for SN/SF,
keyword arbitration when only one voter saw the platform. Job Bank rows required description
evidence (platform named ≥5 times) because their titles carry no signal at all.

### Verification

| Check | Result |
|---|---|
| URL liveness | 52/52 HTTP 200 (2.6 s pacing, 3 attempts, 9 s backoff on 429) |
| Dates | all from the posting's `<time datetime>` or Job Bank `datePosted`; 0 undated |
| `readme_job_row_guard.py --base 0d4f328` | `removed: 3 added: 48`, duplicates 7 → 7, **PASS** |
| `check_readme_sort.mjs` | OK, 7 tables newest-first |
| `check_inbox.py` | OK, 128 files well-formed |
| Actions on `de875f6` | both guards success, Deploy GitHub Pages success |
| Live site | 2,826 rows; 50/52 of this round's rows visible by URL, the other 2 via mirror collapse; Job Bank rows present |

**One classifier miss, caught downstream:** my voters accepted "Customer Success Manager,
MuleSoft – Global Public Sector" (Salesforce) as SF. The merger's remit filter rejected it as a
sales/customer-success role, which is correct. Worth remembering that a MuleSoft/Salesforce
branded title is not evidence of a platform engineering role.

### Fleet traps re-confirmed

- `jobs_merge_inbox.py --dry-run` prints **only the first 15** "will add" lines — the real add
  count is the `+N new` line, not the sample. Reading the sample as a total makes a good merge
  look broken.
- Default `--max-per-table 150` (and CI's 400) truncates the board; this merge used 3000.
- Archiving rows older than 30 days shows up as `removed: 3` in the guard and is expected, not a
  regression — the guard still reports PASS.
- Other agents' 135 inbox files were moved aside for the merge and restored byte-identical, so
  the commit touches only this round's submission.

## Part 2 — Service Graph Lab: say why it exists

The lab's landing page listed what it covers but never argued why to choose it over ServiceNow's
own Learning content, which was the obvious question a visitor arrives with.

`index.md` now opens with a comparison table (8 dimensions) between an official Learning course
and this lab: shared simulated instance vs your own PDI; follow-along steps that reset vs
artifacts you keep (CloudFormation template, least-privilege IAM JSON, ETL diffs, verification
queries); a quiz vs record counts and an IRE outcome table you read yourself; a forum search vs
Lab 10's failure matrix; hours of modules vs ~40 minutes to first CI; and how far each goes past
"the import ran" (IRE rules, CSDM service over real CIs, AWS-vs-Azure precedence, drift).

It closes with what the lab is **not** — not exam prep, not a reference architecture — so the
claim stays honest.

Verified on the live site: single `<h1>`, the comparison table renders as a real `<table>` with
9 rows, both links resolve, no unrendered pipes. Deploy run `20c52fb` succeeded.
