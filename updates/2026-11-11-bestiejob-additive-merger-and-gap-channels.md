# BESTIEJOB — additive merger, backlog flush, and the gap-channel schedule (2026-11-11)

Three follow-ups to the gap-channel hunt, all on `eltonaguiar/BESTIEJOB` main.

## 1. The merger was destroying the board

`tools/jobs_merge_inbox.py` rebuilt README from parsed rows and then applied
`--max-per-table` (default **150**), so any hand run wrote **600 rows total** and pushed
the rest into `README.BAK_*`. On 2026-11-11 that fired twice: 5,827 rows archived once,
6,011 the second time. The row-count guard caught both (nothing was pushed), but it also
meant ~290 reviewed inbox submissions could never reach the board — the merger was only
ever safe when a caller happened to pass `--max-per-table 4000+`.

**Fix (`297f861`)** — additive is now the default:

* new rows are inserted into the matching table (`### ServiceNow|Salesforce|Other jobs`)
  in date order, and the section heading + `<details>` count are bumped;
* every existing README line is preserved byte-for-byte — no re-render, no cap, no archive;
* the run refuses to write if the parsed row count would shrink;
* `--rebuild` keeps the old rewrite available, explicitly opt-in.

**Flush (`297f861`)** — with additivity in place the backlog merged: **+47 rows**, and the
older-than-window row count stayed at 0 (nothing dropped). ServiceNow roles that had been
stuck in the queue are now on the board, e.g. *ServiceNow Developer (ITSM Module) At Client
Site in Ottawa — DXC Technology (2026-11-09)*.

Verified: `README rows 6460 -> 6507`, no shrink, live feed rebuilt on the next scan.

## 2. Phenom and Oracle Cloud added (`3e98056`)

Both were probed first:

| Endpoint | Result |
|---|---|
| `jobs.rbc.com/api/jobs?keywords=…` | 500 |
| `jobs.rbc.com/api/apply/v2/jobs?domain=rbc.com&query=…` | 200, but an error envelope `{data, errorCode, errorMsg, reqData, status}` |
| `estm.fa.em2.oraclecloud.com/hcmRestApi/…/recruitingCEJobRequisitions` | 200, finder accepted, **0 requisitions** for ServiceNow |

So both channels are wired in but **report zero rather than inventing rows**: the sweep
tries several query shapes per tenant (they disagree on `query`/`keywords` and on
`domain` form) and increments `phenom-no-postings` / `oracle-no-requisitions` when a tenant
answers with nothing.

Live run after the change:

```
per-channel rows: {"workday": 11, "jobbank": 0, "workable": 2, "phenom": 0, "oracle": 0}
drops: {... "phenom-no-postings": 1, "oracle-no-requisitions": 1}
unique: 12 | already on board: 11 | NEW: 1
```

The scanner also builds its own dedupe index from the live feed when `/tmp` is empty, so it
works on a clean CI runner (`ensure_board_index`).

## 3. Schedule (`3e98056`)

`.github/workflows/gap-channels-daily.yml`, cron **`40 */6 * * *`** — every six hours, off
the hourly scan's `:00` and fresh-ca's `:25` slots so the runs do not contend. It:

1. builds `/tmp/board_urls.json` + `/tmp/board_content.json` from the live feed,
2. sweeps the 42 reachable Workday boards plus Job Bank / Workable / Phenom / Oracle,
3. writes only net-new rows to `inbox/gap-channels--<date>--v1.md`,
4. prints **only** the net-new ServiceNow/Salesforce rows and the per-channel/drop counters
   to the job summary,
5. merges through the now-additive merger and pushes (rebase-and-retry like the other scans).

## Guardrail that stays in place

The gate is title-only. The description-mention experiment on 2026-11-11 admitted 52
off-topic rows (sales managers, procurement admins, data engineers whose JDs merely list
ServiceNow) and had to be reverted in `4f0e0a8`; `hidden-title fallback = False` is verified
on main.

## Verified live

* scanner on main: `def phenom(` ✓, `def oracle(` ✓, description fallback ✗
* workflow on main: ✓, cron `40 */6 * * *`
* README rows: 6,573 (backlog merged), feed 5,340 at last rebuild

## Still open

* Phenom's RBC tenant needs a working parameter set before it can yield rows; the error
  envelope's `errorMsg` is the next thing to read.
* Oracle's ESDC tenant returned no requisitions for the keyword; other ORC tenants
  (`*.fa.*.oraclecloud.com`) need to be discovered from careers pages.
* `tools/jobs_merge_inbox.py --rebuild` remains destructive by design — CI callers still
  pass large `--max-per-table` values that are now inert under the additive default.
