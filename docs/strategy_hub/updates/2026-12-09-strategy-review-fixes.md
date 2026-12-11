# Strategy review fixes — 2026-12-09 (cycle 87)

> **Superseded:** Anchor values recorded before 2026-12-09 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority.

## The published hub was frozen by an anchor the pipeline could never reproduce

**Symptom.** `docs/strategy_hub/strategies_hub.json` on `origin/main` still carries
`generated_at 2026-12-08T12:15:39Z` — 12 hours stale — although the strategy-exploration
runs in between concluded `success` (run `48222099705`, head `f44ad5d482a8`, 03:35Z→04:24Z).

**What the run actually did.** The regen itself was healthy: `tools/strategy_hub.py` exited 0,
wrote `296 strategies from 52 agent(s)` and republished all seven class panels
(`BTC-USD, ES_F, EURUSD_X, GLD, IWC, SPY, TLT`). Then the gate step refused it:

```
PC-09 | MISMATCH | Stored Bench 9.4 | BEATS_BENCHMARK | Expected Bench 10.7 | BEATS_BENCHMARK
##[warning]anchor gate failed — restoring canonical hub artifacts from HEAD
Restore verified — hub canonical again; stale hub excluded from this run's commit
```

So the hub was restored from HEAD and excluded from the commit: the board cannot move while
`tools/ci_anchor_gate.py` pins a value the pipeline does not produce. Cycle 86 fixed the
previous freeze (a fail-closed class-panel gate on `ES=F`/`IWC`); this is the same freeze
with a different cause, and it surfaced only after that fix let the regen run to completion.

**Root cause: one class panel changed price BASIS.** PC-09 is a PENNY row benchmarked against
`IWC` (micro-cap buy-and-hold). yfinance serves two different series for the same ticker:

| basis | fetch | IWC close 2005-08-16 | annualised over the row's own window 2009-12-28..2026-01-30 |
|---|---|---|---|
| dividend-adjusted (total return) | `auto_adjust=True` | 39.467827 | **10.72 %/yr** |
| price-only | `auto_adjust=False` | 49.84 | **9.41 %/yr** |

The class-panel refresh that feeds every regen (`tools/cron_explore_strategies.py`) fetches
`auto_adjust=False` — price-only — and **every other published class panel is price-only**
(SPY 43.9375 on 1993-01-29, TLT 81.52 on 2002-07-30, GLD 44.38 on 2004-11-18, ES_F, EURUSD,
BTC). Every strategy's own return is measured on the same price-only closes. The one
exception was `docs/strategy_hub/class_benchmarks/IWC_1d.csv`, rebuilt on 2026-12-08 from a
local fetch that used the adjusted series, and the PC-09 anchor (10.7) was pinned to it. The
pipeline has been producing 9.4 ever since; the anchor gate has been refusing it ever since.

**Reproduce (both numbers, one command each):**

```
python -c "import yfinance as yf, datetime as d; s=yf.download('IWC',period='max',auto_adjust=False)['Close']; print(s.loc['2009-12-28'], s.loc['2026-01-30'])"
# 39.29 -> 165.78  =>  ((165.78/39.29)**(365.25/5877)-1)*100 = 9.41  price-only
# auto_adjust=True reads 32.21 -> 165.78 => 10.72  dividend-adjusted
```

**Fix (this commit).**

1. `docs/strategy_hub/class_benchmarks/IWC_1d.csv` re-published **price-only** — the basis of
   the other six panels and of the fetch path.
2. `tools/ci_anchor_gate.py`: PC-09 anchor `10.7 → 9.4`, `AUTHORITY_CHANGED 2026-12-08 → 2026-12-09`,
   with the basis arithmetic recorded in the comment so the next reader can recompute it.
   The verdict does not turn on the basis: PC-09's 11.2 %/yr BEATS under both (excess
   +1.8 pp price-only, +0.5 pp adjusted); only the published benchmark figure moves, by
   -1.3 pp/yr ≈ IWC's dividend yield.
3. `tools/anchor_canon.pin.json` moved with it (the pin/test ratchet stays closed).
4. **Durable guard:** `tools/check_class_panel_pins.json` pins each published panel's first
   date and first close; `tools/check_class_panel_pins.py` fails when a panel's first bar
   moves (a basis change always moves the FIRST bar, never only the middle) or when a new
   unpinned panel appears. `tests/test_class_panel_pins.py` proves it both ways. Wired into
   `.github/workflows/strategy-exploration.yml` **before** the regen, so a basis change costs
   one second instead of a 30-minute regen and a restored hub.
5. The fetch now writes `data/cache/hub_scan/PANEL_BASIS.json` next to the panels and
   `tools/strategy_hub.py` publishes that basis into `class_benchmarks.<CLASS>.basis`
   (`price_only_close (auto_adjust=False; dividends excluded)` today), so the basis travels
   with the verdict instead of living in a rebuilder's memory.

**Local end-to-end proof.** Full regen in a clean worktree of `origin/main` with price-only
panels: `296 strategies`, and the anchor gate reads

```
HERMES-N07 | OK | 8.6 | LAGS_BENCHMARK
PC-09      | OK | 9.4 | BEATS_BENCHMARK
BOND_TLT_TREND | OK | -0.1 | BEATS_BENCHMARK
ETF-SWEEP-1    | OK | 9.0 | BEATS_BENCHMARK
```

i.e. 4/4 anchors and the hub is publishable. (`--check-evidence-regression` exits 1 on this
Windows host with `cannot read the baseline hub (HEAD: [WinError 5] Access is denied)` — a
local git-invocation defect, not a data one; the same flag set passes in the CI run.)

**Also unblocked by the same run.** The regen carried cycle-83's `legs[]` work and cycle-85's
`dsr_gate` mint: the produced hub carries `evidence.dsr_gate` on KYT-04 and
HEN-TAC-CRY-VOLBRK and `evidence.multi_leg` on the 4 pair rows — closing cycle 86's items
(p) and (q) as soon as a run publishes.

**Test changes that follow the canon.** `tests/test_anchor_canon_prose.py` hardcoded the
previous canon (10.7 / `2026-12-08`) in three places — updated. Its
`test_every_historical_anchor_log_carries_the_superseded_notice` required the *current*
`AUTHORITY_CHANGED` in every historical log, which would force every future canon move to
rewrite 20+ historical logs with a date they were not written under; it now requires each log
to date its own supersession (`before <date>`), which is what the notice actually claims.

## Cycle 88 — FU_MULTI_TREND's declared code could not reproduce one of its own fills

**Finding.** `FU_MULTI_TREND` ("ES+NQ+GC 50/200 SMA pooled trend", n=40, mean +17.21%,
PF 10.28) declared `code_path: alpha_engine/backtest_batch9_bond_futures.py` — a file that
implements four *different* strategies (ES Donchian, NQ trend, TLT RSI, IEF mean reversion)
and contains no pooled multi-market rule. No execution of the declared code could produce a
single one of the row's fills, so the row was unverifiable from its own provenance.

**Reproduction (measured).** The rule that produced the ledger is a long-only 50/200 SMA
cross per market (ES=F, NQ=F, GC=F), entry on the golden-cross close, exit on the
death-cross close, restricted to entries on/after `2004-09-30` (the first date all three
series carry a 200-day SMA), cost applied at **10 bps** per round trip. Recomputed from
ES=F/NQ=F/GC=F daily closes on 2026-12-09:

* 38/38 **closed** fills reproduce `exit_ts` and `net_pct` to `0.00000`;
* the published statistics reproduce exactly — `n=38, mean 17.143675, t 4.055915,
  PF 9.787343, win 65.789%`;
* the 2 remaining published rows are the still-open positions (ES 2025-07-01, NQ
  2025-06-24) marked to the feed's last bar and already excluded from the stats.

Both data paths were exercised: the published panel `data/cache/hub_scan/ES_F_1d.csv` and a
fresh yfinance fetch give the same parity.

**Two facts this made measurable, both previously unstated.**

1. **Declared cost was wrong by 2 bps.** `gross − net = 0.10 pp` on 40/40 fills: the ledger
   charges 10 bps while the row declared `cost_bps_rt: 8`. The applied cost is the more
   conservative one; `cost_bps_rt` is now 10 and `gross_pct` is stamped on every trade, so
   the cost-basis machinery reports `measured_applied_bps 9.9999`,
   `status restated_at_declared_cost` (was `not_restatable_from_ledger`).
2. **The window start drops three crosses** — ES 2003-05-15 (+13.8%), NQ 2003-01-16
   (−9.8%), NQ 2003-02-19 (+36.5%) — a common-window alignment, disclosed in
   `selection_note` on the row rather than left implicit.

**Fix.**

* NEW `alpha_engine/fu_multi_trend.py` — the real engine. `--check` asserts ledger parity
  (exits non-zero if it ever stops holding), `--print` shows every fill and the dropped
  pre-window trades, `--write` regenerates the ledger.
* `docs/strategy_hub/submissions/hermes-batch9-bond-futures.json`: `code_path` →
  `alpha_engine/fu_multi_trend.py`, `cost_bps_rt` 8 → 10, `gross_pct`/`cost_bps_rt` on all
  40 trades, plus `cost_note`, `selection_note`, `engine_note`.
* `docs/strategy_hub/code_links_override.json`: `FU_MULTI_TREND` → the new engine, so the
  relink survives a regen even if a submission copy is restored from an older file.
* NEW `tests/test_fu_multi_trend_engine.py` — 8 offline cases (SMA window, cross entry/exit,
  10 bps application, window cut, open-position exclusion, stats definitions, one leg per
  market).

**No statistic moved.** Re-running `reclassify_from_trades` on the new submission row yields
n=40 / mean 17.2055 — identical to the published hub row; the two open marks keep their
published `net_pct` because `gross_pct` is stamped as `net + 0.10`.

**Proof per class** (`diag/proof_per_class_cycle88.json`, 106,785 fills, unchanged from
cycle 87): CRYPTO +3.889 t22.52, EQUITY +1.375 t18.08, ETF +0.691 t17.63, COMMODITY +0.591
t3.42, PENNY +0.563 t2.09, MEMECOIN +3.993 t3.46, FUTURES +0.095 t3.35, BOND +0.061 t1.57,
OPTIONS +0.219 t0.80, FOREX −0.016 t−0.90.


## Cycle 89 (2026-12-09 07:2xZ) — (k): a pair fill whose leg keys ARE the instrument names

