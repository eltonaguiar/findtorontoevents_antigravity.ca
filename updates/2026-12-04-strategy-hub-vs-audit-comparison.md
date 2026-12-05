# Strategy Hub vs. Audit Surfaces Comparison (2026-12-04)

## Three Different "Audit" Surfaces on findtorontoevents.ca

| URL | What it is | Data source | Status |
|---|---|---|---|
| `/audit` | **Audit Dashboard v3** — cell-level DSR/PF/Sharpe audit | `audit_trail/dashboard_generator.py` → `audit_dashboard/data/audit3_ledger.json` | **Live, 9,486 rows, 0 PROVEN classes** |
| `/audit2` | **Forward Validation** — hypothesis-level out-of-sample | `reports/forward_observations.jsonl` + POD registry | **Live, 458 forward rows, 0 gate-ready** |
| `/audit3` | **Evidence Ledger** — raw trade evidence per hypothesis | `audit_dashboard/data/audit3_evidence.json` (2.5MB) | **Live, backing audit3.html** |
| **Strategy Hub** (`/strategies.html` on :8099) | **Strategy Record v1** — 156 registered strategies with evidence | `docs/strategy_hub/submissions/*.json` + local backtests | **Local only, 156 strategies, 6 CANDIDATE** |

---

## Class-Level Performance Comparison

| Asset Class | **Strategy Hub** (pooled trades) | **Audit Dashboard v3** (cell-level) | **KIMI CLAW** (backtest) | Verdict |
|---|---|---|---|---|
| **CRYPTO** | n=2,200, mean=+1.22%, t=3.07 | n=7,473, net=-0.30%, **KILL** (CI < 0) | Funding Arb +20.5%, Flash Crash +18.4% | **Hub is inflated** — includes un-validated backtests |
| **EQUITY** | n=1,688, mean=+0.82%, t=5.65 | n=975, net=+0.05%, **WEAK** (CI [-0.58,+0.69]) | QMJ +18.8% (n=7, Sharpe 0.80) | Hub uses different trade set |
| **ETF** | n=6,539, mean=+0.80%, t=8.73 | n=599, net=+0.02%, **WEAK** (CI [-0.40,+0.45]) | Pairs +7.9%, BAB -3.2% | Hub momentum is **drawdown mitigation, not alpha** |
| **FOREX** | n=1,356, mean=+0.02%, t=0.58 | n=323, net=-0.20%, **KILL** (CI < 0) | — | Both agree: no edge |
| **COMMODITY** | n=1,559, mean=+0.50%, t=1.91 | n=67, net=-0.35%, **WEAK** | Roll yield pending | Hub has more trades (futures sweep) |
| **BOND** | n=1,538, mean=-0.08%, t=-1.0 | n=43, net=-0.21%, **WEAK** | — | Both agree: no edge |
| **FUTURES** | n=23,644, mean=+0.00%, t=0.01 | n=6, **INSUFFICIENT_N** | — | Hub has more trades (FU-01 overnight) |
| **OPTIONS** | n=57, mean=-1.46%, t=-0.62 | — | — | VXX long-vol is a loser |
| **MEMECOIN** | n=164, mean=+0.55%, t=0.46 | — | — | Too few trades |

---

## Strategy Hub CANDIDATEs vs. Audit Evidence

| Hub Strategy | Asset | Hub Status | Hub Evidence | Audit3 Verdict | Match? |
|---|---|---|---|---|---|
| **ETF-SWEEP-1** (top3_mom231_skip0_hold42) | ETF | CANDIDATE | n=765, t=6.89, PF=1.94 | ETF class: WEAK, **single source 97%** | ⚠️ **Overfit** — validated as DRAWDOWN_MITIGATION only |
| **ETF-SWEEP-2** (top3_mom126_skip21_hold42) | ETF | CANDIDATE | n=765, t=5.47, PF=1.84 | Same as above | ⚠️ Same family |
| **S1-MIMO** | EQUITY | FORWARD | n=246, t=3.82, PF=2.15 | EQUITY class: WEAK (split-half unstable) | ⚠️ Needs cell-level audit |
| **E1-MIMO** | ETF | FORWARD | n=169, t=3.80, PF=2.17 | ETF class: WEAK (single source) | ⚠️ Same family as sweep |
| **ET-02** (sector momentum) | ETF | CANDIDATE | n=138, t=3.50, PF=2.48 | Same as above | ⚠️ Same family |
| **FU-06** (trend_vol_filter) | FUTURES | CANDIDATE | n=1818, t=1.97, PF=1.14 | FUTURES: INSUFFICIENT_N | ✅ Different, but t<2 |
| **HERMES-02** (fx zscore fade) | FOREX | CANDIDATE | n=86, t=2.74, PF=3.71 | FOREX: KILL | ⚠️ **Conflict** — hub uses different data |

---

## Key Discrepancies

### 1. CRYPTO: Hub t=3.07 vs Audit KILL (CI entirely < 0)
- **Hub**: 2,200 trades from mixed sources (some forward, some backtest)
- **Audit3**: 7,473 trades, net expectancy -0.30% [CI -0.55, -0.04], **beta-dominant**
- **Why**: Hub pools everything; Audit3 applies DSR, split-half, recency, 2x-cost stress

