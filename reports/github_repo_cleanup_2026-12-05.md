# GitHub repo + Actions cleanup audit — 2026-12-05

Scope: all **111** repos under `github.com/eltonaguiar`, inventoried via the
GraphQL API (workflow listing per default branch), with an unauthenticated
`eltonaguiar.github.io/<repo>/` probe for Pages and REST for run history.

## Headline numbers

| | count |
|---|---|
| total repos | 111 |
| private | 32 |
| public | 79 |
| archived (after the 8 unarchived today) | 1 |
| private repos with **active** workflows | **4** |
| private repos with no workflows | 28 |
| public repos with active workflows | 28 |
| public repos serving live Pages | 33 |
| **public, no Actions and no Pages** | **42** |
| private Pages sites | 0 |

"Active workflow" = a `*.yml`/`*.yaml` file in `.github/workflows/` that is not
`.disabled`, `.retired` or `.draft`. Counting every file in that directory
inflates the totals badly (`findtorontoevents_antigravity_mirror` looks like 400+
but many entries are `.md` notes and retired variants).

## 1. Actions usage on private repos — only one repo actually runs

| private repo | active wf | runs all-time | last run | 30-day runs |
|---|---|---|---|---|
| `findtorontoevents_antigravity_mirror` | 344 | 968 | 2026-12-05T06:27Z | **968** |
| `findtorontoevents_antigravity.ca_copy` | 298 | 416 | 2026-05-14 | 0 |
| `findtorontoevents_antigravity.ca_CLONED` | 40 | 0 | — | 0 |
| `AGLINUXPATCH` | 1 | 15 | 2026-11-16 | 15 |

- The **mirror is the only private repo burning runner time**: 968 runs in the
  last 30 days. All-time split: 700 success, 238 failure, 9 cancelled.
- **Recent health is bad**: of the last 100 runs, 93 failed, 7 skipped, 0
  succeeded — while all-time success is 72%. Something changed recently; the
  failure churn is what generates log noise, artifacts (56) and caches (10).
- `.ca_copy` (298 workflows) and `.ca_CLONED` (40) are **dormant** — last run
  2026-05-14 and never, respectively. GitHub disables scheduled workflows after
  60 days of repository inactivity, which is why their crons are not firing.
  They cost nothing today but are one push away from 338 workflows waking up.
- `AGLINUXPATCH` is a one-workflow lint repo, used once in November.

**Measured minutes:** `GET /actions/runs/{id}/timing` returned
`billable.total_ms = 0` for all 12 sampled runs, including two successes with
wall-clock durations of 13 s and 36 s. So there is currently **no measurable
runner-minute burn** — the cost risk is latent (338 dormant workflows + 968
runs/month), not realised. Confirming the account-level minute total needs the
`user` scope: `users/eltonaguiar/settings/billing/actions` returns
`404 … needs the "user" scope`.

## 2. Public repos — what must stay public

- **33 repos serve live GitHub Pages** (HTTP 200 on `eltonaguiar.github.io/<repo>/`).
  These must stay public or the sites go dark: `findtorontoevents.ca`,
  `findtorontoevents_antigravity.ca`, `TORONTOEVENTS_ANTIGRAVITY`, `BESTIEJOB`,
  `FAVCREATORS`, `STOCKSUNIFY`, `STOCKSUNIFY2`, `MENTALHEALTHRESOURCES`,
  `GTA5TORONTOTRACKER`, the ServiceNow learning set, the movieshows/bootfix
  set, `CLAWSOFDOOM`, `PORTFOLIO_AND_SCREENCONTROL`, `ServiceNow-Remote-Table`,
  `2XKOFRAMEDATA`, `EBOND_ServiceNowSalesforce`, `BROKENMERMAIDTEST`,
  `antigravity_review_Nov192026`, `ALT_PARALLELSWARM_SAM`, and the
  `…-archive-2026-05-23` snapshot.
