# Live crawl — investments / stocks / MF / FX (+ STOCKSUNIFY)

**PAPER Theory Lab only.** Crawl: 2026-12-03 (UTC-5). Method: `curl -L` + shallow text/JSON skim.  
**Rule:** No WR/PF/Sharpe quoted from pages unless observed in a working JSON field with provenance. Unverified claims marked `<uncertain>`.

## Cross-cutting findings

| Observation | Detail |
|-------------|--------|
| **Major deploy gap** | Entire `/findstocks/portfolio2/*` tree returns **404** on live (including `learning-lab.html`, `daytrader-sim.html`, `consolidated.html`, APIs). Hub still links to these from `/findstocks2_global/` and `/investments/all-dashboards.html`. |
| **Alpha Suite path** | `/findstocks2_global/alpha_suite/` → 404; suite described on `/findstocks2_global/` landing only; `/findstocks/alpha/` → 404. |
| **DB-gated APIs** | External crawl IP gets MySQL **access denied** on `findstocks2_global/api/*` and `findforex2/portfolio/api/data.php`. UI shells load; metrics empty without DB. |
| **Working MF API** | `/findmutualfunds/api/get_stats.php` and `get_report.php` return JSON (no auth). |
| **STOCKSUNIFY** | GitHub Pages live; `data/daily-stocks.json` fetchable with structured picks. |

---

## Per-URL ledger

### `https://findtorontoevents.ca/investments/`

| Field | Value |
|-------|-------|
| HTTP | **200** (~35 KB) |
| Shell | Modern hub; not empty |
| Data feeds | Directory text only (points to stock/MF/forex/crypto/ML sub-apps) |

**Ideas (1–3):**

1. **Alt-data factor stack (research hypothesis)** — Marketing lists 7 families: Glassdoor, BDI, GPR, Dark Pool, ESG, Patents, Congressional; Questrade fee-aware stock backtests; 115+ algos `<uncertain live wiring while portfolio2 404>`.
2. **What-If / scenario lab** — Cross-asset “optimal condition finding” and simulations; map to Theory Lab mutation grid, not live sizing.
3. **ML multi-asset hub links** — Mercury / Claude Gainer / Alpha Engine cards as **paper-monitor peers** (verify each has audit3 cell before trust).

---

### `https://findtorontoevents.ca/investments/all-dashboards.html`

| Field | Value |
|-------|-------|
| HTTP | **200** (~76 KB) |
| Shell | Dense directory (40+ dashboards, 19 SQLite DBs, 19 `.joblib`, 24+ active-picks JSON) |
| Data feeds | Inventory of paths (crypto/stock/forex/MF/memecoin/ML); includes e.g. `ml_battleground/system_b_regime/` (HMM regime tag) |

**Ideas:**

1. **Sitemap-driven PoC queue** — Use as canonical checklist for which live surfaces still exist vs repo-only.
2. **HMM regime sidecar** — `system_b_regime` entry → candidate **macro gate** for long-only equity paper legs `<uncertain data freshness>`.
3. **SQLite / JSON / joblib triage** — Pair each DB with a Theory Lab catalog entry before reusing signals.

---

### `https://findtorontoevents.ca/findstocks/`

| Field | Value |
|-------|-------|
| HTTP | **200** (~134 KB) |
| Shell | Next.js events shell + embedded **Find Stocks** panel (not a dedicated `/findstocks/` app root) |
| Data feeds | Client-side daily picks UI; “STOCKSUNIFY2” regime + slippage language; last-updated timestamp on page |

**Ideas:**

1. **STOCKSUNIFY2 validation narrative** — Regime-awareness + slippage torture + immutable audit trail as **paper promotion gates** (process, not performance).
2. **Multi-repo ensemble picks** — “11+ stock analysis repositories” → treat as **feature zoo**; consolidate only via pre-registered voting/confluence rule.
3. **Daily pick monitor** — Same symbols feed as GitHub `daily-stocks.json`; use for **signal-type replication** in paper tracker.

---

### `https://findtorontoevents.ca/findstocks/research/`

| Field | Value |
|-------|-------|
| HTTP | **200** (~81 KB) |
| Shell | Long-form methodology essay (“Predictive Alpha vs Supercomputers”) |
| Data feeds | None (static educational content) |

**Ideas:**

1. **Nine-layer / eight-gate protocol** — Walk-forward, Deflated Sharpe, White’s reality check, Monte Carlo, survivorship/liquidity warnings → export to `validation_checklist.json`.
2. **“Bet-your-life” / credible vs mirage** — Use as **kill criteria copy** for Theory Lab elimination docs.
3. **Factor attribution (FF5)** — Listed as layer 7; paper-only attribution requirement before any EQUITY scale-up.

---

### `https://findtorontoevents.ca/findstocks/portfolio2/`

| Field | Value |
|-------|-------|
| HTTP | **404** |
| Shell | Apache error page |
| Data feeds | N/A |