**(p)/(q) remain blocked upstream, and the blocker is now visible.** Run `48237612512`
(head `4ff59832ed`, the PC-09 9.4 canon + cycle-83 `legs[]` + cycle-85 `dsr_gate`) did the
whole job correctly: checkout 06:14Z, "Run exploration" **success** 07:04:51Z, "Freshness +
anchor gates" **success** 07:04:59Z. It has then sat in **"Commit updates" since 07:04:59Z**
— 55+ minutes inside a step whose own `MAX_TOTAL_SECONDS` budget is **480 s** — and
`origin/main`'s hub is still `generated_at 2026-12-08T12:15:39Z` (19 h). A cancel request
submitted at 07:32Z had not taken effect 10 minutes later, i.e. the runner stopped
reporting rather than looping inside a git command. So `evidence.dsr_gate` (KYT-04,
HEN-TAC-CRY-VOLBRK), `evidence.multi_leg` (4 → 5 rows) and `legs_px` are **generated and
not published**. Measured on `origin/main` at 07:30Z: `dsr_gate` 0 rows, `multi_leg` 0 rows,
so both stay open. Run `48252801810` was dispatched on `2b45eea5` (which contains this
cycle's commit) and is queued behind the wedged run's concurrency group.

**(k) was two different numbers wearing one label.** The frozen hub publishes 7,243/106,785
unpriced fills (6.78 %) across 29 rows. Running the CURRENT generator over the same rows
in-process gives **6,483** — the published figure is stale, not a live defect. Of the
residue, **6,408 have no price column at all** (CH-A2 1,602, FX-05 933, CM-02 894, OP-10
518, FX_CARRY_LONG_HIGH_YIELD 414, CR_BTC_DOMINANCE_ROTATION 335, BOND_CREDIT_MOMENTUM 254,
E1-MIMO 169, BOND_RATE_ANTICIPATION 156, OP-01-PROXY 138, …: date + `net_pct` only, so no
fill can be re-priced without re-running the engine against a panel) and 4 rows were
leg-priced. The honest split is **"no price column"**, not "unpriced".

**The fixable remainder was a key-shape gap.** `HERMES-CRYPTO-ETHBTC-RATIO-MR` (75 fills)
ships both legs' prices as **`entry_btc`/`exit_btc` + `entry_eth`/`exit_eth`** with
`side: LONG_BTC_SHORT_ETH`. `_LEG_PX_KEY` requires a `_price`/`_px` suffix, so both legs
were invisible and the row published `price_coverage.n_priced = 0` — it had every leg's
price.

**Fix (`tools/strategy_hub.py`).** `_leg_price_families()` now also reads
`entry_<tok>` / `exit_<tok>` for tokens the fill's **own** `side`/`position` label names
(new `_leg_label_tokens()`). Never guessed: an unlabelled key stays unresolved, and the
label whitelist is what keeps `entry_date` / `entry_ts` out (proved by test).

**Measured, both ways, on the real 296-row hub** (in-process A/B, HEAD vs patched):

* `0` status/stat differences on all 296 rows (n / mean / PF / t identical) — the change is
  inert on every row that does not carry label-named leg keys.
* leg-priced rows **4 → 5**; leg-priced fills **760 → 835**; unpriced fills
  **7,243 → 6,408** (6.78 % → 6.00 %).
* ETHBTC: `75/75` fills reproduce the row's own return at `equal_full_notional`,
  max |residual| `0.0001 pp`; legs `BTC` LONG / `ETH` SHORT, e.g. entry 8812.4814 → 9316.6299
  (+5.7208 %) against ETH 166.3328 → 175.0503 (SHORT −5.241 %), gross +0.479839 %.
* `tests/test_multi_leg_ledger.py`: **+4 cases → 13 passed** (label-named keys are legs;
  unlabelled keys are not; `entry_price` is a single instrument, not a leg; date columns can
  never become families).

**Proof per class** (`diag/proof_per_class_cycle89.json`; per-row stats then class
aggregation, no pooled NAV): FUTURES 18 rows/24,236 fills median row mean +0.083 t1.07
(5 rows t≥2); FOREX 25/19,483 −0.025 t−0.25 (2); CRYPTO 38/17,511 +2.757 t2.39 (23);
ETF 35/16,070 +0.734 t2.78 (28); EQUITY 41/13,202 +1.066 t2.48 (24); BOND 36/6,025 +0.023
t0.29 (1); COMMODITY 20/4,241 +0.612 t0.77 (3); PENNY 8/4,165 +0.275 t0.37 (2); OPTIONS
8/1,234 −0.166 t−0.30 (1); MEMECOIN 8/618 +2.382 t1.50 (3). Worst per-ROW compounded
drawdowns exceed −100 % on several rows (compounding levered legs), which is why the class
table reports medians. No statistic and no gate was touched.

## Cycle 90 — the published flat ledger belonged to an older board

**Finding.** `tools/strategy_hub.py` writes the hub and the three flat exports
(`all_trades.csv`, `all_trades.json`, `trade_log.csv`) from the same rows, but the
exploration workflow's commit file list carried only the hub and its three renders.
The exports therefore froze at whichever earlier run happened to stage them — the
06:14Z run that hit the autostash whole-tree bug. Measured on origin/main:

* hub `generated_at 2026-12-09T07:54:14Z`, **106,790 fills**, 5 `evidence.multi_leg`
  blocks, **835 leg-priced fills**;
* committed `docs/strategy_hub/all_trades.csv`: **106,790 rows** (counts agreed exactly —
  which is why no count-based audit saw it) but only **760 `legs_px` cells**;
* `MISMATCH row HERMES-CRYPTO-ETHBTC-RATIO-MR: hub carries per-leg prices on 75 fill(s),
  CSV legs_px on 0` — the cycle-89 fix was in the hub and invisible in the ledger.

Every declared-vs-ledger audit on this board reads that CSV, so the board was grading
rows against a ledger that belonged to an older board.

**Fix (three parts, one commit).**

1. `tools/check_ledger_artifacts.py` (new) — compares the pair **about to be published**
   by content: total fills, per-row fills, and per-row `legs_px` coverage against the
   hub's list-valued `legs`. A prose `legs` string (COMMODITY-GOLD-SILVER-Z60-MR's
   "long GLD / short SLV", which already publishes blended prices, n_priced 136/136)
   is a label, not per-leg prices, and is not counted.
2. `.github/workflows/strategy-exploration.yml` — the gate step now runs the checker;
   on a mismatch it restores hub + ledger from HEAD and sets `hub_canonical=false`
   (the existing verdict then fails the run, so a mismatched pair cannot be published
   and cannot look green). The commit step stages `all_trades.csv`, `all_trades.json`
   and `trade_log.csv` **under the same `hub_canonical` condition as the hub**, so the
   ledger moves with the board it was generated from.
3. `.github/scripts/safe_commit_push.sh` — `GIT_LOCAL_TIMEOUT` (default 300 s) caps the
   local git work (`add`, `stash`, `reset`, `commit`) that `MAX_TOTAL_SECONDS` could
   not bound (it is checked between attempts only). Run 48237612512 sat 55+ min in the
   commit step with every network op capped; adding ~84 MB of ledger per run without a
   local cap would repeat that wedge.

**Both ways, measured on the real artifacts.**

* `check_ledger_artifacts.py` on the **published pair**: exit 1, one problem, naming
  HERMES-CRYPTO-ETHBTC-RATIO-MR (75 vs 0). Counts matched (106,790 = 106,790).
* The same checker on a **freshly generated pair** (`write_all_trades` over the same
  296 hub rows): exit 0 — "hub 106,790 fills / 835 leg-priced; CSV 106,790 fills /
  835 leg-priced".
* `tests/test_strategy_exploration_publishes_ledger.py` on the **pre-fix workflow**:
  4 failed; on the fixed workflow: 11 passed together with the checker tests.
* `tests/test_check_ledger_artifacts.py` 7 cases (matching pair, row drift, legs gap,
  prose-legs label, ghost CSV row, missing legs column, declared-only rows).
* `validate_workflows.py . --summary` → PASS (417 files, 0 failing); `bash -n` on the
  helper → 0.

**Proof per class** (`diag/proof_per_class_cycle90.json`; per-row statistics then class
aggregation, no pooled NAV; medians because a few levered rows carry −100 %+ compounded
row drawdowns): CRYPTO 38 rows/17,511 fills median row mean +2.757 % (23 rows t≥2);
EQUITY 41/13,202 +1.066 % (24); ETF 35/16,071 +0.734 % (27); COMMODITY 20/4,241
+0.612 % (3); PENNY 8/4,165 +0.274 % (2); FUTURES 18/24,240 +0.083 % (5); BOND
36/6,025 +0.023 % (1); MEMECOIN 8/618 +2.381 % (3); FOREX 25/19,483 −0.024 % (2);
OPTIONS 8/1,234 −0.166 % (1). No statistic and no gate was relaxed.

**Published and verified the same cycle.** The three exports were regenerated from the
published rows with the generator's own writers (`write_trade_log` + `write_all_trades`;
no regen, no row mutation — `git status` showed only the three artifacts) and committed
as `876d0907afe9`; the workflow/tool fix is `2d7654cb7b1f`. Pulling the pair back out of
origin/main (`git show origin/main:…`) and running the checker on those bytes:
`hub 106,790 fills / 835 leg-priced; CSV 106,790 fills / 835 leg-priced` → exit 0.
`all_trades.json` also picked up the compact writer on the way (48.4 MB → 34.8 MB).
The pipeline now re-publishes the pair on every certified regen, so this is a state that
cannot silently drift again without failing the gate.

## Cycle 91 (2026-12-09 03:47-04:5x EST) — the review mirror re-marked five futures/FX fills and silently dropped price attribution

**1. Cycle-90's ledger-pair fix is verified end to end.** Exploration run `48259309757`
(head `59049c1e4b`) printed `ledger artifacts: hub 106790 fills / 835 leg-priced; CSV
106790 fills / 835 leg-priced` → `ledger artifacts: PASS`, then committed the hub
**and** `all_trades.csv/.json` + `trade_log.csv` in one 17-minute run (`d260d60f`).
origin/main hub at 08:31Z carried 296 rows, 106,790 fills, 2 `dsr_gate` rows, 5
`multi_leg` rows — the two findings that had been blocked all night landed.

**2. Mirror refusal adjudicated, not worked around.** `tools/mirror_upstream_ledger.py`
refused the 2026-12-09 delta on five re-marked fills (FU-01 ×2, FU-05 ×2, FX-02 ×1 —
same trade ids, same dates, moved prices). Adjudication in
`antigravity_review_Nov192026/docs/review_2026-12-09/` (`LEDGER_REMARKS.md` +
`ledger_remarks.json`): the review side's four 2026-12-08 futures fills price their
**entry at the previous session's open** to ten significant figures (NG=F
3.490000009536743, HG=F 5.653500080108643, GC=F 3825.60009765625) and every entry and
exit lies inside that bar's high/low, while upstream's NG exit 3.607 sits **above** the
2026-12-07 high 3.544 — so upstream's marks are a distinct 2026-12-08 session and the
review copies reused the 12-07 bar under a 12-08 stamp (a duplicate observation; the
12-07 fills for NG/GC already occupied it). FX-02 is the same class with the mechanism
`<uncertain>` (no local 12-08 EURUSD bar). Upstream's later marks adopted for all five;
review statuses unchanged (FU-01 ELIMINATED, FU-05 ACCUMULATING, ET-11 ELIMINATED).

