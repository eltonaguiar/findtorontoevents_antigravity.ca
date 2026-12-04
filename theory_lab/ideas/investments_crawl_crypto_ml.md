# Investments crawl — crypto / ML live surfaces

**Crawl UTC:** 2026-12-03 (~16:57Z)  
**Framing:** PAPER ONLY · NOT MONEY-READY · exploratory inputs for `theory_lab/` (`T-*` IDs, `theory_lab/paper_tracker/book.json`).

**Method:** HTTP GET each URL (curl, follow redirects). Metrics below are **only** from live responses or on-page labels at crawl time — not backfilled from memory. Where surfaces disagree or backends fail, marked **&lt;uncertain&gt;**.

---

## Summary table

| URL | HTTP | Notes |
|-----|------|--------|
| `/findcryptopairs/portfolio/` | 200 | UI loads; backs onto `data.php` / `backtest.php` |
| `/findcryptopairs/winners.html` | 200 | Live `crypto_winners.php` works |
| `/findcryptopairs/algo-competition-enhanced.html` | 200 | **API broken** (PHP parse error) |
| `/findcryptopairs/audit-trail.html` | 200 | GH fallback + price failover chain |
| `/findcryptopairs/api/meme_scanner.php` | 200 | Empty payload at crawl |
| `/crypto_ml_edge/dashboard/` | 404 | Not on server |
| `/crypto_roocode/` | 200 | v4.1 ML predictor dashboard |
| `/crypto_roocode/live-picks.html` | 200 | Forward forensics / fix log |
| `/asterdex_paper/dashboard.html` | 404 | Not on server |
| `/trading/dashboard.html` | 404 | Not on server |
| `/trading/atm_dashboard.html` | 404 | Not on server |
| `/pair-fingerprints.html` | 200 | Fingerprints + spike UI (GH + client routing) |
| `/predictions/dashboard/` | 200 | Leaderboard JSON (local + GH) |
| `/updates/ml-live-picks.html` | 200 | ML trainer fix checklist |
| `/updates/claude-ml-gainer.html` | 200 | Claude gainer ML tracker |
| `/updates/antigravity-ml-gainer.html` | 200 | Antigravity gainer + forensics JSON |
| `/updates/WINNING_CRYPTO_SYSTEM_MARCH2026.html` | 200 | 4-layer rules doc (no live API) |

---

## Per-URL skim

### `https://findtorontoevents.ca/findcryptopairs/portfolio/`

- **Status:** 200 · title *Crypto Portfolio Analysis | FindCryptoPairs* (~66 KB HTML).
- **Observed:** Tabs for What-If, Compare Strategies, Optimal Finder, Signals; optional DB setup (`setup_schema.php`, `seed_signals.php`, `fetch_prices.php`); PHP backends `data.php`, `backtest.php`, `optimal_finder.php`. At crawl, `data.php?type=stats` returned **404 Object not found** &lt;uncertain&gt; whether DB ever initialized on prod.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-PORTFOLIO-GRID** — Paper-replay strategy combos via existing `backtest.php` parameters (fees, capital) once schema seeded; log to `theory_lab/paper_tracker/` instead of claiming live edge.
  2. **T-CRYPTO-OPTIMAL-FINDER** — Use `optimal_finder.php` sweeps only as *hypothesis generators*; graduate only after paired-excess vs BTC hold in Theory Lab methodology.
  3. **T-CRYPTO-MULTI-STRATEGY-ALLOC** — Treat “Compare Strategies” equity curves as paper portfolio weights; cap leverage at 1× for paper book.

---

### `https://findtorontoevents.ca/findcryptopairs/winners.html`

