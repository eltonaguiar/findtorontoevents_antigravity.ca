# BESTIEJOB — gap-channel hunt for new ServiceNow / Salesforce postings (2026-11-11)

## Question

Which channels can add postings that are **not already on** `github.com/eltonaguiar/BESTIEJOB`
and `eltonaguiar.github.io/BESTIEJOB`, and specifically ServiceNow developer / administrator
roles in Canada?

## Coverage map first (measured, not assumed)

Pulled the live feed and counted URL hosts:

| Measure | Value |
|---|---|
| `jobs.json` rows | 5,340 |
| README rows | 6,456 |
| distinct URL hosts | 328 |
| `ca.linkedin.com` + `adzuna.ca` | 1,603 + 1,357 = **55%** of the board |
| Workday rows / tenants | 31 rows across ~12 tenants |
| Job Bank rows | 11 |
| Workable rows | 0 |

So breadth had to come from Workday tenants, Job Bank and Workable — not from more
keywords against LinkedIn/Adzuna, which recent rounds already showed were saturated.

## Channel probes (all real HTTP, 2026-11-11)

| Source | Result |
|---|---|
| Workday CXS `POST /wday/cxs/<tenant>/<site>/jobs` | **200**, returns reqs — best channel |
| Job Bank `jobsearch/jobsearch?searchstring=…` | 200, 277 KB, `article > span.noctitle` + `li.date` |
| Workable `jobs.workable.com/api/v1/jobs` | 200, 19 Toronto jobs, date in `created` |
| Careerjet | 200 but no absolute dates |
| Talent.com 403 · Jobillico 404 · SmartRecruiters global search 404 · Recruitee 404 | blocked / no endpoint |
| Himalayas / Arbeitnow | 200 but global, no Canadian date signal |
| Eluta | 200, no ISO dates |

## Iterations and measured yield

1. **Guessed Workday tenants** (30 Canadian employers × host/site guesses): only 2 resolved
   (BMO, Accenture) → 14 rows, 1 ServiceNow req (BMO *ServiceNow SAM Administrator – ITAM*).
   *Lesson: tenant host + site name cannot be guessed.*
2. **Careers-page discovery** — regex `<tenant>.<wdN>.myworkdayjobs.com/<site>` out of each
   employer's careers page, plus the board's own Workday URLs. **42 of 43 candidate boards
   validated live.** 106 SN/SF-titled rows; 8 after URL dedupe.
3. **Content dedupe** (title+company, not just URL): 8 → **1** net-new.
   The rest were already on the board under LinkedIn/Adzuna/partner links
   (RSM *ServiceNow Architect*, BMO *SAM Administrator*, Interac, McKesson, Salvation Army).
4. **+16 institutional employers** (UHN, SickKids, Sunnybrook, UofT, York, TMU, City of
   Toronto, Ontario PS, Hydro One, IESO, Canada Post, VIA, CBC, Laurentian, ATB, Equitable)
   *and* a description-mention fallback behind an IT-title gate: 53 rows — but **52 were
   off-topic** (sales managers, procurement admins, data engineers whose JDs merely list
   ServiceNow among tools). Reverted; gate is title-only again.

Interac's two genuine ServiceNow reqs (*Senior Business Systems Analyst (ServiceNow)*,
*Quality Engineering, Senior Specialist (ServiceNow Platform)*, both 2026-10-05) fall
outside the board's 30-day window and so are correctly excluded.

## What shipped

* `scripts/gap_channels_scan.py` — Workday CXS + Job Bank + Workable sweep, with
  board discovery (board URLs + careers pages + guesses), absolute-date-only rule
  (Workday `startDate`, Job Bank `li.date`, Workable `created`), 30-day window,
  Canadian-location gate that does **not** accept a bare "Remote", title-only platform
  gate, URL **and** title+company dedupe, and inbox writer.
* Commits on `eltonaguiar/BESTIEJOB` main: `32a3f1e` (sweep + first row),
  `3ceb26a` (16 institutional employers), `4f0e0a8` (revert of the over-admitted rows).
* Net new board rows: **+1** (Altus Group *Salesforce Business Analyst*), verified live.

## Hazard found: the merger is not a safe full refresh

`tools/jobs_merge_inbox.py` rewrites the tables rather than adding to them:

* `--max-per-table` defaults to **200**, so every run writes 600 rows total and archives
  the rest — 5,827 rows archived on the first attempt, 6,011 on the second.
* Even with `--days 3650 --max-per-table 3000` it writes **5,372** rows against a 6,460-row
  board, because its own filters drop 276 sales/marketing rows and 183 aggregator listing
  pages that the board currently carries.
* The row guard (README must not shrink) blocked every attempt, so nothing was lost — but
  this is why ~180 already-reviewed inbox rows (DXC *ServiceNow Developer* Ottawa, Galent,
  Brock Solutions, IT Connex, REDPATH) never reach the board.

## Verdict

The strategy is **proven at the channel level** (42 live Workday boards discovered and
swept, vs 12 the board had) but the **net-new rate is ~1 per sweep**, because the Canadian
30-day ServiceNow/Salesforce niche is already covered by LinkedIn guest + Adzuna + partner
ATS. More breadth now needs a different axis than another source:

1. **Re-sweep daily** — Workday reqs rotate; the same 42 boards will surface new SN reqs
   each day at near-zero cost.
2. **Fix the merger to be additive** (keep `--max-per-table` ≥ table size, stop dropping
   listing pages on merge) and flush the ~180-row backlog, which already contains
   ServiceNow developer roles.
3. **Boards the aggregators do not crawl**: RBC (`jobs.rbc.com`, Phenom), Oracle Cloud
   (`jobs.oraclecloud.com`), SuccessFactors/Taleo tenants — none are on the board's 328 hosts.
4. **Hidden titles** need title-level evidence (e.g. "Business Systems Analyst (ServiceNow)").
   Description mentions are not evidence and were proven to over-admit.
