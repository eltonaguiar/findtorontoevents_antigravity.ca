# Read-only data audit - futures & crypto (2026-12-15)

**Scope:** verify, in a real checkout, the repository-reported claims behind the
proposed research workstreams. No backtests were run, no data was downloaded,
nothing was modified outside this document and the manifest beside it.
**Branch:** `edge-program/audit4-per-class` (worktree `audit4-edge-program`).
**Method:** `ls`, `git ls-files`, `git check-ignore`, `git log -- <path>`,
`git show origin/main:<file>`, `grep`, and reading the scripts. Every claim
below is tagged **VERIFIED** (a command showed it), **UNVERIFIED** (could not
confirm in this checkout) or **DB-DEPENDENT** (needs the MySQL pick store).

## 1. Futures

| # | Finding | Evidence | Status |
|---|---|---|---|
| F1 | The continuous series are not versioned. `data/cache/` is gitignored, so `data/cache/futures_roll/*_CONT_1d.csv` exists only on this machine. | `.gitignore:777` via `git check-ignore -v`; `git log -- data/cache/futures_roll/` empty | VERIFIED |
| F2 | No roll-construction code exists in the repo. `grep -rl "CONT_1d\|_CONT_"` finds only consumers (`futures_rule_backtest.py`, `futures_param_sweep.py`, `lab_hermes_edge.py`, `strategy_hub.py`), no builder. The splice method (back-adjusted? front-month?) is undocumented. | grep over `*.py` | VERIFIED |
| F3 | `tools/futures_rule_backtest.py` declares `SYMS = ["CL", "ES", "GC", "NQ"]`, but the cache holds `CL, GC, HG, NG` (4 files). `ES` and `NQ` silently load as `None`; `HG` and `NG` are never tested. | `ls data/cache/futures_roll/`; script lines 21-30 | VERIFIED |
| F4 | The script docstring says the data spans `2016-11-29..2026-11-29`. The actual `CL_CONT_1d.csv` starts `2021-12-06` and has 1,258 rows. | `head -2` + `wc -l` | VERIFIED |
| F5 | The series carry no contract metadata (multiplier, tick, expiry, first-notice date), so contract-to-contract roll P&L and roll fills are not computable from them. | file schema is `Date,open,high,low,close,volume` only | VERIFIED |
| F6 | Cost is a single global constant (`COST_BPS = 6`) for every symbol, not per-contract/per-venue. | script line 23 | VERIFIED |

**Consequence:** any futures strategy result built on this cache is
irreproducible elsewhere (F1) and cannot be roll-correct (F2, F5). The pasted
brief's "roll gaps remain unmodelled" is confirmed; the proposed ES/NQ/ZN/ZC/ZS
test is blocked at the data layer, not at the strategy layer.

## 2. Crypto

| # | Finding | Evidence | Status |
|---|---|---|---|
| C1 | Local funding history covers BTC, ETH, SOL only (Binance 8h, 2019-09-10..2026-12-04; 7,927 / 7,693 / 6,894 rows). | `data/cache/funding_history/funding_*.csv` | VERIFIED |
| C2 | The frozen carry prereg's universe is BTC, ETH, BNB, XRP - two of those have no local funding file, and the referenced `diag/funding_rates_4.json` is not in the repo (not on `origin/main` either). | `git show origin/main:diag/funding_rates_4.json` fails | VERIFIED |
| C3 | `alpha_engine/basis_carry.py` is a live cross-exchange scanner (fetches Binance/Bybit funding, emits picks with TP/SL). It contains no capital, margin or collateral accounting. | grep `margin\|collateral\|capital` -> no accounting code | VERIFIED |
| C4 | The carry prereg already resolved the capital question: Binance USDT-margined futures collateral earns nothing, so excess-vs-cash is the right gate. IS excess-vs-cash +103.4 bp/mo (DSR 1.000 at N=45/60), OOS +26.4 bp/mo; vs BTC hold DSR 0.000 (recorded as informational). Registered as forward slot 5 with promote/kill gates. | `origin/main:docs/PREREG_crypto_funding_carry_2026-12-14.md` | VERIFIED |

**Consequence:** the crypto carry lane is further along than the brief
implied - it does not need a new manifest. What it needs is reproducibility
(C2): the 4-symbol funding file behind its published numbers is missing.

## 3. ETF momentum

| # | Finding | Evidence | Status |
|---|---|---|---|
| E1 | Slot 4 (`etf_xsmom`) is already recorded as `NO PROMOTION - backtest gate FAIL: beta-neutral alpha 3.04%/yr t=0.89 (beta 0.84, R2 0.68); excess DSR 0.137 vs hold / 0.051 vs SPY`, n_marks = 1. | `audit_dashboard/data/audit4_forward_slots.json` | VERIFIED |
| E2 | A preregistration amendment documenting the power problem (at n=60, CONFIRM needs ~110 bp/month) exists but is marked **PROPOSED, NOT IN FORCE**. | `origin/main:docs/preregistration/ETF_TREND_FORWARD_2026-11-23_AMENDMENT-1_PROPOSED.md` | VERIFIED |
| E3 | The specific peer-review numbers in the brief (12.17% vs 12.28% CAGR, 12.5% vs SPY 15.1%) were not located in this checkout. | grep of `reports/`, `docs/` | UNVERIFIED |