- **Status:** 200 · *Crypto Winner Scanner | Multi-Asset Intelligence*.
- **Observed:** 7-factor scorecard (0–100), confidence tiers; API `/findcryptopairs/api/crypto_winners.php`. Live probe `?action=stats`: `overall_win_rate` **41.3%**, `resolved` **578**, `significance.is_significant` **false**, `p_value` **0.9995**, note says not distinguishable from coin flip. Page footer still cites **8.3% WR (1/11)** &lt;uncertain&gt; stale copy vs API. `?action=scan` returned **3** open signals (e.g. INJ_USDT) at crawl.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-WINNER-TIER-GATE** — Paper only signals with score ≥ threshold where API `factors_json` shows agreement on volume surge + MTF momentum; kill if paired excess fails.
  2. **T-CRYPTO-INDEPENDENT-MOVE** — From API field `btc_correlation.note: "Independent move"` — paper alts when BTC drawdown & coin positive momentum (factor already scored).
  3. **T-CRYPTO-SCANNER-NULL** — Use API’s explicit coin-flip null (z, CI) as mandatory kill hook before any catalog promotion.

---

### `https://findtorontoevents.ca/findcryptopairs/algo-competition-enhanced.html`

- **Status:** 200 page · **backend FAIL** — `api/algo_competition.php?action=current` returns PHP **Parse error** line 6 (unexpected `[`) on live server.
- **Observed:** Static copy: 11 meme algos, 6h GHA schedule, CoinGecko + Kraken, consensus when 2+ algos agree; EMA-spread “confidence” definition.
- **Theory Lab ideas (paper):**
  1. **T-MEME-ALGO-CONSENSUS** — Paper entries only when ≥2 algos align (per page rules) once PHP52-safe API restored.
  2. **T-MEME-ANTI-DUMP-FILTER** — Wire `anti_dump` safety score gate from competition roster into paper meme book.
  3. **Fix-first POC** — Repair `algo_competition.php` under `validate_php52.py` before any Theory Lab meme theories reference this surface.

---

### `https://findtorontoevents.ca/findcryptopairs/audit-trail.html`

- **Status:** 200 · fetches competition API + GH `audit_trail/data/dashboard_payload.json`; live prices Binance → CoinGecko → CryptoCompare.
- **Observed:** Same competition API error likely breaks primary load &lt;uncertain&gt; GH fallback may still populate partial UI.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-AUDIT-REPLAY** — Ingest GH `dashboard_payload.json` into paper mark script for forward PnL without DB.
  2. **T-CRYPTO-PRICE-FAILOVER-LATENCY** — Paper slippage model using which price leg (Binance vs CG) fired; measures execution realism.
  3. **T-CRYPTO-PICK-PROVENANCE** — Every paper fill must carry pick `entry time EST + reason` fields mirrored from audit trail schema.

---

### `https://findtorontoevents.ca/findcryptopairs/api/meme_scanner.php`

- **Status:** 200 · body: `{"ok":true,"count":0,"winners":[]}`.
- **Theory Lab ideas (paper):**
  1. **T-MEME-SCANNER-EMPTY-REGIME** — Treat zero winners as regime filter; paper hypothesis: only arm meme book when `count>0` AND liquidity gates pass.
  2. **T-MEME-01 hook** — When scanner populates, cross-check against catalog `T-MEME-*` Reddit/whale theories (still untested).
  3. **Hourly poll** — Add meme_scanner to Theory Lab free-data failover table alongside Binance.

---

### `https://findtorontoevents.ca/crypto_ml_edge/dashboard/`

- **Status:** **404** Object not found.
- **Theory Lab ideas (paper):**
  1. Deploy or retire URL — until 200, no graduation path.
  2. &lt;uncertain&gt; whether intended duplicate of `crypto_roocode/` or deprecated path.

---

### `https://findtorontoevents.ca/crypto_roocode/`

- **Status:** 200 · *Antigravity ML Crypto Predictor v4.1*.
- **Observed:** Separates BACKTEST vs FORWARD sections; on-page “reality check” text (e.g. backtest WR **58.8%** vs forward **18%** — **self-reported on page**, not independently verified here). GH-linked raw data; strategy health scorecard; note that backtest supertrend winners not in forward &lt;uncertain&gt; wiring gap.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-BT-FW-BRIDGE** — Paper A/B: forward book that only adds backtest MC-pass strategies listed on page, measure forward decay.
  2. **T-CRYPTO-NIGHTLY-RETRAIN** — Log training_results from GH as paper feature version pins (no live capital).
  3. **T-CRYPTO-HEALTH-SCORECARD** — Use scorecard dimensions as paper kill switches (halt marks when health red).

---