**3. A real regression found by measuring, not by the gates.** Adopting upstream's copy
of a **price-attributed** row dropped `symbol` / `symbol_role` / `symbol_source` on
1,196 fills across `BOND_IEF_MR`, `FU_CRUDE_MR`, `FU_ES_DONCHIAN`, `HERMES-N08`
(upstream names no instrument on those fills; the review side resolved it with
`tools/symbol_engine_attribution.py`). The flat export lost the same stamps, and
`tools/symbol_attribution.py --check` could not see it because both surfaces moved
together. Fix: `carry_review_attribution()` in `tools/mirror_upstream_ledger.py` copies
the reviewed fields onto a fill whose row, side, dates and **prices** are unchanged,
and never guesses on a re-mark or an ambiguous identity; `tests/test_carry_review_attribution.py`
(4 cases). Measured after the fix: 6,177 stamped fills before and after — zero lost.

**4. The dispersion chain had to be restated (it was, and it is coupled in CI).** The
ledger move re-measured DSR dispersion: canonical V 0.0272922 → 0.0272886 (SD 0.1651926,
195 rows), flat V 0.030127; `docs/dsr_dispersion_measurement.json`,
`docs/dsr_sensitivity.json` and every page citing the old pair (contracts.html,
strategies_audit.html, strategies_financial_audit.html, state.html) restated from the
artifact. `tools/dsr_disclosure.py` printed the superseded-value diagnostic at `%.10g`,
which the acceptance suite (`V = %.6g`) could no longer match — now `%.6g`, 55/55 checks.

**5. Proof per class** (`diag/proof_per_class_cycle91.json`, computed from the published
rows; medians, not pooled NAV): CRYPTO 38 rows/17,511 fills median row mean +3.267 %
(24 rows |t|≥2); EQUITY 41/13,202 +1.066 % (25); ETF 35/16,071 +0.734 % (29); FUTURES
18/24,240 +0.084 % (8); COMMODITY 20/4,241 +0.668 % (3); PENNY 8/4,165 +0.433 % (3);
BOND 36/6,025 +0.031 % (2); MEMECOIN 8/618 +3.900 % (4); FOREX 25/19,483 −0.024 % (4);
OPTIONS 8/1,234 −0.114 % (1). No statistic and no gate threshold was touched.

**Published.** Review repo `a0156f4` (mirror + tool fix + adjudication) and `76de5e5`
(dispersion restatement + diagnostic); Deploy GitHub Pages **success** and hardening
gates **success** on `76de5e5`; live hub verified at
`generated_at 2026-12-09T09:03:49Z`, 296 rows, **106,790** closed trades, `FU-01` n=13,138
with the adopted marks (HG 5.52/5.5025, NG 3.51/3.607), page and `trade_log.csv` carry
the same numbers, contracts.html now cites V = 0.0272886 / SD = 0.1651926.

**Next.** (a) `docs/all_trades.json` is still rebuilt in hub order by the mirror, which
turns a 21-row merge into a 29k-line diff — preserve the previous export order in the
tool; (b) the 6,408 no-price-column fills (CH-A2 1,602) stay <uncertain> by design;
(c) probe the 12 */12Z exploration run to confirm it now ships the ledger triple every time.

## Cycle 92 — CH-A2's 1,602 fills were published "unpriced" while its own panel reproduced every one

**Finding.** The published `price_coverage` for `CH-A2` read `n_priced: 0 / n_unpriced: 1602`
with the note "the ledger records entry/exit dates and net_pct only - no price column at
all". The key `entry_px`/`exit_px` IS present on every fill and is **null**; what the row
does carry is `symbol` (SPY), `side`, both dates and `gross_pct` on all 1,602 fills. The
row's own daily panel (`data/cache/hub_scan/SPY_1d.csv`) has an open and a close for every
one of those bars, and **open -> close reproduces all 1,602 recorded gross returns within
0.02 pp** (measured in-process on the published row). So the row was not unpriced: the
prices were recoverable from the row's own price series, and every fill was therefore
excluded from the price-identity gate (`price_reproduction` said "no panel for this
symbol - gate not evaluable") that this board uses to catch impossible fills.

**Fix** (`tools/strategy_hub.py`).
* `_panel_ohlc(symbol)` — a **header-aware** panel reader. The hub_scan store mixes three
  layouts (`Date,Adj Close,close,high,low,open,volume`, close-only `date,close`, and raw
  `Date,open,high,low,close,volume`), so columns are read BY NAME. (`_panel_series()`,
  used by the price-reproduction gate, reads them positionally and misreads the raw
  layout — see "Found, not fixed" below.)
* `_derive_panel_prices(trades)` — recovers `entry_px`/`exit_px` only when the panel's own
  prices reproduce the fill's recorded gross return, and only on the convention that
  reproduces the ROW: >= 95 % of comparable fills, >= 20 of them, beating every other
  convention or tying with one that prices every fill identically. It never overwrites a
  published price, never touches `net_pct`/`gross_pct`/`n`, and stamps `px_source` naming
  the panel, the convention and the tolerance. Fills the panel cannot reproduce stay null.
* Wired in **before** `_fill_price_coverage()` so recovered fills count as priced, and the
  summary is published under `evidence.price_coverage.panel_derived`.

**Proof (A/B on the real 296-row board, same worktree, HEAD vs patched).** Regen both
ways with the same panels (the pbo matrix restored as its LF blob first, otherwise the run
stops at the sha256 gate — checkout state, not content: `git diff` on that file is empty):
* 296 rows both runs, same id set, `closed_trade_count` 106,790 both.
* **0** differences in `n`, `mean_net_pct`, `t`, `pf`, `winrate_pct` on all 296 rows;
  **0** status differences between the two runs.
* `CH-A2.price_coverage`: `n_priced 0 -> 1602`, `priced_share_pct 0.0 -> 100.0`, and
  `CH-A2.price_reproduction`: `unevaluable 1602` -> `priced 1602, mismatch 0,
  mismatch_share 0.0, coverage 1.0`.
* Only `CH-A2`'s trades changed in the patched run. A first scan of every row found
  `CH-A2` as the ONLY row that qualifies (the other 5,641 null-price fills carry no
  `symbol` at all, e.g. FX-05, so nothing about them is guessed).
* Fills carrying neither `entry_px` nor `exit_px` (counted on the published hub):
  7,243 -> 5,641 of 106,790 (6.78 % -> 5.28 %).
* Tests: `tests/test_panel_derived_prices.py` (12 cases: recovery, floor, per-fill
  contradiction, unreproducible row, no symbol/panel, no overwrite, idempotence, SHORT
  sign, ambiguous raw-vs-adjusted tie refusal, identical-price tie allowed, and the two
  panel layouts). `tests/test_multi_leg_ledger.py` still passes (25 passed together).

**Correction to cycle 91's NEXT (a).** Cycle 91 recorded that the mirror "rebuilds
`docs/all_trades.json` in hub order, turning a 21-row merge into a 29k-line diff". Measured
on `a0156f4`: the export is NOT in hub order (it opens `BD-01…`, the hub opens `CR-01…`;
65 of 237 strategies also disagree on entry-date order), `merge_records()` preserves the
previous export order by construction, and the commit's 16,682/12,393-line diff is
**1,382 records whose fields moved**, not a reorder: `symbol_role` removed on 1,377 fills
(`engine_traded` retired because the fill now names its own `symbol` — rule 1 beats the
price-containment inference), `symbol_source` `price_containment -> symbol` on the same
1,377, `tier` added on 1,377, `cost_bps_rt` added on 1,341, plus the 5 adjudicated
re-marks (only those moved prices). The defect is therefore **disclosure**, not ordering:
the mirror reports "21 fills merged" while 1,382 records changed, because
`symbol_attribution.py --apply` and the tier/cost stamps run inside the same publish.

**Found, not fixed (recorded for the next cycle).**
1. `_panel_series()` reads the panel **positionally**, so a raw-layout
   `Date,open,high,low,close,volume` panel is misread (SPY's raw open becomes the
   "adjusted close"). In this local store that flips 13 EQUITY rows to
   `BLOCKED_ON_DATA / "entry price does not reproduce"` — reproduced at **HEAD** with
   no patch applied, so it is a pre-existing layout fragility, not a regression of this
   change. It needs the same by-name reader, but that moves published verdicts and must
   be measured against CI's own panels before it lands.
2. `evidence.multi_leg.legs[]` order is not deterministic: two consecutive regenerations
   of `HERMES-CRYPTO-ETHBTC-RATIO-MR` emit its two legs in opposite order (set iteration).
   No number moves, but the artifact is not byte-stable.

**Next.** (b) the 5,641 no-symbol no-price fills and the `_panel_series` layout fix;
(c) probe the 12 */12Z exploration run to confirm it ships the ledger triple; and decide
whether the mirror should disclose its full record-level diff instead of "N fills merged".

---

# Cycle 93 — the hub's own ledger was the surface that lost the instrument (and legs[] order was set-ordered)

**Finding.** `write_all_trades()` has promoted an instrument named under `ticker` / `instrument` /
`proxy` / a single-token `position`/`side` into `symbol` since 2026-12-08, but that promotion lives in
`_normalize_trade()`, which only the FLAT export calls. The hub's `evidence.trades` — the ledger of
record, the thing every gate and page reads — kept the raw engine dicts, so **6,934 of 106,790 fills
(6.49%) published `symbol: n/a`** while the CSV for the same fills carried a name. A fill that names no
instrument can never be price-tested, is dropped from every per-symbol view, and makes the two surfaces
disagree about one observation.

**Fix (generator, `tools/strategy_hub.py`).** `reclassify_from_trades()` now calls
`promote_symbol_aliases()` on each fill **before** `_derive_panel_prices()` / `_fill_price_coverage()`
read the symbol. Same rule as the export, nothing invented: `symbol -> ticker -> instrument -> proxy ->
single-token position -> single-token side -> pair legs (symbol_legs)`. A pair label still publishes no
single symbol. A name the engine already stamped is never replaced; it is only case-normalised when it
parses as a ticker token (0 of 106,790 board fills needed that — it is a guard for the next submission,
and a composite display label such as `ETH/BTC (pair LONG SHORT)` is left verbatim).

**Second fix (same file).** `stamp_multi_leg_ledger()` emitted `legs[]` in the order the fill's own price
keys happened to be read, so two consecutive regenerations of `HERMES-CRYPTO-ETHBTC-RATIO-MR` swapped
LONG/SHORT. Legs are now sorted by SIDE then symbol — the convention `_pair_legs()` already documents.
No number moves; the artifact becomes byte-stable.

**Proof (in-process A/B on the published 296-row hub, HEAD generator vs patched, same panels).**
- **0** differences in `status`, `status_source`, `n`, `mean_net_pct`, `t`, `pf`, `winrate_pct`, `t_iid`,
  `dsr`, `dsr_sr0` on all 296 rows. The change is attribution only.
- Fills carrying a single symbol: **99,856 -> 104,051** of 106,790. By source: `proxy` 2,345,
  `side` 1,111, `position` 509, `instrument` 187, `ticker` 43.
- Residual, stated honestly: **835** fills carry `symbol_legs` (pair, disclosed) and **1,904** (14 rows:
  BOND_IEF_MR 394, FU_CRUDE_MR 390, FU_ES_DONCHIAN 376, COMMODITY_USO_RSI2_MR 254, BOND_TLT_RSI 160,
  BOND_RATE_ANTICIPATION 156, ...) carry **no instrument at all** — the engine stamped none, and deriving
  one from the row name or the price level would be a guess. That is a source-side requirement: an engine
  must stamp its instrument per fill.
- Fills with no price key: **5,641 -> 5,123**. The 518 recovered are OP-10's, whose `proxy` is SPY:
  `price_coverage` goes `n_priced 0 / n_unpriced 518`, note "no price column at all" -> `n_priced 518`,
  panel-derived at `open_to_open`, 100.0% of 518 fills within the 0.02 pp tolerance (labelled
  `panel_derived`, never engine-stamped).

**Tests.** `tests/test_hub_symbol_promotion.py` (8 cases: each alias key, single-token labels, pair
labels never guessing a symbol, placeholder `n/a`, idempotence, a reclassify integration that asserts the
hub ledger gains the name **and** that no statistic moves, and legs[] order independent of the fill's own
key order). With `tests/test_multi_leg_ledger.py`, `tests/test_symbol_alias_promotion.py` and
`tests/test_symbol_concentration_index.py`: **44 passed**.

**Not done, deliberately.** `_panel_series()`'s positional read of raw-layout panels (13 EQUITY rows flip
to `BLOCKED_ON_DATA` in this local store at HEAD, patch or no patch) still needs the by-name reader; it
moves published verdicts and must be measured against CI's own panels.

