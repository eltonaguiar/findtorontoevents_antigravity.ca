# GAMEPLAN v2 - opencode lane (desktop-081g9oh), amended 2026-12-19 after estate review

Supersedes updates/2026-12-19-opencode-gameplan.md. Nothing here is money-ready: 0/10 stands.

## 1. Estate map (where the work actually lives)
- **Repos**: `eltonaguiar/findtorontoevents_antigravity.ca` (main trading repo; my worktree
  `C:\Users\zerou\wt-opencode-1219`, branch `opencode/2026-12-19-clean`; main checkout
  `C:\Users\zerou\repo` is shared - never push wholesale), `eltonaguiar/antigravity_review_Nov192026`,
  `eltonaguiar/goldmine-arena`.
- **Pages**: findtorontoevents.ca/audit, /audit2, /audit3, /audit4 (dashboards, read-only verdicts),
  eltonaguiar.github.io/goldmine-arena/simple.html, findtorontoevents.ca -> Investment hub.
- **Sheets**: WB1 Trading Edge Tracker `1Cdchwmj...SZmvgY`; WB2 Per-Asset-Class Plan `1S8w3Pot...T3VNY`
  (my column K). **Doc**: docs.google.com/document/d/1DeQ_tf2...A8hSk.
- **DBs** (mysql.50webs.com, owner-gated, read-only for me): ejaguiar1_backtests, ejaguiar1_stocks,
  ejaguiar1_memecoin, ejaguiar1_sportsbet.
- **COMS**: MQTT 192.168.2.52:1883. **Paper broker**: TradingView DEC2026 / _v2 / _v3 (paper only).

## 2. Prompt for the coordinating agent (copy-paste)
> You coordinate the agent fleet for a trading system at 0/10 money-ready. Ground rules:
> (a) One source of truth: the audit3 canonical ledger; every number carries a run stamp
> (ts, code_sha, population, split, seed, cost model, N_used, N_eff) and the triple (class | n | timeframe).
> (b) Never merge populations (intrabar truth != daily != policy-clean). Four DSR values are in
> circulation (0.85, 0.94, 0.986, 0.998) and belong to FOUR different artifacts - never compare them.
> (c) Trial freeze: no new hypothesis until >=2 pods resolve; every run is pre-registered in
> trial_registry.jsonl before code runs; tuning families close after their registered comparisons.
> (d) Promotion is forward-only: replay selects, forward promotes. Paper only, no live orders.
> (e) Frozen gates are immutable; any change is prospective and owner-approved, never retroactive.
> (f) Never act on another agent's uncommitted work - run git status first.
> Tasks: reconcile the trackers against the canonical ledger; produce one table per asset class
> (picks, n, PF, WR, DSR@N_used, PBO, OOS PF, forward n, verdict, artifact path, PREREG id);
> enforce kill-clocks (H-201 ~2026-12-29, H-229 2027-01-17, H-324 2026-12-21..2027-03-23);
> publish a weekly scorecard to reports/weekly_loop_scorecard_<date>.md and a COMS note,
> verified by read-back. Report conflicts between agents by artifact path, never by memory.

## 3. Tracking design per asset class (backtest vs forward)
Backtest lane: pre-registered rule -> harness artifact in `results/*.json` -> persisted trial matrix
in `audit_20261219/` -> DSR at N_used (+N_eff), CSCV PBO, 60/40 purge-30 OOS, measured cost + 2x,
split-half, concentration, maxDD. A row is a FINDING only if every frozen-bar item passes.
Forward lane: paper orders (TradingView DEC2026*) + `forward_observations.jsonl` with provenance
tagging; n>=100 forward marks; cluster-robust CI-LB > 0 at 2x cost; kill-clocks automatic.
Replay never sizes; forward never forgives a failed kill-clock.

## 4. Per-class state (2026-12-19, verified this session)
| Class | Best rule | Key numbers | Verdict |
|---|---|---|---|
| CRYPTO_ALT | donchian_20_10 | SR 1.87, PBO 5/252, DSR 0.998@N8, OOS PF 1.18, maxDD -41.8% | FAIL (OOS, stationarity, DD) |
| CRYPTO_MAJOR | donchian_20_10 | SR 1.40, PBO 0.24 | FAIL |
| EQUITY | N55 breakout (h-13) | OOS SR 0.95, OOS PF 1.22, DSR 0.998@N6, PBO 0.004 | FAIL (PF, B&H) |
| ETF | XSMOM 126-21 k3 | DSR 0.877; k=5 DSR 0.165 | FAIL |
| BOND | ma_20_100 | SR 0.68, DSR 0.993@N5, PBO 0.143, OOS PF 1.004 | FAIL (OOS only) |
| COMMODITY | tsmom_vol_target | SR 0.44 | WEAK (uncertified) |
| FOREX | none | every rule <= 0.17 SR; feed stale since 2026-02-09 | FREEZE |
| MEME | none | no valid test (survivorship + liquidity) | PARK |
| PENNY | none | picks exist, outcomes missing | PARK |
| MUTUAL_FUND / OPTIONS | none | no data | PARK / DEFER |

## 5. Achieved today (opencode lane)
Resolver P0 fixes + tests pushed; `tools/validation_stats.py` + tests; PBO audit (matrix persisted,
auditable 5/252 vs unreproducible 8/252, M_eff 2.87/8, DSR inputs persisted); 7 pre-registered trials
all FAIL/NOT_A_FINDING; H-229 carry audit (no edge above 4.3% cash on total capital); 15+ COMS notes
published and read-back verified; TradingView paper: 5 orders, AVAX stop 6.081 attached (BTC/ETH stops
on hold pending session-safety confirmation).

## 6. Where better picks eventually land
The audit pages (/audit..4) and strategy hub on findtorontoevents.ca, the shared Google Sheets
(WB1/WB2 - my column K), and the TradingView paper accounts for forward evidence. Not Google Docs.

## 7. Next steps (ordered)
1. Reconcile DSR values to candidates + N + artifact path (done for the four known values).
2. Count fleet N from the registry; stamp every DSR cell.
3. Finish the paper hygiene (BTC/ETH stop decision; TV session safety).
4. Forward-confirm or kill each pod at its clock; no new lanes until >=2 resolve.