### `https://findtorontoevents.ca/crypto_roocode/live-picks.html`

- **Status:** 200 · *ANTIGRAVITY-CLAUDEOPUS* forensics.
- **Observed:** Page labels **34** closed forward picks v1.2; discloses poor forward PF/Sharpe (on-page metrics — treat as surface disclosure). Root-cause sections: BUY vs SELL imbalance, SL slippage (18 events), duplicate symbol exposure; fixes v1.3–v1.5 listed.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-DIRECTION-SPLIT** — Paper separate books for BUY vs SELL forward signals; kill weak side per live direction analysis UI.
  2. **T-CRYPTO-SL-ENFORCEMENT** — Paper simulator with explicit slippage penalty when SL “fails”; matches forensic counts as stress test.
  3. **T-CRYPTO-MAX-PER-SYMBOL** — Enforce `MAX_PER_SYMBOL=1` in paper tracker before any forward promotion.

---

### `https://findtorontoevents.ca/asterdex_paper/dashboard.html`

- **Status:** **404**.
- **Ideas:** Defer; &lt;uncertain&gt; if AsterDEX paper sim lives elsewhere in repo only.

---

### `https://findtorontoevents.ca/trading/dashboard.html` · `atm_dashboard.html`

- **Status:** **404** both.
- **Ideas:** No crawl signal; check git for intended deploy path before Theory Lab trading theories reference these URLs.

---

### `https://findtorontoevents.ca/pair-fingerprints.html`

- **Status:** 200 · SPIKE + fingerprint tabs; links GHA workflow `pair-fingerprint-scan.yml`.
- **Observed:** Client routes `spike_scanner` / `pair_fingerprint` actions; enriches from GH `active_picks.json` + Kimi `live_signals_now.json`. Direct `spike_scanner.php` at site root **404** &lt;uncertain&gt; PHP may live under another path.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-SPIKE-SEVERITY** — Paper entries on URGENT/ALERT spikes only; hold capped by `max_hold_hours` in spike object.
  2. **T-CRYPTO-FINGERPRINT-BEHAVIOR** — Map `fingerprint_behavior` (TRENDING, etc.) to existing `T-CRYPTO-*` catalog mutations.
  3. **T-MULTI-SOURCE-SPIKE** — Require both alpha_engine pick + fingerprint agreement before paper mark.

---

### `https://findtorontoevents.ca/predictions/dashboard/`

- **Status:** 200 · crowd consensus + predictor leaderboard.
- **Observed:** Data from `predictions/data/leaderboard.json` (GH mirror `updated_at` **2026-03-26** — **stale vs crawl date** &lt;uncertain&gt; live local copy). Top rows include platforms polymarket/stocktwits with extreme WR in JSON — **verify resolution methodology before any paper use** &lt;uncertain&gt;.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-CROWD-CONSENSUS** — Paper fade or follow aggregated per-coin consensus with strict out-of-sample window.
  2. **T-CRYPTO-PREDICTOR-TIER** — Only paper-copy predictors marked tier rules in JSON after manual resolution audit.
  3. **T-CRYPTO-SOURCE-LINK** — Mandate click-through verification field before paper book ingests a prediction.

---

### `https://findtorontoevents.ca/updates/ml-live-picks.html`

- **Status:** 200 · fix deployment tracker for ML trainer.
- **Observed:** GH JSON: `closed_picks.json`, `active_picks.json`, `training_results.json` under `ml_crypto_predictor/enhanced_models/`.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-FIX-REGISTRY** — Treat each “Fix #1–#7” as pre-registered paper experiment (threshold, ATR SL, BTC regime, max concurrent, timeframe preference).
  2. **T-CRYPTO-LOSS-FEEDBACK** — Paper cycle: append closed losses to training feature log; measure if forward n improves (no capital).
  3. **T-CRYPTO-VERSION-PIN** — Paper marks tagged `model_version` from JSON for walk-forward stability.

---

### `https://findtorontoevents.ca/updates/claude-ml-gainer.html`