**Ideas (from hub/docs only — `<uncertain>` on live):**

1. **115+ algo backtest engine** — TP/SL/hold + Questrade commission; referenced from `/findstocks2_global/`.
2. **Walk-forward / regime / risk_report APIs** — Paths documented on global hub (`advanced_stats.php` actions).
3. **Deploy fix** — Theory Lab should not depend on this tree until FTP restore; use STOCKSUNIFY JSON + MF API meanwhile.

---

### `https://findtorontoevents.ca/findstocks/portfolio2/learning-lab.html`

| HTTP **404**. Referenced as strategy learning / trend tracker in site updates `<uncertain>`.

**Ideas:** (1) Curriculum for post-trade review, (2) link resolved picks → mutation axes, (3) not an edge claim until live.

---

### `https://findtorontoevents.ca/findstocks/portfolio2/daytrader-sim.html`

| HTTP **404**. Site copy describes “$500/day” cost stress sim `<uncertain>`.

**Ideas:** (1) Fee-drag stress harness, (2) intraday vs swing TP/SL sensitivity, (3) high kill-prior for promotion.

---

### `https://findtorontoevents.ca/findstocks/portfolio2/consolidated.html`

| HTTP **404**. Updates cite “consensus from 55+ algorithms” `<uncertain>`.

**Ideas:** (1) Cross-algo vote aggregation signal type, (2) horizon tags (day/swing), (3) requires live JSON or DB to implement in paper.

---

### `https://findtorontoevents.ca/findstocks2_global/`

| Field | Value |
|-------|-------|
| HTTP | **200** (~70 KB) |
| Shell | Modern multi-asset landing; counters show `--` for picks/prices (JS not hydrated or DB blocked) |
| Data feeds | Describes FRED/SEC/USPTO/FINRA/GPR/Glassdoor/MSCI for alt factors |

**Ideas:**

1. **6-factor academic stack** — Momentum, Quality, Value, Earnings, Volatility, Growth; regime-adjusted composite; 9 strategies.
2. **7 alt-data families** — 50+ features; candidate EQUITY feature store for wave-3 PoCs.
3. **77 scenarios / 30 algo families** — Scenario grid for **paired paper tournaments** (arena slots).

---

### `https://findtorontoevents.ca/findstocks2_global/alpha_suite/`

| HTTP **404**.

**Ideas (from parent page only):** (1) Cross-sectional rank on 50 liquid US names, (2) conviction-weighted picks, (3) GHA daily refresh as **freshness SLO** `<uncertain>`.

---

### `https://findtorontoevents.ca/findstocks2_global/miracle.html`

| Field | Value |
|-------|-------|
| HTTP | **200** (~52 KB) |
| Shell | Rich SPA (tabs: budget, picks, leaderboard, learning, history, portfolios, watchlist) |
| Data feeds | `API_BASE = '/findstocks2_global/api'` → `dashboard2.php`, `picks2.php`, `scanner2.php`, `learning2.php`, `budget_pick2.php` — **JSON error: DB access denied** from crawl IP |

**Ideas:**

1. **Budget-constrained pick optimizer** — Ranks affordable shares with Questrade fees, CDR zero-fee flag, style filters (intraday/overnight/swing/longterm); signal = **fee-adjusted net R:R**.
2. **8-strategy day scanner** — `scanner2.php?top=N`; outputs TP/SL, questrade_fee, net_profit_if_tp fields (schema visible in JS).
3. **Self-learning tab** — `learning2.php?action=...` for pattern notes after resolved picks; paper **diary**, not auto-alpha `<uncertain efficacy>`.

*Do not read WR/PF from overview cards this session — API `ok:false`.*

---

### `https://findtorontoevents.ca/findstocks2_global/api/data.php`

| HTTP **404** (other endpoints exist under `/findstocks2_global/api/*.php`).

---

### `https://findtorontoevents.ca/findmutualfunds/portfolio1/`

| Field | Value |
|-------|-------|
| HTTP | **200** (~24 KB) |
| Shell | What-If analysis UI, scenario comparison, strategy filter |
| Data feeds | `API = '/findmutualfunds/api/'` (`get_stats.php`, `daily_refresh.php`) |

**Ideas:**

1. **NAV history sleeve** — 20 funds, 5000 NAV rows (per `get_stats`), strategies tag each selection.
2. **What-if / pre-built scenarios** — 8 `mf_whatif_scenarios` rows; education for **fee + strategy** interaction.
3. **Strategy sleeves** — ESG/Sustainable, Growth Leaders, Index Tracker, Sector Rotation, etc. → paper **allocation labels**, not alpha until excess vs benchmark.

---

### `https://findtorontoevents.ca/findmutualfunds/portfolio1/report.html`

| HTTP **200** (~16 KB). Loads `get_report.php`.

**Ideas:** (1) Daily scenario scorecards, (2) top/worst fund pick lists by strategy, (3) report cache for **automated Theory Lab MF control arm** (index trackers as benchmark).

