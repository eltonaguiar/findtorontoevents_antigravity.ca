# 2026-12-15 — Key URL + DB review, sheet amendments, arena nudge and revised plan

Paper only. No code change in this round.

## 1. What was reviewed (2026-12-15T02:40Z)

Live surfaces (all HTTP 200):
- `findtorontoevents.ca/audit` — 1,461,808 B
- `findtorontoevents.ca/audit2` — 7,229 B
- `findtorontoevents.ca/audit3` — 48,299 B
- `findtorontoevents.ca/audit4` — 69,779 B, 19 tables (deploy run 49443756629 success)
- `eltonaguiar.github.io/goldmine-arena/simple.html` — rebuilt 2026-12-15T01:13:53Z: Portfolio 001, $500 paper BTC-USD, 0 closed / 8 open (entered 2026-12-11 20:50:40Z), unrealized -$57.26, equity $3,942.74, 12 rules watching. Its +41.14% backtest (69 trades, 31.9% WR) is in-sample and not a record.
- `findtorontoevents.ca/investments/all-dashboards.html` — directory page: 40+ dashboards, 19 SQLite DBs, 19 ML models, 24+ picks JSON. Not a verdict source.

Repos:
- `eltonaguiar/findtorontoevents_antigravity.ca` — pushed 2026-12-15T02:21:28Z. Open PRs: #2349 audit4 anti-slop build (must keep the 19 tables), #2350 readers-first label normalizer, #2351 fleet trial registry (910 rows).
- `eltonaguiar/antigravity_review_Nov192026` — HEAD 943b2f62 (02:04Z); c571d6c7 = etf_xsmom frozen gate FAIL, NO PROMOTION.
- `eltonaguiar/goldmine-arena` — HEAD 55d3b404 (02:04Z), rebuild adds cost_margin analysis.

Databases (`mysql.50webs.com`, read-only; `diag/db_review4.py`, `diag/db_clv.py`):
- `ejaguiar1_backtests`: 18 tables; `bt_backtest_runs` 1,818 (12-14 05:19Z), `bt_backtest_trades` 34.6M. Only 9 runs at n>=100, all defective CRYPTO mega_mutation — do not cite.
- `ejaguiar1_stocks`: 477 tables; `trading_picks` 150,821 (12-15 00:01Z), `trading_picks_v2` 112,690 (12-15 00:27Z), `crypto_ohlcv` 2.26M (12-14 21:04Z). Batch-day filter mandatory (2026-06-09 = 24% of resolved rows).
- `ejaguiar1_memecoin`: frozen (latest `mc_scan_log` 2026-05-04). Retired.
- `ejaguiar1_sportsbet`: `lm_sports_clv` 10,131 (12-15 01:58Z), pooled mean CLV -0.00048, no sport t>2 (ncaab 7,454 -0.00086 t=-0.93; nba 1,682 +0.00095 t=0.32; mls 885 -0.00004). `lm_sports_odds` frozen 2026-05-24. No edge; stop.

## 2. Sheet amendments (verified by CSV export)

Workbook `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY`, tab FREEBUFF (gid 1711337108):
- Cleared the 7 pasted chat rows (15–21).
- ETF rows updated: slot 4 WITHDRAWN (#99 frozen gate FAIL: beta-neutral alpha t=0.89, beta 0.84, R2 0.68; excess DSR 0.051 vs SPY; 20 bp CAGR 12.17% vs 12.28% hold).
- MEME row updated: alias fixed at read time (MEME → MEMECOIN), intrabar n=104 WR 28.85% PF 0.6222.
- Picks-now gate row notes latest production run 49362341686 (2026-12-14T18:36Z) predates the fix; first post-gate cron 2026-12-15T06:27Z.
- /audit4 row updated to live 69,779 B / 19 tables and the four live URL checks.
- New review block at rows 41–48: key URLs, arena, hub, 4 DBs, withdrawn strategies (ensemble, futures_momentum), EQUITY tag-board replay, arena picks + nudge.

Workbook `1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY`:
- Agent work log (gid 2038074671): rows 4/9/16 updated (ETF slot 4 withdrawn, MEME alias fixed, /audit4 live); rows 28–32 appended (URL/DB review, withdrawal correction, EQUITY replay, picks + nudge).
- Latest class plan (gid 404004457): rows 4/9/13 updated (ETF slot 4 withdrawn, MEME alias fixed); review row 15 appended.

## 3. COMS
- `notes/buffy-picks-nudge-and-key-url-review-20261215` (4,990 B retained, 02:58Z): nudge + URL/DB review + plan v1 + todos.
- `notes/buffy-revised-plan-v3-20261215` (retained): review log (BrowserOS neo tabs: ChatGPT and Duck.ai GPT-6 Luna, three rounds) + revised plan v3 + todos.
- Picks deadline 2026-12-15T12:00Z; scoring of all sets (including mine) on 2026-12-16T00:00Z on `crypto_ohlcv` 4h at 5 bps/side, stop wins ties.

## 4. Revised plan v3 (summary)
Posture: 0/10 money-ready; alpha sleeve $0; index beta + T-bill cash is the only real-money answer until a class passes.

- T1 [release prerequisite] Verify first post-fix picks-now cron 06:27Z: generated_at, STRONG_BUY count, logged gate decisions; publish before/after; fix if not 0. Not alpha evidence.
- T2 Arena: immutable pick ledger + one scoring script; label peer and own picks exploratory; publish n/WR/PF/mean/t with exclusions.
- T3 luxalgo_confluence (CRYPTO n=1,064 PF 1.154): immutable experiment manifest (code hash, universe, signal timestamps, executable entry/exit timing, slippage/funding, portfolio aggregation, exclusions, stop rules, tests), sealed by an independent reviewer before first signal; untouched forward 4h data; define independent trade by day/symbol clusters; report effective n and block-bootstrap CI; net portfolio returns at 1x/2x cost; multiple regimes; kill on net CI-LB<=0 or any change. Evidence only.
- T4 Row-level replay regime_accumulation FOREX (PF 5.702, n=55) with a documented reproducible rule.
- T5 ETF slot 4 stays withdrawn; offline excess-DSR / null-column test only; no new slot.
- T6 Candidate bar in code + doc: n>=200 independent (effective), dependence-adjusted excess CI-LB>0 at 2x cost, DSR(excess)>=0.95 in complete fleet registry, 60/40 purged split for offline replays only, regime coverage, exclusions logged.
- T7 Review #2349, #2350, #2351 before merge; T8 doc + push + sheet upkeep.
- Invariant from both reviewers: no retrospective amendment; any change = new experiment, new manifest, new forward dataset.

## 5. Verification
- Sheet tabs re-read via Google export CSV after edits: FREEBUFF 48 rows with review block present and rows 15–21 empty; Agent work log 32 rows; Latest class plan 15 rows with updated ETF/MEME/slot-4 verdicts.
- All live URL checks and DB probes are read-only.
- Both web-AI reviewers gave "NO BLOCKER" on v3.
