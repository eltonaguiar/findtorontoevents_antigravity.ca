# BESTIEJOB — one more hunt round, and what it says about saturation (2026-11-11)

Follow-on round to the gap-channel work. Three postings merged (`807450f`); the more useful
output is the measurement of where the remaining yield is, and two board defects found on
the way.

## What the round did

| Step | Result |
|---|---|
| Audited all 297 tracked inbox files (6,406 rows) | 1,874 platform-titled, **37 net-new** after URL + title/company dedupe |
| Curated those 37 through the gates | 16 in-window Canada; 11 foreign, 8 aged out, 2 no Canada hint |
| Manual relevance pass on the 16 | 3 usable — the rest were Agentforce/Data-360 **account executive** roles (sales) or aggregator listing pages ("63 salesforce developer jobs in Toronto") |
| LinkedIn guest wave 1 (14 queries, `f_TPR=r259200`) | 130 cards → 1 net-new (Bevertec senior architect) |
| Workday CXS (TD, Manulife, BMO, CIBC, SunLife × ServiceNow/Salesforce/ITSM) | 197 postings → 0 net-new; scotiabank/telus 422, rbc 404 |
| LinkedIn guest wave 2 (27 queries: partner firms, boutiques, staffing, product lines, French titles) | 260 cards → **0 net-new** (110 already on board, 74 off-topic, 76 sales/excluded) |

Merged (`807450f`): Bevertec senior technology architect (Mulesoft, 2026-11-10), Purolator
IT operations & CMDB analyst (2026-10-31), QuoteMachine ServiceNow developer (2026-10-30).
All three URLs returned 200 before the merge; dates come from `<time datetime>`, the
Workday `postedOn` field or the underlying inbox row.

## Finding 1 — LinkedIn is saturated for this profile

Wave 2 asked the questions the playbook calls richest (Deloitte/Accenture/KPMG/CGI/IBM,
Thirdera/GlideFast/NewRocket/Plative/NeuraFlash, Procom/TEKsystems/Akkodis, HRSD/SPM/Now
Assist/SecOps/CPQ/Revenue Cloud/Omnistudio/Copado, plus French titles) and returned **zero**
rows the board lacked. Those queries overlap heavily with what the hourly scans already run,
and the board's own coverage reflects it: 1,966 of 6,533 rows come from `ca.linkedin.com`.

The remaining yield is not in more keywords on the same engine. It is in boards with their
own inventory — Workday tenants beyond the five that answer, Phenom, Oracle Cloud, Job Bank —
which is what the gap-channel sweep already targets.

## Finding 2 — the merger drops rows when a section is malformed

`tools/jobs_merge_inbox.py` re-renders the sections it writes. Two rows that other agents had
added as **broken markdown** were silently dropped on a merge attempt:

```
### Salesforce jobs (1241)_developer / administrator / architect / consultant roles_<details>
  <summary><strong>Show 1237 postings</strong></summary>| Posted | Role | Company | ...
| 2026-11-11 | [Principle Salesforce Developer - Moneris ...] | Toronto, ON](https://...) | Workopolis Canada | Toronto |
```

The heading, the `<details>` block, the table header and the first two rows are all glued
onto one line, and the location column contains a second copy of the URL. The row parser
cannot see those rows, so any re-render of that section loses them.

Because of that, this round did **not** use the merger. It inserted with a splice that
provably touches nothing else, then verified:

* rows `6533 -> 656`,
* rows lost `0`,
* `node scripts/check_readme_sort.mjs` OK,
* `readme_job_row_guard.py` PASS (removed 0, added 1 in its table scope).

## Still broken, deliberately not touched here

The `### Salesforce jobs` and `### Other jobs` sections are still one-line-glued. Repairing
them means re-parsing ~5,400 rows from malformed text — a rewrite, not a fix, and the sort
check passes today. It should be done as its own change with a full before/after row-set
comparison, not folded into a harvest.

## Next

1. Repair the two malformed section headers, comparing the full row set before and after.
2. Make the merger refuse to write when its parsed row count differs from the raw `| 20..`
   line count — that would have caught this instead of needing a manual diff.
3. Workday tenants: keep rediscovering (scotiabank, telus, rbc all reject the guessed
   tenant/site pair), and extend the Phenom parameter search beyond the three shapes tried.
