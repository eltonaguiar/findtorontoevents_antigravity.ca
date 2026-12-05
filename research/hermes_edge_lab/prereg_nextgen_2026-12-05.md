# NextGen Pre-Registration Proposal — 2026-12-05

- Agent: `hermes-ooshunt-nextgen`
- Generated at: `2026-12-05T19:30:00+00:00`
- Entries: 7

Source of truth: `docs/strategy_hub/strategies_hub.json` (verified OOS stats per strategy row). Pre-registration file mirrors `docs/strategy_hub/preregistrations.json` entry conventions.

| id | class | gate | clock start | status | note |
|---|---|---|---|---|---|
| HERMES-CRYPTO-MTF20-50 | CRYPTO | n>=100 net>0 PF>=1.2 t>=2.24 | 2026-12-05 | PRE_REGISTERED | Hub row HERMES-CRYPTO-MTF20-50 (strategies_hub.json, strategies[]). Verified OOS: n=744, t=5.39, mean net +2.5886%/trade (verdict OOS_HOLDS). Gate: n>=100, net>0, PF>=1.2, t>=2.24. CAVEAT: crypto MTF is long-only; per-trade excess vs BTC buy-and-hold is NEGATIVE (MTF20-50: -0.98%/trade, t=-6.95); forward promotion must also require B&H excess. |
| HERMES-CRYPTO-MTF20-100 | CRYPTO | n>=100 net>0 PF>=1.2 t>=2.24 | 2026-12-05 | PRE_REGISTERED | Hub row HERMES-CRYPTO-MTF20-100 (strategies_hub.json, strategies[]). Verified OOS: n=679, t=4.31, mean net +1.9995%/trade (verdict OOS_HOLDS). Gate: n>=100, net>0, PF>=1.2, t>=2.24. CAVEAT: crypto MTF is long-only; per-trade excess vs BTC buy-and-hold is NEGATIVE (MTF20-50: -0.98%/trade, t=-6.95); forward promotion must also require B&H excess. |
| HERMES-CRYPTO-VOLTREND20 | CRYPTO | n>=100 net>0 PF>=1.2 t>=2.24 | 2026-12-05 | PRE_REGISTERED | Hub row HERMES-CRYPTO-VOLTREND20 (strategies_hub.json, strategies[]). Verified OOS: n=1765, t=4.77, mean net +2.1589%/trade (verdict OOS_HOLDS). Gate: n>=100, net>0, PF>=1.2, t>=2.24. CAVEAT: crypto MTF is long-only; per-trade excess vs BTC buy-and-hold is NEGATIVE (MTF20-50: -0.98%/trade, t=-6.95); forward promotion must also require B&H excess. |
| HERMES-EQUITY-RSI-PM14-25 | EQUITY | n>=100 net>0 PF>=1.2 t>=2.24 | 2026-12-05 | PRE_REGISTERED | Hub row HERMES-EQUITY-RSI-PM14-25 (strategies_hub.json, strategies[]). Verified OOS: n=108, t=6.55, mean net +2.4027%/trade (verdict OOS_HOLDS). Gate: n>=100, net>0, PF>=1.2, t>=2.24. |
| HERMES-EQUITY-RSI-LLY14-30 | EQUITY | n>=100 net>0 PF>=1.2 t>=2.24 | 2026-12-05 | PRE_REGISTERED | Hub row HERMES-EQUITY-RSI-LLY14-30 (strategies_hub.json, strategies[]). Verified OOS: n=164, t=6.61, mean net +3.5963%/trade (verdict OOS_HOLDS). Gate: n>=100, net>0, PF>=1.2, t>=2.24. |
| HERMES-EQUITY-BRKOUT-TSLA20 | EQUITY | n>=100 net>0 PF>=1.2 t>=2.24 | 2026-12-05 | PRE_REGISTERED | Hub row HERMES-EQUITY-BRKOUT-TSLA20 (strategies_hub.json, strategies[]). Verified OOS: n=242, t=5.78, mean net +4.9184%/trade (verdict OOS_HOLDS). Gate: n>=100, net>0, PF>=1.2, t>=2.24. |
| HERMES-EQUITY-BRKOUT-NVDA10 | EQUITY | n>=100 net>0 PF>=1.2 t>=2.24 | 2026-12-05 | PRE_REGISTERED | Hub row HERMES-EQUITY-BRKOUT-NVDA10 (strategies_hub.json, strategies[]). Verified OOS: n=396, t=6.18, mean net +2.9023%/trade (verdict OOS_HOLDS). Gate: n>=100, net>0, PF>=1.2, t>=2.24. |
