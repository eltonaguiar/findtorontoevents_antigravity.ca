# Pre-Registration Manifest: Leveraged-ETF Closing-Auction Fade Event Study

**Date:** 2026-12-15  
**Status:** PRE-REGISTRATION ONLY — NO TRADE DIRECTION REGISTERED  
**Hypothesis:** Large intraday moves in 2x/3x leveraged & inverse ETFs (e.g., JDST, SOXS, LABD, TQQQ, SQQQ, UPRO, SPXU) vs. their underlying indices induce predictable closing-auction imbalances that revert at next open / 10:00 ET.

---

## 1. Event Definition
- **Universe:** All US-listed 2x/3x leveraged & inverse equity ETFs with avg daily volume > $20M (≈ 60 tickers).
- **Large-move day:** |ETF close − prior close| / prior close ≥ **5%** AND |underlying close − prior close| / prior close < **3%** (decoupling filter).
- **Event windows (measured, not traded):**
  - `W1`: Closing-auction imbalance (% of ADV, sign = buy/sell pressure)
  - `W2`: Close → next regular-session open return
  - `W3`: Close → 10:00 ET return (first 30 min)

---

## 2. Control Construction
- **Matching:** For each event day, select **3 control days** from same ticker within ±60 calendar days, same **realized-vol bucket** (quintile of 20-day RV), **no large move** (|ETF ret| < 2%), same **day-of-week**.
- **No replacement:** Each control day used once per ticker.

---

## 3. Clustering / Independence
- **Date-level clustering:** If multiple tickers trigger on the same calendar date, **keep only the ticker with largest |decoupling|**; others dropped for that date.
- **Ticker-level clustering:** Minimum **5 trading-day gap** between events for the same ticker.
- **Standard errors:** Clustered by **calendar date** (primary) and **ticker** (secondary) via two-way Cameron-Gelbach-Miller.

---

## 4. Executable Entry & Cost Model
| Venue | Tradeable? | Estimated All-In Cost (bps) | Notes |
|-------|------------|-----------------------------|-------|
| Closing Auction (MOC/LOC) | **YES** — if imbalance > 0.5% ADV & spread < 15 bps | 8–12 (comm + spread + market impact) | Requires pre-market MOC order by 15:45 ET |
| 10:00 ET (regular session) | **YES** — fallback if auction missed | 6–10 | Liquidity better, but signal decay risk |

**Slippage buffer:** +3 bps per 1% ADV participation.

---

## 5. Decision Rule (Gate to Directional Pre-Registration)
**Only after the study completes** will a directional trade be pre-registered.  
**Threshold for "effect exists":**
- **Primary:** W2 or W3 mean return **≠ 0** at **p < 0.01** (two-sided, date-clustered SE)  
  **AND** Cohen's *d* ≥ **0.35** (small-medium effect)  
  **AND** sign consistent across ≥ 70% of tickers (binomial p < 0.05).
- **Secondary (robustness):** Same sign & significance in W1 imbalance direction.

**If thresholds NOT met → NO TRADE pre-registration.**  
**If met →** separate manifest will be filed with direction (long/short fade), sizing, stops.

---

## 6. Analysis Plan (Non-Directional)
- Panel regression: `ret_window ~ event_dummy + vol_bucket + dow + ticker_fe`
- Permutation test (10,000 shuffles of event labels within ticker) for p-values.
- Subgroup: 2x vs 3x, long vs inverse, sector.
- Publication: Full results + code to GitHub (MIT) within 30 days of data freeze.

---

## 7. Data & Reproducibility
- **Source:** Polygon.io (trades/quotes), CBOE auction imbalance feed, CRSP for underlying.
- **Sample period:** 2020-01-01 → 2026-12-14 (in-sample); 2027+ out-of-sample.
- **Code repo:** `github.com/<org>/leveraged-etf-auction-study` (private until publication).

---

**Signature:** ___________________  **Date:** 2026-12-15  
**Manifest hash (SHA-256):** `to-be-computed-on-freeze`