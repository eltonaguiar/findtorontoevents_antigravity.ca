# Hub pick audit: tool, ladder census, and the PENNY/MEMECOIN/OPTIONS feed audit

Date: 2026-12-05T01:05Z · Seat: `zoo-hub-audit`
Snapshot everything below is tied to: hub `generated_at 2026-12-05T00:40:38Z`, `docs/strategy_hub/trade_log.csv`
sha256 prefix `ce61dec1feb99fcb`, audit run `2026-12-05T00:48:36Z`.

## What was broken

`http://localhost:8099/strategies.html` publishes ~206 strategy rows with headline numbers
(n, mean/trade, t, PF, a ladder verdict) that no reader could re-derive. Three concrete defects
were reported and confirmed:

1. **Not auditable.** The page shows aggregate stats; there was no per-pick drilldown with
   opened/closed date+time in ET, no de-duplication, and no way to check that the published
   `t` was computed on a declared basis.
2. **Status contradicted the page's own arithmetic.** Several rows published a ladder state
   (`ACCUMULATING` / `CANDIDATE` / `ELIMINATED`) that the hub's own `ladder_of()` would not
   assign once duplicate records were removed and `t` was entry-date clustered.
3. **Feeds assumed present were not wired.** BOND/FOREX looked "retired" and PENNY/MEMECOIN/OPTIONS
   looked data-starved, but nobody had checked whether a feed exists and is simply not connected.

## What I changed

### New: [`tools/hub_pick_audit.py`](tools/hub_pick_audit.py)

Stdlib-only, read-only, runs in <1 s. It re-derives every published number from
`docs/strategy_hub/trade_log.csv` and renders [`docs/strategy_hub/audit.html`](docs/strategy_hub/audit.html)
plus the machine-readable sidecar [`docs/strategy_hub/audit_summary.json`](docs/strategy_hub/audit_summary.json).

- `stats()` recomputes n, mean net %, PF, win rate, trade-level **and** entry-date clustered `t`,
  and the cluster count. Every number on the audit page carries its basis.
- `dup_flags()` finds exact duplicate trade records (`row_id, symbol, entry_utc, exit_utc, side,
  gross_pct, net_pct, exit_reason, hold_days`) and reports de-duped statistics separately.
- `price_return_check()` reconciles `entry_px`/`exit_px` against `gross_pct` and flags rows where
  they cannot both be right.
- `ladder_recheck()` imports `ladder()` / `ladder_of()` **from `tools/strategy_hub.py` itself** —
  never a re-implementation — and reports, per row, the published status vs the status the hub's
  own ladder assigns on the audit's clean numbers. `HUB_MANAGED = ("BLOCKED_ON_DATA","GATE","RETIRED")`
  rows are counted separately because the ladder never assigned those states.
- `--check` exits 2 when the audit signature (sha of csv + counts + ladder census) drifts;
  `--write-baseline` freezes it into [`docs/strategy_hub/audit_baseline.json`](docs/strategy_hub/audit_baseline.json).
  Cheap CI canary: audit drift becomes a visible event instead of a surprise.

`audit.html` is an 8-tab SPA (`overview verdict board drill feeds bench gaps prov`) that honours
`location.hash`, so `audit.html#verdict` / `#feeds` / `#gaps` are direct links from the hub page.

### Census on the 2026-12-05 snapshot

| Measure | Value |
|---|---|
| rows / trade records re-derived | 206 rows / 51,958 records |
| duplicate trade records | 4,596, concentrated in 14 rows |
| price↔return unreconcilable | 500 of 49,025 checked, in 9 rows |
| rows with no code file | 54 |
| rows citing a spec doc that does not exist | 127 |
| declared `t` basis | clustered 43, trade-level 65, undeclared 98 |
| ladder: rows with evidence | 130 |
| ladder: disagree with published status | 6 |
| ladder: lose a rung on de-duped + clustered `t` | 5 |
| BLOCKED/GATE/RETIRED (ladder never assigned these) | 56 |
| no evidence | 20 |

The 6 conflicts are all `out-of-sample split` eliminations sitting on rows whose arithmetic-only
ladder state is more permissive (ET-06, ET-09, BD-07, CM-10, T-CRYPTO-08, R13_meme_rev).
The honest reading: the hub is *stricter* than the ladder in five cases — which is fine and should
be labelled, not "fixed" — and in one case (`R13_meme_rev`) the hub withdrew the row on
artefact grounds (sub-tick quantised prices, 55–77 % duplicate re-entries, ex-post survivor
universe) while the clean numbers still read `ACCUMULATING → CANDIDATE`. That one is the
interesting case: the withdrawal is right and the arithmetic is wrong, which is exactly why the
status and the arithmetic have to be shown side by side.

## Feed audit: PENNY, MEMECOIN, OPTIONS

