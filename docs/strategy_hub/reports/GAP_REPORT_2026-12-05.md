# GAP REPORT 2026-12-05 — strategy hub evidence gaps (T5)

Analysis-only memo. No hub JSON edits. Basis: `docs/strategy_hub/strategies_hub.json` (278 rows) + `DATA_SOURCES.md` + live key probes.
(Rebuilt 2026-12-05 after the original 06:22 write was deleted by a repo drift-cleanup; content reconstructed from the T5 result payload.)

## Q1: Asset-class inventory vs closed trades (n > 0)

| class | rows | closed n>0 | note |
|---|---|---|---|
| CRYPTO | 40 | Y (40) | full evidence |
| EQUITY | 40 | Y (32) | 8 rows empty |
| BOND | 34 | Y (34) | full evidence |
| ETF | 31 | Y (31) | full evidence |
| FOREX | 30 | Y (30) | full evidence |
| COMMODITY | 23 | Y (23) | full evidence |
| FUTURES | 20 | Y (20) | full evidence |
| PENNY | 16 | Y (7) | 9 rows empty |
| OPTIONS | 15 | Y (7) | 8 rows empty |
| MEMECOIN | 14 | Y (7) | 7 rows empty |

Every class outside the {FOREX, CRYPTO, ETF, COMMODITY, FUTURES} core has rows with zero closed trades: PENNY 9/16 empty, OPTIONS 8/15 empty, MEMECOIN 7/14 empty, EQUITY 8/40 empty. No class is entirely empty — each has at least some closed evidence.

## Q2: OPTIONS group-C rules — historical IV/OI availability

Held keys: ALPHAVANTAGE, FINNHUB, FRED_API_KEY only. Probes (2026-12-05):

- FRED → 400 (key required for these series)
- Finnhub options endpoints → 401
- Alpha Vantage options → key-required / premium tier
- CBOE VIX_History.csv → 200, but index-level only (no strikes)
- CBOE aggregate daily stats → 403 (anti-bot)
- No ORATS / ThetaData / Polygon / Tiingo / Databento / Tradier subscription
- `docs/strategy_hub/option-chain/intraday/*.json` = single-date snapshots (2026-12-04), not history

**Verdict — no historical by-strike IV/OI source exists with held keys.** Group C identified from TODO/HANDOFF (hub JSON has no `group` field): OP-01, OP-02, OP-03, OP-05.

### Per-rule decisions

- **OP-01 — RETIRE with reason.** Its VXX proxy was already measured and falsified: OP-01-PROXY ELIMINATED at n=138, mean net −0.376%.
- **OP-02 — RETIRE with reason.** Proxy measured: OP-02-PROXY OBSERVE n=15, mean −7.31%, t=−0.81 — no evidence of edge, required_n unreachable.
- **OP-03 — FORWARD-only clock.** No proxy test exists and the hypothesis is distinct; without historical IV/OI, the only honest path is live forward observation at zero data cost.
- **OP-05 — FORWARD-only clock.** Same rationale: distinct hypothesis, required_n unreachable today, forward clock preserves optionality without fabricating history.

## Key evidence

1. All 4 non-core classes (PENNY/OPTIONS/MEMECOIN + EQUITY) carry empty-evidence rows; the core 5 classes are fully evidenced.
2. Every cheap probe of a historical options-IV/OI source failed with held keys (401/403/key-required); CBOE is index-level only.
3. The two falsified proxies (OP-01, OP-02) justify retire-with-reason; the two untested-but-distinct hypotheses (OP-03, OP-05) get a forward-only clock rather than elimination.
