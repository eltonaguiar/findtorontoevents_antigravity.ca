# 2026-11-06 — BESTIEJOB round 15 + Service Graph Lab repo

## 1. BESTIEJOB fresh scan (round 15)

**Pushed:** `666aaef` to `eltonaguiar/bestiejob` main — 15 net-new postings, README 1179 → 1194 rows.

### Why the first harvest looked empty

Querying partner firms as `keywords="ServiceNow Deloitte"` returns Deloitte's *entire* req
list, not platform roles: 220 raw rows produced only a handful of ServiceNow titles. Switching
to title-specific queries (`ServiceNow Developer`, `ServiceNow Administrator`,
`ServiceNow Architect`, plus `Salesforce …` equivalents) and widening to 14 days across GTA and
other metros is what produced usable candidates. Search-engine-style company filters are the
wrong tool for a job-title objective.

### What was harvested

| Source | Calls | Raw | Kept |
|---|---|---|---|
| LinkedIn guest, title + metro queries (14 d) | ~28 searches | 570 | 15 |
| Workday CXS — TD, Manulife, BMO, CIBC, Sun Life | 10 searches | 100 | 0 |
| Greenhouse — NeuraFlash, D2L (+18 slugs that 404'd) | 20 | 100 | 2 |

Workday `searchText` matches body text, so its results were generic analysts and engineers —
zero platform roles survived the title filter. Greenhouse slugs are mostly guesswork: 18 of 20
did not exist.

### Classification and merge guards

- Strict title filter (platform keyword or drop), reject regex for sales/CSM/recruiter/exec/helpdesk
- Dual voters: local vLLM `Qwen2.5-14B` **and** the `ROCKETSPEED-FREE` group on the local LiteLLM
  proxy — **unanimous 17/17**, 12 SF / 5 SN
- All 17 URLs fetched: 200 (four returned 429 on a burst and passed on retry)
- Inbox isolated to `inbox/buffy--2026-11-06--v1.md`: the branch's inbox held **110 other
  agents' pending files**, which the merger would otherwise have published as mine
- Merger run with `--max-per-table 500`; verified **0 rows removed**, 15 added
- `check_readme_sort.mjs` OK; `readme_job_row_guard.py` PASS ("no posting rows lost")
- CI: Inbox submission guard + README job-row guard both green

Two NeuraFlash rows landed in the "Other" table because the merger's keyword classifier does
not know `Agentforce`. Pre-existing merger behaviour, left alone.

## 2. ServiceNow_ServiceGraph_Lab

**Repo:** https://github.com/eltonaguiar/ServiceNow_ServiceGraph_Lab (new, public)
**Site:** https://eltonaguiar.github.io/ServiceNow_ServiceGraph_Lab/ — all 14 URLs return 200

A 12-lab sequence plus a fallback path that takes a free-tier AWS account into a PDI CMDB:

| Lab | Subject |
|---|---|
| 0 | PDI + free AWS account, budget alarm |
| 1 | Real inventory via CloudFormation (VPC, subnet, SG, tagged EC2) |
| 2 | Install Service Graph Connector for AWS (`sn_aws_integ`), entitlement check |
| 3 | Read-only IAM user + connection record + test |
| 4 | Run imports, verify with numbers |
| 5 | IRE results, identification rules, deliberate duplicate |
| 6 | IntegrationHub ETL mappings, add a field, break one on purpose |
| 7 | CSDM application service / service instance → real CI, dependency views |
| 8 | Azure connector, multisource CMDB, reconciliation precedence |
| 9 | Drift (retag / terminate / replace) and connection monitoring |
| 10 | Troubleshooting ladder |
| 11 | Cleanup: revoke keys first, then delete stack |
| 12 | Fallback: boto3 → `/api/now/identifyreconcile` when the Store app won't install |

Engineering choices worth noting:

- **AMIs are not hardcoded.** `aws/lab-stack.yaml` resolves the image from the public SSM
  parameter `/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64`, so the
  stack works in any region and never rots. Hardcoded `ami-…` ids were written first and
  removed — they are region- and date-specific and would have shipped broken.
- **Explicit `permalink` per page.** Links use trailing-slash URLs; without explicit permalinks
  Jekyll emits `.html` paths and every lab link 404s.
- Pages deploys with `actions/jekyll-build-pages` + `deploy-pages`, `build_type=workflow`.

### Dark mode, beginner primer, integration-methods page (follow-up)

Pushed `334dbef`. Site redeployed, workflow green, all pages still 200.

- **Dark mode:** CSS custom properties with a `[data-theme="dark"]` block, a
  `prefers-color-scheme` fallback for readers who never touch the toggle, an inline head script
  that applies the stored choice before first paint (no white flash), and a header toggle that
  persists to `localStorage`.
- **Primer (`/basics/`):** ELI5 one-minute story, then plain-English explanations of AWS, Azure,
  the CMDB, CI, CI class (with a table of the classes the lab actually touches), IRE,
  IntegrationHub, CSDM and Service Graph Connector — plus an alphabetical glossary of every
  abbreviation used site-wide, in collapsible sections.
- **Integration methods (`/integration-methods/`):** states explicitly that IRE and
  IntegrationHub are separate layers, maps each lab to the layer it proves, lists the concrete
  benefits of a Service Graph Connector, and compares eight methods (SGC, custom IntegrationHub
  flow, direct IRE REST API, import sets/CSV, Discovery with a MID Server, Agent Client
  Collector, provider exports such as AWS Config, third-party sync tools).
- **First-occurrence expansions** added to all 13 lab pages, plus an ELI5 box on each.

Structure verified after deploy: CSS/JS return 200, dark selector present, toggle markup on every
page, `class="eli5"` present on each lab, primer and methods pages contain their expected
sections, and every internal link target resolves (0 missing permalinks across 16 pages).

### Dark theme verified in headless Chrome, and beginner-review fixes (commit `43e2cdf`)

**Theme audit** (`/tmp/theme_check2.js`, Playwright 1.58, Chromium): 16 pages × 2 modes =
32 page-loads. It patches `Element.prototype.setAttribute` before page scripts run, so it can
record the moment `data-theme` is applied relative to `<body>` existing and to
`first-contentful-paint`, then samples 21 element types per page and computes WCAG contrast
against the *effective* ancestor background.

- **No flash: 32/32.** `data-theme` is set ~17–23 ms in, always when `document.body === null`
  (i.e. during head parsing, before any body paint). Both the stored preference and the
  `prefers-color-scheme: dark` default resolve before body exists.
- **Contrast: 0 AA failures** across 263 sampled element/mode pairs. Lowest light-mode ratio
  5.08 (`.eli5 .label`, muted grey on note panel); lowest dark-mode ratio 7.43 — i.e. dark mode
  clears AAA (7.0) at its worst point, light clears AA (4.5) at its worst.
- **Toggle:** light → click → `dark` + `localStorage.sglab-theme=dark` + body bg `rgb(13,19,25)`;
  survives reload; second click returns to light. With `prefers-color-scheme: dark` and **no**
  stored preference the page is dark and writes nothing to storage.

**Review fixes** — the response to an external beginner review of the live site:

- Lab 0: 2026 free-tier reality (credit-based Free plan, ~6-month/credit expiry, billed public
  IPv4, monthly hour allowances) and an explicit "create → verify → stop → delete the same day"
  rule; a PDI-hibernation-mid-lab recovery procedure (wake, URL may change, re-test, re-run);
  a "get the lab files" section; a minimum-viable-success list.
- Lab 1: the CloudFormation command now states it needs the clone, and "stop the instance" is
  "immediately, not after the import".
- Lab 2: a symptom→action decision tree for the install (entitled / greyed-out / absent /
  dependency failure / empty module tree), and how to confirm the real plugin id on any release
  via `sys_store_app` + `v_plugin` + the app's Dependencies tab; Guided Setup vs SGC Central
  now says what each screen asks for instead of leaving the choice ambiguous.
- Lab 3: **leads with the narrow custom policy**, and describes what `ReadOnlyAccess` actually
  grants (every service, billing, all bucket listings) rather than recommending it; points at
  the connector's own Guided Setup template as the authoritative per-version action list.
- Lab 4: the exact four-condition success bar (one CI, `object_id` = `i-…`, connector discovery
  source, zero row-count on re-run), plus a "Processed with errors" table separating cosmetic
  field errors from rows actually dropped.
- Lab 5: direct table URLs and the import-set IRE related list, since menu paths move.
- Lab 8: marked optional and deliberately lighter than the AWS track, with `B1s` VM creation /
  deallocation steps and an Azure-specific failure table (`AuthorizationFailed` from assigning
  Reader to the app registration instead of the enterprise app, tenant mismatch, secret **ID**
  vs secret **value**, secret expiry).
- Lab 10: opens with "the first 60 minutes — the four failures that stop most people", a
  row-error interpretation table, and a table-name navigation reference that survives UI churn.
- Landing page: duplicate `<h1>` removed (title + hero), plus explicit notes that the AWS track
  assumes a recent PDI release, that the scripts live in the repo, and where to go when stuck.

Post-deploy: 16/16 pages 200, every new section grep-confirmed in the served HTML, one `<h1>`
per page, Pages run `42247459540` success.

### Verification done / not done

- Done: site build succeeded on Actions, all 14 pages return 200 with expected headings,
  YAML parses for the workflow, config and CloudFormation template (permissive loader for
  `!Ref`-style intrinsics), all three scripts compile.
- **Not done:** no script has been executed against a live ServiceNow instance or a real AWS
  account from this machine. The IRE payload shape, table names and field names follow the
  documented APIs but are unproven end to end; the first person to run Lab 4/12 should expect
  to adjust field names for their release.
