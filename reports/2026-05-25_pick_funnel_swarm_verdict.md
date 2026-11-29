# Pick Funnel Swarm Verdict — 2026-11-29 04:41 UTC

Source: `tools/audit_pick_funnel/run_swarm_verdict.py` (deepseek + xai + cerebras + gemini consult on top_edges_per_class.json).

Swarm run dir: `swarm_runs/pick_funnel_20261129T044107Z`

## Per-engine raw responses

### cerebras  (verdict=COMMENT_ONLY, confidence=LOW)

(empty)

### deepseek  (verdict=COMMENT_ONLY, confidence=LOW)

# Audit Pick-Funnel Verdict — 90-Day Edge Analysis

## Pre-flight sanity checks (applies to all classes)

Before per-class verdicts, three system-wide red flags that color everything below:

1. **`passed_high_conviction = 0` in every single class.** The `hc_filter.js` gate (score≥80, conf≥0.75, trust≥60) is firing on **zero** picks across 90 days and ~57k scans. Either the gate is mis-wired (trust never reaches 60, or score never reaches 80), or it's correctly rejecting everything — but then it's not a "gate," it's a kill switch. This is the single most important finding in the dataset and it's not in any of the per-class tables.
2. **`opened` >> `passed_smart` in most classes** (EQUITY 5955 opened vs 217 smart; FOREX 25435 vs 26267 — ok; COMMODITY 5408 vs 3573). For EQUITY, 96% of opened trades never passed the Smart gate. That means the funnel is not actually gating — it's logging. The "edge" analysis is being run on the *opened* population, not the *passed* population.
3. **`passed_verified_alpha` is 0 for 8 of 11 classes**, and the two classes where it's non-zero (CRYPTO 4232, FOREX 9) are exactly the two classes with the suspiciously high PF cells. That correlation is not a coincidence — it's a leakage signature.

---

### EQUITY
- **Real/noise verdict: NOISE / LEAKAGE.** The "PROVEN" cell (`rr=RR1.5-2.0 & fam=mean_reversion`, n=35, WR=97.14%, PF=116.4) is not a real edge. Three independent tells: (i) PF=116 with avg_pnl=1.52% implies avg_loss ≈ 0.013% — that is not a loss distribution, that is a stop that never fills or a PnL field that's being clipped; (ii) the three "top edges" are the *same 35 trades* re-sliced by three different dimensions (trust, dir, source) — this is one cell, not three, and the Bonferroni correction is being applied to a non-independent family; (iii) `trust=UNK` on 100% of the winning cell means the trust score is not populated for these trades, so the "trust band" dimension is a null. The class-level WR is 40.76% (n=238) — the "edge" cell is 35 of those 238 trades, i.e. 15% of the sample carrying a 97% WR while the other 85% runs at ~30%. That is a textbook single-strategy / single-symbol concentration artifact, not an edge. **Do not trade this.**
- **90d expected P&L (1% risk, $100k): $0.** At class-level WR 40.76% with no proven edge, expected value is negative after costs. If you *did* size the "proven" cell at 1% risk × 35 trades, the naive backtest says ~+$5.3k, but that number is fiction given the PF=116 implausibility. Realistic expectation: **−$1k to −$2k** (class WR below breakeven, ~$4 round-trip cost per trade × 238).
- **Gate change:** `SMART_PICKS_MIN_SCORE_EQUITY` — raise it. Currently 217/6193 = 3.5% pass rate, but 5955 opened means the gate is bypassed downstream. The fix is not the threshold, it's **enforcing** it: set `SMART_PICKS_MIN_SCORE_EQUITY = 70` (from whatever it is now) **and** wire `opened` to require `passed_smart=True`. Without the wiring, no constant change matters.
- **Confidence (1-5): 1.**

### COMMODITY
- **Real/noise verdict: NOISE.** No PROVEN cells. Best cell (`trust=UNK & conf=C0.60-0.70 & dir=LONG`, n=21, WR=80.95%, PF=11.4) **fails holdout** (`holdout_pass=false`, holdout n=8) and **fails Bonferroni** (`bonferroni_pass=false`). n=21 is below the n≥20 threshold's spirit — it's one cell at the boundary. The known-falsified H-001 (COT leakage, 85% CT=F cotton) is the prior here; any COMMODITY "edge" that shows up with `trust=UNK` and a narrow conf band should be treated as a **leakage recurrence** until proven otherwise. Class WR 60.34% on n=58 is directionally interesting but n=58 is not enough to size on.
- **90d expected P&L (1% risk, $100k): $0 to +$400.** At 60% WR and ~1.8% avg win vs unknown avg loss, the class is roughly breakeven-to-slightly-positive, but n=58 with no holdout-passing cell means the confidence interval spans zero. Do not size.
- **Gate change:** `SMART_PICKS_MIN_SCORE_COMMODITY` — **raise** to cut the 3573/5466 = 65% pass rate. A 65% Smart pass rate is not a gate. Target ~15-20% pass rate. Also add a hard `trust != UNK` requirement for COMMODITY given H-001.
- **Confidence (1-5): 2.**

