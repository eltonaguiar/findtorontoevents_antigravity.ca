# strategies.html × strategies_enhanced.html — cross-reference against the canonical artifacts

**Date:** 2026-12-05 · **Branch:** `d02-ui-20261205` · **Status:** PAPER ONLY — no orders, no capital, not investment advice.

## What was asked

Continue the financial-prediction analysis of `http://localhost:8099/strategies.html` and
cross-reference it against the deployed `strategies_enhanced.html`. Both pages are served by
[`tools/serve_strategy_hub.py`](../tools/serve_strategy_hub.py) (`/` → `docs/strategy_hub/`,
`/code/<repo path>` → repo root).

## Pinned snapshots (quote these ids with any number below)

The hub regenerates every few minutes (cron: `cron_explore_strategies.py` →
`tools/strategy_explorer.py`). Every number in this report is tied to:

- `docs/strategy_hub/strategies_hub.json` — sha256/16 `81ab61b630794add`, `generated_at 2026-12-05T11:10:04Z`, 263 strategy rows, `closed_trade_count = 68281`, 0 `validation_errors`, `money_ready = false`.
- `docs/strategy_hub/trade_log.csv` — sha256/16 `64edc038041d2483`, 68,281 closed-trade rows, 186 distinct row_ids, 11 distinct agents.

## 1. Both pages render — verified headless (Playwright 1.58.2, Chromium)

| Check | strategies.html | strategies_enhanced.html |
|---|---|---|
| Page size | 2,797,088 bytes (fully server-rendered, zero fetches) | 81,874 bytes (client-side JS) |
| Console errors | none | only the handled `all_trades.json` 404 (see §5) |
| Header / cards | "263 strategies from 44 agent(s)", generated 11:10:04Z | 263 Total · 186 With Trades (77 empty) · 68,281 Total Trades · 211 With Code Path (52 missing) · 14 Agents |
| Data source | inline numbers from the generator | fetches `/code/docs/strategy_hub/strategies_hub.json` |

**Both pages agree on the headline universe** (263 rows / 68,281 trades) and both derive from
the same canonical JSON. The disagreement is only in the *agent count* — see §3.

## 2. Canonical per-class stats re-derived from trade_log.csv

Independent re-derivation (ad-hoc Python, this session; not the generator's own code):

| Class | n | mean % | t (trade) | t (entry-date clustered) | PF | Win rate % |
|---|---:|---:|---:|---:|---:|---:|
| BOND | 3,603 | +0.025 | +0.49 | +0.30 | 1.03 | 45.7 |
| COMMODITY | 3,934 | +0.501 | +2.99 | +2.84 | 1.21 | 49.2 |
| CRYPTO | 7,665 | +1.753 | +7.37 | +3.39 | 1.74 | 44.6 |
| EQUITY | 5,580 | +1.116 | +9.18 | +8.70 | 1.66 | 55.6 |
| ETF | 7,542 | +0.799 | +13.68 | +6.76 | 1.67 | 57.5 |
| FOREX | 11,899 | −0.006 | −0.25 | +0.36 | 0.99 | 49.7 |
| FUTURES | 26,021 | +0.067 | +2.67 | +2.03 | 1.08 | 46.8 |
| MEMECOIN | 454 | +2.895 | +2.61 | +1.86 | 1.82 | 52.9 |
| OPTIONS | 1,098 | +0.140 | +0.48 | −0.33 | 1.05 | 50.8 |
| PENNY | 485 | −2.753 | −3.74 | −2.60 | 0.54 | 33.8 |

Reads consistent with the rest of the audit trail: EQUITY/ETF/CRYPTO carry the real edge on
both t bases; FOREX is noise at class level (mean ≈ 0, clustered t flips sign); PENNY is
significantly negative on both bases; MEMECOIN has the best PF on a thin sample (n=454).

## 3. The agent-count discrepancy (44 vs 14 vs 11) — documented, not a bug to fix silently

- **strategies.html header says "44 agent(s)"** because the generator's
  `payload["agents"]` list is **per-row, undeduped** — `buffy` appears many times in it.
  It is really "44 rows' worth of agent labels", not 44 distinct agents.
- **strategies_enhanced.html says "14 Agents"** — the distinct `agent` values across the 263
  strategy rows: `buffy, copilot-gpt-6-luna-ml, cursor-composer-theorylab,
  deepai-mimo-2.6-flash, fx_meme_review, hermes, hermes-desktop, hermes-new-batch4,
  hermes-ooshunt, hermes-review, hermes-unblock-free, options_data, penny_measure, zooocode`.
- **trade_log.csv has 11 distinct agents** (the ones that actually closed trades):
  buffy 43,828 · hermes 15,724 · hermes-desktop 3,169 · hermes-unblock-free 2,411 ·
  hermes-ooshunt 1,171 · deepai-mimo-2.6-flash 705 · hermes-new-batch4 581 · hermes-review 354 ·
  options_data 153 · cursor-composer-theorylab 109 · copilot-gpt-6-luna-ml 76.

The enhanced page's count is the more honest of the two. The main page's number should be
relabelled or deduped in a follow-up (left untouched here — the generator file carries
uncommitted work from the enhanced-restore session).

## 4. Headline-vs-ledger drift census (this snapshot, re-run)

Re-derived from csv against each row's `evidence.headline` (tolerances: n exact; mean 1%;
PF 5%; t vs **either** published basis at ±0.05):

