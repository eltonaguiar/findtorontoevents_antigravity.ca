# Investments multi-system crawl — Hub, Goldmine, aggregation (Theory Lab)

**Probe date:** 2026-12-03 (HTTP `curl -L`, body skim + keyword extract).  
**Scope:** User-supplied live URLs + `eltonaguiar/CLAWSOFDOOM` README (via `gh api`).  
**Rule:** No invented WR/PF. Numbers below are **quoted only when visible on a fetched page** and tagged `[SRC: …]`. Live JSON/API values marked **&lt;uncertain&gt;** when the probe could not verify them.

---

## URL reachability summary

| URL | HTTP | Notes |
|-----|------|--------|
| findtorontoevents.ca/hub/ | **404** | Object not found |
| eltonaguiar.github.io/…/hub/ | **404** | GitHub Pages missing |
| findtorontoevents.ca/cross_aggregation/ | **403** | Access forbidden (exists but blocked) |
| findtorontoevents.ca/mercury2/ | **404** | Object not found |
| findtorontoevents.ca/riseoftheclaw.html | **200** | KIMI Claw algorithm battle royale |
| findtorontoevents.ca/alpha_engine/live_dashboard.html | **200** | Live autonomous dashboard |
| findtorontoevents.ca/alpha_engine/premium_dashboard.html | **200** | Premium signal shell |
| findtorontoevents.ca/genome/ | **200** | Strategy DNA unified catalog |
| findtorontoevents.ca/battleground/ | **200** | Superpowers arena / horse race |
| findtorontoevents.ca/breakout_arena/ | **200** | 3-system breakout forward test |
| findtorontoevents.ca/regime_terminal/ | **200** | HMM regime terminal |
| findtorontoevents.ca/meta_strategy/ | **404** | Object not found |
| ml_battleground/arena + system_a/b/c | **200** | SUPERPOWERS ML horse race |
| live-monitor/goldmine-dashboard.html | **200** | Goldmine Checker UI |
| live-monitor/research/live-vs-research.html | **200** | Static research ↔ live crosswalk |
| investments/goldmines/windsurf/ | **200** | GOLDMINE_WS consolidated tracker |
| findtorontoevents.ca/audit/ | **200** | Unified audit (~1.4MB HTML) |
| findstocks/kimis_claw/leaderboard.html | **404** | Object not found |
| STOCKS/algorithm-competition.html | **200** | Simulated algo arena |

**API spot-check:** `GET /live-monitor/api/goldmine_tracker.php?action=summary` returned **PHP parse error** (`unexpected ':'` line 725) — dashboard KPIs may be stale or client-only empty states. **&lt;uncertain&gt;** for current aggregate goldmine stats until PHP is fixed and re-probed.

**Pattern:** Several **navigation hubs** (`/hub/`, `meta_strategy/`, `mercury2/`, GitHub `hub/`, Kimi leaderboard) are dead or forbidden while **leaf arenas** (genome, battleground, ml_battleground, goldmine pages) remain live → fragmentation without a single cross-system index.

---

## CLAWSOFDOOM README theme (GitHub, reachable)

| Theme | Detail |
|-------|--------|
| Positioning | **v2 = working system, no broken ML** — removed LightGBM/SHAP pipeline where **0 models pass DSR** |
| Strategies | Connors RSI-2, Fib pullback, VIX/F&G fear reversal — literature-cited, minimal deps |
| Ops | `trade.yml` every 30m; patches for cost model + DSR gate in legacy `crypto_ml_edge` |
| Claimed expectations | README table cites **expected** WR 68–73% per strategy — **not verified here**; treat as author intent, not live goldmine proof |

**Graveyard lesson for Theory Lab:** Sophisticated ML battlegrounds can be **operationally dead** while simple rule systems ship — aligns with live pages showing **ML Ensemble: 0 picks imported** on GOLDMINE_WS and ensemble-only/killed-strategy patterns on alpha live dashboard.

---

## Cross-system surfaces (what actually aggregates)

