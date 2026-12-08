# Flat export / hub alignment: 455 restored bond trades and the dates on 30 ledgers

**Status:** fixed and published. `docs/strategy_hub/trade_log.csv` and
`all_trades.{json,csv}` are now generated from the hub's own `evidence.trades[]`
and agree with it on every row.

## 1. What disagreed

| | before | after |
|---|---|---|
| hub `closed_trade_count` | 106,324 | **106,909** |
| rows in `trade_log.csv` | 106,781 | **106,909** |
| rows in `all_trades.csv` | 106,781 | **106,909** |
| sum of `evidence.n` | 106,324 | 106,909 |
| rows for BD-02/04/08/10 | 455 (hub said `n=0`) | 455 (hub agrees) |
| trades with a date but a blank stamp | 4,897 across 30 rows | **0** |
| `hub_ledger_export.py --check` | MATCH 152 / DRIFT 79 / SUBSET 2 / NO_CLAIM 63 | MATCH 205 / DRIFT 33 / SUBSET 0 / NO_CLAIM 58 |

Two independent defects produced that:

1. **455 phantom-vs-real trades for BD-02 / BD-04 / BD-08 / BD-10.** The hub
   published four bond rows as `BLOCKED_ON_DATA` with `evidence.n = 0` while the
   flat log carried 105 / 85 / 143 / 122 measured trades for them. One of the two
   artifacts was wrong about 455 trades.
2. **`_trade_row()` read only `entry_ts / signal_ts / exit_ts`.** Every
   `entry_date`-stamped ledger exported an empty `entry_utc` and
   `stamp_kind=unknown`, so the reconciler could not cluster those rows at all
   (it filed 30 rows as "ledger lost its dates"). Fixed in the generator by
   #1572; this commit is the first export written with that fix.

## 2. Ledger of record: the measurement, not the block

**Verdict: the ledger is right and the hub row was wrong.** The 455 trades are
real measurements; nothing was deleted.

Evidence, reproducible on one host:

* `tools/unblock_rules.py` (with the panel resolver fixed in
  `fix/unblock-rules-panel-paths`) reproduces the archived sequence trade for
  trade: **n = 105 / 85 / 143 / 122**, identical entry and exit dates, identical
  sides, and the same means (-0.2865 / 0.4507 / 0.3512 / 0.1418) and t
  (-0.82 / 0.96 / 1.00 / 0.34). Only the fill prices move, because the panel's
  TLT series is dividend-adjusted.
* The trades left the artifact, not the market: `tlt_bars()` built
  `data/cache/hub_scan/TLT_1d.csv` by hand and read `Date/open/close` against a
  file spelled `date,close`. The `KeyError` was swallowed per rule in `main()`,
  so the **2026-12-08T01:23 exploration cycle** (`55c23c2`) rewrote
  `submissions/buffy_unblocked.json` with 3 of 7 rules and the four bond rows
  lost their evidence. `git log --all -S panel_paths -- tools/unblock_rules.py`
  is the repair commit (`a44190de`); the regenerated submission it carries is
  the ledger of record used here.
* CR-08 `basis_carry` is the same defect's second casualty: the funding cache
  carries `markPrice`, so the rule is measurable at n=130 and was published as
  `n=0` for the same reason.

So the flat export keeps the rows, and the hub rows get their evidence back
instead of the trades being deleted to match a broken block.

## 3. What changed

| file | change |
|---|---|
| `tools/remint_hub_ledger_evidence.py` | **new.** Re-attaches a measured ledger to rows the hub published at `n=0`, through the generator's own path (`recompute_status_from_ledger` -> cost restate, `cluster_t_block`, ladder; then hygiene / OOS / staleness / falsifier / DSR), then rewrites the flat export from the hub. `--check` is the agreement gate. |
| `tools/unblock_rules.py` (+ regenerated `research/theory_lab/unblocked_ledger.json`, `docs/strategy_hub/submissions/buffy_unblocked.json`, `tests/test_unblock_rules_always_emits_every_rule.py`) | cherry-picked from `a44190de`: the panel resolver that makes the four bond rules measurable again. |
| `docs/strategy_hub/strategies_hub.json` | five rows gained their ledger (see below); `closed_trade_count` 106,324 -> 106,909; trade-derived blocks (`recent_closed`, `timestamp_view`, `class_performance`, `audit3_summary`, `class_baseline_leaderboard`, `variants_tried_summary`, `status_counts`) rebuilt. **No other row changed a single field.** |
| `docs/strategy_hub/trade_log.csv`, `all_trades.json`, `all_trades.csv` | regenerated from the hub: 106,909 rows, every one with a date. |
| `tests/test_flat_export_hub_agreement.py` | **new.** Pins the contract below. |

