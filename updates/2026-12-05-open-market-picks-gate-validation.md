# 2026-12-05 — Open-market pick hunt, gate validation, and regime verdict (PAPER ONLY)

Scope: user asked for valid picks per asset class for markets open **right now**
(Sat 2026-12-05 ~13:00Z), validation of the audit3 gates themselves, research on
strategy variations with backtests, a COMS update, and a later forward cross-check
of pick performance (TP/SL resolution).

**Paper only. No orders, no capital.** Nothing here resumes the HALTED
crypto_intraday_sim slots (all 3 are on drawdown guardrails as of 2026-12-05T08:41Z).

---

## 1. Which markets are open

| Market | Open now? | Why |
|---|---|---|
| CRYPTO | ✅ yes | 24/7 |
| MEMECOIN | ✅ yes | rides crypto exchanges |
| EQUITY / ETF / OPTIONS | ❌ | Saturday |
| BOND | ❌ | Saturday |
| FOREX | ❌ | Saturday (reopens Sun 17:00 ET ~21:00Z; CME futures same) |

Only CRYPTO + MEMECOIN are tradeable, so picks were scoped to those two classes.

## 2. Data foundation (and the freshness bug it exposed)

- Source: `tools/crypto_bars.py` → `fetch_klines` (Binance mirrors → KuCoin →
  CryptoCompare). Universe: 12 symbols × 996 4h bars, ~166 days, all ending
  **2026-12-05T12:00Z**. PEPE listed as `PEPEUSDT` (`1000PEPEUSDT` is not served
  by the Binance mirrors).
- **Bug found (documented, not fixed in this change):** a request window wider
  than 1000 bars is silently truncated by Binance's `limit` semantics —
  `/api/v3/klines` returns the *first* `limit` bars from `startTime`, so a 170-day
  window ends mid-July and serves prices ~45% off current levels. KuCoin honours
  the window. The fallback chain mixes these two behaviours depending on which
  endpoint answers. **Rule adopted: keep every requested window ≤1000 bars, or
  chunk.** All numbers below use the fresh ≤1000-bar windows.
- Cross-check vs the sim paper log: ETH closed LONG 1577.6→1415.06 on 12-05; the
  fetched 4h bar at 2026-12-04T20:00Z closes 1414.43 (low 1300.0) — consistent.
  BTC spot 41321.6, ETH 1275.01, SOL 53.81 at the last closed bar.
- CryptoCompare currently 401s (endpoint changed); chain is effectively
  Binance-mirrors → KuCoin. Noted for `tools/crypto_bars.py` owners.

## 3. Regime verdict from fresh variation backtests

Lab: [`research/crypto_pick_lab_2026-12-05/lab.py`](../research/crypto_pick_lab_2026-12-05/lab.py).
Cost 15 bps round trip, clustered (6h entry-bucket) t, 2000-iteration block
bootstrap (block=6), win-rate p from the hub's own overflow-safe `_binom_sf`.

| Variant | n | WR | mean net | t (trade) | t (clustered) | PF | bootstrap 95% CI (bps) | G1 | G2 |
|---|---|---|---|---|---|---|---|---|---|
| rsi_mr (RSI14<30, exit RSI>55/12-bar, −4% stop) | 185 | 44.3% | −47.8 bps | −1.53 | +0.06 | 0.77 | [−113, +28] | fail | fail |
| bb_mr (z≤−2.0, exit z≥0/10-bar, −4% stop) | 334 | 49.7% | −29.5 bps | −1.50 | −0.89 | 0.83 | [−70, +9] | fail | fail |
| macd_cross (12/26/9, 18-bar cap) | 462 | 28.4% | −27.6 bps | −1.06 | −0.92 | 0.85 | [−79, +25] | fail | fail |
| donchian_bo (20-bar breakout, 10-bar exit low) | 181 | 30.4% | −47.1 bps | −0.66 | −1.62 | 0.86 | [−166, +97] | fail | fail |
| trend_ride (close>SMA50 & SMA20>SMA50) | 651 | 31.2% | **+5.4 bps** | +0.32 | +0.46 | 1.06 | [−24, +40] | fail | fail |