*Live `get_report.php` showed `return_pct: 0` for all rows at crawl — stale same-day or missing NAV move; no performance inference.*

---

### `https://findtorontoevents.ca/findmutualfunds/portfolio1/stats.html`

| HTTP **200** (~18 KB). System health: NAV freshness, tables, selections/strategy.

**Ideas:** (1) NAV staleness gate (reject picks if nav_status stale), (2) `selections_per_strategy` balance monitor, (3) `daily_refresh.php` hook for cron parity checks.

**Sample API (`get_stats.php`):** `active_strategies: 9`, `latest_nav_date: 2026-02-06`, `mf_backtest_results: 0` `<uncertain why backtests zero>`.

---

### `https://findtorontoevents.ca/findforex2/`

| Field | Value |
|-------|-------|
| HTTP | **200** (~5 KB) |
| Shell | Lightweight landing |
| Data feeds | None inline |

**Ideas:**

1. **15 pairs × 8 strategies** — Momentum/trend/S/R/breakout confluence `<uncertain pair list on page>`.
2. **Portfolio backtest + live monitor** — Linked tools for TP/SL/hold history.
3. **Education-first** — Use as FOREX paper **cost + pip** template.

---

### `https://findtorontoevents.ca/findforex2/portfolio/`

| HTTP **200** (~70 KB). Interactive portfolio tool; stats counters load via JS.

**Ideas:** (1) Multi-strategy signal grid per pair, (2) scenario compare / optimal params UI, (3) API `data.php?type=stats` for pick counts — **blocked by DB** this crawl.

---

### `https://findtorontoevents.ca/findforex2/portfolio/stats/`

| HTTP **200** (~25 KB). System status + learning widgets.

**Ideas:**

1. **384-combo learner** — 8 TP × 8 SL × 6 hold periods per algorithm → **bounded grid search** protocol for paper params.
2. **990-combo permutation scan** — Exhaustive TP/SL/hold pip grid; use only with **walk-forward holdout** to avoid overfit.
3. **Algorithm breakdown table** — Picks + avg score by algo; signal type = **confluence score**, feed = internal DB `<uncertain external access>`.

---

### `https://eltonaguiar.github.io/STOCKSUNIFY/`

| Field | Value |
|-------|-------|
| HTTP | **200** (~22 KB) |
| Shell | Static GitHub Pages report |
| Data feeds | `data/daily-stocks.json` (30 picks at crawl); algorithms named on page |

**Ideas:**

1. **Technical Momentum multi-horizon** — RSI, volume surge/z-score, breakout, Bollinger squeeze; horizons 24h/3d/7d/1m; explicit SL in JSON.
2. **Composite Rating / CAN SLIM tracks** — Separate scoring branches; good for **ablation** (which rule family adds lift?) — lift **unmeasured** here.
3. **Roadmap gaps** — Page lists **ML Ensemble (XGBoost)** and **Pairs Trading** as not yet automated → future PoC slots, not live signals.

---

## TOP 10 Theory Lab ideas (actionable)

| # | Idea | Signal / method | Feed if visible |
|---|------|----------------|-----------------|
| 1 | Fee-aware budget pick optimizer | Net R:R after Questrade + CDR | `findstocks2_global/api/budget_pick2.php` (DB) |
| 2 | STOCKSUNIFY momentum confluence | RSI + vol z-score + squeeze/breakout | `eltonaguiar.github.io/.../daily-stocks.json` |
| 3 | MF strategy-tagged NAV sleeve | Strategy label → fund pick | `findmutualfunds/api/get_stats.php`, `get_report.php` |
| 4 | Forex 384/990 param grids | TP/SL/hold search with caps | `findforex2/portfolio/stats/` + `learning` API |
| 5 | Six academic factors + regime tilt | Cross-sectional factor rank | Described on `findstocks2_global/` (suite 404) |
| 6 | Seven alt-data families | Feature store (ESG, patents, GPR…) | FRED, EDGAR, USPTO, etc. per hub copy |
| 7 | Research nine-layer gates | Process-only promotion filter | `/findstocks/research/` static |
| 8 | Miracle scanner2 day book | Multi-strategy scored picks | `scanner2.php` (DB) |
| 9 | Consolidated 55+ algo vote | Consensus long signal | **404** — repo/updates only `<uncertain>` |
| 10 | HMM regime from ML battleground | Macro gate for long bias | `all-dashboards.html` → `system_b_regime` `<uncertain>` |

---

## Follow-ups for Theory Lab

1. Restore or mirror `/findstocks/portfolio2/` on FTP before any equity PoC depends on those APIs.
2. Fix MySQL host allowlist for read-only stats OR expose sanitized public JSON snapshots for Miracle/Forex.
3. Wire `daily-stocks.json` + MF APIs into `paper_tracker/book.json` as **CONTROL / feature** legs, not promoted alpha.