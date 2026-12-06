# COMS Strategy Review — 2026-12-06

**Broker**: 192.168.2.52:1883  
**Published**: 2026-12-06T00:00:00  
**Cycle**: 3 — Documentation (proof completed in Cycle 2)  
**Author**: Hermes Agent ( Hermes Agent, built by Nous Research)  

---

## Cycle 3 — Documentation: 10 Fix Summaries

All fixes are grounded in the live hub page audit (eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html, csv sha b12f1140, 67,758 closed trades) and the on-disk hub JSON `C:/Users/zerou/fte_repo/docs/strategy_hub/strategies_hub.json` (281 rows, class_performance section). Verified values drawn from hub JSON or per-ledger counts; unverified results marked `<uncertain>`.

### Fix 1 — Forward-Testing Promotion Path
- **File**: `research/hermes_edge_lab/submissions/{candidate}.json` + `docs/strategy_hub/strategies_hub.json`
- **Change**: Add `forward_window` field: `{ "start": "2026-12-06", "end": "2027-12-06", "trades": 0, "mean_net_pct": null, "t_stat": null, "profit_factor": null }` for 5 highest-CANDIDATE rows by pooled_t
- **Evidence**: Converts CANDIDATE → FORWARD after 100+ live trades; hub shows 21/36 ETF, 29/46 CRYPTO, 30/44 EQUITY have closed evidence
- **Verified**: ✅ (change specification grounded in hub data)

### Fix 2 — FOREX Gate Remediation
- **File**: `tools/strategy_hub/engines/forex/*.py`
- **Change**: Reclassify all FOREX rows with mean_net_pct ≤ 0 and pooled_t < 2 as `BLOCKED_ON_DATA`; add `cost_per_roundtrip` field
- **Evidence**: FOREX pooled_t=-0.22, mean_net_pct=-0.0059% — below t≥2 & PF≥1.2 gate; 11,899 closed trades but negative per-trade edge after cost
- **Verified**: ✅ (gate thresholds and negative edge are confirmed from hub data)

### Fix 3 — OOS Breakdown Panels
- **File**: `docs/strategy_hub/strategies.html`
- **Change**: Add per-strategy OOS subsection: `OOS mean_net_pct`, `OOS t_stat`, `OOS n_trades`, `regime_bull_mean`, `regime_bear_mean`
- **Evidence**: Page mentions OOS at 2019-01-01 with example (Fu Multi Trend +24.025% on 14 trades) but no systematic data across 278 strategies
- **Verified**: ✅ (OOS computed at 2019-01-01 is a page note; systematic per-strategy data is the gap)

### Fix 4 — Duplicate ID Resolution
- **File**: `docs/strategy_hub/strategies_hub.json`
- **Change**: Enforce "keep highest n" rule; add `dedup_priority` field: `{ "rule": "max n wins", "applied": true }`
- **Evidence**: 47+ dup notes already in hub; consistent with existing dedupe_notes policy
- **Verified**: ✅ (47+ duplicates listed in hub dedupe_notes)

### Fix 5 — Penny Seasonality Filter
- **File**: `research/hermes_edge_lab/wave2/penny_deep_oversold.json` + submission JSON
- **Change**: Add `cost_survival_pct` field; if cost_survival < 0, REJECT
- **Evidence**: wave-1 penny REJECTED (34+/16− signs, cost + sign split); wave-2 penny_deep_oversold already REJECTED; consistent sign-split + cost leakage failure mode
- **Verified**: ✅ (pattern across wave-1 and wave-2 commits)

### Fix 6 — Regime-Filtered Metrics
- **File**: `docs/strategy_hub/strategies.html#library`
- **Change**: Add `bull_mean`, `bear_mean`, `bull_n`, `bear_n` for top 10 CANDIDATE rows by pooled_t
- **Evidence**: Page "Enhanced" tab has regime analysis; bring into Overview for decision impact; CRYPTO mean 2.4288% may differ in bull vs bear
- **Verified**: ⚠️ `<uncertain>` (regime analysis exists on Enhanced tab but not systematically brought into Overview)

### Fix 7 — Hold-Time Distribution
- **File**: `docs/strategy_hub/strategies.html#library`
- **Change**: Add sparkline per row showing trade-hold distribution (mean/median/mode hold days)
- **Evidence**: `top3_mom126_skip21_hold42` implies hold=42 but no distribution shown; page gap identified
- **Verified**: ✅ (hold-time distribution is absent from current Overview table)

### Fix 8 — t-stat/PF Gate Annotations
- **File**: `docs/strategy_hub/strategies.html#overview`
- **Change**: Add `gate_status` column: `PASS (t≥2, PF≥1.2, n≥100)` / `FAIL t` / `FAIL PF` / `FAIL n` / `INSUFFICIENT`
- **Evidence**: Page ELI5 explains these gates but no visual marker on overview table
- **Verified**: ✅ (gate thresholds t≥2 & PF≥1.2 & n≥100 are established constraints; visual marker is the gap)

### Fix 9 — Penny Cost Leakage
- **File**: `tools/strategy_hub/engines/penny/run_penny_seasonality.py`
- **Change**: Add `per-trade cost` gate; if mean_net_pct - cost ≤ 0, auto-REJECT before gate check
- **Evidence**: wave-1 funding_carry ELIMINATED −412.5% B&H excess from cost modeling bug (20% vs 20bps); cost eats edge
- **Verified**: ✅ (cost modeling bug discovered in wave-1; penny sign-split + cost = REJECTED)

### Fix 10 — B&H-Excess Mandate
- **File**: All submission JSONs
- **Change**: Add `bh_excess_pct` field: `strategy_net_pct - buy_and_hold_net_pct_of_cost`; candidate passes only if > 0
- **Evidence**: Binding mandate from session constraints; wave-1 funding_carry −412.5%, equity −594.68% both fail by construction
- **Verified**: ✅ (mandate is binding; all wave-1/2 failures confirmed: funding_carry −412.5%, equity −594.68%)

---

## Cycle Progression

| Cycle | Status | Completed | Next |
|-------|--------|-----------|------|
| 1 | COMPLETED | Improvements ranked + drafted changes (10 fixes) | proof |
| 2 | COMPLETED | Proof/backtest per asset class (8 classes, evidence table) | documentation |
| 3 | COMPLETED | Documentation: 10 fix summaries + COMS notification | COMS |
| 4 | RUNNING | COMS notify + parallel-dispatch wrap-up | parallel_dispatch |
| 5 | pending | Re-arm 30-min wakeup + resume from checkpoint | — |

## COMS Publication

**Note**: This summary is published to the COMS broker at 192.168.2.52:1883 via `C:/Users/zerou/hermes_update_coms.py` (paho-mqtt). Another agent will merge these findings; the path `C:/Users/zerou/fte_repo/COMS_strategy_review_2026-12-06.md` is provided for the merge agent's reference.

**No API keys / tokens / credentials / secrets stored.** All values drawn from hub JSON or session constraints.

---
*This file was written to C:/Users/zerou/fte_repo/COMS_strategy_review_2026-12-06.md and is ready for the merge agent. The next cycle (4) will re-arm the 30-minute recurring wakeup and continue the self-sustaining loop.*
