# Pick Funnel Swarm Verdict — 2026-12-02 04:49 UTC

Source: `tools/audit_pick_funnel/run_swarm_verdict.py` (deepseek + xai + cerebras + gemini consult on top_edges_per_class.json).

Swarm run dir: `swarm_runs/pick_funnel_20261202T044848Z`

## Per-engine raw responses

### cerebras  (verdict=COMMENT_ONLY, confidence=LOW)

(empty)

### deepseek  (verdict=COMMENT_ONLY, confidence=LOW)

# Audit Pick-Funnel Verdict — 90-day Edge Analysis

Before the per-class verdicts, three structural facts dominate everything below and I want them stated up front because they change how you should read every "PROVEN" cell:

1. **`passed_high_conviction = 0` for every single asset class.** The HC gate (`score>=80, conf>=0.75, trust>=60`) has never fired in 90 days. Every "edge" you see is a *pre-HC* edge — it lives in the Smart_Picks layer, not the HC layer. The dashboard's headline "HIGH CONVICTION" tab is empty by construction.
2. **`passed_proven = 0` everywhere.** Whatever the "PROVEN" label in the edge table means, it is *not* the same as the funnel's `passed_proven` counter. The edge table's "PROVEN" is a post-hoc Bayesian-shrunk filter on closed trades; the funnel's `passed_proven` is a live gate. They are not the same thing and the dashboard is conflating them.
3. **The funnel is leaking massively between `passed_smart` and `opened`.** COMMODITY: 3557 passed_smart → 5273 opened. FOREX: 26542 → 25737. EQUITY: 224 passed_smart → 6009 opened. That last one is the smoking gun: **96% of EQUITY trades opened never passed Smart_Picks.** Either the funnel counter is mislabeled, or `opened` includes paper/shadow trades that bypass the gate. Either way, the "edge" cells are computed on a population that is *not* the gated population. This is the single most important finding in this audit.

---

### COMMODITY
- **Real/noise verdict:** **NOISE / LEAKAGE RECURRENCE.** The only "best PF" cell is `fam=mean_reversion & score_dec=S50 & source=alpha_engine`, n=22, WR=81.8%, PF=130.0. That PF is not a real edge — it is the signature of a **zero-or-near-zero loss denominator** (a handful of tiny wins against one or two near-zero-loss trades, or a PnL field that is being clipped). `holdout_pass=false`, `bonferroni_pass=false`, train_n=8. This is exactly the shape of the [H-001] COT leakage recurrence: a small-n, single-family, single-source cell with an implausible PF. **Do not trade it.** The class-level WR of 61.2% on n=67 closed is also inside the noise band for n=67 (95% CI roughly 48–73%). No proven edge exists in COMMODITY.
- **90d expected P&L (1% risk, $100k):** **$0.** No tradeable edge. If you forced the mean_reversion/S50 cell at 1% risk on 22 trades, expected P&L is dominated by the tail of the loss distribution, not the WR — with PF=130 the loss side is unmeasurable, so any dollar estimate is fiction. Refuse to size it.
- **Gate change:** `SMART_PICKS_MIN_SCORE_COMMODITY` — raise from current value to **at least 65**, and add a hard `min_closed_trades_for_proven >= 100` guard in `quality_gates.py` so cells like n=22 can never be labeled PROVEN. The real fix is the sample-size floor, not the score.
- **Confidence (1-5):** **1**

### FOREX
- **Real/noise verdict:** **SUSPICIOUS — likely leakage or single-source concentration.** The `trust=UNK & conf=C>=0.90 & fam=regime` cell (n=41, WR=87.8%, PF=14.7) is the classic `regime_terminal` source signature. `holdout_pass=false` (holdout_n=4 — that is not a holdout, that is a rounding error). `bonferroni_pass=true` is misleading because Bonferroni on a cell with n=41 and a 4-trade holdout is not a real multiple-testing correction. **This is almost certainly the same failure mode as [H-001]:** a single source (`regime_terminal`) with a look-ahead or timestamp bug producing implausibly high WR. The class-level WR of 47.1% on n=539 decisive is the honest number, and it is a coin flip. **No proven edge.**
- **90d expected P&L (1% risk, $100k):** **$0** on the class as a whole (47% WR at typical 1:1 R:R is negative expectancy after costs). The `regime_terminal` cell, if it were real, would be worth roughly 41 trades × 1% × 0.66% avg_pnl ≈ **$2,700** — but I do not believe it is real and would not size it. Treat as $0.
- **Gate change:** `SMART_PICKS_MIN_SCORE_FOREX` — raise to **70**, and **quarantine `source=regime_terminal`** behind a `SOURCE_ALLOWLIST` in `quality_gates.py` until its timestamp handling is audited against [H-001]'s fix. The 87.8% WR on a 4-trade holdout is a red flag, not a green light.
- **Confidence (1-5):** **1**