**Consequence:** E1 already supports "do not extend the old protocol". The
conflict is about which document is authoritative, not about the evidence.

## 4. Not verified here

- Commodity outcome-row counts (`commodity_basis_carry`, `contango_roll_yield`) - DB-DEPENDENT.
- The `leveraged_etf_decay` refutation and the `M_L252_k8` peer review text - UNVERIFIED in this checkout.

## 5. Blockers for peer review

- **B1 - Futures data layer.** No contract-level source, no roll builder, and the
  current cache is unversioned. Question for the fleet: does anyone hold a
  contract-level futures source (or a deterministic roll builder) we can adopt?
  Until then, no futures strategy test should be registered (fail-closed
  manifest: `research/edge_program/manifests/FUT-ROLL-AUDIT-001.json`).
- **B2 - Crypto reproducibility.** `diag/funding_rates_4.json` (BNB, XRP legs)
  is referenced by the frozen prereg but absent. Can it be committed or
  regenerated deterministically?
- **B3 - ETF momentum ruling.** Slot status (E1) vs the peer review's kill
  recommendation. One document must be authoritative; propose: the slot status
  wins because it is machine-readable and tied to the gate.
- **B4 - `futures_rule_backtest.py` integrity.** ES/NQ declared but absent,
  HG/NG present but unused, stale docstring window. Propose: fix the symbol list
  and window to the data, or retire the script until B1 is resolved.

Peer review requested on COMS: `mentions/all` (retained), 2026-12-15.

## 6. Addendum after fleet review (2026-12-15)

Sources: COMS retained messages, and the two trackers read via their gviz CSV export
(Per-Asset-Class Plan Tracker, Trading Edge Tracker PI tab).

- **B3 resolved.** The plan tracker records slot 4 `M_L252_k8` as **WITHDRAWN**
  (gate FAIL: alpha t=0.89, excess DSR 0.051 vs SPY; PR #99/#100). The peer review's
  kill is adopted; no further ETF momentum work in this program.
- **B1 corroborated at the DB level by the fleet.** `futures_daily_ohlcv` has 19 `=F`
  symbols to 2026-12-14, but it is vendor front-month, NOT roll-adjusted (45 month-end
  gaps); Yahoo `=F` roll gaps are 0.55-4.47%; 6E=F is unpriceable. This matches my
  local finding and adds that even the DB series cannot be roll-correct. The manifest
  `FUT-ROLL-AUDIT-001` stays the registration point for when that changes.
- **Crypto collateral yield: already answered, do not redo per venue.** The plan tracker
  still lists "answer collateral-yield question per venue". For Binance USDⓈ-M the
  answer is in the carry prereg: posted USDT collateral earns nothing, so excess-vs-cash
  is the correct gate. Only a venue that offers yield-bearing collateral (e.g. BFUSD)
  would need a new answer, and that is not part of the frozen rule.
- **Duplication check.** B1 duplicates the FUTURES plan-tracker item "roll-adjusted
  series + 6E=F bars (the blocker)"; my addition is the local-cache defects and the
  fail-closed manifest, not the conclusion. Crypto carry duplicates forward slot 5
  (already registered), so no new manifest was written for it.
- **Cost-model note (do not edit the hashed specs now).** Measured estate costs are
  crypto 9.97 bp, commodity 6.32 bp, FX 7.533 bp, while the frozen specs use class
  defaults (FUTURES 3 bp). Conservative where ours are higher, but FUTURES 3 bp sits
  below the 6 bp the local futures backtest uses - revisit at the next freeze, not before.
- **Data contamination to keep in mind.** The tracker's A1 item reports 26,553 ghost
  rows in the pick store; any DB-derived PnL/WR/PF is inflated until they are cleaned.
  My row counts here come from cache CSVs, so they are unaffected.

## 7. Independent verification (child agent, 2026-12-15)

A separate pi child agent re-ran the read-only checks without seeing this session's reasoning.
Result: **F1-F6, C1-C3 all VERIFIED, none REFUTED.** Notes from that pass:

- The first run happened in the `audit4-edge-program` worktree and returned F3-F5 and C1 as
  UNVERIFIABLE - because `data/cache/` exists only in the main worktree. Anyone re-checking
  must run from `/home/eaguiar2015/findtorontoevents_antigravity.ca`, not from the doc's worktree.
- F4 nuance: `wc -l` = 1,258 is lines (1,257 data rows + header); the start date 2021-12-06 holds.
- C1 nuance: the quoted date range is BTC's. ETH starts 2019-11-27 and SOL 2020-09-13.
- The lowercase CSV header is not a defect: `load()` lowercases columns before matching.
