# strategies_enhanced.html — restored to a working page, falsifier state wired to real data

**Date:** 2026-12-05
**Files touched:** `docs/strategy_hub/strategies_enhanced.html`, `docs/strategy_hub/index.html`, `tools/strategy_hub.py`

## What the user observed

`strategies_enhanced.html` (mirrored at `eltonaguiar/antigravity_review_Nov192026:docs/strategies_enhanced.html`)
carries content the main board at `localhost:8099/strategies.html` does not: a filterable trade
ledger, equity curves, drawdown analysis, an in/out-of-sample split, a falsifier audit, code/config
links and CSV/JSON export of the filtered set. The two copies differ by exactly one hunk — a missing
brace — and the copy committed here held the **broken** side of that hunk.

## What was actually broken

1. **Fatal JS syntax error (page rendered nothing).** In `getLatestBarDate()` the inner
   `forEach` was never closed, so `});` stood in place of `}` + `});`. The whole inline script
   (`node --check`) failed to parse, so *every* tab was empty. This is the one-hunk difference
   against the review repo copy.
2. **`strategies_hub.json` is not valid JSON.** The artifact contains 7 bare `"pf": Infinity`
   tokens. `json.dumps` writes `Infinity` for non-finite floats by default and Python's `json.load`
   happily reads it back, so the generator never noticed — but `JSON.parse` in a browser throws
   `Unexpected token 'I'`, which aborted `loadData()` for the entire page. One sub-1-trade row
   (a profit factor whose loss total is zero) was enough to take the page down.
3. **Falsifier Audit tab lied.** `extractFalsifiers()` hardcoded `fired: false` and
   `eval_status: 'UNEVALUATED'` for all 263 rows, even though the hub publishes
   `falsifier_state` / `falsifier_reason` — 63 rows had TRIGGERED and 103 had been evaluated and
   held. The tab rendered a uniform "UNEVALUATED" wall.
4. **Trades tab threw.** `trades.sort((a,b) => a.symbol.localeCompare(b.symbol))` dies on the
   7,173 trades that carry no `symbol` (the FX rows are keyed by pair).
5. **OOS tab threw.** `filteredStrategies.forEach(...).filter(Boolean)` — `.filter` called on
   `forEach`'s `undefined` return. The function returned nothing, so the tab never rendered.
6. **Duplicate definitions.** `renderEquityStrategySelector` and `toggleEquityStrategy` are each
   defined twice in the file (identical bodies; legal JS, later definition wins). Left in place —
   see "Not changed".

## What changed

| File | Change |
|---|---|
| `strategies_enhanced.html` | Closed the missing brace in `getLatestBarDate()`. |
| `strategies_enhanced.html` | Added `parseHubJSON()` — neutralises `Infinity` / `-Infinity` / `NaN` **only in value position** (after `:`, `[` or `,`) before `JSON.parse`, so string content that merely mentions "Infinity" survives. Used for the hub payload and the optional trades payload. |
| `strategies_enhanced.html` | `extractFalsifiers()` now reads `falsifier_state` + `falsifier_reason`: `TRIGGERED` → fired/ELIMINATED, `…not triggered` → held/CANDIDATE, `unparsed` / `not evaluable` / `not applicable` → unreadable, absent → NOT EVALUATED. At-fire n / mean / t come from the row's evidence for fired rows. Filter chips map to the real states. |
| `strategies_enhanced.html` | Trade sort is null-safe; missing symbol renders `—` instead of `undefined`. |
| `strategies_enhanced.html` | `computeOOSBreakdown()` returns `filteredStrategies.map(...).filter(Boolean)`; PF and t return `null` (not `Infinity`) when the loss total or variance is zero. |
| `index.html` | Linked `strategies_enhanced.html` from the hub index so the page is reachable, not orphaned. |
| `tools/strategy_hub.py` | New `_json_finite()` helper; `strategies_hub.json` is now written as `json.dumps(_json_finite(payload), indent=2, allow_nan=False)` — non-finite floats become `null`, and any future leak raises at build time instead of publishing an artifact no browser can parse. |

## How it was verified

- `node --check` on the page's inline script: **passes** (it failed with `SyntaxError: Unexpected
  token ')'` before the brace fix).
- `python3 -c "import py_compile; py_compile.compile('tools/strategy_hub.py', doraise=True)"`: **OK**.
- `_json_finite()` unit check: `inf`/`-inf`/`NaN` → `null`, plain strings untouched, and the result
  re-parses under `allow_nan=False`.
- `parseHubJSON()` unit check: `{"a": Infinity, "b": [1, -Infinity, NaN], "c": "PF was Infinity here"}`
  → `{"a":null,"b":[1,null,null],"c":"PF was Infinity here"}`.
- Headless Chromium (Playwright) against the live `tools/serve_strategy_hub.py` on :8099, clicking
  all ten tabs. Before: banner `Failed to load data: Unexpected token 'I' … "pf": Infinity`,
  every tab `0 children`. After:

  ```
  total 263 strategies, 14 agents, 6 summary cards, no alert banner
  overview 50 | trades 100 | equity 30 | drawdown 181 | open 1 (placeholder)
  falsifiers 263 | oos 94 | regime 1 (placeholder) | code 263
  falsifier states: FIRED 63 · HELD 103 · UNREADABLE 69 · NOT EVALUATED 28
  ```

  The only remaining console entry is a handled 404 for `docs/strategy_hub/all_trades.json` (the
  file has never existed; the page falls back to extracting `evidence.trades` from the hub, which
  yields 68,281 trades).

## Not changed / still known

- **Regime Analysis** and **Open Picks** are still placeholders in the page itself: regime needs
  VIX/SMA200/ADX series it never loads, and open picks needs a live engine connection. Both say so
  on screen.
- **Duplicate function definitions** (`renderEquityStrategySelector`, `toggleEquityStrategy`) are
  harmless but dead; removing them is a cosmetic refactor, not part of this fix.
- The published `strategies_hub.json` still contains the 7 `Infinity` tokens **until the hub is
  regenerated**; the page no longer depends on that being fixed (it sanitises on read), and the
  next `tools/strategy_hub.py` run will write strict JSON.
- The review-repo copy (`antigravity_review_Nov192026:docs/strategies_enhanced.html`) still has the
  old falsifier/`Infinity` logic; it was used only as the reference for the brace fix.
