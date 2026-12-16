# PREREG 2026-12-15 — Crypto basis/carry v2 (paper only, #2396)

**Status:** paper-only prereg record. No production data writes. No live orders.
**Gates:** this v2 doc covers Gate 1–4 data checks for #2396. It does **not**
replace the earlier `docs/PREREG_crypto_funding_carry_2026-12-14.md`; the older
prereg stays the governing rule for the forward paper slot.

## Why v2 exists

The 2026-12-14 prereg specifies a 4-asset monthly carry rule and a computed
pooled result (`+26.4 bps/mo` OOS vs cash). Issue #2396 opened a separate
data-blocker track: spot and perp must come from separate feeds, mark-price
MTM must be verified, and borrow/collateral yield must be explicit.

This v2 prereg covers only those data checks. It does **not** carry the
`+26.4 bps` claim forward: that number is prior evidence from the 2026-12-14
rule, not a result of the v2 Gate 1–3 QA.

## Data (Gate 1–3)

- Window: 2021-01-01 .. present (monthly slices).
- Symbols: BTCUSDT, ETHUSDT.
- Primary source: Binance Vision monthly ZIPs (keyless):
  - spot klines 1m, perp klines 1m, markPriceKlines 1m, fundingRate.
  - Each dataset is a separate endpoint/feed; spot is never derived from perp
    or the reverse.
- Secondary source (context only): OKX `history-candles` 1m, separate spot and
  swap feeds, recorded with venue/instrument provenance.
- 2026-06-29 mark-archive gap: detected as a 1440-minute gap
  (`1782691200000`–`1782777540000`) in BTCUSDT and ETHUSDT 2026-06. Recovery
  is attempted from Binance public `fapi/v1/markPriceKlines` and accepted only
  if a cross-check against the archive overlap agrees (max relative difference
  below 0.5 %). If recovery fails, the affected funding events are marked
  `DATA_UNAVAILABLE` and excluded; **never forward-filled**.
- Timestamp units: normalised to UTC milliseconds (Binance Vision archives can
  carry microsecond timestamps).

## Gate 1–3 QA checks (paper baseline)

- Gate 1 — fetchability: each month x dataset has expected vs fetched rows and
  an HTTP/source status. An unpublished month (all four Vision ZIPs 404) is
  `DATA_UNAVAILABLE`, not `FAIL`.
- Gate 2 — alignment/join: 1m grid coverage, gap ranges, duplicate count,
  funding-event audit (8h schedule), funding-to-mark timestamp delta histogram
  (tolerance ≤ 1 s). Mark-vs-perp divergence above 0.5 % is a flagged
  dislocation, not a join failure.
- Gate 3 — fee/slippage/DSR: paper baseline at 1x and 2x measured cost; DSR is
  an approximate Bailey-style haircut with the union trial count. Not a
  promotion claim.

## Gate 4 — collateral/cash yield

- Baseline: 0 % collateral yield for the standard setup.
- Proxy (flagged, not baseline): DeFiLlama Aave v3 `proxy_onchain_supply_apy`
  (available from 2023-02), labelled as a supply-yield proxy.
- Cash benchmark: FRED DGS3MO (3-month Treasury).
- Venue-native borrow/margin history: **unavailable** without a read-only key
  or forward collection. A 4 % assumption, if ever shown, is a sensitivity
  only, never measured history.

## Decisions attached to this prereg

- **No strategy promotion** and no carry claim follows from these Gate 1–4
  data checks.
- Prior `+26.4 bps` OOS claim is **not carried forward** into v2.
- Pre-2023 `NO_TEST` window: **owner decision pending**; the QA report carries
  the pre-2023 coverage evidence.

## Result artifacts

- `reports/crypto_basis_gate_qa_2024-01_bounded.json` (bounded sample, on main)
- `reports/crypto_basis_gate_qa_2024-02_06_bounded.json` (bounded sample, on main)
- `reports/crypto_basis_fullwindow_2024-01.json`, `reports/crypto_basis_fullwindow_2026-06.json`
  (full-window QA tool, PR #2426 — not merged at the time of writing)
- `docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md`
- `docs/GATE_QA_crypto_basis_2396_20261216.md`

*Paper only. No capital.*