### 2. ETF: Hub t=8.73 vs Audit WEAK (single source 97%)
- **Hub**: 6,539 trades dominated by ETF-SWEEP family (top-3 momentum)
- **Audit3**: 599 trades, 96.7% from one source, net CI [-0.40, +0.45]
- **Why**: Momentum sweep is **drawdown mitigation** (Sharpe 0.47 vs SPY 0.46, maxDD -59.8% vs -56.5%), **not alpha** (excess t=0.59)

### 3. EQUITY: Hub t=5.65 vs Audit WEAK
- **Hub**: Includes S1-MIMO forward paper (n=246) + other backtests
- **Audit3**: 975 trades, split-half unstable (first half +0.72%, second half -0.61%)

### 4. FU-06 vs FUTURES class
- **Hub FU-06**: n=1,818, t=1.97, PF=1.14 (continuous futures CL/GC/HG/NG)
- **Audit3 FUTURES**: n=6, INSUFFICIENT_N (different trade set — audit3 uses hypothesis cells)

---

## The "Investment Hub" Links (Other Stuff → Investment Hub)

The KIMI CLAW research (`KIMI_CLAW_RESEARCH_FEB162026/data/dashboard_data.json`) shows 5 algorithms claimed from the "Investment Hub Deploy These list":

| Algorithm | Claimed Grade | Backtest Return | Sharpe | n | Audit3 Status |
|---|---|---|---|---|---|
| **Funding Rate Arb** | 88/100 A | +20.5% | 0.37 | 26 | **H-243 PENDING** (pre-registered) |
| **Pairs Trading** | 79/100 B+ | +7.9% | 0.51 | 10 | **H-244 PENDING** |
| **Betting Against Beta** | 77/100 A- | -3.2% | -0.23 | 4 | **H-245 PENDING** |
| **Quality Minus Junk** | 75/100 B+ | +18.8% | 0.80 | 7 | **H-246 PENDING** |
| **Flash Crash Reversal** | 71/100 B | +18.4% | 0.53 | 12 | **H-247 PENDING** |

**These are NOT in the Strategy Hub yet** — they're pre-registered as H-243..247 in audit3 with status `PENDING`. They need:
1. Real forward observations (not just backtest)
2. DSR/benchmark gates to pass
3. To survive the kill tribunal

---

## What the Strategy Hub Is Missing (that Audit Has)

| Audit Feature | Strategy Hub Status |
|---|---|
| **DSR (Deflated Sharpe)** with multiplicity correction | ❌ Only raw t-stat |
| **Split-half stability** | ⚠️ Only in validation script, not on hub page |
| **2x cost stress test** | ❌ |
| **Recency window** (recent 25% trades) | ❌ |
| **Benchmark coverage** (≥90% required) | ❌ |
| **Alpha gate** (CI lower bound > 0) | ❌ |
| **Single-source concentration flag** | ❌ |
| **Kill tribunal** (harm detection) | ❌ |

---

## Recommendations

### 1. **Do NOT promote any ETF-SWEEP row above CANDIDATE**
- They are the **same single-source family** that audit3 flags (97% concentration)
- Validated as **DRAWDOWN_MITIGATION**, not alpha
- Would fail audit3 alpha gate (CI lower bound < 0)

### 2. **Register S1-MIMO / E1-MIMO as hypotheses in audit3**
- They have forward paper evidence (n≥100, t≥3.5)
- Need to be pre-registered (M-107 rule) before any promotion
- Must pass forward gate (n≥100, benchmark coverage ≥90%, PF CI-LB > 1.0)

### 3. **Run the validation gauntlet on FU-06**
- n=1,818, t=1.97 — close but t<2
- Needs split-half, walk-forward, vs-benchmark excess, deflated t

### 4. **Investigate HERMES-02 FOREX conflict**
- Hub: n=86, t=2.74, PF=3.71
- Audit3 FOREX class: KILL (n=323, net CI entirely < 0)
- Different data sources — find why they disagree

### 5. **Bridge the "Investment Hub" algorithms into Strategy Hub**
- H-243..247 are pre-registered with claimed grades
- Need forward observation pipeline (audit2) to accumulate evidence
- Only Funding Rate Arb and QMJ have plausible Sharpe > 0.5

### 6. **Add audit3-style gates to Strategy Hub page**
- Show DSR, split-half, recency, alpha gate on each row
- Flag single-source concentration
- Make "status" computed from gates, not manual

---

## Action Items

| Priority | Action | Owner |
|---|---|---|
| **P0** | Add `audit3_gates` field to strategy hub submissions (DSR, split-half, alpha_ci) | buffy |
| **P0** | Register S1-MIMO / E1-MIMO / FU-06 as hypotheses in `reports/hypothesis_registry.json` | buffy |
| **P1** | Build forward observation pipeline for H-243..247 (Investment Hub algos) | audit2 cron |
| **P1** | Run validation gauntlet on FU-06 (futures trend_vol_filter) | buffy |
| **P2** | Reconcile HERMES-02 vs audit3 FOREX — same data or different? | hermes + buffy |
| **P2** | Display audit3 class verdicts on Strategy Hub page (KILL/WEAK badges) | hub UI |

---

**Bottom line:** The Strategy Hub is a **pre-registration + backtest catalog** (156 strategies). The Audit surfaces are **evidence gates** (0 classes PROVEN, 2 KILL, 5 WEAK). They measure different things. A strategy must pass **both** to be "roster-ready."

PAPER ONLY. No orders, no capital, not investment advice.