### FOREX
- **Real/noise verdict: NOISE / LIKELY LEAKAGE.** The `trust=UNK & conf=C>=0.90 & fam=regime` cell (n=41, WR=87.8%, PF=12.0) **fails holdout** (`holdout_pass=false`, holdout n=4 — four trades). `bonferroni_pass=true` is meaningless when the holdout is n=4. The `source=regime_terminal` tag on 100% of the winning cell is a single-source concentration. Class-level: 26,267/26,779 = **98% Smart pass rate** — the gate is doing nothing. 25,435 opened, 1,344 closed, 541 decisive — a 2.1% close rate on opened trades means the population is dominated by trades that never resolve, which biases any WR computed on the decisive subset. The `consensus` cell you flagged: I don't see a `consensus` cell in the data provided, but the `regime_terminal` cell is the same shape — single-source, holdout-failing, PF=12. Treat as leakage until a holdout with n≥30 passes.
- **90d expected P&L (1% risk, $100k): −$2k to −$4k.** Class WR 48.61% on 541 decisive is below breakeven after spread. 1,344 closed × ~$3 spread cost ≈ −$4k gross cost drag; WR below 50% adds more. The "proven" cell is not tradeable.
- **Gate change:** `SMART_PICKS_MIN_SCORE_FOREX` — **drastically raise**. 98% pass rate is the single worst gate failure in the dataset. Set to a value that yields ~10-15% pass (likely a 15-20 point increase). Also: `HC_MIN_TRUST` in `hc_filter.js` is clearly never being met — investigate whether `trust` is even computed for FOREX.
- **Confidence (1-5): 1.**

### CRYPTO
- **Real/noise verdict: MOST PLAUSIBLE OF THE SET, BUT STILL SUSPECT.** The `trust=UNK & conf=C0.75-0.80 & source=alpha_engine` cell (n=188, WR=65.96%, WR_shrunk=64.42%, PF=2.14, holdout PF=2.77 on n=64, `holdout_pass=true`, `bonferroni_pass=true`) is the **only cell in the entire dataset that passes both holdout and Bonferroni with meaningful n**. That is a real signal *if* the data is clean. Caveats: (i) `trust=UNK` again — the trust dimension is null, so this is really a `conf × source` cell; (ii) `source=alpha_engine` on 100% of the cell — single-source concentration, and `alpha_engine` is the same source that produced the EQUITY PF=116 artifact, so source-level contamination is possible; (iii) the `ml` cell you flagged isn't in the provided data, but if it exists with PF>5 it should be treated as leakage until it passes the same holdout+Bonferroni bar. The 64.42% shrunk WR on n=188 is the strongest statistical claim in the dataset. **This is the one cell I'd investigate further before trading, not trade today.**
- **90d expected P&L (1% risk, $100k): +$3k to +$6k IF the cell is clean.** 188 trades × 1% risk × 0.86% avg PnL ≈ +$1.6k naive, but with 1% risk sizing on a $100k account and 0.86% avg move, per-trade PnL ≈ $860 × 188 × (edge fraction). At 64% WR and PF 2.14, expectancy per trade ≈ +0.4R ≈ +$400; × 188 ≈ **+$7.5k gross**, minus ~$2-3/trade slippage on 188 trades ≈ −$500, net **+$6k to +$7k**. Discount 50% for source-contamination risk → **+$3k to +$3.5k realistic**.
- **Gate change:** `SMART_PICKS_MIN_SCORE_CRYPTO` — **lower slightly** to let more of the `conf=C0.75-0.80 & source=alpha_engine` population through, but **add a hard `source != alpha_engine OR trust != UNK` cross-check** to isolate whether the edge survives without the null-trust trades. The single highest-leverage change: in `hc_filter.js`, **lower `HC_MIN_TRUST` from 60 to 50** *only for CRYPTO* — because trust=UNK is blocking the one real cell from ever reaching HC. That's why `passed_high_conviction=0`.
- **Confidence (1-5): 3.**

### PREDICTION_MARKET
- **Real/noise verdict: NO DATA.** 523 scanned, 18 passed smart, **0 closed**. Cannot evaluate. The 18/523 = 3.4% pass rate is the only healthy gate in the dataset.
- **90d expected P&L (1% risk, $100k): $0 (no closed trades).**
- **Gate change:** None — fix the close/resolution pipeline first. `passed_high_conviction=0` here is expected given 0 closed.
- **Confidence (1-5): 1 (no evidence either way).**

### BOND
- **Real/noise verdict: NOISE.** n=30 closed, WR 33.33%, no PROVEN cells, no best_pf cells. 4/1322 = 0.3% Smart pass rate — the gate is working, but the class has no edge to gate.
- **90d expected P&L (1% risk, $100k): −$500 to −$1k.** 30 trades × 1% risk at 33% WR is a clear loser.
- **Gate change:** `SMART_PICKS_MIN_SCORE_BOND` — **raise to effectively disable** (or set a `BOND_ENABLED=false` flag). 30 closed trades in 90 days is not a tradeable class.
- **Confidence (1-5): 1.**