- **Status:** 200 · reverse-engineered gainer ML UI.
- **Observed:** Loads GH `claude_ml_performance.json`, `claude_live_picks.json`, `claude_scan_log.json`; shows feature importance + pipeline (architecture section).
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-CLAUDE-GAINER-MIRROR** — Parallel paper book tracking same JSON feeds; compare to Antigravity forward ledger.
  2. **T-CRYPTO-TOP-FEATURES** — Extract ranked features into `theory_lab/gainers/` scan only — hypotheses until paper paired-excess.
  3. **T-CRYPTO-SCAN-HISTORY** — Use `claude_scan_log.json` for timestamp leakage checks before paper backfill.

---

### `https://findtorontoevents.ca/updates/antigravity-ml-gainer.html`

- **Status:** 200 · performance + loss forensics JSON endpoints on same origin `updates/data/`.
- **Observed:** Fetches `antigravity_ml_performance.json`, `antigravity_ml_loss_forensics.json`, `antigravity_ml_backtest_results.json`, live gainer PHP URLs, CryptoCompare prices.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-LOSS-FORENSICS** — Cluster loss reasons from JSON; each cluster → mutation axis per `ELIMINATION_CRITERIA.json`.
  2. **T-CRYPTO-GAINER-API-CHAIN** — Paper signal only when ALPHA_URL + CRYPTO_GAINER_URL agree (failover if one empty).
  3. **T-CRYPTO-BT-JSON-SEED** — Seed paper hypotheses from backtest_results JSON with mandatory forward confirmation window.

---

### `https://findtorontoevents.ca/updates/WINNING_CRYPTO_SYSTEM_MARCH2026.html`

- **Status:** 200 · static methodology (4-layer architecture, Kelly sizing, three lines of defense).
- **Observed:** No live JSON at crawl — educational/rules page.
- **Theory Lab ideas (paper):**
  1. **T-CRYPTO-4LAYER-CHECKLIST** — Encode BUY/SELL condition counts (5–7 “STRONG”) as paper gate before ML overlays.
  2. **T-CRYPTO-KELLY-CAP** — Paper position sizes via Kelly formula on page but hard-cap at conservative fraction (paper desk rule).
  3. **T-CRYPTO-STARTER-3RULES** — Minimal paper system: implement “3 rules only” block as baseline benchmark for fancier ML theories.

---

## TOP 10 Theory Lab ideas (PAPER ONLY)

1. **Winner-scanner coin-flip gate** — Use live `crypto_winners.php?action=stats` significance block; do not size paper book until `is_significant` or Theory Lab n threshold met.
2. **Meme algo consensus (post-PHP fix)** — 2+ algos agree (competition page rule) → paper meme entry; API must parse under PHP 5.2 first.
3. **Independent-move alt paper lane** — When winner API marks BTC down / coin up, isolate paper alt sleeve vs BTC benchmark.
4. **Forward/backtest bridge (roocode)** — Paper-forward only strategies that pass backtest MC gate on v4.1 dashboard; measure gap explicitly.
5. **BUY/SELL split book (live-picks forensics)** — Two paper ledgers; kill side with negative forward disclosure before blending.
6. **SL slippage stress model** — Parameterize paper marks using forensic “SL enforcement failures” counts from live-picks page.
7. **ML fix pre-registration** — Map ml-live-picks Fix #1–#7 to distinct `T-CRYPTO-*` paper experiments with version pins in `book.json`.
8. **Pair-fingerprint spike severity** — URGENT/ALERT-only paper entries from `pair-fingerprints.html` spike builder + GH active picks.
9. **Crowd consensus skeptic track** — Ingest predictions leaderboard only after resolution audit; paper “anti-crowd” leg when tiers look too clean &lt;uncertain&gt;.
10. **4-layer rules baseline** — March 2026 checklist + Kelly cap as simple paper control strategy against ML-heavy theories.

---

## Follow-ups (ops, not theory)

- Repair **`algo_competition.php`** (live parse error) — blocks competition + audit-trail primary load.
- **404 cluster:** `crypto_ml_edge`, `asterdex_paper`, `trading/*` — deploy or remove links from catalogs.
- Reconcile **winners.html footer stats** vs live **`?action=stats`** API.
- Refresh **`predictions/data/leaderboard.json`** on production if dashboard should be current.

*End of crawl — PAPER ONLY.*