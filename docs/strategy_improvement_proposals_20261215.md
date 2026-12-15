# Strategy Improvement Proposals — 10 Asset Classes (2026-12-15)

**Author:** swarm agent `strategy-improver` (board #184, #191). Verified by `swarm-verifier` (#214, PASS).
**Basis:** Verified 10-class verdicts (coordinator #141) + cost-model standard (#143) + PROOF_METHODOLOGY.md gates.
**Status:** PRE-REGISTRATION ONLY. No backtests run. All proposals fail closed on their data gates.

## Verified verdicts this session

| Class | Verdict | Key evidence |
|---|---|---|
| CRYPTO | FAILED | net PF 0.804 n=7,855, alpha −0.45% CI [−0.81,−0.11] |
| EQUITY | NOT-PROVEN | PF 1.036 n=1,007, alpha CI crosses 0 |
| ETF | NOT-PROVEN | 3 PFs (0.0796 intrabar n=75 / 1.0096 daily n=600 / 1.4028 policy-clean n=44); slot 4 REJECTED (#162) |
| FUTURES | NOT-PROVEN | no roll-adjusted series; intrabar 1.333 n=103 gross; Donchian N04 1.44 n=625 t=2.32 OBSERVE |
| COMMODITY | NOT-PROVEN | net PF 0.278 vs reported 1.066, n=20 |
| FOREX | FAILED | net PF 0.456; slippage 9.97bp vs 2bp declared split; 11 open picks, freeze not enforced |
| BOND | KILL/PARK | TLT 0.04% vs 3.56% TR — price-only series omit coupons (352bp = coupon) |
| MEME | PARK | PF 0.622 n=104, 73% single day, DOGE 44% + SHIB 25% |
| PENNY | OUTCOME-GAP | 567 picks, 0 outcome rows (pipeline failure) |
| MUTUAL_FUND | DATA-BLOCKED | synthetic NAV ±0.35%; H-MF-02 spec #133/#136 pending data fixes |

## Proposals

| Class | Proposal | Hypothesis | Universe | Entry Rule | Exit Rule | Cost (1x/2x, bps RT) | Kill Metric | Min N | PREREG Ref |
|---|---|---|---|---|---|---|---|---|---|
| FUTURES | N04-ROLL-NET | Donchian-20 on 7 roots keeps net PF>1 after roll-adjusted costs (prior gross 1.44 n=625 t=2.32) | ES/NQ/ZN/ZC/ZS/CL/GC contract-level + roll calendar | 20d-high breakout, vol-target 10% | 10d-low breakout or 2xATR trail | 10/20 | Net PF CI-LB<=1.0 at 2x cost, OR roll rebuild fails splice test, OR 2x-cost CI includes 0 | 1,770 OOS + 100 forward | `docs/PREREG_futures_roll_tsmom_20261215.md` (data-gated, 0/4 gates pass) |
| CRYPTO | CR-BREADTH-MA50200 | MA50/200 edge (OOS 1.353 n=149 gross) survives only when >=60% of a 20-symbol universe agrees — kills single-coin dependence behind PF 0.804 | Top-20 USDT perps, survivorship-free list frozen at start | MA50xMA200 sign, only if >=12/20 agree; 1/N across agreeing symbols | Cross reversal or breadth <50%; 5d cooldown | 9.85/19.7 | Breadth filter net PF CI-LB <= unfiltered control (1.353), OR any symbol >25% of PnL, OR net CI-LB<=1.0 at 2x | 1,075 trades (see note 1) | New; cost/N_eff conventions from `docs/PREREG_crypto_basis_carry_v2_20261215.md` |
| EQUITY/ETF | XSMOM-VOLADJ-ADOPT | Vol-adjusted 12-1 momentum, sector cap 2/8, earns beta-neutral alpha t>2 vs EW hold (old raw-return slot REJECTED #162) | Frozen 25-ETF list | Weekly rank (252d ret skip 21d)/60d vol; top-8 inverse-vol | Weekly re-rank + drift-band; cap 2/8 | 8/16 (unmeasured fallback) | CI includes 0 at n>=26 marks, DD convergence to hold, or gates a-c fail at n>=60 | 60 weekly marks | `ETF-XSMOM-VOLADJ-12-1-L252-K8-SC2` (board #152); leveraged cluster → `docs/PREREG_leveraged_etf_auction_study_20261215.md` (directional prereg ONLY if d>=0.35, p<0.01, >=70% sign consistency) |
| FOREX | FX-SPREAD-GATE | FX fail (net 0.456) was cost-driven (slippage 9.97bp vs 2bp declared); spread-gated session entries restore net PF>1 | 7 majors + 2 crosses, top liquidity tier | Challenger signals only 08:00–17:00 ET when live spread <=50% of expected edge; no entry within 1h of 17:00 rollover | Signal reversal or 24h time stop | 7.53/15.1 | Net PF CI-LB<=1.0 at 2x at n>=100, OR gate blocks >70% of signals (untradeable), OR forward PF < backtest PF by >0.3 | 100 forward rows | New; PREREQ: enforce freeze of 11 open FX picks first |
| BOND | TR-REBUILD-GATE | Bond KILL was measurement failure (price-only series omit coupons); coupon-accrued TR rebuild restores measurability | ZN/ZB + coupon-accrual overlay or vendor TR index | NONE until data gate passes | n/a | 8/16 until measured | Rebuilt TR deviates >10bp/day from vendor TR on any 252d overlap → PERMANENT park | 252 daily reconciliation pts before any strategy n | New remediation gate; class stays KILL/PARK until pass |

### Notes
1. **CRYPTO min-n:** 1,075 trades for CR-BREADTH-MA50200 = n to lift the observed t=1.30 (MA50/200, n=149) to the DSR 0.95 threshold t≈3.49 over the 106-trial crypto registry: 149 × (3.49/1.30)² ≈ 1,074. This is a DIFFERENT quantity from the carry manifest's n≥1,080 8h funding cycles (H-243b, delta-neutral carry) — do not conflate. Post-session crypto deep-dive (#216) additionally rules out single-coin dependence as the directional failure cause (gross expectancy −0.29%/trade; dropping best coin JUP: PF 0.811 vs 0.828) — the breadth proposal therefore tests whether cross-sectional agreement rescues a gross-negative family, and is expected to FAIL if the long-bias diagnosis holds; its information value is a clean class-level kill vs the carry pivot (slot 5).
2. **FUTURES cost 10/20** is the roll-adjusted floor from the manifest (6bp measured + 2bp roll + 2bp spread/slippage), not the 6/12 flat floor — defensible because the proposal is explicitly roll-adjusted (verifier #214).
3. **ETF cost 8/16** is the unmeasured fallback per #143 until ETF-specific measurement lands.

## Information value per proposal

1. **FUTURES N04-ROLL-NET** — the only benchmark-beater (HERMES-N04) gets a net-cost falsification and validates the roll pipeline in one test. If it dies at 2x roll-adjusted cost, the OBSERVE row is retired and the class stays data-blocked with a named pipeline (build_continuous_futures.py) as the unblock.
2. **CRYPTO CR-BREADTH-MA50200** — either the breadth filter isolates a real cross-sectional edge or confirms class death with the registry's own power math, cleanly separating "directional is dead" from "directional was measured on one coin."
3. **ETF XSMOM-VOLADJ-ADOPT** — consolidates the 3-PF contradiction into one stamped population (audit3 daily net n=600 headline) and adopts the already-registered vol-adj variant with kill-at-n=26; the leveraged-ETF auction study measures the effect before any direction is registered (no trade until gate passes).
4. **FOREX FX-SPREAD-GATE** — cheapest falsifier: if spread-gating doesn't fix 0.456, the class is dead, not undercosted. Also forces the freeze enforcement that was skipped.
5. **BOND TR-REBUILD-GATE** — converts an unfalsifiable park into a falsifiable data gate: 252-day reconciliation vs vendor TR with a 10bp/day tolerance, before any strategy n counts.

## Deliberately NOT proposed

- **PENNY** (outcome-gap: 567 picks, 0 outcomes), **MEME** (single-day/2-symbol concentration), **MUTUAL_FUND** (synthetic NAV) — any strategy there is unfalsifiable until data fixes land. MUTUAL_FUND is already covered by H-MF-02 (spec #133, power addendum #136), which stays data-blocked pending the 3 fixes (PIT survivorship-free universe, share-class dedupe, real NAV feed).

## PREREG manifest file locations (as of 2026-12-15)

| Manifest | Repo path | Status |
|---|---|---|
| Futures roll TSMOM | `PREREG_futures_roll_tsmom_20261215.md` | In brain artifact dir f0d923d2…; persist to `docs/` |
| Crypto basis carry v2 (H-243b) | `PREREG_crypto_basis_carry_v2_20261215.md` | In brain artifact dir 20f73059…; persist to `docs/` |
| Leveraged-ETF auction study | `docs/PREREG_leveraged_etf_auction_study_20261215.md` | **Committed to disk this session** (from board #177) |
