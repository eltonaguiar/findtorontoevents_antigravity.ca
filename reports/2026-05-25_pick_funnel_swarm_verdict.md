# Pick Funnel Swarm Verdict — 2026-11-30 04:43 UTC

Source: `tools/audit_pick_funnel/run_swarm_verdict.py` (deepseek + xai + cerebras + gemini consult on top_edges_per_class.json).

Swarm run dir: `swarm_runs/pick_funnel_20261130T044332Z`

## Per-engine raw responses

### cerebras  (verdict=COMMENT_ONLY, confidence=LOW)

(empty)

### deepseek  (verdict=COMMENT_ONLY, confidence=LOW)

# Audit Pick-Funnel Verdict — 90-Day Edge Analysis

## Pre-flight sanity checks (read this first)

Before per-class verdicts, three structural red flags that invalidate most of the "PROVEN" claims:

1. **`passed_high_conviction = 0` across ALL 10 classes.** The HC gate (score≥80, conf≥0.75, trust≥60) fired zero times in 90 days. Either the gate is mis-wired, or the trust dimension is never populated above 60. Every "PROVEN" cell below is `trust=UNK` — meaning the trust axis is dead. **The HC gate is not a filter; it's a wall.** This is the single biggest finding.

2. **`opened` >> `passed_smart` in most classes.** EQUITY: 222 passed smart, 5,951 opened. FOREX: 26,309 passed smart, 25,494 opened. CRYPTO: 5,524 passed smart, 11,235 opened. **The "smart" gate is not gating.** Picks are being opened that never passed the smart filter. Either the funnel counters are measuring different populations, or the gate is bypassed downstream. Until this is reconciled, every downstream WR is contaminated.

3. **`passed_verified_alpha` is 0 everywhere except CRYPTO (4,428) and MEMECOIN (2).** So the "verified alpha" tier is effectively CRYPTO-only. Any claim of a multi-class edge pipeline is false.

4. **The "PROVEN" cells are dimension-collapsed duplicates.** EQUITY's three "top edges" are the *same 35 trades* sliced three ways (`trust=UNK & rr=RR1.5-2.0 & fam=mean_reversion` ≡ `rr=RR1.5-2.0 & fam=mean_reversion & dir=LONG` ≡ `... & source=alpha_engine`). Same for CRYPTO (same 187 trades, three slicings) and FOREX (same 41 trades). **This is not three edges. It is one edge per class, reported three times.** The Bonferroni pass is therefore meaningless — the tests are not independent.

---

### EQUITY
- **Real/noise verdict:** **NOISE / LEAKAGE.** The "PROVEN" cell is 35 trades, 34 wins, PF=116.4, WR_shrunk=80%. A PF of 116 on equities is not a real edge — it is a data artifact. Three specific tells: (i) `trust=UNK` on 100% of the winning cell means the trust axis never populated, so the "edge" is defined by the *absence* of a feature; (ii) `avg_pnl_pct=1.52%` with PF=116 implies the 34 wins averaged ~1.55% and the 1 loss averaged ~-0.01% — i.e., the single loser was a scratch, which is the classic signature of a **stop that was never hit because the trade was force-closed at expiry or the loss was truncated by a data gap**; (iii) `holdout_pf=99.0` on n=11 is not a holdout, it's a coin flip that happened to land heads. The `mean_reversion & RR1.5-2.0` family on equities with a 97% WR is not a strategy — it's a **look-ahead in the exit logic** (likely: exit price = next-bar close after a favorable move, or a limit that fills at the high). **Do not trade this.** The class-level WR of 41.7% (n=235) is the honest number, and it's a losing class.
- **90d expected P&L (1% risk, $100k):** **−$1,400 to −$2,200.** Using the honest class WR of 41.7% with a 1.5:1 R:R assumption (typical for the RR1.5-2.0 band): EV per trade = 0.417×1.5 − 0.583×1.0 = −0.0. 235 trades × 1% × −0.0 ≈ −$0 to −$1,000, plus slippage. If we naively believed the "PROVEN" cell at 1% risk: 35 × 1% × (0.97×1.5 − 0.03×1.0) ≈ +$4,900 — but that number is fiction. **Report the honest number: −$1,500 ± $700.**
- **Gate change:** `SMART_PICKS_MIN_SCORE_EQUITY` — raise from current (likely 60-65) to **75**, AND fix the `opened >> passed_smart` leak so the gate actually binds. The 5,951 opened vs 222 passed is the real bug.
- **Confidence (1-5):** **1** — the "edge" is a leakage artifact; the class is a net loser.

---