The five re-attached rows:

| id | n | window | mean net % | t | n_clusters | status before | status after |
|---|---|---|---|---|---|---|---|
| `BD-02` curve_steepener | 105 | 2005-05-19 .. 2026-11-11 | -0.2865 | -0.82 | 105 | BLOCKED_ON_DATA | ELIMINATED (loses money, t<0) |
| `BD-04` tips_breakeven | 85 | 2003-01-06 .. 2021-01-14 | 0.4507 | 0.96 | 85 | BLOCKED_ON_DATA | RETIRED (last trade 2y+ old) |
| `BD-08` carry_roll_down | 143 | 2002-07-30 .. 2021-12-23 | 0.3512 | 1.00 | 143 | BLOCKED_ON_DATA | RETIRED (last trade 2y+ old) |
| `BD-10` fed_funds_divergence | 122 | 2002-07-30 .. 2026-11-30 | 0.1418 | 0.34 | 122 | BLOCKED_ON_DATA | ELIMINATED (falsifier fires: excess <= 0) |
| `CR-08` basis_carry | 130 | 2024-03-13 .. 2026-12-01 | 0.6438 | 1.11 | 130 | BLOCKED_ON_DATA | ACCUMULATING |

The same statuses a full `strategy_hub.py` regen produces for those rows - but a
full regen on a workstation also re-derives 144 of 237 ledgers from live panels
and re-mints ~160 benchmarks, so this commit re-publishes five rows and leaves
the other 291 byte-identical rather than smuggling that churn in.

## 4. Proof that the only diffs are the intended ones

Built directly from the hub (`strategy_hub.trade_records`) and compared row by row:

* **records from the committed hub -> new `trade_log.csv`: 233 of 238 ids are
  byte-identical; exactly 5 differ** - `BD-02`, `BD-04`, `BD-08`, `BD-10`
  (absent before: their 455 trades) and `CR-08` (absent before: 130 trades).
  Nothing else moved.
* **old `trade_log.csv` -> records from the committed hub** (i.e. what the
  export *should* have said yesterday) differs on 144 ids, for two reasons that
  both mean "the CSV was stale", not "the regen invented data":
  * 4,897 rows across 30 ids exported a blank `entry_utc` / `stamp_kind=unknown`
    because of the `_trade_row()` defect - all dated now (0 remain). The card
    estimated 3,284 trades / 26 ledgers from the author's local regen; the
    committed CSV is older than that regen, so the population it actually
    blanked is larger.
  * the CSV was last written by `6c1ab58` at 2026-12-08 00:02 while the hub was
    regenerated by `55c23c2` at 01:23, so 134 ids' rows catch up to ledger
    revisions the hub had already published (nets published at 4 dp, the newest
    one or two trades of the window). Four ids differ *only* in the date
    columns (`R2_best_six_months`, `R6_crypto_rp_mom_top3`,
    `R13_meme_rev`, `R18_crypto_monthly_rp_mom`).
  * `ET-05` and `ET-12` each lose the one stale row that made the flat log
    disagree with their own `evidence.n` (407 -> 406, 1,106 -> 1,105).

## 5. The 33 remaining DRIFT rows, named

> **Superseded in part (2026-12-08, card t_057ee09d):** the 31 overlap-adjusted
> rows below were never disagreements. `tools/hub_ledger_export.py` now imports
> the hub's own `overlap_stats()` and reconciles a row that claims that basis
> against its `t_overlap`; the census is **MATCH 234 / DRIFT 4**, with
> `t basis of the published t: {"clustered": 80, "None": 66, "both": 119, "overlap": 31}`.
> 29 of the 31 moved to MATCH; `HERMES-N01` and `HERMES-N04` stay DRIFT on the
> win rate that their t gap had masked. The four remaining rows are named in
> [`updates/2026-12-08-overlap-adjusted-t-basis.md`](2026-12-08-overlap-adjusted-t-basis.md).
>
> **5b/5c resolved (2026-12-08, card t_08de36e6):** the three claimed win rates
> and the n=1 `t=0.0` are fixed - the legacy aliases publish the ledger's rate,
> the submission's number stays as `winrate_claim_pct`, and `t_stat` is gone
> from the data and from the mint. On top of this PR the census is **MATCH 238 /
> DRIFT 0**. See
> [`updates/2026-12-08-publish-one-winrate-per-row.md`](2026-12-08-publish-one-winrate-per-row.md).
>
> Everything below is the state this PR left behind, kept as written.

