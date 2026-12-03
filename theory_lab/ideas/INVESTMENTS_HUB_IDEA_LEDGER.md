# Investments hub crawl → Theory Lab idea ledger (2026-12-03)

**PAPER ONLY.** Source: user Level-1/2 crawl of `/investments/` + spot probes.  
Do **not** treat page WR/PF as truth without audit3/intrabar. Mark page claims `<uncertain>`.

## Crawl hygiene (verified this session)

| URL | Status | Note |
|-----|--------|------|
| `/investments/`, `all-dashboards.html` | 200 | Master directory — use as sitemap |
| `/hub/` | **404** | Prefer GH Pages hub mirror if needed |
| `/cross_aggregation/` | **403** | ModSecurity? try alternate path later |
| `/meta_strategy/` | **404** | Dead link in directory |
| stocks/forex/crypto/alpha/genome/regime/breakout | 200 | Live shells; many JS-fed |

## Goldmine lessons (live-vs-research page — treat as hypothesis fuel)

Page states forward survival ~22% and backtest/forward correlation ~0.34 `<uncertain — verify against dated goldmine DB>`.  
Operational idea for Theory Lab: **KEEP / MONITOR / THROTTLE / DISABLE / KILL** ladder already matches our K1–K7.

Ideas to steal (method, not numbers):
- **IH-01** Require forward clock before any “KEEP & SCALE” language.
- **IH-02** Explicit THROTTLE % mutations (70%/50%) as Theory Lab mutation axis.
- **IH-03** “Edge Confluence” rebuild after meme/consensus kill — aligns with our confluence scanner.

## Nine-layer validation (`/findstocks/research/`)

Steal the **process**, not the marketing confidence:
1. Pre-commit assumptions  
2. Integrity / PIT audit  
3. Cost realism  
4. Multi-path / regime sims  
5. DSR / White reality check  
6. Adversarial ±20% params  
7. Factor attribution (FF5)  
8–9. `<uncertain>` remaining layers — read page for exact labels before citing  

**IH-04** Map nine layers → checklist JSON in `theory_lab/validation_checklist.json` (gate PoC→paper).

## Regime Terminal

HMM / Gaussian regimes, multi-confirm, CASH in chop.
- **IH-05** Gate all OPEN paper legs with regime ∈ {Strong Bull, Mild Bull} for long-only equities; CASH → flat.
- **IH-06** Require N-of-M confirms stable ≥3 bars (same idea as our min_votes).

## Breakout Arena

Multi-approach forward tournament; only winner survives.
- **IH-07** Run Theory Lab families as **arena slots** with shared cost + paired-excess; weekly kill bottom quartile.

## Genome / battleground

EDGE / ASYMMETRIC / MARGINAL / TRAP / DEAD / PHOENIX taxonomy.
- **IH-08** Adopt genome status labels on `paper_tracker/performance.json`.
- **IH-09** Phoenix = re-test eliminated theory **only** via pre-registered mutation (M-107), never silent revive.

## Crypto winners / ML edge / AsterDEX paper

Multi-factor score, BTC regime gate, correlation rejection, RSI overbought filter; paper traders; DSR-gated models `<uncertain>`.
- **IH-10** Import **BTC regime gate + corr rejection** into CRYPTO paper rules.
- **IH-11** AsterDEX/ATM dashboards = paper-monitor peers; dual-mark only, no merge.
- **IH-12** Treat “Winning Crypto System March 2026” pages as **graveyard candidates** until audit3 cell exists.

## Stocks / Learning Lab / $500 day sim / Alpha Suite / Miracle

- **IH-13** Learning Lab = curriculum for mutation education; not a live edge claim.
- **IH-14** Daytrader sim = stress harness for cost sensitivity (do not promote day-PnL goals).
- **IH-15** Alpha Suite factors → candidate features for EQUITY PoC wave-3 (value/quality/mom) after free-data rebuild.
- **IH-16** Miracle daytrade page = high kill prior; paper curiosity only.

## Mutual funds

Pages endorse index vehicle; fund analysis tools for **fee drag** education.
- **IH-17** MF what-if = CONTROL education vs SPY sleeve; never alpha unless fee-adjusted excess proven.

## Forex portfolio tools

What-if / optimal finder / backtest history via API.
- **IH-18** Pull forex API schemas for free-data PoC inputs; keep half-size until costs clear.
- **IH-19** Competition JSON (`competition-forex.json`) = idea source, not truth.

## Cross-system / Mercury / Rise of Claw / Alpha Engine / Claws of Doom

- **IH-20** Cross-aggregation pattern: only emit when ≥K independent systems agree (confluence of **systems**, not just indicators).
- **IH-21** Mercury/Claw/Alpha = shadow feeds; require audit3 non-KILL + forward n before paper OPEN size > watch.
- **IH-22** CLAWSOFDOOM repo = external graveyard/swarm patterns — document, don’t auto-trade.

## Master directory meta-idea

- **IH-23** Maintain `theory_lab/ideas/sitemap_investments.json` of URL→HTTP status→last_probed to avoid relying on dead hub/404s.
- **IH-24** Prefer `/audit`+`/audit3` as **court**; investments dashboards as **witnesses**.

## Priority next actions for OMS

1. Build `validation_checklist.json` from nine-layer page (IH-04).  
2. Regime gate hook on paper mark (IH-05).  
3. Genome status field on performance rows (IH-08).  
4. Wave-3 PoCs: factor tilt from Alpha Suite descriptions (IH-15) — free yfinance only.  
5. Subagent enrichments land in sibling `investments_crawl_*.md` files.

## Crypto/ML subagent enrich (2026-12-03)
See `investments_crawl_crypto_ml.md`. Priority: CM-01 significance gate, CM-03 BTC-independent alts, CM-05 split BUY/SELL books, CM-10 rules CONTROL. Do not size from winners.html footer WR while API null-hypothesis fails.

## Hub/goldmine subagent enrich (2026-12-03)
See `investments_crawl_hub_goldmine.md`. Priority: HG-03 throttle matrix import, HG-04 multi-system consensus, HG-05 genome sync, HG-07 regime upstream, HG-12 closed loop. Dead: /hub, mercury2, meta_strategy, GH hub, Kimi leaderboard; cross_aggregation 403; goldmine summary PHP broken.

## Stocks/MF/FX subagent enrich (2026-12-03)
See `investments_crawl_stocks_mf_fx.md`. Priority: SF-02 STOCKSUNIFY free JSON confluence PoC, SF-03 MF fee-drag CONTROL education, SF-04 FX grid paper-only, SF-10 regime sidecar. Dead: entire `/findstocks/portfolio2/*` + alpha_suite 404; Miracle/forex APIs Access denied from crawl IP.