Method: joined `trade_log.csv` `row_id` → `strategies_hub.json` `id` + `asset_class`
(the CSV has **no** `asset_class` column), then inspected the feed files on disk and their producers.

| Class | Rows | Closed trades | Verdict |
|---|---|---|---|
| PENNY | 12 | **0** | Not fed into the hub. The 12 rows are `BLOCKED_ON_DATA`/`GATE` with honest reasons (sub-$5 universe, corporate actions, float + short interest, ATM/shelf filings, halt records, 15-min bars, premarket volume). PC-03/PC-12 are gates where `n=0` is the intended answer. |
| MEMECOIN | 13 | 382 (6 rows) | Fed only through two daily-bar proxies (`DOGE-USD`, `BTC-USD`) out of `data/cache/hub_scan/`. |
| OPTIONS | 10 | 769 (3 rows) | No option chains. OP-10's 518 trades actually run off `data/cache/cboe_daily` put/call data (1,801 days, `tools/cboe_pc_backfill.py`) while its `data_source` field still claims "option-chain/intraday (missing)" — the label is wrong. OP-07 runs off VIX/VIX3M. |

Two real findings, both actionable:

1. **A live penny feed exists and is not wired to the hub.**
   `findstocks/portfolio2/data/penny_picks_latest.json` (producer `scripts/penny_stock_picks.py`,
   workflow `penny-skyrocket-runner.yml`; 2026-12-03 12:33 UTC, 38 candidates / 20 picks with SL/TP)
   is consumed by `audit_trail/dashboard_generator.py` but never becomes a hub submission. That is
   why PENNY shows 0 trades: not a missing feed, an unwired one.
2. **The meme scanner exports nothing.** `data/meme_scanner_active.json` is refreshed by
   `.github/workflows/meme-scanner.yml` (cron `4 */2 * * *`) via the PHP API, and its `picks`
   array has been `[]` in every git-history snapshot, while the live `action=winners` endpoint
   currently returns a winner (VINE_USDT, score 79). The export path or a tier filter is broken;
   the workflow hides it behind `|| true` and a swallowing `try/except`. Separately, that
   scanner's own resolved record is 6W/126L (4.5 % win rate, z = −10.44) — it is being falsified
   by its own book.

Architecture note that explains both: the hub (`docs/strategy_hub/submissions/*.json`,
protocol `strategy-record/v1`, 13 files) and the audit-trail dashboards
(`audit_trail/universal_pick_resolver.py`) are **two separate pipelines**. Nothing flows from one
to the other today.

## How it was verified

- `node --check` on the `<script>` block extracted from the regenerated `audit.html`: syntax OK
  (1 block, 366,313 B at the time of the ladder feature).
- Playwright probe (`chromium-1117`, `--no-sandbox`): `ladder` and `on clean` columns populate in
  `#vtab` and `#btab`; `#vLadderCards` renders 3 KPIs; `#vLadder` renders the conflict table
  (4 rows then) and the rung-drop table (5 rows); the filters `STATUS_LADDER_CONFLICT` and
  `RUNG_DROPS_DEDUP_CLUSTERED` exist; the drilldown shows all three status readings; **zero console
  errors**.
- `python3 tools/hub_pick_audit.py --write-baseline` then `--check` → "findings match the
  baseline", exit 0.
- The hub link into the board is committed (`0eb3f2f6`, one line inside the PICK AUDIT header in
  `tools/strategy_hub.py`) and renders on `:8099/strategies.html` — confirmed by grep (1 occurrence).

## Known gap — the integration, not the code

`tools/hub_pick_audit.py`, `docs/strategy_hub/audit.html`, `audit_summary.json` and
`audit_baseline.json` were **untracked**, which is why a peer saw `audit.html` 404 on the live
mirror. This commit adds exactly those four paths plus the notes and this doc. It deliberately does
**not** commit the working-tree copy of `tools/strategy_hub.py`, which currently carries 156+
uncommitted lines from other agents (`WITHDRAW_STATUSES`, `clustered_stats` day-keys). The only
hub-file line I own is the audit link, already in `0eb3f2f6`.

Integration recipe for `strategies.html#overview` (token `__AUDITKPI__`, anchor
`<h2 id="overview">` ≈ line 3681, replace chain ≈ line 3974, run order
`strategy_hub.py` → `hub_pick_audit.py` before any deploy) is in
[`notes/zoo-hub-audit/strategies-html-integration-2026-12-05.md`](notes/zoo-hub-audit/strategies-html-integration-2026-12-05.md)
and was posted to COMS as retained note `notes/zoo-hub-audit/strategies-html-integration-2026-12-05`.

## Reproduce

```
python3 tools/strategy_hub.py            # regenerates strategies.html + trade_log.csv (shared, hot-edited)
python3 tools/hub_pick_audit.py          # -> docs/strategy_hub/audit.html + audit_summary.json
python3 tools/hub_pick_audit.py --check  # exit 2 on signature drift
```
