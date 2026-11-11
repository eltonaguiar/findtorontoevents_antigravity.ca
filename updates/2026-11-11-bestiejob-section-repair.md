# BESTIEJOB — un-gluing the two collapsed section headers (2026-11-11)

The `### Salesforce jobs` and `### Other jobs` sections had been damaged by an earlier edit:
`807450f` was the last state before this repair.

## What was wrong

Two lines held an entire section preamble *plus several complete rows*:

```
### Salesforce jobs (1250)_developer / administrator / architect / consultant roles_<details>
 <summary><strong>Show 1238 postings</strong></summary>| Posted | Role | Company | Location | Source / note |
| 2026-11-11 | [Principle Salesforce Developer - Moneris …](https://…) | Toronto, ON](https://…) |
 Workopolis Canada | Toronto || 2026-11-11 | [Salesforce Developer with Java OR SQL - LTM …] | …
```

1,232 and 917 characters on one line, rows joined by `||`, and the `Other` section kept its
`|---|---|---|---|---|` separator *below* its first two rows. `ServiceNow` carried the milder
version — `<details><summary>` and the table header on one line, no separator at all.

Consequences: any tool that re-rendered a section from its parsed rows could not see the
buried ones, so a merge silently dropped them (the reason this round's insert was hand-spliced
instead of merged); and the tables did not render as tables.

## What changed

Each section is now a canonical block — heading, one `<details>` block, one table header, one
separator, one row per line, closing `</details>`:

```
### Salesforce jobs (1239)_developer / administrator / architect / consultant roles_

<details><summary><strong>Show 1239 postings</strong></summary>

| Posted | Role | Company | Location | Source / note |
|---|---|---|---|---|
| 2026-11-11 | … |
```

Counts were set to the rows actually present, which were wrong in three places:

| Section | heading before | summary before | rows actually |
|---|---|---|---|
| ServiceNow | 1099 | 1099 | 1099 |
| Salesforce | 1250 | 1238 | 1239 |
| Other | 4163 | 4208 | 4162 |

The `**N live postings**` line said 6,427 against 6,500 rows in the sections; it now reads
6,500.

## How it was verified

* **Cell-exact proof.** Rows were parsed from both the old and new file by splitting on the
  date-cell boundary (the only row delimiter, including inside glued lines) and trimming only
  the outer empty cells, then compared as multisets of `(date, cells…)`: 6,500 -> 6,500,
  **missing 0, extra 0**. A first attempt collapsed *interior* empty cells and shifted the
  columns of 4 rows that legitimately have a blank location — caught by this same comparison,
  reverted, redone preserving interior empties. Those 4 rows are the `|  |` cells still in the
  file.
* **Structure.** `|| 20` occurrences 2 -> 0; lines holding more than one dated cell 2 -> 0;
  `<details>`/`</details>` 7/7; longest line 1,232 -> 517.
* **Ordering.** `node scripts/check_readme_sort.mjs` now sees 7 tables and passes. Sorting each
  section newest-first moved rows but changed no cell; the multiset stayed equal.
* **Row-loss guard.** `readme_job_row_guard.py` PASS — removed 0, added 1, duplicate URLs
  3 -> 5. That growth is pre-existing duplicates that the extractor could not see while the
  rows were buried, not new duplication.

Pushed as `70231aa`; `git ls-remote` confirmed the advance from `807450f`.

## Left alone

Two things are content problems, not structure, and would mean rewriting thousands of rows:

* Workopolis rows encode the city twice — `| Toronto, ON](https://…) | Workopolis Canada |
  Toronto |` in the company column, so the company cell is a link artifact.
* The same URL can legitimately appear twice on the board (the guard counts 5 duplicates).
  Deduplication is a separate decision, not part of a structure repair.