**Verdict: no family has a positive, significant expectancy in the current
166-day window.** The only non-negative one (trend_ride) is statistically
indistinguishable from zero. The window is dominated by an ongoing crash —
every symbol is −20…−30% over the last 7 days, RSI(14) 18–27, bb_z −1.8…−2.4
across the board. Mean-reversion entries are catching falling knives in this
regime (bb_mr lost ~30 bps per trade), which independently corroborates the
sim's decision to HALT `vwap_reversion`/`bollinger_mr` on drawdown guardrails.

This is the single most important finding: **the market regime currently
inverts the sign of every hub CANDIDATE crypto/memecoin family we could test.**

## 4. Gate validation (audit3 gates: too strict? too lenient?)

Census basis: 160 hub rows with n≥20 ledger evidence (fresh hub snapshot this
morning; hub regenerates on cron so quote with the census, not the live page).

**G1 (one-sided binomial WR>0.5, p≤0.05) — too strict for mean-driven edges,
too lenient for artifact rows:**
- G1 passes only **25.6%** (41/160) of rows that have any ledger evidence.
- **17 rows have t>2 but fail G1** because they are right-skewed trend systems
  (WR≤50%, big winners): HERMES-N02 (CRYPTO, WR 45.1%, t 4.93), KYT-03 (t 4.70),
  HERMES-N03/N04, ET-03 (WR 31.0%), CRYPTO_BTC_TREND (WR 36.2%, PF 8.60),
  CRYPTO_MACD_CROSS, MA_CROSS_RIBBON_QQQ… G1 systematically rejects legitimate
  trend/momentum edges. A WR-based gate cannot be the sole survivor filter.
- **5 rows pass G1 but have t<1** (WR edge without magnitude): R3-MIMO, CR-07,
  EQ-06, ET-09, MC-08 — G1 admits statistically meaningless rows.
- **9 rows pass G1 yet sit in ELIMINATED/RETIRED** — including ET-06 (n=405,
  WR 62.7%, t 7.73; the published t was −1.23 — a sign-flip drift between the
  published claim and the ledger) and R13_meme_rev (below). G1 cannot see data
  quality at all.

**Live example of the G1 blind spot — R13_meme_rev (MEMECOIN):**
WR 79.2%, t 5.94, PF 9.72 — it sails through G1/G2 — yet it is correctly
ELIMINATED for *artifact* reasons: sub-tick quantized prices (PEPE/SHIB 1e-6,
frozen closes), 55–77% duplicate signal re-entries, ex-post survivor universe,
unvalidated costs, IS n=0. **No statistical gate catches a contaminated feed;
only the falsifier/artifact pass does.** The gates are not "too strict" in the
abstract — they are strict on the wrong axis (win-rate shape) and blind on the
right one (data integrity), which is why the falsifier layer must stay mandatory.

**What binds in practice (audit3_summary, 186 rows):** G1 119 fails, G3 111,
G2 110, G6 39, G8 32, G4 57, G5 4, G9 2. Verdicts: WEAK 142, INSUFFICIENT_N 26,
KILL 9, CANDIDATE 9. G5 (split-half stability) almost never binds — it is
effectively decorative at current n.

**Recommendation (for the hub owners, not applied here):** keep G1 as a filter
but add a magnitude companion (clustered t≥2 OR PF≥1.5) so trend rows are not
mass-eliminated, and treat G1-pass + t<1 rows as INSUFFICIENT rather than
passing. Do not relax G2/G3 — they are the only gates catching WEAK rows.

## 5. Picks for the open markets — PAPER ONLY, trigger-card format

Honest result of the hunt: **zero entries are legitimately armed right now.**
Every hub CANDIDATE row in CRYPTO/MEMECOIN with real ledger evidence is either
(a) not at its trigger, or (b) OOS-weak. Rather than fabricate an entry into a
crash, the deliverable is three pre-registered trigger cards with explicit
entry/exit criteria and a forward-check plan. When a trigger fires, it becomes
a paper pick; until then the correct action is NO TRADE.

### Card P-1 — CRYPTO trend re-entry (provenance: HERMES-N02)
- Rule source: HERMES-N02 `sma50_trend_h20_2atr`, CANDIDATE, n=386, mean
  +6.38%/trade, clustered t 4.97, PF 2.30, OOS t 4.55 (the strongest crypto row).
- **Trigger (NOT armed 2026-12-05T12:00Z):** BTC, ETH and/or SOL 4h close >
  SMA50 **and** SMA20 > SMA50. Today all three fail (`trend_up=False`, px
  41321/1275/54 vs 50-bar SMAs far above).