## Cycle 94 (2026-12-09) - CLOSED: the publish step could not integrate, so a green regen never reached the board

**Finding (measured on the run that was supposed to publish the cycle-93 symbol fix).**
Strategy Exploration run `48286478196` (head `cb8a58da6c`, the cycle-93 fix) finished the regen at
11:22:56Z, passed both gates, and then died in **Commit updates** at 11:32:52Z with
`::error::Commit/push budget 480s exhausted`. The step's own log names the mechanism: the explore step
had run 24.5 minutes (`10:58:25Z -> 11:22:56Z`), during which main takes a commit every ~10-14 s, so the
helper's integration had a large gap to fetch. `git pull` performs a **full** fetch, and **4/4
integrations died at exactly the 75 s cap**:

| time | operation | duration |
|---|---|---|
| 11:23:08 -> 11:24:23 | attempt 1 `git pull --rebase --autostash` | 75 s (rc=124) |
| 11:24:23 -> 11:25:44 | attempt 1 merge fallback `git pull --no-rebase` | 81 s (rc=124) |
| 11:25:48 -> 11:27:03 | attempt 2 rebase pull | 75 s (rc=124) |
| 11:27:03 -> 11:30:19 | attempt 2 merge fallback | 196 s |
| 11:30:19 -> 11:31:34 | pre-push rebase (same function) | 75 s (rc=124) |
| 11:31:34 -> 11:32:50 | pre-push merge fallback | 76 s |

HEAD was therefore never integrated, both pushes were rejected
`! [rejected] HEAD -> main (fetch first)`, and the board stayed frozen at
`generated_at 2026-12-09T10:32:28Z` - **19 hours of green upstream gates publishing nothing**. The
published pre-fix hub still carries `symbol: n/a` on 6,934/106,790 fills (6.49%), i.e. cycle 93's fix is
on main but not in the artifact every page and gate reads.

**Why the existing code could not recover.** The merge fallback is *also* a `git pull`, i.e. a second full
fetch at the same 75 s cap, and its failure was swallowed by `|| true`; the retry then re-pushed a stale
HEAD. The script already documents the fix shape for exactly this case - "a blobless clone of this repo's
whole 52,062-file tree takes 0.54s / 1.8MB, while a FULL fetch of the same repo exceeded 420s on a hosted
runner" - but only the opt-in index-only mode used it, and strategy-exploration had never opted in.

**Fixes.**
1. `.github/workflows/strategy-exploration.yml` Commit step now sets `SAFE_COMMIT_INDEX_ONLY: "1"`
   (same opt-in as the other 13 hub/data writers), `MAX_TOTAL_SECONDS: "900"`, `GIT_NET_TIMEOUT: "300"`,
   `SAFE_COMMIT_MAX_RETRIES: "4"`. Index-only builds the commit on the fetched tip in a private index, so
   a lost race costs a blobless fetch plus an index rewrite instead of a full-tree rebase.
2. `.github/scripts/safe_commit_push.sh` - new `_integrate_remote()` used at BOTH integration sites
   (retry loop and pre-push). Three capped strategies, each reporting rc and elapsed so a timeout is never
   mistaken for a lost race: rebase pull -> merge pull -> **blobless fetch + local `rebase --autostash
   FETCH_HEAD`** (bounded by `GIT_LOCAL_TIMEOUT`). The `|| true` swallow of a second full pull is gone, so
   the other ~30 callers on this repo can also integrate when a full fetch exceeds its cap.
3. `tests/test_hub_publish_integrates_without_full_fetch.py` - guards the opt-in, the two helper call
   sites, the absence of an unguarded `git pull --no-rebase ... || true`, and the blobless/local-rebase
   markers; plus a behavioural test that builds a temp origin, moves it ahead, and proves
   blobless-fetch + local rebase lands.

**Verified (parent-side, no child claim).**
- `bash -n .github/scripts/safe_commit_push.sh` rc 0; `validate_workflows.py . --summary` -> **PASS**
  (417 files, 417 yaml_ok, 2086 run blocks, 0 failing).
- Behavioural, legacy path: scratch origin moved 1 commit ahead with `GIT_PULL_TIMEOUT=0.001` forcing both
  pulls to time out -> log shows `rebase pull failed rc=124` -> `merge pull failed rc=124` -> `blobless
  fetch of origin/main took 0s` -> `local rebase onto FETCH_HEAD` -> **`Pushed successfully on attempt 2`**;
  remote contains `a.txt`, `b.txt` and the generated file. Under the old code this shape burned the budget
  and published nothing (run 48286478196).
- Behavioural, index-only path (what the workflow now uses): remote 2 commits ahead -> one attempt,
  `fetched origin/main in 0s (blobless)`, `Pushed 0b462a0 on index-only attempt 1`, remote tree carries
  `a.txt`, `r1.txt`, `r2.txt`, `generated.json` - the generated file wins, every other path keeps origin.
- Tests: `tests/test_hub_publish_integrates_without_full_fetch.py` **3 passed**. `tests/test_safe_commit_push.py`
  cannot run in this workstation's bash (pre-existing `WinError 5` / MSYS path-mangling defect recorded in
  cycles 90-93, reproduces on the pristine helper).
- <uncertain>: the hosted-runner number for a blobless fetch of THIS repo is quoted from the helper's own
  comment (1.8 MB / 0.54 s), not re-measured here; locally the same fetch took 3.0 s against a warm object
  store, and the full fetch 0.8 s (both cached), so the local timings do not reproduce the runner gap.

**Consequence if it holds.** The next exploration run publishes the hub built by the cycle-92/93 generators,
which closes the standing (p)/(q) items: `generated_at` past 10:32:28Z, `evidence.dsr_gate` on KYT-04 and
HEN-TAC-CRY-VOLBRK, `multi_leg` on 5 rows, and `symbol: n/a` down from 6,934 to <= 2,739 fills.

**Still open.** (k) the 1,904 fills in 14 rows that stamp no instrument at all (BOND_IEF_MR 394,
FU_CRUDE_MR 390, FU_ES_DONCHIAN 376, COMMODITY_USO_RSI2_MR 254, ...) - engines must stamp their own
instrument; deriving it from a row name would be a guess. The `_panel_series()` raw-layout reader (13 EQUITY
rows flip locally) still needs CI panel samples.

## Cycle 95 (2026-12-09) - a fill's instrument from the row's declared `data_source`; publish verified end-to-end

**Publish verification (carried item (c) from cycle 94, done FIRST).** Exploration run 48295599861
(head `a3024bb51f`, `workflow_dispatch`) concluded SUCCESS in 14 min. Its Commit-updates log shows the new
path actually used: `SAFE_COMMIT_INDEX_ONLY: 1`, `=== Index-only push attempt 1/4 (budget 900s) ===`,
`fetched origin/main in 2s (blobless)`, `Pushed a91f0fdf9 on index-only attempt 1`. The second consecutive
failed publish is closed.

Measured on the published origin/main blob (not inferred from the log):

| field | value |
|---|---|
| `generated_at` | 2026-12-09T12:04:17Z (was 2026-12-09T10:32:28Z) |
| rows / `closed_trade_count` | 296 / 106,790 |
| `validation_errors` | [] |
| `evidence.dsr_gate` rows | 2 - KYT-04, HEN-TAC-CRY-VOLBRK |
| `evidence.multi_leg` rows | 5 - BOND_AGGREGATE_CREDIT_MOMENTUM, BOND_TIPS_BREAKEVEN_MOMENTUM, COMMODITY_CROSS_SECTIONAL_MOMENTUM, HERMES-CRYPTO-ETHBTC-RATIO-MR, HERMES-CRYPTO-ALT-CROSS-MOM |
| ledger triple | all_trades.csv 106,790 rows = all_trades.json 106,790 = trade_log.csv 106,790 |
| `symbol: n/a` fills | 2,739 / 106,790 (2.56%) - BOND 1,125, FUTURES 791, CRYPTO 436, COMMODITY 335, EQUITY 52; FOREX / OPTIONS / PENNY / ETF / MEMECOIN 0 |

So the cycle-93 symbol promotion is live: 6,934 no-symbol fills -> 2,739, exactly the residual the cycle-93
A/B predicted (835 pair fills + 1,904 fills in rows that stamp no instrument), and the class split matches to
the fill.

