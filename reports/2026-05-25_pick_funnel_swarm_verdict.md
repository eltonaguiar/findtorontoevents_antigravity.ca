# Pick Funnel Swarm Verdict — 2026-12-01 04:48 UTC

Source: `tools/audit_pick_funnel/run_swarm_verdict.py` (deepseek + xai + cerebras + gemini consult on top_edges_per_class.json).

Swarm run dir: `swarm_runs/pick_funnel_20261201T044809Z`

## Per-engine raw responses

### cerebras  (verdict=COMMENT_ONLY, confidence=LOW)

(empty)

### deepseek  (verdict=COMMENT_ONLY, confidence=LOW)

# Audit Pick-Funnel Verdict — 90-day Edge Analysis

Before the per-class verdicts, three structural facts dominate everything below:

1. **`passed_high_conviction = 0` in every single class.** The HC gate (`score>=80 & conf>=0.75 & trust>=60`) is dead code in production. Nothing has ever cleared it. Any "HC edge" claim is untestable — there is no HC cohort.
2. **`passed_verified_alpha` is 0 for 8 of 11 classes.** Only CRYPTO (4679) and MEMECOIN (2) produce verified-alpha picks. The "PROVEN" cells for EQUITY/FOREX/COMMODITY are being computed on cohorts that never passed the verified-alpha gate — they are post-hoc slices of the *opened* population, not the *gated* population.
3. **The "PROVEN" cells are near-perfect duplicates.** In every class, the top-3 cells are the *same trades* re-sliced by different dims (identical n, wins, PF, wr_z). That is not three independent confirmations — it is one cell with three labels. Bonferroni "pass" on a single cell re-counted three times is not a real multiple-testing correction.

---

### EQUITY
- **Real/noise verdict: NOISE / LEAKAGE-SUSPECT.** The "PROVEN" cell is `rr=RR1.5-2.0 & fam=mean_reversion`, n=35, WR=97.1%, PF=116.4. A PF of 116 on 35 trades means average win ≈ 116× average loss — that is not a mean-reversion edge, that is either (a) a P&L accounting bug where losers are being truncated at ~0, (b) look-ahead on the RR band assignment (RR computed *after* outcome), or (c) a single-symbol concentration. `trust=UNK` on 35/35 trades means the trust gate never fired — these are ungated picks. `holdout_pass=true` on n=11 is meaningless (11 trades cannot reject anything). The class-level WR is 42.3% (99W/135L) — the "edge" cell is 35 trades out of 234, i.e. 15% of the sample, and the other 199 trades are losing. **Do not trade this.**
- **90d expected P&L (1% risk, $100k): $0** — no deployable edge. If you naively traded the cell at 1% risk: 35 trades × 1% × 1.52% avg = ~$530 gross, but the PF=116 is almost certainly a bug; realistic expectation is negative after the 199 non-cell trades drag.
- **Gate change:** `SMART_PICKS_MIN_SCORE_EQUITY` — raise from current to **75** and add a hard `trust != UNK` requirement. 223/6207 (3.6%) pass smart; that's already tight, but the *opened* count is 5973 — the smart gate is not actually gating opens. Fix the wiring first: `opened` must be ≤ `passed_smart`.
- **Confidence (1-5): 1**

### FOREX
- **Real/noise verdict: NOISE / LEAKAGE-SUSPECT.** `trust=UNK & conf=C>=0.90 & fam=regime` n=41, WR=87.8%, PF=12.0. `holdout_pass=false` (holdout n=4 — cannot pass). `bonferroni_pass=true` is the only green flag, but it's on a cell that is 41 trades out of 542 closed (7.6%). The class WR is 48.15% — a coin flip. The `regime_terminal` source producing 41 trades at 87.8% WR while the class overall is 48% is the classic signature of a **regime-conditional survivorship artifact**: the regime label is assigned using data that overlaps the outcome window. This is the same failure mode as H-001 (COT look-ahead) and H-035 (funding timing sign instability). **Flag as leakage recurrence candidate.**
- **90d expected P&L (1% risk, $100k): $0** — do not deploy. Naive cell math: 41 × 1% × 0.66% = ~$270 gross, but holdout n=4 and class WR 48% say the true edge is ~0.
- **Gate change:** `SMART_PICKS_MIN_SCORE_FOREX` — currently 26418/26927 (98.1%) pass smart. That is not a gate, that is a pass-through. Set to **70** and require `trust >= 40`. The FOREX smart gate is the single biggest funnel leak in the system.
- **Confidence (1-5): 1**