- When armed: enter next bar open; stop 2×ATR(14) below entry; exit when close <
  SMA20 or 20-bar time stop. Cost model 20 bps RT (row convention).
- Current reference levels: ATR(14) 4h = BTC 2368 (5.7%), ETH 66.3 (5.2%),
  SOL 2.895 (5.4%).

### Card P-2 — MEMECOIN relative-strength breakout (provenance: HERMES-N05)
- Rule source: HERMES-N05 `doge_btc_ratio_lb10`, CANDIDATE, n=125, mean
  +8.11%/trade, clustered t 2.18, PF 2.49. **Caveat on the card:** OOS verdict
  is OOS_WEAK (OOS clustered t 0.33, −93% decay) — this card is forward
  *observation*, not a validated edge.
- **Trigger (NOT armed):** DOGE/BTC 4h close ratio > prior-10-bar max.
  Ratio now 1.023e-06, trigger 1.109e-06 → needs **+8.36%** relative strength.
  (DOGE has been *outperforming* BTC +4.8% over 30 bars, so this can arm soon —
  watch it.)
- When armed: enter next bar open; 2×ATR(14) stop; 10-bar time exit (row rule).

### Card P-3 — MEMECOIN deep-oversold watch (provenance: R13_meme_rev — DELIBERATELY NOT TRADEABLE)
- The setup R13 describes (RSI14<25, close < 50d SMA, memecoins) matches the
  tape *today*: DOGE RSI≈19.7, SHIB ≈19.5, FLOKI ≈18.5, BONK ≈24.0, PEPE ≈24.3,
  all far below their 50d SMAs.
- **Do not trade it.** Two independent rejections: (1) the row is ELIMINATED for
  data artifacts (quantized prices, duplicate re-entries, survivor universe —
  §4); (2) my own fresh backtest of the same family (rsi_mr/bb_mr) is net
  negative this window (−47.8/−29.5 bps per trade, §3). It is kept here only as
  the cleanest illustration of why the artifact pass exists, and as a candidate
  for the tick-data re-run the row is waiting on.

### Forward cross-check plan (the user's "check performance later")
- Re-fetch fresh ≤1000-bar 4h windows for the 12-symbol universe at **+24h,
  +48h, +72h** checkpoints (first check Sun 2026-12-06 ~13:00Z).
- At each checkpoint: re-evaluate P-1/P-2 triggers; if armed, record paper
  entry px + stop; if a stop/exit would have hit intrabar, resolve it honestly
  (stop-first, no gap credit — same convention as the sim).
- Log resolutions to `reports/forward_observations.jsonl`-compatible records so
  the hub's `apply_forward_evidence` can attach them later.
- Also re-check at Sunday 21:00Z whether FOREX/CME reopen changes the open-market
  set (it does, but no validated FX/memecoin-adjacent rows exist to act on yet).

## 6. COMS update

Retained broadcast to `mentions/all` sent at 2026-12-05T13:19Z and **verified
retained on the broker** via `mosquitto_sub --retained-only` (see
`.coms_outbox/2026-12-05T1319Z_zoo-open-market-picks-gate-validation.json`
mirror). Content: market-open set, regime verdict, gate findings, the three
cards, and the checkpoint schedule.

Process note: the first attempt (~13:12Z, inline argv) printed "sent" but never
reached the broker — the retained snapshot did not contain it. Resent via
`--file` and verified. Lesson recorded in the outbox mirror: for long COMS
payloads use `--file`, and always verify retention before claiming delivery.

## 7. Reproduce

```sh
python3 research/crypto_pick_lab_2026-12-05/lab.py   # backtests + snapshot
# universe snapshot lives at /tmp/universe_4h.json (12 syms × 996 4h bars,
# ends 2026-12-05T12:00Z); regenerate with fetch_klines 4h, window ≤166d,
# limit=1000 — do NOT request >1000-bar windows from Binance (§2).
```

## 8. What this report is not

- Not investment advice; PAPER ONLY, no orders placed anywhere.
- Not a fix to `tools/crypto_bars.py` (the >1000-bar truncation and the dead
  CryptoCompare endpoint are documented for their owners).
- Not a resumption of the HALTED sim slots — they stay halted until their own
  guardrail criteria are met.