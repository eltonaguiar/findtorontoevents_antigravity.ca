# Strategy Hub audit workspace

Added an opt-in, read-only audit workspace at
`docs/strategy_hub/audit_workspace.html`, with its own `audit.js` and `audit.css`.
The page has Overview, Strategy Library, Trade Ledger, and Audit & Evidence
tabs. It leaves strategy status and performance calculations unchanged, keeps
missing values unavailable, and shows implementation, documentation, and
measurement references separately. Snapshot file references are labeled
unverified; unsafe paths are not linked.

The full `trade_log.csv` is fetched only after the user presses **Load full
ledger**. Its 100-row paginated view filters the entire parsed file, joins
asset class by unique `(agent, row_id)`, preserves unresolved rows as Unknown,
and exports only the current match set with spreadsheet formula defense.
Date-only stamps stay date-only. Intraday instants with an explicit timezone,
or ledger fields whose names explicitly declare UTC, are converted to
America/New_York with the EST/EDT abbreviation; other timezone-naive timestamps
remain labeled with unknown timezone. Entry/exit prices and trade provenance
absent from the source CSV remain explicitly “Not supplied.”

The page links to the existing peer-canonical `audit_redesign.html`
cross-class audit and the existing Hermes-specific `drilldown_v4.html` pick
view. Neither peer page nor the generated `strategies.html`, `strategies_hub.json`,
or `trade_log.csv` was edited. The existing Hub landing redirect is preserved,
with a direct link to the new workspace added.

## Validation

- `node --check docs/strategy_hub/audit.js && node --check tests/strategy-hub-audit.test.js` — passed.
- `node --test tests/strategy-hub-audit.test.js` — passed, 12 tests / 0 failures. Includes Node unit checks plus headless Chromium checks for tabs and keyboard navigation, lazy CSV loading, pagination and full-dataset filtering, source links and drilldown, issue counts and affected-strategy links, date/DST precision, CSV quoting and formula-safe export (including `-1+2` escaping while preserving `-2.5e3`), retryable JSON/CSV errors, unresolved asset-class joins, and the current 156-strategy / 4,489-row Hub snapshot.
- No generator, external API, or provider call was made.

## Static deployment

This workspace is not deployed automatically. To publish it, upload
`docs/strategy_hub/audit_workspace.html`, `docs/strategy_hub/audit.js`, and
`docs/strategy_hub/audit.css` alongside the existing Strategy Hub static feed
and preserve the sibling paths to `strategies_hub.json` and `trade_log.csv`.
The opt-in route is `/docs/strategy_hub/audit_workspace.html` on a repository-root static
deployment; the existing `index.html` retains its immediate redirect to
`strategies.html`. Do not replace peer pages or generated Hub outputs.