At the time this PR was cut, `python tools/hub_ledger_export.py --check` exited 2
with 33 DRIFT rows.
None of them is a flat-export/hub disagreement: in every one the hub's published
`t` is a number the reconciler *cannot* derive because it is a different
estimator, and the ledger reproduces the hub's own `t_overlap` field exactly.

### 5a. 31 rows publish the overlap-adjusted t

These rows carry `t_source = "overlap-adjusted (n_eff=... hold Xd vs Yd entry
gap)"`. The published `t` equals `evidence.t_overlap` (an estimate over
`n_overlap` non-overlapping vintages) in all 31 cases. At the time this PR was
cut, `hub_ledger_export.py` re-derived only the entry-date-clustered t and the
trade-level iid t, so it reported the published t as drift - closed by card
t_057ee09d (see the note at the top of this section). Published `t` vs the two bases it can derive:

| row | n | published t | n_overlap | t_overlap | recon: clustered t | recon: iid t | win rate (claim / ledger) |
|---|---|---|---|---|---|---|---|
| `EQ-03` | 211 | 0.59 | 40 | 0.59 | 2.98 | 3.138 | agree |
| `ETF-SWEEP-1` | 765 | 2.26 | 99 | 2.26 | 5.605 | 6.892 | agree |
| `ETF-SWEEP-2` | 753 | 2.75 | 98 | 2.75 | 5.433 | 6.486 | agree |
| `ETF_MOM_126_3_42_21` | 249 | 2.16 | 33 | 2.16 | 3.048 | 3.968 | 0.602 / 60.241 |
| `FU-04` | 464 | 0.32 | 57 | 0.32 | 1.131 | 1.131 | agree |
| `FU_MULTI_TREND` | 40 | 2.56 | 14 | 2.56 | 4.287 | 4.287 | agree |
| `FX-07` | 166 | 1.33 | 58 | 1.33 | 0.128 | 0.298 | agree |
| `HEN-ETF_MOM_126_21_42` | 372 | 1.9 | 52 | 1.9 | 3.672 | 4.935 | agree |
| `HEN-TAC-CRY-MOM12` | 361 | 3.04 | 143 | 3.04 | 3.601 | 3.69 | agree |
| `HEN-TAC-EQ-MOM12` | 1191 | 5.22 | 444 | 5.22 | 6.607 | 6.653 | agree |
| `HEN-TAC-ETF-MOM12` | 948 | 1.86 | 318 | 1.86 | 3.312 | 3.849 | agree |
| `HEN-Z_FADE_200_09_VIX25` | 144 | 0.44 | 37 | 0.44 | 2.811 | 2.848 | agree |
| `HERMES-07` | 160 | 0.03 | 30 | 0.03 | 0.292 | 1.508 | agree |
| `HERMES-CRYPTO-MTF20-100` | 1697 | 3.28 | 120 | 3.28 | 14.137 | 14.137 | agree |
| `HERMES-CRYPTO-MTF20-50` | 1859 | 2.71 | 127 | 2.71 | 14.487 | 14.487 | agree |
| `HERMES-CRYPTO-VOLTREND20` | 4412 | 1.36 | 211 | 1.36 | 10.346 | 10.346 | agree |
| `HERMES-EQUITY-BRKOUT-NVDA10` | 990 | 3.11 | 259 | 3.11 | 6.593 | 6.593 | agree |
| `HERMES-EQUITY-BRKOUT-TSLA20` | 605 | 3.0 | 169 | 3.0 | 7.044 | 7.044 | agree |
| `HERMES-EQUITY-RSI-LLY14-30` | 410 | 2.56 | 90 | 2.56 | 7.657 | 7.657 | agree |
| `HERMES-EQUITY-RSI-PM14-25` | 269 | 2.53 | 66 | 2.53 | 6.312 | 6.312 | agree |
| `HERMES-N01` | 841 | 3.71 | 314 | 3.71 | 5.258 | 5.496 | 61.2 / 60.642 |
| `HERMES-N02` | 386 | 2.57 | 154 | 2.57 | 4.959 | 4.919 | 45.1 / 45.078 |
| `HERMES-N03` | 637 | 1.29 | 110 | 1.29 | 3.337 | 3.424 | agree |
| `HERMES-N04` | 625 | 2.32 | 218 | 2.32 | 2.597 | 2.927 | 33.4 / 33.44 |
| `HRV-COM-1` | 289 | 0.9 | 77 | 0.9 | 1.84 | 1.652 | agree |
| `HRV-EQU-1` | 233 | 3.81 | 69 | 3.81 | 6.048 | 6.02 | agree |
| `HRV-ETF-1` | 417 | 3.35 | 37 | 3.35 | 7.722 | 10.093 | agree |
| `HRV-FUT-1` | 218 | 0.92 | 74 | 0.92 | 1.675 | 1.824 | agree |
| `PC-11_rsi50` | 3427 | 1.31 | 249 | 1.31 | 0.657 | 0.445 | agree |
| `R13_meme_rev` | 53 | 3.53 | 17 | 3.53 | 5.941 | 5.97 | agree |
| `R3-MIMO` | 329 | 3.37 | 94 | 3.37 | 4.152 | 4.879 | agree |

