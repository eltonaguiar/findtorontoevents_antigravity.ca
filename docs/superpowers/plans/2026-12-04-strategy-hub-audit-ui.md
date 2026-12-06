# Strategy Hub Audit UI Implementation Plan

## Scope and source contract

Implement an additive, hand-maintained audit workspace at
`docs/strategy_hub/audit_workspace.html` with colocated `audit.js` and `audit.css`.
The data inputs remain the existing `strategies_hub.json` snapshot and
`trade_log.csv`; do not change the feed producer or run the Strategy Hub
generator. The existing `drilldown_v4.html` is present on the `origin/main`
baseline and is a separate, Hermes-focused seven-tab drilldown. Keep it intact
and link to it as an agent-specific companion, rather than duplicating or
replacing its gates, forward book, methodology, or verdict content.

The actual Hub JSON has root keys including `generated_at`, `status_counts`,
`class_performance`, `open_picks`, `recent_closed`, `closed_trade_count`, and
`strategies` (156 records in the inspected snapshot). Strategy records expose
`agent`, `id`, `name`, `asset_class`, `status`, `rule`, `falsifier`,
`data_source`, `cost_bps_rt`, `hold`, `required_n`, `evidence`, `source_doc`,
`code_path`, `code_url`, and related optional fields. `implementation_state`,
`code_symbol`, `source_commit`, and `test_command` are absent in the current
records, so the UI must not infer that a referenced file implements a strategy.
Show the declared implementation state if supplied; otherwise show UNKNOWN,
with no-reference and unresolved-reference details. Keep docs, implementation,
and measurement/reproducer references in separate groups; only link safe,
repo-relative paths and label their target/implementation relationship
unverified rather than claiming the remote file was checked.

The CSV has 20 fields and 4,489 rows. It has no `asset_class`, entry price, or
exit price columns; all rows resolve uniquely to a strategy via normalized
`(agent, row_id)` lookup in the JSON, but an absent/ambiguous match must remain
Unknown. It supplies `entry_utc`, `entry_et`, `exit_utc`, `exit_et`,
`hold_days`, returns, costs, exit reason, tier, TP, SL, tie-break, and
`stamp_kind`. The inspected ledger has 3,505 `date_only` rows and 984
`intraday` rows; TP/SL are blank in 4,480 rows and tie-break is blank in every
row. Display absent entry/exit prices and bracket evidence as not supplied.
Do not turn date-only normalized values into execution times.

## Implementation steps

1. Add `audit_workspace.html` as an opt-in static page with four semantic tabs
   (Overview, Strategy Library, Trade Ledger, Audit & Evidence), Overview
   initially selected, accessible tab/panel relationships, responsive layout,
   and restrained evidence-first styling inspired by Edward Tufte. Link back
   to `strategies.html` and the existing focused `drilldown_v4.html`.
2. Add `audit.js` to fetch the sibling JSON at page load, render overview and
   searchable/filterable strategy details, compute issue groups from current
   records, and keep source/document/measurement links distinct. Treat metric
   values as unavailable when missing or non-numeric. Render all external
   record data as text, validate source references before creating links, and
   expose JSON failures with a retry action.
3. Implement a robust quoted/multiline CSV parser and load the ledger only
   after the explicit “Load full ledger” action. Resolve asset class from the
   normalized strategy key, preserve Unknown when unresolved, filter the full
   parsed dataset, show 100 rows per page, and export only matching rows with
   formula-injection defense. Show loading/error/retry states and keep the
   original full CSV download available. Render date-only values as dates;
   format actual timestamps in `America/New_York` with EST/EDT; expose missing
   price, TP/SL, tie-break, and provenance fields as not supplied.
4. Link to the peer-canonical `audit_redesign.html` cross-class audit and the
   Hermes-specific `drilldown_v4.html` from the additive workspace; preserve
   both files and their content. Add a visible link to the new audit workspace
   on the existing small, non-generated `docs/strategy_hub/index.html` landing
   page without changing its current redirect to the generated strategy listing.
5. Add focused `node:test` and browser coverage for CSV quoting/newlines,
   complete-dataset filtering/export, formula injection, asset-class resolution,
   date-only versus DST timestamp display, safe/missing source links,
   lazy loading, tab keyboard behavior, strategy drilldown, pagination, and
   JSON/CSV retryable error states.
6. Add `updates/2026-12-04-strategy-hub-audit-ui.md` with the change summary,
   exact validation commands/results, and static deployment instructions.

## Boundaries and verification

- Do not edit `tools/strategy_hub.py`, generated `strategies.html`,
  `strategies_hub.json`, `trade_log.csv`, or `drilldown_v4.html`.
- Do not change metric/status calculations, invent fills, claim profitability,
  add packages, call APIs/providers, or run generators.
- Validate the JavaScript with `node --check`; run focused Node tests with
  `node --test`; run the focused browser test with the repository Playwright
  dependency when the available browser runtime permits. Inspect the final
  worktree diff and ensure all changes are confined to the plan, audit UI,
  focused tests, safe landing link, and update note.