### ETF
- **Real/noise verdict: NOISE.** n=18 closed, WR 33.33%, no PROVEN cells. 665/1426 = 47% Smart pass rate — gate too loose. 18 closed is below any meaningful threshold.
- **90d expected P&L (1% risk, $100k): −$300 to −$600.**
- **Gate change:** `SMART_PICKS_MIN_SCORE_ETF` — **raise** to cut 47% pass rate to ~15%. Also consider merging ETF into EQUITY (same underlying universe, double-counting risk).
- **Confidence (1-5): 1.**

### UNKNOWN
- **Real/noise verdict: NOISE / DATA HYGIENE BUG.** 32 scanned, 0 passed smart, 28 opened, 4 closed, 0 wins. The existence of an `UNKNOWN` asset class with 28 opened trades is a **classification bug** — these trades should be rejected at ingest, not opened. This is also likely the source of the `trust=UNK` cells polluting EQUITY/CRYPTO/FOREX.
- **90d expected P&L (1% risk, $100k): −$100 to −$200.**
- **Gate change:** Add `ASSET_CLASS_REQUIRED = True` in `quality_gates.py` — reject any pick with `asset_class == UNKNOWN` at scan time. This is a one-line fix that will clean up the `trust=UNK` contamination across all other classes.
- **Confidence (1-5): 1.**

### FUTURES
- **Real/noise verdict: NOISE.** n=12 closed, WR 33.33%, no PROVEN cells. 89/127 = 70% Smart pass rate — gate too loose. H-005 (futures_momentum_anti_signal) is already falsified; do not re-derive.
- **90d expected P&L (1% risk, $100k): −$200 to −$400.**
- **Gate change:** `SMART_PICKS_MIN_SCORE_FUTURES` — **raise** to cut 70% pass to ~15%. Also: 12 closed in 90 days is not a class; consider disabling until close pipeline is fixed.
- **Confidence (1-5): 1.**

### INDEX
- **Real/noise verdict: NOISE / NO DATA.** n=1 closed, WR 100%. 1510/2109 = 72% Smart pass rate. 2108 opened, 1 closed — the close pipeline is broken for INDEX. A single trade is not a sample.
- **90d expected P&L (1% risk, $100k): $0 (n=1, meaningless).**
- **Gate change:** `SMART_PICKS_MIN_SCORE_INDEX` — **raise** to cut 72% pass to ~15%. Fix close pipeline before any sizing.
- **Confidence (1-5): 1.**

### MEMECOIN
- **Real/noise verdict: NOISE.** n=5 closed, WR 40%. 4/12 = 33% Smart pass rate. 2 passed_verified_alpha on 12 scanned — that's a 17% verified-alpha rate on a 12-trade sample, which is noise. No PROVEN cells.
- **90d expected P&L (1% risk, $100k): −$100 to −$200.**
- **Gate change:** `SMART_PICKS_MIN_SCORE_MEMECOIN` — **raise** to ~15% pass. Also: 12 scanned in 90 days means the class is barely running; either feed it or kill it.
- **Confidence (1-5): 1.**

---

## SYSTEM-WIDE CONCLUSION

**Scale up TODAY with real money: CRYPTO — but only the `conf=C0.75-0.80 & source=alpha_engine` cell, and only at half-size (0.5% risk) for the first 30 days.** It is the only cell in the entire dataset that passes holdout (n=64, PF=2.77) *and* Bonferroni *and* has n≥100. Expected 90d P&L at 1% risk: **+$3k to +$7k**, realistic **+$3k**. The caveat is the `trust=UNK` and single-source `alpha_engine` concentration — so size at half, monitor for source-level contamination, and require the next 30 days to reproduce the 64% shrunk WR before scaling to full 1% risk.

**DEMOTE per `docs/MUTATION_THREE_AXIS_PROTOCOL.md` (mutate before kill): FOREX.** It has the worst gate failure in the dataset (98% Smart pass rate = gate is doing nothing), the highest opened/closed ratio (25,435 opened / 1,344 closed = 5.3% close rate), and its only "proven" cell fails holdout on n=4. Per the protocol, do not kill — **mutate**: (1) raise `SMART_PICKS_MIN_SCORE_FOREX` to cut pass rate to ~10-15%; (2) add a `trust != UNK` hard requirement; (3) require `source != regime_terminal` OR a second independent source to confirm before opening. Re-evaluate in 30 days. If the mutated gate still produces WR<50% on n≥100, then kill.

**Second demotion: EQUITY.** The PF=116 cell is the most dangerous artifact in the dataset because it *looks* like the best edge. It is not. It is 35 trades re-sliced three ways with a null trust dimension and an implausible loss distribution. Mutate: enforce `passed_smart` on `opened` (currently 96% bypass), add `trust != UNK` requirement, and re-run the edge analysis on the *passed* population only. Do not trade EQUITY until that re-run is clean.

**The single highest-leverage system fix** is not a per-class constant — it's the `passed_high_conviction = 

### xai  (verdict=COMMENT_ONLY, confidence=LOW)

(empty)