Two of them also publish a win rate that disagrees with their own ledger:
`HERMES-N01` 61.2 vs 60.64 and `HERMES-N04` 33.4 vs 33.44 (the second is display
rounding at the tolerance edge). Both publish `evidence.winrate_claim_pct`,
i.e. the submission's claim, where it disagrees with `evidence.winrate_pct`
re-derived from the ledger.

### 5b. 1 row publishes a claimed win rate over its ledger

`HERMES-N07` - published 56.8 %, ledger 56.02 % (`winrate_claim_pct` vs
`winrate_pct`). Its clustered t reproduces exactly; only the win rate differs.

**Fixed** (card `t_08de36e6`): the legacy `win_rate` alias now publishes the
ledger's 56.02 %, the submission's 56.8 % stays as `winrate_claim_pct`, and the
mint refuses to carry an alias that disagrees. The row reconciles MATCH.

### 5c. 1 row publishes a t where no statistic exists

`TLT_OVERSOLD_BOUNCE` - `n=1`, `evidence.t = None`, `t_source = "undefined
(single entry-date cluster)"`, yet the row carries a legacy `evidence.t_stat =
0.0` and the reconciler reads the published t as **0.0**. A one-trade ledger has
no t; publishing 0.0 says "measured, no effect".

**Fixed** (card `t_08de36e6`): `t_stat` is removed from the row and from the
mint, `published_of()` no longer falls back to it, and a published t at n<2 is
now its own reported gap (`t_at_n_lt_2`). The row reconciles MATCH.

These three groups are pre-existing and out of this card's scope (they are not
flat-export drift). They are named here so the canary's remaining red is
explained row by row.

## 6. Not done here

* **`strategies.html` / `drilldown_v4.html` were not rebuilt.** Rebuilding them
  on this workstation re-mints ~160 rows' benchmarks and re-evaluates four
  unrelated falsifiers (it flips `BOND_FOMC_RATE_DIRECTION_DRIFT` and `FX-07` to
  ELIMINATED - the t-dependent re-rank #1572 deliberately deferred). The
  scheduled strategy-exploration cycle regenerates page + hub together from the
  submissions, which now carry the four bond ledgers, so the page catches up on
  its next run with the same content.
* **Win-rate claims** (5a/5b) and the `t=0.0` single-trade row (5c) are recorded
  here; card `t_08de36e6` then fixed them (see
  `updates/2026-12-08-publish-one-winrate-per-row.md`).

## 7. Verification

```
python3 tools/remint_hub_ledger_evidence.py --check   # flat export vs hub: 0 failures
python3 tools/hub_ledger_export.py --check            # MATCH 205 / DRIFT 33 (all named above)
python3 -m pytest tests/test_flat_export_hub_agreement.py -q   # 9 passed
python3 -m pytest tests/test_flat_export_hub_agreement.py tests/test_hub_ledger_export.py \
    tests/test_strategy_hub_all_trades.py tests/test_strategy_hub_strict_json.py \
    tests/test_cluster_count_invariant.py tests/test_unblock_rules_always_emits_every_rule.py \
    tests/test_hub_flaw_audit_invariants.py -q                  # 87 passed
```