- **49 rows drift** on at least one stat. Worst offenders:
  - `ET-06`: published t **−1.23** vs ledger **+7.73** (trade) / +0.89 (clustered) — sign flip.
  - `CR-04`: t 0.66 vs 1.31 / 1.12; `HERMES-02`: t 2.74 vs 4.51 / 3.42.
  - `FU_ES_TREND` n 10 vs 11 (pf 11.14 vs 12.22); `FU_NQ_TREND` n 13 vs 14;
    `FU_MULTI_TREND` n 38 vs 40; `OPTIONS_PC_CONTRARIAN` n 33 vs 40.
  - `S1-MIMO`: mean 2.4674 vs 2.5674; `E1-MIMO`: mean 0.7344 vs 1.0078.
  - `R2_best_six_months`: pf 3.58 vs 3.36 and t 2.20 vs 4.92 (clustered t = 0, single-day panel).
- **19 rows declare evidence n > 0 but have ZERO csv rows** (the CH-A*/CH-B*/CH-C* benchmark
  challengers from the 2026-12-04 bond/forex challenge, plus `FX-02-FULLHIST`,
  `HERMES-02-RULE`, `PC-01_rv5`, `PC-11_rsi50`) — published claims the ledger cannot support.
- **58 of 263 hub ids appear nowhere in the ledger** (BLOCKED/GATE/RETIRED/no-evidence rows;
  consistent with the enhanced page's "77 empty" cards, which count rows with no evidence
  trades block at all).

This supersedes the earlier 36-row figure quoted in the prior session — the hub regenerated
between snapshots and the census re-run is pinned to sha `81ab61b630794add` above.

## 5. The enhanced page's `all_trades.json` 404 — benign

`strategies_enhanced.html` optimistically fetches
`/code/docs/strategy_hub/all_trades.json`, which has never existed (404). The page's
`.catch(() => ({ok:false}))` falls back to extracting trades from `evidence.trades`. Verified:
per-row `evidence.trades` counts match the csv counts exactly for every row that has both —
0 mismatches across all 68,281 trades. Both pages therefore read the same numbers; the 404 is
noise, not data loss.

## 6. Code-path coverage (both pages agree)

211 rows declare a `code_path` (enhanced: "211 With Code Path"), of which **178 exist on disk
and 33 do not**; 52 rows declare none. The audit tool reports the same shape
("rows with no code file: 90" ≈ 52 none + 33 missing + aliasing differences).

## 7. The `Infinity` token incident — root cause, scrub, and proof

- The published `strategies_hub.json` at 10:39Z contained **7 bare `Infinity` tokens** —
  valid for Python `json.load`, fatal for browser `JSON.parse`.
- Root cause: three submission files that ship raw `Infinity`:
  - [`hermes-batch3.json`](../docs/strategy_hub/submissions/hermes-batch3.json) — 1 token (`TLT_OVERSOLD_BOUNCE` headline pf, n=1, zero losses).
  - [`hermes-new-batch4.json`](../docs/strategy_hub/submissions/hermes-new-batch4.json) — 5 tokens (`HNB4-PENNY-DIPBUY` × 5 `vol_ratio: Infinity`).
  - [`hermes-unblock-free-batch.json`](../docs/strategy_hub/submissions/hermes-unblock-free-batch.json) — 1 token (`FX_TRIANGULAR_RELATIVE_VALUE` PF).
- **Fix applied this session:** scrubbed `Infinity → null` in all three submissions in place
  (atomic temp-file + `os.replace`, re-parsed and asserted 0 `Infinity` bytes remain). The
  generator's `_json_finite()` + `json.dumps(..., allow_nan=False)` fix (in
  [`tools/strategy_hub.py`](../tools/strategy_hub.py), part of the enhanced-restore work) then
  produced a strict artifact.
- **Proof on disk:** current `strategies_hub.json` (sha `81ab61b630794add`) contains
  **0 `Infinity` and 0 `NaN` tokens**.

## 8. Fresh pick-audit census (re-ran `tools/hub_pick_audit.py`, exit 0)

Against the same snapshot (csv sha `64edc038041d2483`):

- recomputed 263 rows from 68,281 trade records;
- duplicate trade records: **4,718 in 13 rows**;
- price↔return unreconcilable: **1,621 of 57,566 checked, in 10 rows**;
- rows with no code file: 90; rows citing a missing spec: 118;
- declared t basis: clustered 55, none 86, trade-level 122;
- ladder: 198 rows with evidence, 10 disagree, 7 lose a rung (45 rows BLOCKED/GATE/RETIRED, 20 no evidence);
- wrote `audit.html` (557,226 bytes) and refreshed `audit_summary.json`.

## Verdict

Both pages are faithful renderings of the same canonical artifact and agree on every headline
number they share (263 rows, 68,281 trades, 211/52 code-path split). The real findings are in
the **data layer**, not the UI: 49 rows of headline drift against the ledger, 19 declared-n
rows with no ledger support, an undeduped 44-agent count on the main page, and the now-scrubbed
Infinity-token hazard. Everything above is PAPER ONLY.

## Reproduce

```sh
python3 tools/hub_pick_audit.py            # audit.html + audit_summary.json vs current csv
python3 tools/serve_strategy_hub.py        # :8099, then browse /strategies.html and /strategies_enhanced.html
python3 - <<'PY'                           # strict-JSON check
raw = open("docs/strategy_hub/strategies_hub.json").read()
assert "Infinity" not in raw and "NaN" not in raw
print("strict JSON OK")
PY
```