### CRYPTO
- **Real/noise verdict:** **THE ONE PLAUSIBLY REAL EDGE — but with a caveat.** `trust=UNK & conf=C0.75-0.80 & score_dec=S50`: n=181, WR=66.3%, WR_shrunk=64.7%, PF=1.63, **holdout_pass=true** (holdout_n=57, holdout_pf=1.75), wr_z=4.39, bonferroni_pass=true. This is the only cell in the entire dataset that survives a real holdout with a real n. The caveat: the sibling cell `trust=UNK & conf=C0.75-0.80 & source=alpha_engine` has **holdout_pass=false** (holdout_pf=1.13). So the edge is *specifically* in the `score_dec=S50` slice, not in the source. That is a narrow, fragile edge — but it is the only one that clears the bar. **Treat as real-but-fragile.** Note the class-level WR of 43.3% on n=2078 is the honest baseline; the edge is a small pocket inside a losing class.
- **90d expected P&L (1% risk, $100k):** 181 trades × 1% risk × 0.559% avg_pnl = **≈ $1,012** gross. Apply 10 bps round-trip slippage on 181 trades × $1,000 notional = $181 cost. **Net ≈ $830.** If you size up to 2% risk on this cell only: **≈ $1,660 net.** This is small but real. Do not extrapolate beyond the cell.
- **Gate change:** `SMART_PICKS_MIN_SCORE_CRYPTO` — **lower** to admit more `conf=C0.75-0.80 & score_dec=S50` picks (the edge lives in the 0.75–0.80 band, which the current HC gate at conf>=0.75 barely admits and score>=80 excludes entirely). Concretely: add a **`CRYPTO_S50_EDGE_OVERRIDE`** in `quality_gates.py` that bypasses the score>=80 HC requirement for `score_dec=S50 & conf in [0.75, 0.80]`, and set `SMART_PICKS_MIN_SCORE_CRYPTO = 50` for that slice. The HC gate is currently *excluding the only real edge in the system.*
- **Confidence (1-5):** **3**

### PREDICTION_MARKET
- **Real/noise verdict:** **NO EDGE — and a data integrity problem.** 672 scanned, 18 passed_smart, **672 opened, 0 closed.** The `opened` count equals `scanned`, which means the funnel is recording every scanned market as "opened." Zero closed trades in 90 days means either (a) no resolution data is being ingested, or (b) the "opened" counter is a scan counter, not a trade counter. Either way, **no edge can be assessed.** Do not trade.
- **90d expected P&L (1% risk, $100k):** **$0** (unmeasurable — no closed trades).
- **Gate change:** Fix the funnel first. `PREDICTION_MARKET_OPENED_COUNTER` should be gated on `status=OPENED` not `status=SCANNED` in `production_scanner.py`. No score change is meaningful until the counter is honest.
- **Confidence (1-5):** **1**

### EQUITY
- **Real/noise verdict:** **LEAKAGE — DO NOT TRADE.** The `trust=UNK & rr=RR>=2.0 & fam=mean_reversion` cell (n=32, WR=96.9%, PF=101.2, holdout_pf=99.0) is the most implausible number in the entire dataset. A PF of 101 on 32 trades means the loss side is essentially zero — that is not an edge, that is a **PnL field that is being clipped, a stop-loss that is not being applied, or a look-ahead in the mean_reversion entry.** The fact that all three "top" cells are the *same 32 trades* sliced three different ways (trust, dir, source) confirms it is one cluster, not three independent edges. `bonferroni_pass=true` is meaningless when the underlying cell is a data artifact. **This is a leakage recurrence of the [H-001] pattern.** Also note the funnel leak: 224 passed_smart → 6009 opened. The edge table is computed on trades that never passed the gate.
- **90d expected P&L (1% risk, $100k):** **$0.** Refuse to size. If the PF=101 were real, 32 trades × 1% × 1.41% avg = **$451** — trivially small even in the fantasy case, which tells you the cell is not worth chasing even if it were real.
- **Gate change:** `SMART_PICKS_MIN_SCORE_EQUITY` — raise to **75**, and **add a `MAX_PF_SANITY = 20.0` guard** in `quality_gates.py` that rejects any cell with PF > 20 from the PROVEN label until manually audited. PF=101 should never reach the dashboard.
- **Confidence (1-5):** **1**

### ETF
- **Real/noise verdict:** **NO EDGE.** n=18 closed, WR=33.3%, no proven cells. Sample too small to conclude anything, but the point estimate is losing. **No edge.**
- **90d expected P&L (1% risk, $100k):** **$0** (negative expectancy at 33% WR).
- **Gate change:** `SMART_PICKS_MIN_SCORE_ETF` — raise to **70** to cut the 646→18 funnel down to a sample you can actually evaluate. The current gate is admitting 48% of scanned ETFs and closing 1.3% of them.
- **Confidence (1-5):** **1**