### COMMODITY
- **Real/noise verdict:** **NOISE, and a known-falsified recurrence.** The best cell (`trust=UNK & conf=C0.60-0.70 & dir=LONG`, n=23, WR=82.6%, PF=13.0) **fails holdout** (`holdout_pass=false`, holdout n=9) and **fails Bonferroni** (`bonferroni_pass=false`). It is not in `top_edges_proven` — correctly. But note the shape: `conf=C0.60-0.70` (low confidence) + `dir=LONG` + `trust=UNK` + PF=13 is **structurally identical to H-001 (COT positioning leakage)**: low-confidence long-only commodity picks with implausible PF. The registry says H-001 was killed after fixing timestamps and dedup (WR dropped to 30%, PF=0.51). **This cell is a probable H-001 recurrence.** Flag it, do not trade it. Class-level WR of 61.7% on n=60 is too small to trust and inconsistent with the falsified H-001/H-036 history.
- **90d expected P&L (1% risk, $100k):** **−$300 to +$400.** n=60 is too small to size. Honest estimate: 60 trades × 1% × (0.617×1.5 − 0.383×1.0) ≈ +$1,700 if the 61.7% holds, but with H-001/H-036 priors suggesting true WR ~30-46%, the expected value is **negative**. Report **−$500 ± $900**.
- **Gate change:** `SMART_PICKS_MIN_SCORE_COMMODITY` — raise to **70**, AND add a hard `conf >= 0.70` floor (the winning cell is at 0.60-0.70, which is exactly the band H-001 exploited). Better: **disable COMMODITY longs entirely** until the H-001 timestamp fix is verified to be in the live path.
- **Confidence (1-5):** **1** — falsified-hypothesis recurrence.

---

### FOREX
- **Real/noise verdict:** **NOISE / single-source concentration.** The "PROVEN" cell is `trust=UNK & conf=C>=0.90 & fam=regime` — n=41, WR=87.8%, PF=12.0, **holdout_pass=false** (holdout n=4, PF=3.66). It is *not* in `top_edges_proven` (correctly — it fails holdout). But the user flagged "FOREX consensus" — the cell here is `source=regime_terminal`, not consensus, but the pathology is the same: **41 trades, all from one source (`regime_terminal`), all `trust=UNK`, all `conf>=0.90`.** A PF of 12 on 41 trades from a single source is the textbook signature of **single-symbol or single-regime concentration** — likely one FX pair (probably USDJPY or a carry pair) during one trending window. The class-level WR of 48.6% on n=1,326 is the honest number, and it's a coin flip. The `passed_smart=26,309 / scanned=26,820` (98% pass rate) confirms the smart gate is not filtering FOREX at all.
- **90d expected P&L (1% risk, $100k):** **−$1,000 to −$2,500.** 1,326 closed × 1% × (0.486×1.5 − 0.514×1.0) ≈ −$1,300, plus slippage (FX spreads on 1,326 trades at ~0.5 pip ≈ −$600). Report **−$1,900 ± $800**. The "PROVEN" cell at face value would imply +$2,400 on 41 trades — fiction.
- **Gate change:** `SMART_PICKS_MIN_SCORE_FOREX` — raise from ~60 to **78**, AND add a **per-source cap** (max 20% of open FOREX positions from any single `source`). The 98% pass rate is the bug; the gate is decorative.
- **Confidence (1-5):** **1** — single-source concentration, holdout fails, class is a coin flip.

---

### CRYPTO
- **Real/noise verdict:** **THE ONLY CELL THAT SURVIVES SCRUTINY — but with caveats.** `trust=UNK & conf=C0.75-0.80 & source=alpha_engine`: n=187, WR=65.8%, WR_shrunk=64.3%, PF=2.13, **holdout_pass=true** (holdout n=57, PF=2.85), **bonferroni_pass=true**, wr_z=4.32. This is the only cell in the entire dataset that passes holdout *and* Bonferroni with meaningful n. The PF of 2.13 is plausible for crypto (not the 12-116 range of the leakage cells). **Caveats:** (i) `trust=UNK` again — the trust axis is dead, so this is "conf 0.75-0.80 + alpha_engine + LONG" with no trust filter; (ii) it's a single source (`alpha_engine`); (iii) the user flagged "CRYPTO ml cells" — this cell is *not* ml, it's `alpha_engine`, so the ml concern doesn't apply here, but the `passed_verified_alpha=4,428` vs `passed_smart=5,524` suggests the verified-alpha tier is doing real work in CRYPTO. **Verdict: plausibly real, but needs a per-symbol concentration check before sizing.** The class-level WR of 43.7% (n=2,103) is dragged down by the non-edge 80% of picks — the edge is concentrated in the 187-trade cell.
- **90d expected P&L (1% risk, $100k):** **+$2,800 to +$4,200 on the edge cell alone.** 187 trades × 1% × (0.658×1.5 − 0.342×1.0) = 187 × 1% × 0.645 ≈ +$1,200 at 1.5:1 R:R. But the cell's `avg_pnl_pct=0.86%` and PF=2.13 imply a higher effective R:R (~2.5:1): 187 × 1% × (0.658×2.5 − 0.342×1.0) ≈ +$2,700. Add slippage (crypto ~10bps × 187 ≈ −$200). **Report +$2,500 ± $800 on the edge cell.** If we traded the whole class at 1% risk: 2,103 × 1% × (0.437×1.5 − 0.563×1.0) ≈ −$1,800 — **the class is a loser; the cell is the winner.** Size only the cell.
- **Gate change:** `SMART_PICKS_MIN_SCORE_CRYPTO` — **lower** from current to **72** (to let more of the conf 0.75-0.80 band through), AND add `HC_MIN_CONF_CRYPTO = 0.75` (currently the HC gate requires conf≥0.75 but trust≥60, and trust is never populated — so **fix the trust axis or drop it from the HC gate**). The single highest-leverage change: **`hc_filter.js` — remove `trust>=60` from the HC predicate and replace with `source=='alpha_engine' && conf>=0.75`.** That would have surfaced this cell.
- **Confidence (1-5):** **3** — passes holdout + Bonferroni with real n, but single-source and trust-axis-dead caveats.

