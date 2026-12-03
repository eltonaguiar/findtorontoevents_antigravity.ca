# Quant strategist review — Pages + /audit + /audit2 + /audit3 (2026-12-03)

Sources stamped: Pages site (live 200); `money_ready_verdict.json` 2026-11-20; `audit3_ledger.json` 2026-11-20 (362 cells: 0 PASS / 59 WEAK / 8 KILL / 295 INSUFFICIENT_N); `audit2_forward.json` 2026-11-19 (H-119 n=430). PAPER ONLY.

## Short critique + per-class method (<700 words body lives in chat; this file elaborates)

See companion COMS `notes/theory-lab-quant-strategist-review-20261203`.

## Strategy families (claimed edge / failure / evidence)

| Family / surface | Claimed edge | Failure modes | Evidence quality |
|------------------|--------------|---------------|------------------|
| Fixed-TP/SL pick emitters (`stochrsi_macd_combo` etc.) | Technical combo predicts direction | Cost > edge; fade-worthy low WR; CI&lt;0 | **Strong negative** — audit3 KILL examples with explicit reasons |
| Dashboard / policy_clean WR-PF | Class looks tradeable | Daily vs intrabar divergence (ETF flag pf_inflation_x≈90) | **Poor if used alone** — promotion_note requires intrabar |
| Smart-sleeve / leaderboard PF | High PF sleeves | `audit3:NOT_SCORED`; concentration; EXPIRED→WON | <uncertain> live sleeve PF without tribunal cell |
| Equity breakout pods (playbook) | OOS trend premium | Regime flip; cost on frequent trades | <uncertain> playbook claim — verify pod ledger independently |
| Index ETF buy&hold (Pages endorse) | Equity risk premium net of tiny fee | Drawdowns; FX for CAD investors | **Best-supported vehicle claim** on Pages (not alpha) |
| Theory Lab PoCs (our free-data) | Premia proxies | Proxy universes; next-close fill | **Exploratory** — see `theory_lab/poc/summary.json` |

## Repeatable edge-extraction methodology (all classes)

1. Pre-register signal text (T-* → H-* before denser tests).  
2. Free data, look-ahead-free, stated RT costs.  
3. Paired excess vs same-universe EW (or SPY/BTC/AGG/GSG beta).  
4. Walk-forward windows + kill K1–K7 / audit3 gates.  
5. Shadow paper book; no size-up without PASS + forward clock.

## Additional ideas to park (do not lose)

- **AI-01** ETF daily PF vs intrabar honesty panel on theory-lab HTML (cite verdict divergence flags).  
- **AI-02** Treat audit3 KILL strategies as **fade research** only after pre-register invert hypothesis.  
- **AI-03** Dual-cost report (OMS bps vs 20/40/8) on every PoC JSON.  
- **AI-04** Sector RS (T-ETF-01/02) → monthly paper sleeve with SPY paired gate.  
- **AI-05** Equity 5d reversal (T-EQUITY-02) → capacity/liquidity mutation before believing n=2940.  
- **AI-06** CRYPTO: funding + TSMOM only after risk-off abates; keep VWAP fail as documented kill hint.  
- **AI-07** BOND steepener needs rates history depth; don't promote on n&lt;30.  
- **AI-08** Map Pages “endorsed index only” into theory_lab as **CONTROL sleeve** (SPY/VEQT) for every book.  
- **AI-09** audit2 H-119 rows as read-only forward panel (FR-01).  
- **AI-10** Reject any community/peer number not reproducible from dated JSON.

## Per-class proposed method (canonical)

### Stocks
- **Signal:** 12–1 momentum or quality+momentum composite on liquid names.  
- **Entry/exit:** Monthly rebalance; long top bucket; exit next rebalance.  
- **Risk:** Vol-target sleeve; 15% sleeve MDD stop.  
- **Validation:** Paired excess vs EW liquid universe; n≥50; net after 20 bp RT.

### Crypto
- **Signal:** Vol-targeted TSMOM on BTC/ETH only (majors).  
- **Entry/exit:** Position when multi-lookback trend agrees; time/vol exit.  
- **Risk:** ≤5–10% NAV; no leverage; 40 bp RT.  
- **Validation:** Beat BTC buyhold + audit3 cell not KILL; forward clock.

### Bonds
- **Signal:** Curve steepener / roll-down via SHY–IEF (or TLT SMA regime).  
- **Entry/exit:** Monthly; flatten when spread momentum dies.  
- **Risk:** Duration cap; 15 bp RT.  
- **Validation:** Excess vs IEF; n≥30 closed months.

### ETFs
- **Signal:** Sector 63d/126d relative strength top-k.  
- **Entry/exit:** Monthly equal-weight top 3; exit rebalance.  
- **Risk:** Cap single sector; 20 bp RT.  
- **Validation:** Excess vs EW sectors and vs SPY; intrabar honesty check.

### Commodities
- **Signal:** 63d trend on CL/GC proxies (USO/GLD if futures thin).  
- **Entry/exit:** Long when trend&gt;0; flat otherwise.  
- **Risk:** Small sleeve; money_ready WATCH only.  
- **Validation:** n≥30; PF/net after 25 bp; no size-up on WATCH.

### Forex
- **Signal:** Slow G10 carry **or** RSI extremes only as research.  
- **Entry/exit:** Monthly carry basket; or 5d RSI fade with hard time stop.  
- **Risk:** Half-size; 8 bp RT minimum (conservative 20/40/8 peer schedule in dual report).  
- **Validation:** Must clear costs + paired excess; default prior = fail until proven.
