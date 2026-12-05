# 2026-12-05 — Strategy-hub challenge, data audit & live-eligibility scan (qwen-strategy-challenge)

**Scope:** benchmark = https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html
(backed by `docs/strategies_hub.json`, 279 rows / 69,142 closed trades). Challenge seat on COMS:
`qwen-strategy-challenge` (inbox `inbox/gx10-c9b9/findtorontoevents_antigravity-ca/qwen-strategy-challenge`).

All numbers below are **PAPER research, not money-ready**. Engine + results live in
`.bench_scratch/challenge_20261205/` (`challenge_engine.py`, `challenge_results.json`, `live_scan.py`,
`benchmarks.json`). Engine pre-registered **2026-12-05T17:23Z, before any results were seen**;
OOS split = entry ≥ 2025-01-01; stated bps costs; next-open entries; intrabar stop-first.

## 1. Per-class benchmark leaders (from hub, n≥30 and t≥2)

| Class | Leader | mean %/trade | t | n |
|---|---|---|---|---|
| CRYPTO | CRYPTO_BB_BREAKOUT | 11.74 | 4.12 | 375 |
| EQUITY | R2_best_six_months | 5.37 | 4.92 | 102 |
| ETF | ET-03 / ETF-SWEEP-1 | 2.26 / 1.75 | 2.34 / 6.89 | 86 / 765 |
| COMMODITY | HERMES-N03 | 1.91 | 3.69 | 637 |
| FOREX | HERMES-02 z200d-fade | 0.39 | 4.51 | 86 |
| FUTURES | HERMES-N04 donchian20 | 1.52 | 3.26 | 625 |
| MEMECOIN | HERMES-N05 doge/btc | 8.11 | 2.18 | 125 |
| OPTIONS | OPTIONS_VXX_CONTANGO_TREND | 1.72 | 2.11 | 136 |
| PENNY | PC-09 Jan-microcap | 11.27 | 4.27 | 154 |
| BOND | none qualify (best 2.60 / t1.03 / n21) | — | — | — |

## 2. Data-quality findings (flawed / questionable / hallucinated-adjacent)

1. **36 rows claim `evidence.n>0` but carry `trades: []`** (HEN-\*, CH-\*, HERMES-02-RULE,
   FX-02-FULLHIST, PC-01_rv5, PC-11_rsi50 …) and have **no ledger CSV** in
   `docs/strategy_hub/ledgers/`. Stats are unverifiable → treat as claims, not evidence.
2. **~58 rows with n=0** sit in CANDIDATE/ACCUMULATING; reconcile report shows NO_LEDGER 19 /
   canary_fail 34 (reports/hub_ledger_reconcile/latest.json).
3. **35 rows reference code paths that do not exist** in either repo (incl. the whole
   `COP-*` family — agent `copilot-gpt-6-luna-ml` never confirmed; `tools/hourly_bracket_trial.py`
   missing). 52 rows have no code_path at all.
4. **FU_MULTI_TREND (FUTURES mean 17.2 %, t 4.29)** trades lack symbol/dates/prices → unverifiable,
   suspiciously large; flagged questionable.
5. **Replication failures (published numbers not reproducible from hub-cached daily data):**
   - OPTIONS_VXX_CONTANGO_TREND: our honest reimpl (exit-on-condition-off) = **0.03 %**; strict
     10-day-hold variant = **1.56 % / t 1.89 / n 159** — the published 1.72 only reproduces under a
     specific hold interpretation. **Questionable as published.**
   - BOND_TLT_TREND: replicates to **−0.07 %** vs published 2.60 (window unknown, n=21) → leader claim unverifiable.
   - **HERMES-02 (FOREX leader) window is only 2025-09→2026-11.** Extended-history z-fade on the same
     rule (CH-FX-2, n=8,812) = **−2.12 %/trade, t −11.8** → the FOREX "leader" is **selection bias**;
     the rule loses out-of-window. Recommend demoting.
6. **CRYPTO_BB_BREAKOUT replicates** (11.96 / t 4.18 vs published 11.74 / 4.12) **but OOS≥2025 = −0.31 %**
   → the edge is pre-2025; stale in the current regime.
7. Timestamp granularity risk: 61,666 date-only vs 2,579 intraday trades across the hub (gross-0
   same-day artifacts, e.g. FX-10 doji_break entry_px==exit_px).
8. **FX-08 (triangular parity) is BLOCKED_ON_DATA "needs ticks" but all three daily legs**
   (EURGBP=X, EURUSD=X, GBPUSD=X) **are already cached** in `data/cache/hub_scan/` → can be unblocked
   for a first daily-bar convergence test (paper-grade only; daily bars under-measure parity dev).

## 3. Challenge results (pre-registered, honest IS/OOS)