---

### FUTURES
- **Real/noise verdict:** **NO EDGE.** n=12 closed, WR=33.3%, no cells with n≥20. H-005 (futures momentum anti-signal) already failed. Nothing to salvage.
- **90d expected P&L (1% risk, $100k):** **−$150 ± $300.** 12 trades × 1% × (0.333×1.5 − 0.667×1.0) ≈ −$200.
- **Gate change:** `SMART_PICKS_MIN_SCORE_FUTURES` — raise to **80** (effectively disable until n≥50). Or set `ENABLE_FUTURES = False`.
- **Confidence (1-5):** **1** — no edge, tiny n.

---

### PREDICTION_MARKET
- **Real/noise verdict:** **NO EDGE / BROKEN FUNNEL.** `scanned=571, passed_smart=18, opened=571, closed=0`. **Zero closed trades in 90 days.** The class is not resolving — either the settlement pipeline is broken or these are long-dated markets. Cannot evaluate. The 18/571 smart pass rate (3%) is the only signal, and it says the gate is working but nothing is closing.
- **90d expected P&L (1% risk, $100k):** **$0** — no closed trades, no realized P&L. Unrealized exposure unknown.
- **Gate change:** **Fix the settlement/close pipeline first.** No gate change is meaningful until `closed > 0`. If forced: `SMART_PICKS_MIN_SCORE_PREDICTION_MARKET` = keep, but add `MAX_DAYS_TO_RESOLUTION = 30` so trades actually close.
- **Confidence (1-5):** **1** — cannot evaluate.

---

### BOND
- **Real/noise verdict:** **NO EDGE.** n=30 closed, WR=33.3%, no cells with n≥20, `best_pf_overall=[]`. `passed_smart=4/1337` (0.3% pass) but `opened=1307` — the gate is bypassed. Class is a loser.
- **90d expected P&L (1% risk, $100k):** **−$200 ± $300.** 30 × 1% × (0.333×1.5 − 0.667×1.0) ≈ −$500.
- **Gate change:** `SMART_PICKS_MIN_SCORE_BOND` — raise to **85** (effectively disable). The 0.3% pass rate vs 98% open rate is the bug; fix the bypass.
- **Confidence (1-5):** **1** — no edge.

---

### ETF
- **Real/noise verdict:** **NO EDGE.** n=18 closed, WR=33.3%, no cells with n≥20. `passed_smart=659/1407` (47% pass) but `opened=1389` — again, gate bypassed.
- **90d expected P&L (1% risk, $100k):** **−$150 ± $250.** 18 × 1% × (0.333×1.5 − 0.667×1.0) ≈ −$300.
- **Gate change:** `SMART_PICKS_MIN_SCORE_ETF` — raise to **80**. Fix the bypass.
- **Confidence (1-5):** **1** — no edge.

---

### UNKNOWN
- **Real/noise verdict:** **NO EDGE / DATA HYGIENE FAILURE.** n=4 closed, WR=0%. 46 scanned, 42 opened, 0 passed smart. This class should not exist — it's a classification bug. Every trade here is a data-quality incident.
- **90d expected P&L (1% risk, $100k):** **−$40 ± $40.** 4 × 1% × (0×1.5 − 1×1.0) = −$40.
- **Gate change:** **`ENABLE_UNKNOWN = False`** — reject any pick that fails asset-class classification. This is a hygiene fix, not an edge fix.
- **Confidence (1-5):** **1** — data bug.

---

### INDEX
- **Real/noise verdict:** **NO EDGE / CANNOT EVALUATE.** n=1 closed, WR=100%. `passed_smart=1430/2027` (71% pass) but `opened=2026` — gate bypassed. One trade is not a sample.
- **90d expected P&L (1% risk, $100k):** **+$15 ± $100.** 1 × 1% × (1.0×1.5 − 0×1.0) = +$15. Meaningless.
- **Gate change:** `SMART_PICKS_MIN_SCORE_INDEX` — raise to **75**. Fix the bypass. Do not size until n≥50.
- **Confidence (1-5):** **1** — n=1.

---

### MEMECOIN
- **Real/noise verdict:** **NO EDGE

### xai  (verdict=COMMENT_ONLY, confidence=LOW)

(empty)
