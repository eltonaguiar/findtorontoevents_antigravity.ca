# 2026-12-17 — CRYPTO per-strategy demotion (not a class block)

## What changed
Added 12 `("CRYPTO", "<strategy>")` entries to `BLOCKED_ASSET_STRATEGY_PAIRS`
in `audit_trail/quality_gates.py`, plus `tests/test_crypto_demotion_2026_12_17.py`
pinning that the keepers stay unblocked and the losers are blocked.

## Evidence (alpha_engine/data/walkforward_results.json, 18 CRYPTO rows)
Rule: demote CRYPTO strategies whose **walk-forward OOS Sharpe is negative**.

KEEP (positive WF-OOS Sharpe, asserted unblocked):
- prediction_market_consensus 0.716, OOSsh 16.68
- clone_hl_copy_lb_None 0.693, OOSsh 9.56
- vwap_deviation_reversion_eth_v1 0.521, OOSsh 1.97 (mean-reversion)
- luxalgo_confluence (borderline, n=1067, OOSsh +0.17) keep-observe

DEMOTE (negative WF-OOS Sharpe):
crypto-momentum-scout (-48.3), crypto-rsi-divergence-scout (-34.6),
btc-4h-rsi-macd-scout (-26.6), crypto_signal_engine (-25.6), cci-crypto-reversal
(-24.4), rsi-divergence-scalp-scout (-22.6), crypto-bb-squeeze-scout (-15.1),
ema-ribbon-momentum-scout (-10.0), price-accel-scout (-7.4),
crypto-funding-confluence (-5.2), extreme_fear (-4.4), macd_rsi_m048 (-3.9).

## Why not a class block
A blanket CRYPTO block (audit3 says KILL, PF 0.809) would also kill the three
keepers. The demotion is per-source and reversible.

## Verification
`python -m pytest tests/test_crypto_demotion_2026_12_17.py tests/test_quality_gates.py -q -p no:seleniumbase`
-> 131 passed. Byte-preserving LF edit (CRLF 0). Diff +20 lines in quality_gates.py.

## Caveat
The SHORT edge (+1.3% entry inflation per the CRYPTO worker) still needs
re-measurement on next-bar-aligned entries before any SHORT sizing claim.