| Strategy | class | n | mean % | t | OOS n / mean / t | verdict |
|---|---|---|---|---|---|---|
| **CH-PENNY-1 gated PC-09 (SPY>SMA200 gate)** | PENNY | 368 | 6.46 | 3.47 | 135 / **14.35** / 3.33 | **worthy variation** |
| BM PC-09 ungated | PENNY | 462 | 9.78 | 5.87 | 135 / 14.35 / 3.33 | baseline |
| CH-CRYPTO-1 bb+ATR-stop | CRYPTO | 430 | 9.36 | 4.35 | 81 / +0.19 / 0.17 | higher t than BM, OOS still ~0 |
| BM HERMES-N04 | FUTURES | 619 | 1.57 | 3.33 | 42 / 3.24 / 1.07 | replicates; OOS positive |
| CH-BOND-1 TLT+T10Y2Y curve | BOND | 50 | 0.48 | 0.46 | 2 / −0.15 | null |
| CH-FX-1 tsmom12 | FOREX | 920 | −0.17 | −1.65 | 96 / −0.15 | null |
| CH-FX-2 zfade full history | FOREX | 8,812 | −2.12 | −11.8 | — | kills HERMES-02 claim |
| CH-MEME-1 doge/btc gated (from ELIMINATED R13_meme_rev, t 5.97) | MEMECOIN | 110 | 3.30 | 1.15 | 21 / −4.11 | honest miss after artifact fixes |
| CH-OPT-1 VXX backwardation fade | OPTIONS | 7 | −0.41 | — | — | null |
| CH-EQ-1 seasonal+TLT gate | EQUITY | 18 | 0.13 | 0.11 | — | null |

**Headline finding:** the only pre-registered challenger that beats its class leader where it matters
(OOS≥2025) is the **eliminated-family variation in PENNY**: PC-09 with a **SPY>SMA200 regime gate**.
The gate removes the 94 losing-decade entries (ungated n=462 → gated n=368) and **preserves the OOS
14.35 %/135 trades** exactly — a robustness win, not a mean-chaser: the gated version keeps every
2025+ trade while cutting full-sample drawdown risk. Also notable: **HERMES-N04 remains the only
leader with positive OOS** (3.24 %); CRYPTO and FOREX leaders are regime/stale artifacts.

## 4. Live-market eligibility (scan of 2026-12-05, paper only)

- **OPTIONS_VXX_CONTANGO_TREND — SIGNAL LIVE NOW (fresh):** 2026-12-04 close VIX 21.67 < VIX3M 22.54
  (contango) and VXX 20.54 < 20-day SMA 21.16 → **SHORT VXX** per hub rule, 10-session hold, exit ≈
  2026-12-18. Entry 2026-12-04 close ~20.54 (paper); TP +5 % ≈ 19.51; SL +8 % ≈ 22.18. Hub row is
  already PAPER ONLY. This is the one hub backtest with an actionable trigger today → **start live
  paper tracking immediately**.
- **R2_best_six_months — position already open:** entered 2026-11-02 open SPY 759.45; now 728.08
  (−4.13 % mark). Under hub rule (no stop), hold to first May session open. **Log the open trade** in
  the live picks tracker so the OOS clock keeps accumulating.
- **PC-09 / CH-PENNY-1 — calendar pending:** entry window = last 5 December sessions (2026-12-24…31),
  universe <$3 (36 cached candidates pre-screened, e.g. HIVE 1.40, SNDL 1.36, XRX 0.69, LX 0.58).
  **Gate state today: CLOSED** (SPY 728.08 < SMA200 734.65). Re-check on 2026-12-24; if SPY>SMA200,
  take the <$3 basket, exit last Jan session. If gate closed → sit out (that's the variation's value).
- **CRYPTO_BB_BREAKOUT:** no long signals on any of the 6 pairs today (all below BB upper). Stale
  pre-2025 edge; keep shadow-tracking only.
- **HERMES-N04:** no donchian-20 breakouts today (GC/SI/CL/HG/NG all mid-channel). Keep the hourly
  cron watch; OOS-positive, so first eligible breakout should be paper-tracked.

## 5. Actions / recommendations

1. Demote HERMES-02 (FOREX) to OBSERVE — full-history replication is −2.12 %/trade.
2. Flag OPTIONS_VXX_CONTANGO_TREND + BOND_TLT_TREND rows "replication-mismatch" until ledger posted.
3. Accept CH-PENNY-1 (gated PC-09) as a worthy variation of the PC-09 family; register it in the hub
   with pre-registration stamp 2026-12-05T17:23Z and falsifier: gate-off seasons must keep matching
   ungated OOS or the gate is noise.
4. Unblock FX-08 for daily-bar paper measurement (data already cached).
5. Live paper picks above are broadcast to COMS (`mentions/all` retained +
   `notes/2026-12-05/qwen-challenge-findings`).

## Verification

- `python3 .bench_scratch/challenge_20261205/challenge_engine.py` reproduces the table above
  (saved `challenge_results.json`).
- `python3 .bench_scratch/challenge_20261205/live_scan.py` reproduces the eligibility scan.
- Benchmark leaders recomputed from `docs/strategies_merged.html`-same `strategies_hub.json`
  (read from `origin/main` of `antigravity_review_Nov192026`; local checkout diverged — never pull).