- **28 repos run Actions while public.** Public Actions minutes are **unlimited
  and free**; making any of these private would start billing immediately.
  Do **not** privatise: `findtorontoevents_antigravity.ca` (409 workflows),
  `findtorontoevents_antigravity.ca-archive-2026-05-23` (348),
  `findtorontoevents_antigravity.ca_FEB162026backup` (95),
  `findtorontoevents.ca` (42), `BESTIEJOB` (12), `hermes-agent` (10),
  `TORONTOEVENTS_ANTIGRAVITY` (8), `PORTFOLIO_AND_SCREENCONTROL` (4),
  `EBOND_ServiceNowSalesforce` (3), `GTA5TORONTOTRACKER` (3), the ServiceNow
  singles, `TorontoEvents`, `TorontoEvents2`, `TORONTOEVENTS_WINDSURF`,
  `ZZZ_M0VIESHOWS2_CURSOR`, `FAVCREATORS`, `CLawSOFDOOM`, `STOCKSUNIFY2`,
  `AGENT_FOLDERFRAMEWORK`, `E-findtorontoevents_antigravity.ca---Copy`.

## 3. Safe to switch to private (42)

No active workflows, no live Pages — privatising changes exposure only, costs
nothing, and breaks no site:

`sense-themable-kpi-tile`, `gridchangerv2EA`, `Qlik-Sense-Screen-Resizer`,
`brandnew`, `bulbasaur`, `LoanerLab`, `eltonsstocks-apr24_2025`,
`SCREENER_PENNYSTOCK_SKYROCKET_24HOURS_CURSOR`,
`SCREENER_PENNYSTOCK_SKYROCKET_24HOURS_AUGMENTCODE`, `mikestocks`,
`michael2stocks`, `mikestocks_april272025`, `Windows11BootBackup`,
`Drivers_Z790GamingPlusWifi`, `MiracleBootV3_ShiftF10`,
`2xkoGamePlayAnalyzer_VisualStudio_2in1`, `2xkoGamePlayAnalyzer`,
`CLAMWINUPDATER`, `MOVIESHOWS3_ZED`, `FAVCREATORS2`,
`ZZZ_MOVIESHOWS_SCROLLINGBROKEN`, `realtekaudiofixerattempt`, `ELTONCODEBUFF`,
`TorontoEvents2-fixes`, `openclaude-multiwindow`, `ServiceNow_UIAction`,
`servicenow_scriptincludesample`, `grokbot`, `ServiceNowDBIntegration`,
`ServiceNowJDBC`, `ServiceNowMidServer`,
`glideajax-scriptinclude-onchange-incident-warning`, `ServiceNow_QuickDiscovery`,
`ServiceNowScheduledExport`, `servicenow-iplookup`, `ServiceNow_ServiceGraph_Demo`,
`poc`, `SWARM_CONSOLIDATED`, `EBOND_ServiceNowSalesforce_RUN`,
`ServiceNow_Portfolio`, `FREELLM`, `COMMUNITY`.

Watch out: `MiracleBootV3_ShiftF10` and `ZZZ_MOVIESHOWS_SCROLLINGBROKEN` are
public **only because they were unarchived today** for push protection. If they
were archived because they are dead, re-archive rather than privatise.

## 4. Recommended order

1. **Freeze the two dormant private mirrors** — archive
   `findtorontoevents_antigravity.ca_copy` and `…_CLONED`. One commit to either
   re-arms 338 workflows that would start billing.
2. **Fix or thin the live private mirror** — 93 % failure on the last 100 runs.
   Either repair the failing workflows or disable them; each failing run costs
   log/artifact storage and buries real signal.
3. **Privatise the 42** listed above (or delete the 2018-era Qlik/Electron
   debris outright).
4. **Leave the 28 Actions-public repos alone**; privatising them converts free
   minutes into billed minutes.
5. Re-check Pages before any visibility change — the 33 Pages sites are the
   other hard constraint.

## 5. Secret-scanning state (same sweep)

All **79 public repos** now have `secret_scanning` + `push_protection` enabled
(free). Private repos cannot: the account is a User, and user-owned private repos
need Enterprise Cloud + EMU. Paid route is GitHub Secret Protection at
$19/active committer/month inside an org on Team or Enterprise.

## Method notes

- The REST quota (5,000/hr) was exhausted mid-audit, which made a first pass
  return all zeros — every probe swallowed its 403. The inventory was redone
  over GraphQL (separate bucket) with retries; the zeros in that first pass were
  **not** data.
- Pages was probed over plain HTTPS, not the API, so it reflects what a visitor
  actually gets rather than a stored flag.
