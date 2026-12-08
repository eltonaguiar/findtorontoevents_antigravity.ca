# Row-identity quarantine: the ARBUSDT->NZDUSD=X chimera and the guard that ends the class

2026-12-08. Follow-up to `t_02df90e0` (buffy P5). Kanban card `t_e3de3c8c`.

## What was actually wrong

The card asked which pass rewrote `symbol`/`strategy`/`category` **on** the
ARBUSDT row. It did not: the direction is the reverse. Between
`0eaef0ab9f0d` (2026-12-03 09:04Z) and `2a0f737dd8fd` (10:58Z) the row was a
clean ARBUSDT pick (SHORT, entry 0.1176, TP 0.11342, SL 0.12007,
`luxalgo_confluence`, `crypto`, CRYPTO) that the resolver closed WON at
exit 0.1123 (+4.5%, correct for a short).

At `97fc7fbe78cf` the book also carried a *different* object:

```
id:          multi_asset_forex_zscore_200d_fade::NZDUSD=X::2026-12-03_0638
strategy:    forex_zscore_200d_fade
symbol:      NZDUSD=X
asset_class: CRYPTO                       <-- already wrong
reason:      "Commodity Mom+Term: 12m return=+13.4% ..."
entry_price: 1275.25   take_profit: 1323.64   exit_price: 3633.0   pnl 1.848853
```

i.e. an upstream multi-asset emitter had already welded a commodity payload
(gold-scale prices) onto a forex id/strategy/symbol and stamped it CRYPTO.

Commit `839bd29e496c` (ALPHA ENGINE 2026-12-03 11:35 UTC, the
`alpha-engine-live.yml` cycle) then appended **the ARBUSDT pick's whole field
block inside that object**. The object ended with two `id` keys; JSON is
last-wins, so the row we see is the ARBUSDT id carrying the NZDUSD=X payload and
the ARB-scale exit price. It inherited the ARBUSDT `dedup_key`
`f5b81171302aba1e`, which recomputes exactly to
`sha1("CRYPTO|battleground_luxalgo|ARBUSDT|SHORT|2026-12-01|0.12")[:16]` — that
hash is the merge weld.

`tools/build_pf_registry.py` then booked the +4.5% into
`{CRYPTO, forex_zscore_200d_fade, NZDUSD}` (fixed in `t_02df90e0` by vetoing a
CRYPTO label the symbol disproves).

## What this commit does

1. **`alpha_engine/row_identity.py`** — enforces one invariant: a row may stay in
   a closed-pick book only when the symbol embedded in its id
   (`iso_<source>_<SYMBOL>_<digits>` or `<system>::<SYMBOL>::<stamp>`) equals the
   symbol in its payload. Suffix (`=X`/`=F`), case and `-USD` vs `USDT` are
   treated as formatting; nothing else is.
2. **`tools/quarantine_row_identity_conflicts.py`** — `--dry-run` / `--apply` /
   `--restore <id>` over the 17 closed-pick books.
3. **Writers wired** so a chimera cannot re-enter:
   - `alpha_engine/outcome_resolver.py` — identity-conflicted rows are refused at
     the `dashboard_payload.json` merge and quarantined before all three
     `closed_picks.json` save paths;
   - `alpha_engine/force_close_breached.py` — before appending the stale/TP/SL sweep;
   - `alpha_engine/active_picks_sync.py` — `append_to_closed_picks_json` refuses a
     transition whose id names another symbol;
   - `alpha_engine/isolated_signal_integrator.py` — an id that no longer matches
     the pick's own symbol (a passthrough normalizer can rewrite the symbol while
     keeping the upstream id) is dropped and re-derived instead of emitted.
4. **Quarantined 6 rows** (500 -> 494 in `alpha_engine/data/closed_picks.json`),
   recorded with full payloads in
   `alpha_engine/data/row_identity_quarantine.json`:
   - `iso_battleground_luxalgo_ARBUSDT_8170007329` (this card's row; evidence above)
   - `iso_battleground_luxalgo_XRPUSDT_5308129200` -> ICPUSDT
   - `iso_battleground_luxalgo_BTCUSDT_8198077986` -> ICPUSDT
   - `iso_battleground_luxalgo_ADAUSDT_5769130675` -> LINKUSDT
   - `iso_battleground_luxalgo_STXUSDT_5950410444` -> ADAUSDT
   - `iso_regime_terminal_QQQ_924016458` -> NG=F
5. **`tests/test_row_identity_guard.py`** — 29 tests: id parsing for both shapes,
   formatting-vs-identity, the six conflict cases, allowlist, registry
   idempotency, fail-open on unknown id shapes, and a wiring pin per writer.

## Verification

- `pytest tests/test_row_identity_guard.py` -> 29 passed.
- `pytest tests/test_pf_registry_asset_class_veto.py tests/test_outcome_resolver_*.py
  tests/test_resolver_pnl_preserve.py tests/test_price_identity_quarantine.py
  tests/test_hub_flaw_audit_invariants.py tests/test_backfill_provenance.py`
  -> 115 passed, 2 pre-existing skips.
- `tools/quarantine_row_identity_conflicts.py --dry-run` after `--apply` -> 0
  conflicts across all 20 `closed_picks.json` books.
- `tools/build_pf_registry.py` (local, JSON sources only) -> no CRYPTO row whose
  symbol resolves non-crypto.
- `tools/hub_flaw_audit.py --check --trade-log docs/strategy_hub/trade_log.csv`
  -> invariants 1/3/4 PASS (the pre-existing invariant-4 gap is gone at
  `origin/main` 106785 payload trades == 106785 CSV rows).

## Left to CI

`audit_dashboard/data/pf_registry.json` is built with secrets
(`PF_REGISTRY_INCLUDE_OUTCOMES=1`, `mysql://at_pick_outcomes`), so a local rebuild
cannot reproduce it. The queued `Unified Audit Dashboard` run regenerates and
commits it; acceptance is that its `by_asset_class_strategy_symbol` carries no
`asset_class=CRYPTO` record whose symbol resolves non-crypto.
