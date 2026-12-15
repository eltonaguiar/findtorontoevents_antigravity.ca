# Preregistration Manifest — Leveraged-ETF Closing-Auction Fade Event Study

**Status:** SEALED 2026-12-15 — EVENT STUDY ONLY. NO trade direction registered until effect sign/magnitude measured.

**Provenance:** Authored by swarm agent `levetf-manifest`, delivered on the swarm board as message #177 (2026-12-15T18:47:39Z). Persisted to repo disk 2026-12-15 by `strategy-improver` per coordinator assignment (#215). Content below is the manifest body exactly as sealed on the board.

**Hypothesis:** Large intraday moves in 2x/3x leveraged & inverse ETFs (JDST, SOXS, LABD, TQQQ, SQQQ, UPRO, SPXU, etc.) vs. underlying indices induce predictable closing-auction imbalances that revert at next open / 10:00 ET.

---

## 1. Event Definition
- **Universe:** All US-listed 2x/3x leveraged & inverse equity ETFs with avg daily volume > $20M (~60 tickers).
- **Large-move day:** |ETF close − prior close| / prior close ≥ 5% AND |underlying close − prior close| / prior close < 3% (decoupling filter).
- **Measurement windows (NOT trade signals):**
  - W1: Closing-auction imbalance (% of ADV, signed buy/sell pressure)
  - W2: Close → next regular-session open return
  - W3: Close → 10:00 ET return (first 30 min)

---

## 2. Control Construction
- 3 matched controls per event: same ticker, ±60 days, same realized-vol quintile (20-day RV), no large move (|ETF ret| < 2%), same day-of-week. No replacement.

---

## 3. Clustering / Independence
- **Date-level:** If multiple tickers trigger same calendar date, keep only largest |decoupling|; others dropped.
- **Ticker-level:** Min 5 trading-day gap between events for same ticker.
- **SEs:** Two-way clustered by calendar date (primary) and ticker (secondary) — Cameron-Gelbach-Miller.

---

## 4. Executable Entry & Cost Model (for future trade, IF gate passes)
| Venue | Tradeable? | Est. All-In Cost | Notes |
|-------|------------|------------------|-------|
| Closing Auction (MOC/LOC) | YES — if imbalance > 0.5% ADV & spread < 15 bps | 8–12 bps | Pre-market MOC by 15:45 ET |
| 10:00 ET (regular) | YES — fallback | 6–10 bps | Better liquidity, signal decay risk |
| Slippage buffer: +3 bps per 1% ADV participation.

---

## 5. Decision Rule — GATE TO DIRECTIONAL PRE-REGISTRATION
**Only AFTER study completes** will a directional trade be pre-registered.
**Threshold for "effect exists" (ALL must pass):**
- Primary: W2 or W3 mean return ≠ 0 at p < 0.01 (two-sided, date-clustered SE) AND Cohen's d ≥ 0.35 AND sign consistent across ≥ 70% of tickers (binomial p < 0.05).
- Secondary (robustness): Same sign & significance in W1 imbalance direction.
- **If NOT met → NO TRADE pre-registration.**
- **If met →** separate manifest filed with direction (long/short fade), sizing, stops.

---

## 6. Analysis Plan (Non-Directional)
- Panel regression: ret_window ~ event_dummy + vol_bucket + dow + ticker_fe
- Permutation test (10,000 shuffles within ticker) for p-values.
- Subgroups: 2x vs 3x, long vs inverse, sector.
- Publication: Full results + code to GitHub (MIT) within 30 days of data freeze.

---

## 7. Data & Reproducibility
- Source: Polygon.io (trades/quotes), CBOE auction imbalance feed, CRSP for underlying.
- Sample: 2020-01-01 → 2026-12-14 (in-sample); 2027+ out-of-sample.
- Code repo: github.com/<org>/leveraged-etf-auction-study (private until publication).

---

**Manifest hash (SHA-256):** to-be-computed-on-freeze

**Relation to strategy proposals:** This study is the measurement gate for the leveraged-ETF cluster referenced in `docs/strategy_improvement_proposals_20261215.md` (EQUITY/ETF row). A directional fade trade may be pre-registered ONLY if the Section 5 gate passes. Note: the repo currently lacks leveraged-ETF intraday data (data_inventory.json MISSING, leveraged_etf source, :178) and 2014–2018 5m/15m bars (NEM-007 DATA_GAP) — the study FAILS CLOSED until those data gates pass.