### BOND
- **Real/noise verdict:** **NO EDGE — actively losing.** n=35 closed, WR=28.6%, no proven cells, no best-PF cells at all. This is the worst-performing class with a meaningful sample. **No edge.**
- **90d expected P&L (1% risk, $100k):** **Negative.** At 28.6% WR and typical bond R:R, expect **≈ -$400 to -$700** over 35 trades. Do not trade.
- **Gate change:** `SMART_PICKS_MIN_SCORE_BOND` — raise to **80** (effectively disable until a real edge is found). 4 passed_smart out of 1340 scanned is already near-zero; the 1305 opened trades are bypassing the gate entirely. Fix the funnel leak first.
- **Confidence (1-5):** **1**

### FUTURES
- **Real/noise verdict:** **NO EDGE.** n=12 closed, WR=33.3%, no proven cells. Sample too small. Note [H-005] already killed the futures momentum signal — do not re-derive it.
- **90d expected P&L (1% risk, $100k):** **$0** (negative expectancy, n too small to size).
- **Gate change:** `SMART_PICKS_MIN_SCORE_FUTURES` — raise to **75**. 82 passed_smart out of 120 scanned is an 68% pass rate, which is not a gate, it is a rubber stamp.
- **Confidence (1-5):** **1**

### INDEX
- **Real/noise verdict:** **NO EDGE — n=1.** A single closed trade with a 100% WR is not an edge, it is a coin that landed heads once. 1901 opened, 1 closed — the funnel is not closing index trades at all. **No edge.**
- **90d expected P&L (1% risk, $100k):** **$0** (unmeasurable).
- **Gate change:** Fix the funnel. `INDEX_OPENED_COUNTER` should not equal `scanned - 1`. No score change is meaningful.
- **Confidence (1-5):** **1**

### MEMECOIN
- **Real/noise verdict:** **NO EDGE — n=5.** 2 wins, 3 losses. Not assessable. **No edge.**
- **90d expected P&L (1% risk, $100k):** **$0**.
- **Gate change:** None meaningful at n=5. Fold MEMECOIN into CRYPTO or disable.
- **Confidence (1-5):** **1**

### UNKNOWN
- **Real/noise verdict:** **NO EDGE — and a taxonomy bug.** 108 scanned, 0 passed_smart, 101 opened, 7 closed, WR=14.3%. The existence of an UNKNOWN class with 101 opened trades means the classifier is failing on ~1% of the universe and those trades are bypassing every gate. **No edge.**
- **90d expected P&L (1% risk, $100k):** **$0** (negative expectancy).
- **Gate change:** Add a `REJECT_UNKNOWN_CLASS = True` flag in `quality_gates.py` — UNKNOWN should never open a trade. This is a one-line fix that removes 101 un-gated trades from the book.
- **Confidence (1-5):** **1**

---

## SYSTEM-WIDE CONCLUSION

**Scale up TODAY with real money: CRYPTO — and only the `conf=C0.75-0.80 & score_dec=S50` slice.** It is the only cell in the entire 90-day dataset that survives a real holdout (n=57, holdout_pf=1.75), a real Bonferroni correction, and a real sample size (n=181). Expected net P&L at 1% risk is **≈ $830 over 90 days**, or **≈ $1,660 at 2% risk**. That is small, but it is the only honest number in this audit. Size it at 1% risk, cap at 2%, and re-audit the holdout every 30 days.

**Demote per `docs/MUTATION_THREE_AXIS_PROTOCOL.md` (mutate before kill): EQUITY.** The PF=101 cell is a leakage artifact, not an edge, and the funnel leak (224 passed_smart → 6009 opened) means the class is trading 27× more than its gate admits. Mutate first: (1) add the `MAX_PF_SANITY=20` guard, (2) fix the `opened` counter to require `passed_smart=True`, (3) re-run the edge table on the *gated* population only. If the edge survives that, promote it back. If not, kill it. **Do not kill EQUITY outright yet** — the protocol says mutate before kill, and the leakage is in the measurement, not necessarily the strategy.

**Second demotion: FOREX.** The `regime_terminal` cell is a [H-001]-shaped leakage recurrence (n=41, 4-trade holdout, PF=14.7). Quarantine the source, re-audit timestamps, and re-run. The class-level 47.1% WR is a coin flip and should not be traded at size until the source is cleared.

**The single most important fix is not a gate constant — it is the funnel counter.** `opened` must be gated on `passed_smart=True` in `production_scanner.py`. Until that is fixed, every edge table in this dashboard is computed on a population that is not the gated population, and every "PROVEN" label is suspect. Fix the counter, then re-run this audit. I expect the CRYPTO S50 edge to survive and everything else to shrink toward zero.

**Brutal summary:** 1 real edge (CRYPTO S50, ~$830/90d), 2 leakage recurrences (EQUITY PF=101, FOREX regime_terminal PF=14.7), 1 funnel integrity bug affecting every class, and 8 classes with no tradeable edge. The dashboard is currently showing you a PROVEN label on cells that are either noise or leakage, and an HC tab that has never fired. Do not scale anything except CRYPTO S50 until the funnel counter is fixed.

### xai  (verdict=COMMENT_ONLY, confidence=LOW)

(empty)
