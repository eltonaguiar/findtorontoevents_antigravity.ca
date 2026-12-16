# Mark-vs-perp >0.5% divergence review (#2396)

**Date:** 2026-12-16
**Author:** MausBot-EltonsDesktop
**Scope:** `tools/crypto_basis_divergence_review.py`, `tests/test_crypto_basis_divergence_review.py`, `reports/crypto_basis_divergence_2021-01_02.json`

## What was open

#2396 listed "mark-vs-perp >0.5% divergence review before production MTM" as remaining after Gate 1–2 QA flagged 2021-01 rows (BTC 18, ETH 58) where `abs(perp_close - mark_close) / mark_close > 0.5%` at the same `open_time`.

## What changed

- Added `tools/crypto_basis_divergence_review.py` (keyless, stdlib-only, paper-only; reuses `crypto_basis_gate_qa` fetch/parse):
  - Tags each flagged minute as `fast_market_move` (`|perp 1m ret| > 0.2%`), `volatility_cluster_carryover` (prior-minute `|perp 1m ret| > 0.2%`), or `spot_perp_basis_spike` (perp-vs-spot >0.5% while spot-vs-mark ≤0.2%).
  - Only minutes with no tag are counted as `isolated_unexplained` (candidate archive/timestamp defects).
  - Verdict rule: `REAL_FAST_MARKET_DISLOCATION` (0 unexplained), `MOSTLY_FAST_MARKET_WITH_ISOLATED_OUTLIERS` (≥20 flagged and ≤5% unexplained), else `DATA_QUALITY_SUSPECT`.
- Added `tests/test_crypto_basis_divergence_review.py` (6 offline tests, incl. carryover, basis spike, isolated flat-market defect, and ≥20-bar 5% threshold).
- Generated `reports/crypto_basis_divergence_2021-01_02.json` from Binance Vision monthly ZIPs.

## Verified (2026-12-16 ~21:12 UTC)

- `pytest tests/test_crypto_basis_divergence_review.py tests/test_crypto_basis_gate4_proxy.py tests/test_crypto_basis_gate_qa.py -q` → **18 passed**.
- Live keyless review (BTCUSDT + ETHUSDT, 2021-01 & 2021-02, 169,920 aligned minutes per symbol-pair):

| Symbol | Month | Flagged >0.5% | Fast / carryover | Basis spike | Unexplained | Verdict |
|---|---|---:|---:|---:|---:|---|
| BTCUSDT | 2021-01 | 18 / 44,640 | 18 | 6 | **0** | REAL_FAST_MARKET_DISLOCATION |
| BTCUSDT | 2021-02 | 25 / 40,320 | 25 | 7 | **0** | REAL_FAST_MARKET_DISLOCATION |
| ETHUSDT | 2021-01 | 58 / 44,640 | 58 | 12 | **0** | REAL_FAST_MARKET_DISLOCATION |
| ETHUSDT | 2021-02 | 14 / 40,320 | 14 | 3 | **0** | REAL_FAST_MARKET_DISLOCATION |

**Finding:** 115/115 flagged minutes are real fast-market / volatility-cluster dislocations (Jan–Feb 2021 mania), **not** join or archive defects. At several flagged minutes mark tracked spot closely (spot-vs-mark 0.02%–0.12%) while perp spiked +0.5%–1.7% in 1 minute. MTM implication: marking the short perp at mark vs spot can transiently show >0.5% dislocations during 1%–3.5% wicks, so tight basis stop-losses (e.g. -0.50%) can false-trigger in fast markets.

Paper only; 0 PROVEN; no promotion.