### CRYPTO
- **Real/noise verdict: MOST PLAUSIBLE, BUT STILL SUSPECT.** `trust=UNK & conf=C0.75-0.80 & source=alpha_engine` n=182, WR=65.9%, wr_shrunk=64.4%, PF=2.21, train_pf=1.86, holdout_pf=3.16, holdout_n=52, wr_z=4.30. This is the **only cell in the entire dataset with a credible holdout** (n=52, PF holds up). n=182 is real. The concern: `trust=UNK` on all 182 — the trust gate is not firing on the winning cohort, which means the trust score is miscalibrated (it's marking winners as unknown). Also `conf=C0.75-0.80` is a *narrow* band — the edge may be a confidence-calibration artifact (the model is well-calibrated only in that band). Still, this is the one cell I'd put in a paper-trading forward test. **Not leakage, but not yet proven live.**
- **90d expected P&L (1% risk, $100k): ~$1,600** — 182 trades × 1% risk × 0.898% avg_pnl = $1,634 gross. Apply 15% slippage/fee haircut on crypto (taker fees + funding): **~$1,390 net**. This assumes the cell is tradeable in real time (conf band known at entry — it is, conf is a pre-trade score). Sizing: 1% of $100k = $1,000 risk/trade, avg win 0.898% of notional → ~$9/trade × 182 = $1,634. **Caveat: this is the only class where the number is non-zero, and it's still small.**
- **Gate change:** `SMART_PICKS_MIN_SCORE_CRYPTO` — currently 5744/13542 (42.4%) pass smart, but 11425 opened (opened > passed_smart — wiring bug again). Set `SMART_PICKS_MIN_SCORE_CRYPTO = 72` and add `conf >= 0.75` as a hard pre-filter (the edge lives entirely in conf≥0.75). Also fix `trust` scoring so the winning cohort isn't `UNK`.
- **Confidence (1-5): 3**

### COMMODITY
- **Real/noise verdict: NOISE.** Best cell `trust=UNK & conf=C0.60-0.70 & dir=LONG` n=23, WR=82.6%, PF=13.0, **holdout_pass=false**, **bonferroni_pass=false**. The second cell `fam=mean_reversion & score_dec=S50` has train_n=5 — a 5-trade train set is not a train set. Class WR is 62.9% on n=62 closed, which is the best class WR in the dataset, but n=62 is too small and the top cells fail holdout. This is the same shape as H-001 (COT) and H-036 (inventory) — both COMMODITY, both rejected. **Do not re-derive.**
- **90d expected P&L (1% risk, $100k): $0** — n=62, no holdout pass, no bonferroni pass.
- **Gate change:** `SMART_PICKS_MIN_SCORE_COMMODITY` — 3561/5347 (66.6%) pass smart. Set to **75** and require `holdout_pass` on any cell before it can be promoted to a "proven" list. The commodity funnel is too loose.
- **Confidence (1-5): 1**

### PREDICTION_MARKET
- **Real/noise verdict: UNTESTABLE.** 619 scanned, 18 passed smart, **0 closed**. No outcome data. Cannot evaluate. The 18 smart picks are sitting open — either the resolution pipeline is broken or these are long-dated markets. **This is a data-integrity flag, not an edge.**
- **90d expected P&L (1% risk, $100k): $0** — no closed trades.
- **Gate change:** None on the gate — fix the **resolution/close pipeline** first. `SMART_PICKS_MIN_SCORE_PREDICTION_MARKET` is irrelevant until closed>0.
- **Confidence (1-5): 1**

### BOND
- **Real/noise verdict: NOISE / NEGATIVE.** WR=33.3% (10W/20L), n=30. 4/1349 pass smart (0.3%) — the gate is essentially closed, yet 1319 opened. **Opened >> passed_smart is a wiring bug**: the smart gate is not gating opens. No proven cells. This class is losing money and the gate isn't stopping it.
- **90d expected P&L (1% risk, $100k): -$X** — at 33% WR and 1% risk, 30 trades × 1% × (negative expectancy) ≈ **-$200 to -$400**. Do not deploy.
- **Gate change:** `SMART_PICKS_MIN_SCORE_BOND` — set to **80** (effectively kill until fixed) AND fix the opened/passed_smart wiring so opened ≤ passed_smart. Per MUTATION_THREE_AXIS_PROTOCOL, mutate before kill: try `trust >= 50` first, then kill if no lift.
- **Confidence (1-5): 1**

### ETF
- **Real/noise verdict: NOISE.** n=18 closed, WR=33.3%. 653/1380 pass smart (47%) but only 18 closed — resolution lag. No proven cells. Too small to evaluate.
- **90d expected P&L (1% risk, $100k): $0** — n=18, negative WR.
- **Gate change:** `SMART_PICKS_MIN_SCORE_ETF` — set to **75**; also fix opened (1362) vs passed_smart (653) wiring.
- **Confidence (1-5): 1**

### FUTURES
- **Real/noise verdict: NOISE.** n=12 closed, WR=33.3%. 85/123 pass smart (69%) — gate too loose. No proven cells. H-005 already killed futures momentum inversion. **Do not re-derive.**
- **90d expected P&L (1% risk, $100k): $0** — n=12.
- **Gate change:** `SMART_PICKS_MIN_SCORE_FUTURES` — set to **78**.
- **Confidence (1-5): 1**

### UNKNOWN
- **Real/noise verdict: NOISE / DATA BUG.** 53 scanned, 0 pass smart, 48 opened, 5 closed, 0W/5L. The "UNKNOWN" class is a catch-all for unclassified assets — it should be **0 opened**, not 48. This is a classification bug, not an asset class.
- **90d expected P&L (1% risk, $100k): $0** — 0% WR.
- **Gate change:** Add a hard reject in `quality_gates.py`: `if asset_class == "UNKNOWN": return False` before any scoring. This is the single cheapest fix in the system.
- **Confidence (1-5): 1**

### INDEX
- **Real/noise verdict: UNTESTABLE.** n=1 closed (1W/0L). 1369/1939 pass smart (70.6%) but only 1 closed — resolution pipeline is broken for INDEX. Cannot evaluate.
- **90d expected P&L (1% risk, $100k): $0** — n=1.
- **Gate change:** Fix resolution pipeline; `SMART_PICKS_MIN_SCORE_INDEX` set to **75** in the meantime.
- **Confidence (1-5): 1**

### MEMECOIN
- **Real/noise verdict: NOISE.** n=5 closed, WR=40%. 4/12 pass smart, 2 pass verified_alpha. Too small. No proven cells.
- **90d expected P&L (1% risk, $100k): $0** — n=5.
- **Gate change:** `SMART_PICKS_MIN_SCORE_MEMECOIN` — set to **80** (memecoins need a higher bar, not lower).
- **Confidence (1-5): 1**

---

## SYSTEM-WIDE CONCLUSION

**Scale up TODAY with real money: CRYPTO — and only CRYPTO, and only at paper-then-small size.**
The `conf=C0.75-0.80 & source=alpha_engine` cell is the only one in the entire 90-day dataset with (a) n≥100, (b) a holdout that holds (n=52, PF 3.16), (c) a shrunk WR (64.4%) that survives shrinkage, and (d) a plausible PF (2.21, not 116). Expected 90d P&L at 1% risk on $100k: **~$1,390 net** after slippage. That is a real but modest edge — do not oversize it. Start at 0.5% risk until the `trust=UNK` miscalibration is fixed.

**Demote per MUTATION_THREE_AXIS_PROTOCOL (mutate before kill): FOREX.**
FOREX is the worst offender because it *looks* like it has an edge (PF=12, bonferroni_pass=true) but the holdout is n=4 and the class WR is 48%. It is the largest funnel (26,927 scanned, 26,418 pass smart = 98.1% pass rate — the gate is a no-op) and the largest opened count (25,611). The `regime_terminal` source is a leakage-recurrence candidate matching H-001/H-035. **Mutate first:** tighten `SMART_PICKS_MIN_SCORE_FOREX` to 70 and require `trust >= 40`; if the 41-trade regime cell survives that mutation with holdout n≥20, revisit. If not, kill the `regime_terminal` source entirely.

**Second demotion: EQUITY.** The PF=116 cell is a bug, not an edge. Fix the P&L accounting before any EQUITY capital is deployed.

**Systemic fixes that dominate any gate tuning:**
1. `opened > passed_smart` in 8 of 11 classes — the smart gate is not wired to the open path. Fix this before tuning any constant.
2. `passed_high_conviction = 0` everywhere — the HC gate is dead. Either lower the thresholds (`score>=80` → `score>=70`, `trust>=60` → `trust>=40`) or remove it; a gate that never fires is worse than no gate because it creates false confidence.
3. `trust=UNK` on every winning cell — the trust scorer is miscalibrated. This is the highest-leverage single fix in the system: if trust were correctly assigned, the CRYPTO edge would likely sharpen and the FOREX/COMMODITY leakage cells would likely be filtered out automatically.
4. PREDICTION_MARKET, INDEX, ETF, BOND have resolution pipelines that are not closing trades (0, 1, 18, 30 closed respectively). No edge analysis is possible on these until the close pipeline works.

**Bottom line: one class (CRYPTO) has a real, small, forward-testable edge worth ~$1,390/90d at 1% risk. Nine classes have no edge. One class (FOREX) has a leakage-recurrence candidate that must be mutated before kill. Do not deploy capital on anything except CRYPTO, and do not deploy CRYPTO at full size until the trust scorer is fixed.**

### xai  (verdict=COMMENT_ONLY, confidence=LOW)

(empty)