1. **Goldmine Checker** — “Every pick, every page, tracked” across stocks, crypto, forex, sports, penny, daily report cache `[SRC: goldmine-dashboard.html]`.
2. **live-vs-research.html** — Crosswalk KIMI research catalog ↔ goldmine live; explicit throttle/kill table for algos `[SRC: live-vs-research.html, generated Feb 16 2026]`.
3. **GOLDMINE_WINDSURF** — Multi-asset proof score, dead-data detector, duplicate page audit (`/STOCKS/` vs `/findstocks/`) `[SRC: windsurf.html]`.
4. **genome/** — Unified catalog with verdicts EDGE / MARGINAL / TRAP / DEAD / PHOENIX; “Alpha Engine Cross-Aggregation” nav hook `[SRC: genome.html]`.
5. **battleground/** + **ml_battleground/arena.html** — Survivor strategies, permutation engine (Bayesian, Dempster–Shafer, regime, Phoenix), **consensus when 2+ systems agree** `[SRC: battleground.html, ml_arena.html]`.
6. **alpha_engine/live_dashboard.html** — `KILLED_STRATEGIES` excluded from aggregate WR; failing strategies run **ensemble-only** (confluence, not solo promotion) `[SRC: live_dashboard.html]`.
7. **findtorontoevents.ca/audit/** — Canonical policy-clean / intrabar-truth aggregates (JS-fed JSON); not re-quoted here — **&lt;uncertain&gt;** intraday vs this probe.

---

## Goldmine / graveyard signals (page-sourced, not re-audited)

| Signal | Source page | Theory Lab use |
|--------|-------------|----------------|
| ~42% overall WR, net negative across 1,849 picks / 6 systems | live-vs-research | Baseline for **AI-10** (reject unreproducible research WR) |
| Backtest vs live correlation cited as poor; momentum/breakout/Ichimoku dominate signals while forward-validated set under-deployed | live-vs-research | Prioritize **forward-validated 5** over research catalog breadth |
| Pipelines **dead since Feb 12** (sports 0% resolved, meme 0% WR / no feed) | live-vs-research | Halt MEME/sports theories in catalog until outcome API exists (FR-03, NOT_IMPLEMENTED) |
| Forex on live-monitor **not archived** to goldmine | live-vs-research | Ingestion task before any FOREX promote |
| CAN SLIM + ML Ensemble **DEAD / 0 imports** | windsurf.html | Wire production pick path or mark ELIMINATED in tracker |
| crypto_winners v2 prior **8.3% WR** banner; separate algo-performance cited as stronger crypto path | riseoftheclaw / related live-monitor links on winners.body | Cross-system **compare lane** not single WR headline |
| ML arena backtest leaderboard: Regime (B) **56.6% WR, Sharpe 9.91** vs Filter/Net negative Sharpe — labeled backtest, not live | ml_arena.html | Regime-primary ensemble weighting hypothesis; live **&lt;uncertain&gt;** |
| Genome **TRAP** = high WR, negative expectancy; **PHOENIX** = revived from DEAD | genome.html | Mutation-before-kill protocol target list |

---

# TOP 12 Theory Lab ideas

Emphasis: **graveyard/goldmine lessons** and **cross-system aggregation**.

### 1. Fix goldmine API + make it the single write bus  
Repair `goldmine_tracker.php` parse error (PHP 5.2-safe). Every signal surface (forex live-monitor, sports, CAN SLIM, ML ensemble, alpha_engine JSON exports) must append rows to one schema. **Until then, all cross-system WR claims are &lt;uncertain&gt; at source.**  
*Ties:* FR-01 (audit2 forward read-only panel), windsurf dead-data detector.

### 2. Ship a live **Investment Hub index** (replace 404 `/hub/`)  
Static or lightweight hub listing: Goldmine, Genome, Battleground, ML Arena, Regime Terminal, Audit, Theory Lab — with reachability badges (404/403/degraded API). Stops agents and users from guessing URLs. **cross_aggregation (403)** should either open read-only or document why forbidden.

### 3. Import **live-vs-research throttle matrix** into `ELIMINATION_CRITERIA.json`  
Map page verbs (KILL, DISABLE, THROTTLE 50/70%, REBUILD) to Theory Lab `hard_kills` + paper_tracker actions. Research catalog entries linked to a goldmine system_id get auto **WATCH/ELIMINATED** when live row count or net P&amp;L fails K1/K2.  
*[SRC: live-vs-research.html action tables]* — refresh dates matter; re-probe after ingest fix.

### 4. **Cross-system consensus pick** (2+ independent systems, same symbol/direction)  
Production pattern already sketched: ml_battleground consensus panel, battleground Dempster–Shafer combos, alpha **ensemble-only** for solo-toxic strategies. Theory Lab PoC: log consensus legs in `paper_tracker/book.json` with paired-excess vs each leg alone (FR-04). **Do not size on consensus until n≥50 closed paper rows.**

### 5. **Genome verdict sync** — no OPEN theory without catalog + goldmine lineage  
Promote only if unified catalog shows EDGE (or gated MARGINAL) **and** goldmine has ≥N resolved for that `dna_hash` / strategy key. Auto-queue TRAP/DEAD for mutation (FR-02); PHOENIX candidates get isolated paper sleeve, not main book.

### 6. **Graveyard lesson: research prestige ≠ live edge**  
live-vs-research states research “B+ / 35+ strategies” vs live ~42% aggregate `[SRC: live-vs-research.html]`. Theory Lab default: **AI-10** — any WR/PF in chat or peer docs without `[SRC: goldmine row | audit JSON | reproduced script]` → UNMEASURED. Pair with AI-01 intrabar honesty for ETF/daily marks.

### 7. **Regime-upstream aggregation**  
Regime Terminal (HMM, 7 states) and ML System B already marketed as **primary ranker**. Standard pipeline for new theories: `regime_terminal → pass/fail gate → scanner → goldmine → audit`. Breakout Arena and three live breakout systems become **regime-conditional** mutations, not global promotes.

### 8. **CLAWSOFDOOM “proven-only” lane vs orphan ML**  
Parallel track in Theory Lab: (a) rule strategies with published priors + paper forward test; (b) freeze new hedge-lib integrations without production caller (repo wiring rule). README’s “removed broken ML” is the template for **killing DSR-fail stacks** before they generate public picks.

### 9. **Windsurf dead-data CI gate**  
Automate weekly crawl: systems with `pill-dead`, zero imports, or “pipeline dead since Feb 12” flip `STATUS.json` to **INGEST_BLOCKED**. Include duplicate-page audit (`/STOCKS/` vs `/findstocks/`) so aggregation does not double-count.

### 10. **Competition arenas → weight nudges only**  
riseoftheclaw elimination engine + STOCKS algorithm-competition sim are **governance UX**, not capital allocation. Export leaderboard deltas to COMS/FR-07 dual-desk summary; never promote to audit3 without resolver-grade cohort.

### 11. **Breakout Arena winner-takes-all → pre-merge filter**  
Three breakout approaches forward-test with “only winner survives.” Use survivor symbol/universe filters as **input constraints** to cross_aggregation (when 403 cleared), not as standalone size-up. Losers feed genome DEAD with reason code `BREAKOUT_ARENA_LOSS`.

### 12. **Audit ↔ Theory Lab closed loop**  
`/audit/` already aggregates policy_clean_net + intrabar truth; Theory Lab FR-01 adds read-only forward rows for hypotheses. Investment multi-system crawl becomes: **hypothesis in catalog → paper in theory_lab → goldmine resolution → audit class tile → mutate or ELIMINATE**. Hub page links to this MD as the crawl changelog.

---

## Suggested next probes (when API fixed)

- `goldmine_tracker.php?action=systems` + `action=stats` — verify live aggregates (**&lt;uncertain&gt;** today).
- Raw JSON: `ml_battleground/*/data/dashboard.json` (pages already point to GitHub raw).
- `genome/` data endpoint (if any) for live TRAP/DEAD counts vs static HTML shell.

---

## Provenance

- HTTP status table: `curl` 2026-12-03.
- Content quotes: saved HTML under local probe (`/tmp/theory_crawl/*.html`).
- CLAWSOFDOOM: `gh api repos/eltonaguiar/CLAWSOFDOOM/readme`.
- Theory Lab hooks: `theory_lab/FUTURE_RESEARCH_PARKING_LOT.md`, `ELIMINATION_CRITERIA.json`, `QUANT_STRATEGIST_REVIEW_2026-12-03.md`.