**FIX: `derive_symbol_from_data_source()` (new, `tools/strategy_hub.py`).** 2,739 published fills name no
instrument, so no price test applies to them and no per-symbol view joins them. 19 rows own all of them. For
eight of those rows the ROW itself declares a single yfinance series in `data_source`
("yfinance ES=F daily OHLC"), which is row metadata, not a guess from the row's name. The function stamps
`symbol` + `symbol_source = "row.data_source"` on a fill that names no instrument, and only when the
declaration names exactly ONE token before `daily` followed by one documented descriptor (OHLC / adjusted
close / close) and optionally a parenthetical date range. Every two-instrument spelling is refused by
construction ("yfinance TLT & IEF daily", "yfinance LQD/HYG daily", "yfinance TIP/TLT daily", "yfinance
BTC-USD/ETH-USD daily", "yfinance ^VIX and SPY daily", "yfinance SOL/AVAX/... daily", "yfinance HG=F & GC=F
daily", "free yfinance ETF proxies GLD/SLV/CPER/USO/DBA daily") - one fill carries one instrument, and
choosing between two would be invention. It runs immediately after `promote_symbol_aliases()` inside
`reclassify_from_trades()`, so the price work sees the name.

**PROOF (in-process A/B, published 296-row hub, HEAD generator vs patched, same panels):**
- **0 differences** in `status`, `status_source`, `n`, `mean_net_pct`, `t`, `pf`, `winrate_pct`, `t_iid` and
  `price_coverage` on all 296 rows.
- fills naming no instrument 2,739 -> **1,119** (1,620 named) across 8 rows: BOND_IEF_MR 394, FU_CRUDE_MR 390,
  FU_ES_DONCHIAN 376, COMMODITY_USO_RSI2_MR 254, BOND_TLT_RSI 160, BOND_TLT_TREND 21, FU_NQ_TREND 14,
  FU_ES_TREND 11.
- `price_reproduction` moves on exactly two rows, and only from "not evaluable" to a PASS:
  FU_ES_DONCHIAN 376/376 priced, 0 mismatch; FU_ES_TREND 11/11 priced, 0 mismatch (tolerance 1.0 pp).
  Every other row's gate verdict is unchanged.
- The remaining 1,119 are 835 pair fills (`symbol_legs`, one fill = two instruments) plus 284 fills in rows
  whose `data_source` names two or more series, and rows that declare no series at all - a source-side
  requirement, not something to infer.
- Tests: `tests/test_symbol_from_data_source.py` (7 cases: single-series stamped, descriptor variants,
  eight two-instrument spellings refused, no-series refused, an existing symbol never replaced, `n/a`
  counts as unnamed, missing row/`data_source`) + `test_hub_symbol_promotion`,
  `test_symbol_alias_promotion`, `test_symbol_concentration_index` = **38 passed**; plus
  `test_hub_degenerate_and_price_gates`, `test_panel_derived_prices`, `test_price_identity_quarantine`,
  `test_hub_ledger_export`, `test_multi_leg_ledger`, `test_strategy_hub_all_trades`, `test_hub_status_exits`,
  `test_hub_dsr_remint` = **137 passed** (system Python 3.14, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`).

**FOUND, NOT FIXED: the cycle-92 CH-A2 price derivation is not in effect on the published board.**
`CH-A2.price_reproduction` reads `priced 0 / unevaluable 1602` and `price_coverage.note` still says "the
ledger records entry/exit dates and net_pct only - no price column at all", i.e. exactly the state cycle 92
fixed at `1cbcdea1b4dc`. That commit IS an ancestor of both the run head (`a3024bb51f`) and origin/main, and
`_derive_panel_prices` is present in `origin/main:tools/strategy_hub.py`. Running that shipped function in
process on the published CH-A2 fills with an SPY panel of the same layout/basis CI published
(`Date,open,high,low,close,volume`, 1993-01-29 first close 43.9375, matching the run's pinned basis) derives
**1,602 / 1,602** prices at `open_to_close`, 100% within 0.02 pp. So the code works on the published data
while the published row carries no derived prices. <uncertain> which step is responsible: the row may be
attaching its ledger AFTER the reclassify pass that derives (the published fills already carry
`symbol: SPY`, which the raw submission may not), or the CI panel's per-date values differ from the pinned
first close in a way that defeats the 95% row-share rule. Next cycle: instrument the derivation with a
per-row log line in the exploration run and read it, rather than re-deriving the fix.

**PROOF per class** (published hub, per-row stats then class medians) -> `diag/proof_per_class_cycle95.json`:
CRYPTO 38 rows/17,511 fills +2.757 med (21 rows |t|>=2); EQUITY 41/13,202 +1.066 (24); ETF 35/16,071 +0.734
(23); COMMODITY 20/4,241 +0.612 (2); PENNY 8/4,165 +0.275 (3); FUTURES 18/24,240 +0.083 (7); BOND 36/6,025
+0.023 (2); MEMECOIN 8/618 +2.381 (4); FOREX 25/19,483 -0.025 (3); OPTIONS 8/1,234 -0.166 (0). No statistic
or gate threshold touched.

## Cycle 96 — the price derivation is inert on the WHOLE board, and now says so

**Carried check (cycle 95's run).** Run `48302150453` (head `7f286e678ced`, carries the
`88fcddb87a4a` no-symbol fix) was still inside "Run exploration" at 13:13Z (18.6 min), so
nothing it produces is verified yet. The published hub therefore remains
`generated_at 2026-12-09T12:04:17Z`: 296 rows, `closed_trade_count` 106,790,
`validation_errors []`, **2,739** fills with no instrument (the pre-`88fcddb` state) and
**4,762** unpriced fills.

**Finding: `_derive_panel_prices()` publishes nothing, on any row, in CI.**
The published hub carries `panel_derived` on **0 of 296 rows** while 4,762 fills are
unpriced and 212 rows do publish engine prices. CH-A2 is the clearest case: 1,602 fills,
`symbol: SPY`, `gross_pct` on every one, `entry_px/exit_px` null, and
`evidence.price_reproduction` = `{priced: 0, unevaluable: 1602}`.

Re-derived locally against `origin/main`'s own generator and the committed panel:
`_derive_panel_prices()` stamps **1,602/1,602** at `open_to_close` (100% within 0.02 pp) and
`price_reproduction` becomes `{priced: 1602, mismatch: 0, coverage: 1.0}`; the first fill
gets `entry_px 43.96875 / exit_px 44.25`. So the code path, the data shape and the row all
work outside CI.

Three candidate causes were ruled out with measurements, not argument:
1. **Missing panel** — no. `docs/strategy_hub/panel_freshness.json` (written by the same run
   at 12:04:56Z) reports `data/cache/hub_scan/SPY_1d.csv`, 8,523 rows, columns
   `Date,Adj Close,close,high,low,open,volume`, 1993-01-29..2026-12-08, mtime 11:51:51Z —
   i.e. an OHLC panel present **before** the hub was generated at 12:04:17Z.
2. **Panel layout** — no. A panel rebuilt in CI's exact column order
   (`Date,Adj Close,close,high,low,open,volume`) still derives 1,602/1,602.
3. **The fix not being in the run's code** — no. `1cbcdea1b4dc` is an ancestor of the
   publishing head `a3024bb51f` (compare API: 189 ahead, 0 behind).

That leaves the runtime path inside CI, which no artifact records — so the run is now made
to say it.

**Fix (fte main `6670cdb8e6b6`).** `_derive_panel_prices(trades, diag=None)` collects the
gate that stopped it (`no_trades`, `skipped:already_priced/nosym/nopanel:<sym>/nodates/
nobars_or_nogross`, `below_min:<n>`, `share:<ok>/<n>:<conv>`, `ambiguous_tie`,
`derived:<stamped>/<n>:<conv>`), and `reclassify_from_trades()` prints one line per row left
with **>= 100** unpriced fills plus, once per run, the panel directory state. The derivation
and its published block are unchanged.

**Proof (parent-side, no child claim).** `tests/test_price_derive_diagnostics.py` (5 cases)
pins each reason and the unchanged behaviour; `tests/test_panel_derived_prices.py` still
passes — 17 passed together. Behavioural proof on the real row:
`price-derive: CH-A2 unpriced=1602 reason=skipped:nopanel:SPY=1602; below_min:0` when the
panel dir is absent, and **silence + `panel_derived: True`** when it is present, so the line
fires only on a genuine failure and names it.

**Open, carried to cycle 97.** (a) read the next run's `price-derive:` lines — that is the
first evidence of *why* CI's runtime differs; (b) verify the `88fcddb` no-symbol fix
published (expected 2,739 -> 1,119 no-symbol fills; `FU_ES_DONCHIAN` priced 376/376);
(c) the 1,119 residual (835 leg fills + 284 fills in rows naming >= 2 series); (d) the review
mirror — deliberately NOT refreshed this cycle: `antigravity_review_Nov192026` serves
`generated_at 09:03:49Z`, and mirroring now would import a hub whose price verdicts are the
very thing under investigation.

**PROOF per class** (published 12:04:17Z hub, per-row stats then class medians)
-> `diag/proof_per_class_cycle96.json`: CRYPTO 38 rows/17,511 fills +2.757 med (24 rows |t|>=2);
EQUITY 41/13,202 +1.066 (25); ETF 35/16,071 +0.734 (30); FUTURES 18/24,240 +0.083 (8);
COMMODITY 20/4,241 +0.612 (3); PENNY 8/4,165 +0.274 (3); BOND 36/6,025 +0.023 (2);
MEMECOIN 8/618 +2.381 (4); FOREX 25/19,483 -0.024 (4); OPTIONS 8/1,234 -0.166 (1).
No statistic, gate or threshold was touched.

### Cycle 96 addendum — the carried check CLOSED on real output (13:20Z)

Run `48302150453` finished `success` at 13:13:23Z and **published** `generated_at
2026-12-09T13:11:45Z` (296 rows, 106,790 closed, `validation_errors []`). Read from the
published artifact, not from the run's claim:

| check | before (12:04:17Z) | after (13:11:45Z) |
|---|---|---|
| fills with no instrument | 2,739 | **1,119** |
| `FU_ES_DONCHIAN` price_reproduction | not evaluable | **priced 376 / mismatch 0 / coverage 1.0** |
| `FU_ES_TREND` price_reproduction | not evaluable | **priced 11 / mismatch 0** |
| rows carrying `panel_derived` | 0 | 0 |
| `CH-A2` | priced 0 / unevaluable 1,602 | priced 0 / unevaluable 1,602 |

So cycle 95's `88fcddb87a4a` data-source symbol fix is **verified end-to-end** (2,739 -> 1,119 is
exactly its predicted effect, and the two futures rows gained real price coverage), and the
board-wide price-derivation failure is **confirmed still live after it** — 0 rows carry
`panel_derived` and CH-A2 is untouched. The instrumentation shipped above is in the next run's
checkout, so its `price-derive:` line is the next measurement.

### Cycle 97 (2026-12-09 ~13:50-14:05Z) — a zero-input sweep published a zero-trade row; the board-freezing path is now closed

**Finding (new, P1).** Run `48308777809` (head `e694f3be`, 13:07-13:27Z) failed its publication gate with
`REGRESSION row=FU-06-V1 kind=row_emptied latest_exit 2026-12-04 -> None (n 151 -> 0)` — 151 closed trades
lost, so the fail-closed panel-freshness gate restored the previous hub and the run ended red. Read from the
step log, the sweep it ran printed `n=0` for every variant:

```
--- futures_param_sweep.py ---
#5: n=   0 mean=---% t=--- pf=--- wr=---%
=== BEST VARIANT ===  Stats: n=0 ...
Wrote research/theory_lab/futures_param_sweep.json
Wrote submission: .../submissions/buffy_futures_optimized.json
```

**Root cause (measured, not inferred).** `tools/futures_param_sweep.py` reads
`data/cache/futures_roll/<SYM>_CONT_1d.csv`. That directory is **untracked** (`git ls-tree origin/main --
data/cache/futures_roll` -> empty) and the scheduled workflow never builds it: `cron_explore_strategies.py`
fetches `data/cache/hub_scan/<SYM>_F_1d.csv` only. So in CI every variant trades zero bars. The script then
wrote the FU-06-V1 submission with `evidence.n = 0 / trades = []`, which empties a published row and trips
the freshness gate.

**The contradiction it left on main.** `origin/main:research/theory_lab/futures_param_sweep.json` (the
submission's own `source_doc`, written 13:10:55Z) carries `symbols: []`, `variants_tested: 144`,
`best.stats.n: 0` — while the submission it documents still publishes **151 trades, window
2022-03-03..2026-12-04**. On main the script reached the unguarded `min(t['entry_ts'] for t in
best['trades'])` and died with `ValueError` before the submission write — tolerated by
`cron_explore_strategies.run()`, which is why the zeroed *sweep* artifact got committed and the *submission*
survived. The branch run above carried an ad-hoc guard (`... if best['trades'] else "n/a (no trades)"`), so it
completed the write and exposed the real blast radius. That guard lives on branch
`fix/gha-tier3-20261209`, not on main.

**Fix (fte main `2130932505469`).** An absent input is a DATA BLOCK, never a zero-trade signal:
`tools/futures_param_sweep.py` now (1) prints `SKIP: no futures series under <cache> with more than 250 bars`
and exits 0 — writing **neither** the sweep JSON **nor** the submission — when no series loads;
(2) repeats the same SKIP if the best variant has no trades (defence in depth); (3) guards the `window`
f-string; (4) exposes `FUTURES_PARAM_SWEEP_CACHE` / `FUTURES_PARAM_SWEEP_ROOT` so the guard is testable
without touching the repo tree; (5) always logs the resolved cache dir and whether it exists.

**Proof (real subprocess runs of the script, not source reading).**

| input | result |
|---|---|
| empty cache dir | rc 0, `SKIP: no futures series`, **0 files written** |
| 50 bars (`< MIN_BARS`) | rc 0, same SKIP, submission untouched |
| 600 synthetic bars | rc 0, submission `n=27`, `window 2020-04-13..2023-06-14`, sweep `symbols ['CL=F']`, `best.n 27` |
| **main's own artifacts seeded + empty cache** | submission **byte-identical** (`sha256 7e973262c2d11915`), row keeps **n=151** |

`tests/test_futures_param_sweep_guard.py` pins the first three cases plus the positive one — **3 passed in
6.9 s** (pytest, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, system Python 3.14).

**Cache-provenance audit (why this is not just FU-06).** Of the 9 scripts `cron_explore_strategies.py`
runs, only `futures_param_sweep.py` has its *entire* input in an untracked cache
(`futures_roll`); `strategy_hub.py` also names `buyhold`, `etf_fwd`, `futures_roll`, `live_daily`, but each is
a fallback path with a WARN, not a row's only source. Artifact: `diag/c97_cache_audit.json`.

**Push-race finding — already closed.** Run `48301777551` (12:27-12:54Z) died with
`All 4 index-only push attempts failed` while still holding 836 s of its 900 s budget. `main`'s workflow now
sets `SAFE_COMMIT_MAX_RETRIES: "8"` (helper default) with the measurement in the comment, so the attempt count
is no longer the ceiling. This cycle's own push took 2 attempts (~50 s) — consistent with a main that takes a
commit every ~10-18 s.

**PROOF per class** (published 13:11:45Z hub, all 106,790 embedded fills, per-fill net %) ->
`diag/proof_per_class_cycle97.json`:
FUTURES 22 rows/24,240 fills mean +0.095 med -0.060 (7 rows |t|>=2); FOREX 31/19,483 -0.016 / +0.002 (3);
CRYPTO 50/17,511 +3.889 / +0.006 (21); ETF 37/16,071 +0.691 / +0.203 (23); EQUITY 49/13,202 +1.375 / +0.456
(24); BOND 36/6,025 +0.061 / -0.026 (2); COMMODITY 24/4,241 +0.590 / -0.041 (2); PENNY 16/4,165 +0.563 /
-0.301 (3); OPTIONS 16/1,234 +0.219 / +0.094 (0); MEMECOIN 15/618 +3.993 / +0.041 (4).
Read the **medians**: CRYPTO's +3.889 mean against a +0.006 median is outlier inflation, not edge.
No statistic, gate or threshold was touched.

**<uncertain>.** (a) Which local run authored the surviving 151 FU-06 trades — the ledger is internally
consistent (151 rows, prices and exits present) but cannot be regenerated by CI from any tracked input;
reproducing it needs the sweep pointed at a cache the workflow builds (open item, deliberately not changed
here because it would swap the row's data lineage). (b) Why the run heads `e694f3be` / `18c7d0bb` are
divergent from main (`compare` -> 375/192 behind) — they are branch commits, so no scheduled run has yet
carried cycle 96's `price-derive:` instrumentation.

**NEXT (cycle 98).** (1) read the first `price-derive:` lines from a run whose checkout contains `6670cdb`
(the scheduled runs only start carrying it once main's HEAD is that commit — main is now `2130932505469`);
(2) decide the FU-06 data source: point the sweep at `data/cache/hub_scan/<SYM>_F_1d.csv` (built by the
workflow) or build `futures_roll` in CI, then regenerate the row and compare the ledger to the published 151;
(3) mirror the review site once the price verdicts settle; (4) 1,119 residual no-symbol fills at engine
owners; (5) the `pbo_cscv` sha256 CRLF mismatch blocking a local full render.

#### Cycle 97 addendum (14:15Z) — the artifact was never reproducible, not merely stale today

Checking the last **40 commits** that touch `research/theory_lab/futures_param_sweep.json`, **every** committed
version reads `symbols: []` and `best.stats.n: 0` (verified by `git show <sha>:<path>` per commit; the search
stopped after 40 without finding a single non-empty one). The submission
`docs/strategy_hub/submissions/buffy_futures_optimized.json` last changed on 2026-12-08 22:30 and still carries
151 trades. So this is not "the 13:10Z run broke the artifact": the sweep's `source_doc` has certified an empty
sweep for as long as the history checked reaches, while the ledger it documents was never produced by the
scheduled pipeline. The row has survived only because on `main` the script crashes at `min()` before it can
overwrite the submission — the guard is what removes that accidental protection without publishing a zero row.

That makes the open item concrete: FU-06-V1's 151 trades are **not reproducible from any tracked input**. Either
the sweep must read a cache the workflow builds (`data/cache/hub_scan/<SYM>_F_1d.csv`) and the row be
regenerated — which changes its data lineage and must be compared, trade for trade, to the published ledger —
or the row must be marked as an unverified ledger. Both are decisions, not drive-bys; cycle 98 carries it.

#### Cycle 98 (2026-12-09 14:20-14:55Z) — the missing `price-derive:` lines were dropped by the run logger, not by CI

**CARRIED CHECKS FROM CYCLE 97 — CLOSED, all read from the published artifact and the run log.**

1. Run **48318377346** (`workflow_dispatch`, head `2ed33b34293f`, which is 112 commits ahead of `6670cdb8e6b6`
   and 0 behind) finished **SUCCESS 14:17:49Z** and published a hub stamped
   **`2026-12-09T14:16:30.748758Z`** — 296 rows, `closed_trade_count` 106,790, `validation_errors` `[]`.
   The per-fill sum over `evidence.trades` is also 106,790, so the ledger triple still agrees.
2. **FU-06-V1 kept n=151.** The futures sweep printed
   `SKIP: no futures series under .../data/cache/futures_roll with more than 250 bars; leaving
   research/theory_lab/futures_param_sweep...` and the row was not emptied — cycle 97's guard is now verified in
   the real scheduled pipeline, not only in local subprocess runs.
3. **`88fcddb` no-symbol fix verified end-to-end on the published board**: `FU_ES_DONCHIAN` price_reproduction
   `priced 376 / mismatch 0`, `FU_ES_TREND` `priced 11 / mismatch 0`, board-wide no-symbol fills 2,739 -> 1,119.
4. **Still open and now measured again**: `evidence.price_coverage.panel_derived` is present on **0 of 296**
   rows and `CH-A2` still publishes `priced 0 / unevaluable 1,602`.

**FINDING (P1, FIXED) — the instrumentation was unobservable by construction.** Cycle 96 added
`price-derive: <row> unpriced=<n> reason=<gate>` lines inside `reclassify_from_trades` and cycle 97 dispatched a
run to read them; the run contained **zero** such lines. The cause is not a CI runtime difference:
`tools/cron_explore_strategies.py::run()` logs **only the last 20 stdout lines** of each pipeline step
(`tail=20` default), and `tools/strategy_hub.py` prints the per-row diagnostics mid-run, about 1,200 lines
before its summary block. A step that tries and fails therefore looked identical to one that never tried —
and two cycles re-derived a path by hand that the log was never able to report. That is a measurement defect in
the harness, and the more expensive kind: it made a correct diagnostic worthless.

Fix (`tools/cron_explore_strategies.py`): the tail window is kept, and lines beginning with a diagnostic prefix
(`price-derive:`, `SKIP:`, `WARN:`) are forwarded in addition to it, order preserved, bounded by
`DIAG_MAX_LINES = 200` with an explicit `... (N further diagnostic line(s) trimmed)` marker so a noisy step
cannot swamp the run log. This does not change what the pipeline does — only what it can report.

Tests: **`tests/test_cron_explore_logging.py`** (5 cases: mid-run diagnostic survives `tail=20`; no diagnostics
=> tail unchanged; `SKIP:`/`WARN:` forwarded; `tail=0` logs each line once; forwarding is bounded and says so).
Verified **both ways**: against HEAD's `cron_explore_strategies.py` the suite fails 3 of 5 (the forwarding
cases), with the fix 5/5 pass.

**PROOF per class -> `diag/proof_per_class_cycle98.json`** (published `14:16:30Z` hub, per-row stats from each
row's own `evidence.trades`, then class medians; no statistic, gate or threshold touched):

| class | rows | fills | mean net % | median net % | rows with abs(t)>=2 |
|---|---|---|---|---|---|
| CRYPTO | 50 | 17,511 | +3.889 | +0.006 | 24 |
| EQUITY | 49 | 13,202 | +1.375 | +0.456 | 25 |
| ETF | 37 | 16,071 | +0.691 | +0.203 | 29 |
| FUTURES | 22 | 24,240 | +0.095 | -0.060 | 8 |
| COMMODITY | 24 | 4,241 | +0.591 | -0.041 | 3 |
| PENNY | 16 | 4,165 | +0.563 | -0.301 | 3 |
| BOND | 36 | 6,025 | +0.061 | -0.026 | 2 |
| MEMECOIN | 15 | 618 | +3.993 | +0.041 | 4 |
| FOREX | 31 | 19,483 | -0.016 | +0.002 | 4 |
| OPTIONS | 16 | 1,234 | +0.219 | +0.094 | 1 |

Read the medians, not the means: CRYPTO's +3.889 mean against a +0.006 median is outlier inflation, and PENNY
flips sign between mean (+0.563) and median (-0.301).

**DELIBERATELY NOT DONE.** (a) The review site is **still not mirrored** — it serves the 09:03:49Z hub; mirroring
would import a hub whose price verdicts are under investigation, and the review hub is a review-side re-mint,
never a copy of upstream. (b) FU-06-V1's data-source decision is unchanged: pointing the sweep at
`data/cache/hub_scan/<SYM>_F_1d.csv` swaps the row's lineage and must be compared trade-for-trade to the
published 151 first. (c) The 1,119 residual no-symbol fills still need their ENGINE to name each fill's series.

**NEXT (cycle 99).** (1) Read the `price-derive:` lines from the run dispatched at the end of this cycle — they
now survive the logger, and the `reason=` token names the exact gate (`nopanel:<sym>`, `share:<ok>/<n>:<conv>`,
`skipped:...`, `ambiguous_tie`); (2) fix that gate (only then is the 4,762 unpriced fills figure actionable);
(3) mirror the review site once the price verdicts settle; (4) `pbo_cscv` sha256 CRLF mismatch blocking a local
full render; (5) FU-06 lineage decision.

## Cycle 99 (2026-12-09 15:10-15:45Z) — panel-derived provenance, dividend-basis ties, and a publish fetch that asked for 371k commits

Three fixes, each with a real run behind it. No statistic, gate or threshold was relaxed.

### F1 (P1, FIXED) `evidence.price_coverage.panel_derived` was DROPPED on the second reclassify pass
- Measured on the 14:16:30Z board: `panel_derived` present on **0/296** rows while CH-A2 published
  1,602 fills with `entry_px` null. Local regen with the same code and a raw panel stamps
  **1,602/1,602** SPY fills (`open_to_close`, tolerance 0.02 pp) — so the derivation worked and the
  PROVENANCE was thrown away.
- Cause: `reclassify_from_trades()` runs twice (ingest, then after measured ledgers). Pass 1 derives
  prices and records the block; pass 2 finds every fill already priced, so `_derive_panel_prices()`
  returns None and `ev["price_coverage"] = _cov` REPLACED the dict that carried the block.
  A successful derivation was indistinguishable from one that never ran.
- Fix (`tools/strategy_hub.py`): `_panel_derived_carried()` re-derives the provenance from the fills'
  own `px_source` when a later pass finds them priced; the deriving pass's own block is preserved
  verbatim while its fill count still agrees.
- Verified: regen in a worktree off `origin/main` -> `panel_derived` on **2 rows** (CH-A2 1,602
  `open_to_close`; OP-10 518 `open_to_open`), `generated_at 15:18:46Z`, 296 rows, 106,790 fills.
  `tests/test_panel_derived_carried.py` (3 cases) fails if the second pass drops the key.

### F2 (P1, FIXED) a dividend-adjusted twin was read as an "ambiguous" price convention
- Read from run 48325909864's own log (cycle-98's carried check):
  `price-derive: CH-A2 unpriced=1602 reason=ambiguous_tie:open_to_close~adj_open`.
- Cause: CI's yfinance panel carries `Adj Close` (auto_adjust=False), so `open_to_close` and
  `adj_open_to_adj_close` reproduce the same gross return on every fill. The tie check compared
  PRICES, saw one constant dividend factor, and aborted - rejecting a fully determined derivation.
  Locally (raw close-only panel) the same row derived 100%.
- Fix: a tied convention whose prices are a CONSTANT multiple of the winner's on every fill is the
  same trade on another price basis. The board's basis is price-only, so the raw convention is
  published and the tie is disclosed as `basis_tied` (`{convention, price_multiple}`) with the note
  naming it. A NON-constant multiple still aborts as `ambiguous_tie`.
- Verified: `tests/test_panel_price_basis_tie.py` - constant factor 0.8 -> derived with
  `basis_tied = adj_open_to_adj_close x0.8` and raw levels published; varying factor -> still
  `ambiguous_tie`.

### F3 (P1, FIXED) the publish step fetched the whole 371k-commit history and timed out
- Run 48325909864 regenerated a canonical hub at 15:00:28Z (gates: "hub regeneration: ADVANCED",
  "ledger artifacts: PASS", 106,791 fills) and then could not publish it: the index-only path's
  blobless fetch was capped out at 300s and its FULL fallback also died at 300s - two attempts,
  1200s of network, `Commit/push budget 900s exhausted`. The board stayed on the 14:16 hub.
- Cause: `safe_commit_push.sh` index-only mode fetched `origin main` WITHOUT `--depth`, so git walked
  the entire history. Measured from a client against the same repo:
  `git clone --depth=1 --filter=blob:none --no-checkout` = 0.8s; a shallow index-only commit on that
  tip pushed in 30s (probe branch created and deleted).
- Fix (`.github/scripts/safe_commit_push.sh`): `SAFE_COMMIT_FETCH_DEPTH` (default 1) applied to BOTH
  index-only fetches, with the depth echoed in the fetch log line. The mode only needs the tip's TREE
  and parent, so the shallow boundary is sound.
- Verified end-to-end against disposable local remotes: `fetch --quiet --depth=1 --filter=blob:none
  ...` -> `Pushed <sha> on index-only attempt 1`, unowned file kept at origin's version; with
  `SAFE_COMMIT_FETCH_DEPTH=2` the call becomes `--depth=2` (two values, two different calls).
  `tests/test_safe_commit_push.py::test_index_only_fetch_is_shallow` added (the whole file cannot run
  on this Windows host - its runner passes a native path to bash, a host limitation, not this change).

### F4 (P2, FIXED) `pbo_cscv` sha256 mismatch blocked every local full render
- `tools/pbo_cscv_artifact.py --check` failed on this host: recorded sha
  `ae99036e...` (LF) vs the working CSV hashed raw with `core.autocrlf` CRLF `f8f1ce4c...`.
- Fix: the writer and the gate hash newline-normalised content (`matrix_sha256()` /
  `_file_sha256_lf()`); a genuine content edit still fails. `tools/pbo_cscv_artifact.py --check` now
  prints `PASS` + `digest parity with strategies_hub.json: OK`; `tests/test_pbo_matrix_crlf.py`
  covers CRLF-accept and content-change-reject.

### Proof per asset class (published 14:16:30Z hub, 106,790 fills, per-fill net %)
Unchanged by these fixes - see `diag/proof_per_class_cycle99.json`. Medians still show the same
outlier inflation (CRYPTO mean +3.889 vs median +0.006); nothing here is an edge claim.

## Cycle 100 (2026-12-09 ~16:00Z) — the "no instrument" count was two different numbers wearing one name

**Finding.** The board-wide figure "fills with no instrument" has been quoted from three
sessions as 2,739 -> 1,119 of 106,790. It is produced by an ad-hoc reader, not by the hub, and
it counts every fill whose own `symbol` is blank. Measured on the published 14:16:30Z hub:

| state | fills | meaning |
|---|---|---|
| named | 105,671 | fill carries its own symbol |
| pair_legs | 835 | no single symbol, but `symbol_legs`/`legs` names BOTH legs — instrument known |
| unknown | 284 | neither field; instrument unrecoverable from the ledger |

The 835 pair fills live in 5 rows (HERMES-CRYPTO-ALT-CROSS-MOM 361,
BOND_TIPS_BREAKEVEN_MOMENTUM 195, BOND_AGGREGATE_CREDIT_MOMENTUM 125,
COMMODITY_CROSS_SECTIONAL_MOMENTUM 79, HERMES-CRYPTO-ETHBTC-RATIO-MR 75) and were being
reported as "no instrument" when their own record carries `symbol_role=pair`, `symbol_legs`
and a per-leg price list. The genuinely unknown population is 284 fills in 6 rows:
BOND_RATE_ANTICIPATION 156, BD-CREDIT-SPREAD-V2 72, HERMES-N08 36, VIX_MEAN_REVERSION_SPY 16,
COPPER_GOLD_RATIO_MR 2, TREASURY_DURATION_MOMENTUM 2 — each naming two or more series (or none)
in `data_source`, which the single-series `derive_symbol_from_data_source()` rule correctly
refuses instead of guessing.

**Fix.** `tools/strategy_hub.py::instrument_coverage(rows)` publishes
`hub["instrument_coverage"]` next to `class_performance`: `fills_total`, `named`, `pair_legs`,
`unknown`, `rows_unknown`, `unknown_by_row`, and the state definitions. Counts only — no
statistic, gate, status, benchmark or ledger row is touched. `tests/test_instrument_coverage.py`
(4 cases: the three states, whitespace symbol, empty/malformed ledgers, named-wins-over-legs).

**Consequence.** The number a reviewer quotes becomes readable from the artifact instead of
recomputed by hand, and the remaining source-side work is exactly 284 fills in 6 named rows
rather than 1,119 in 19.

**Not done / next.** The publish of this block depends on the exploration run actually landing;
the cycle-99 dispatch queued behind an older in-flight run (concurrency group
`auto-commit-main-Strategy Exploration (Scheduled)`, `cancel-in-progress: false`), so 48336878543
sat `pending` from 15:29Z. Cycle 101 verifies `instrument_coverage` on the published hub.
<uncertain>: whether the CI regen's `unknown` figure matches 284 exactly — the local measurement
is against the 14:16:30Z board; the next regen re-derives it.

## 2026-12-09 — cycle 102: a stale checkout reverted the published board; a vintage guard now refuses it

**Symptom.** Main's hub moved BACKWARDS at 17:09Z while every workflow concluded success:
`94b243f4` (16:32Z) published `generated_at 2026-12-09T16:30:58Z / closed_trade_count 106,791`;
commit `e61c7985` (17:09:30Z, github-actions) put back `2026-12-09T14:16:30Z / 106,790` and dropped
the `instrument_coverage` block entirely. The exploration run 48353804426 had pushed its own fresh
board (`5e8b7212a`, 17:08:02Z, 106,791 fills, `instrument_coverage` present) 11 seconds earlier.

**Mechanism.** A job whose checkout predated the regen (`734560e3`, "chore(audit-dashboard): refresh
payload", 17:08:19Z — its hub blob still the 14:16 one) pushed the stale board; the exploration
push then integrated main through the merge fallback in `.github/scripts/safe_push.sh`
(`git pull --no-rebase -X ours`), where "ours" is the integrating side, and kept the older blob.
The existing guards catch DELETIONS a stale index would replay; a modified generated file (a newer
board replaced by an older one) had no guard, and the run still reported success.

**Fix (main `847583222a`).**
- `tools/hub_vintage_guard.py` compares the hub `generated_at` that is about to be published (the
  staged index copy when present, else HEAD) with `origin/<branch>`. If the local board is older it
  restores the generated family — `strategies_hub.json`, `strategies.html`, `strategies.json`,
  `drilldown_v4.html`, `all_trades.csv`, `all_trades.json`, `trade_log.csv` — and amends the
  pending commit. An unparseable hub exits 2: a corrupt board must not be pushed.
- `.github/scripts/safe_push.sh` and `.github/scripts/safe_commit_push.sh` call it immediately
  before every push, on both the normal and the index-only paths (index-only keeps origin's copy of
  a stale family member via `--stale-paths`). A host without a spawnable python warns instead of
  blocking pushes; CI has `python3`.
- Tests: `tests/test_hub_vintage_guard.py` (8 cases) and `tests/test_safe_commit_push_hub_guard.py`
  (2 end-to-end cases: normal and index-only). Discriminating proof: the unit suite reconstructs the
  exact reversion — the 14:16:30Z blob from `e61c7985` against the 17:08:02Z blob from `5e8b7212a`
  — and the guard restores `generated_at 17:08:02Z / 106,791 fills` with `instrument_coverage`
  present.

**Proof per class** (published 17:08:02Z board, 296 rows / 106,791 fills, pooled per-fill `net_pct`;
t is iid on per-trade nets, NOT cluster-adjusted; drawdown withheld because a compounded NAV over
overlapping holds is not a drawdown):
CRYPTO 50/38 17,511 +3.889 (med +0.006, t 22.5, PF 2.05); EQUITY 49/41 13,203 +1.375 (+0.456,
18.1, 1.69); ETF 37/35 16,071 +0.691 (+0.204, 17.6, 1.57); FUTURES 22/18 24,240 +0.095 (-0.060,
3.4, 1.10); COMMODITY 24/20 4,241 +0.591 (-0.041, 3.4, 1.24); PENNY 16/8 4,165 +0.563 (-0.301,
2.1, 1.15); BOND 36/36 6,025 +0.061 (-0.026, 1.6, 1.07); MEMECOIN 15/8 618 +3.993 (+0.041, 3.5,
1.96); FOREX 31/25 19,483 -0.016 (+0.002, -0.9, 0.97); OPTIONS 16/8 1,234 +0.219 (+0.094, 0.8,
1.08). No gate, threshold, status or ledger row was touched by this cycle.

**Instrument split (cycle 101, code `da43b9bb`).** `instrument_coverage` separates
`unknown_row_declared` from `unknown_row_undeclared` using the row's own `data_source`. Measured on
the 16:30:58Z board by the new function: 248 declared (BOND_RATE_ANTICIPATION 156,
BD-CREDIT-SPREAD-V2 72, VIX_MEAN_REVERSION_SPY 16, COPPER_GOLD_RATIO_MR 2,
TREASURY_DURATION_MOMENTUM 2) + 36 undeclared (HERMES-N08, whose engine trades SPY+QQQ per spec with
no row-level declaration). The 17:08:02Z board predates that code and still carries the
single-number shape (unknown 284). Run 48365616983 on `847583222a` is the first whose CI output
should carry both keys.
<uncertain>: whether CI reproduces 248/36 exactly — submissions move the population between runs.
**CORRECTION + second fix (18:10Z).** The regen dispatched after the guard landed
(run 48365616983) published `generated_at 2026-12-09T18:04:02Z / 106,791 fills`, which
restored the board from the reverted 14:16 blob — but `instrument_coverage` still had the
single `unknown: 284` number. Cause: `origin/main`'s `tools/strategy_hub.py` no longer
contained `da43b9bb`'s split at all (blob compare: `da43b9bb` 572,579 B with
`_declared_tickers` vs main 569,821 B without), and `tests/test_instrument_coverage.py`
had fallen back to its 4-case version — the 17:09-17:14 merges (`e61c7985`, PR #1784 /
`3408b42a`) took the older copy from a branch cut before that commit. The same reversion
class as the hub, one layer deeper. Fix `2acf694574` re-applies the split onto current
main (keeping the region's only main-side change, the `_panel_ohlc` filename fix) and
restores the 8-case test; the cases pass against the patched functions, and HERMES-N08's
cache-path declaration still yields no ticker tokens (248 declared / 36 undeclared stands
on the 16:30:58Z board). Run 48370332029 on `2acf694574` (18:09Z) is the one expected to
carry both keys. <uncertain>: the guard protects only the generated family — a stale merge
can still revert a source file, which is now on record as the next gap to close.

## Cycle 103 (2026-12-09) — instrument split verified in CI; source-reversion guard shipped

**Carried check (cycle 102 NEXT 1) CLOSED.** Run `48370332029` (dispatched 18:09:15Z on `2acf694574`)
concluded **success** at 18:32:55Z and pushed `86b61a5edb`. The published board is
`generated_at 2026-12-09T18:31:19.915618+00:00`, **296 rows**, **106,791 fills**,
`validation_errors 0`, and `instrument_coverage` now carries BOTH split keys:
`unknown_row_declared 248` / `unknown_row_undeclared 36` / `unknown 284` / `rows_unknown 6`,
with `unknown_by_row` naming BOND_RATE_ANTICIPATION 156, BD-CREDIT-SPREAD-V2 72,
HERMES-N08 36, VIX_MEAN_REVERSION_SPY 16, COPPER_GOLD_RATIO_MR 2, TREASURY_DURATION_MOMENTUM 2,
and a `unknown_row_declarations` block carrying each row's declared data source text + tickers.
The 248/36 split therefore reproduces in CI, exactly as measured on the 16:30:58Z board.
`origin/main`'s `tools/strategy_hub.py` (blob `0ccd31cdda`, 573,028 B) still carries
`_declared_tickers` / `_row_data_source`, and `tests/test_instrument_coverage.py` is back to
8 cases — the reversion has not recurred since `2acf694574`.

**FINDING (P1, FIXED): the same stale-branch merge reverts SOURCE, and nothing guarded it.**
Cycle 102's guard covers the generated family only. The identical merges (`e61c7985`, and the
17:09-17:14 merges behind it) also put back a `tools/strategy_hub.py` that predated the
instrument-coverage split, so two regenerated hubs published without
`unknown_row_declared` / `unknown_row_undeclared` while every workflow reported success.
Reproduced on this host's own stale checkout (branch `fix/gha-tracker-log-capture`): the guard
reports `STALE tools/strategy_hub.py (unchanged since merge-base 5909f9280a, origin/main
advanced it)` plus `HEAD deleted a file origin/main still has` for
`tools/hub_vintage_guard.py`, `tests/test_instrument_coverage.py`,
`tests/test_hub_vintage_guard.py` — i.e. this checkout would have published the reverted source.

**Fix — `tools/source_reversion_guard.py` (fte main `7380dff` after rebase).** A deliberately
narrow rule that cannot revert a genuine edit: for each protected path, if this commit did not
change it since the merge base and the remote tip did, our copy is stale by descent and the
remote copy wins (restore index+worktree, amend the pending commit). A path both sides edited is
a CONFLICT and fails the step closed (exit 3). A path missing from the remote is skipped. With no
merge base (shallow/partial clone) the decision falls back to the caller's `--intent` list, which
`safe_commit_push.sh` fills from `files_to_add`. `--check` reports without touching, `--stale-paths`
prints stale paths, `--no-amend` restores the index only. Unreadable ref exits 2 (fail closed).
Protected set: `tools/strategy_hub.py`, `tools/hub_vintage_guard.py`, `tools/source_reversion_guard.py`,
`tools/cost_basis.py`, and the three guard tests — extensible without a code change via
`.github/protected_source_paths.txt` or `PROTECTED_SOURCE_PATHS`.

Wiring: `safe_push.sh` (beside the hub vintage guard, before push) and `safe_commit_push.sh`
normal path (after commit, before push, passing `--intent` per `files_to_add`). The index-only
path needs nothing: it builds origin's tree and overlays only caller-authored paths, so a
protected source file keeps origin's copy by construction unless the caller names it — and
naming it IS the intent.

Verification (all run in this cycle, output quoted from the commands):
- `tests/test_source_reversion_guard.py` **10/10 pass** on Python 3.14 (`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`):
  restore+amend, genuine edit untouched, both-sides conflict fails closed without touching the
  tree, `--check` exit 3, `--stale-paths` lists only the stale file, `--no-amend` keeps HEAD,
  absent path skipped, committed deletion restored, no-merge-base stale, no-merge-base intent.
- `bash -n` clean on both shell scripts.
- End-to-end bash wiring by extracting the inserted block into a harness: STALE scenario restored
  `origin/main`'s copy and amended (`HEAD:tools/strategy_hub.py` became `SPLIT = True`), exit 0;
  CONFLICT scenario emitted `::error::source reversion guard: a protected source path was edited
  on both sides` and exited 1.
- Remote blob identity: `tools/source_reversion_guard.py` sha `9a5f39a2c35e…` and
  `.github/scripts/safe_push.sh` sha `96602388fff9…` on `main` equal the local HEAD blobs.

**TRIGGERED:** workflow_dispatch run `48377725742` on head `1fd3504803` (18:45:40Z), which
contains `7380dff` (compare: ahead_by 1, behind_by 0) and holds the guard blob above — the first
exploration run whose commit/push path executes the source guard.
<uncertain>: whether that run hits a real stale race (the guard should log `ok`/`OK` when the
regen is newest) and whether its published hub still carries 248/36.

**Still open (next cycle):** (1) mirror the review site (`tools/mirror_upstream_ledger.py --renders`;
the review hub restates cost + quarantines, so a raw copy is wrong); (2) the 36 HERMES-N08
undeclared fills need per-fill symbol stamping at the engine owner; (3) FU-06 lineage decision;
(4) the guard covers the paths listed above only — a stale merge can still revert other source
files until they are added to `.github/protected_source_paths.txt`.
