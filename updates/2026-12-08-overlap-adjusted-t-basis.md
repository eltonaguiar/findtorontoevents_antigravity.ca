# The reconciler learns the overlap-adjusted t basis (31 rows were DRIFT by construction)

**Card:** t_057ee09d (follow-up to t_76878b4a / PR #1574)
**Files:** `tools/hub_ledger_export.py`, `tests/test_hub_ledger_export.py`,
`tests/test_flat_export_hub_agreement.py`,
`reports/hub_ledger_reconcile/{latest,reconcile_2026-12-08}.json`

## 1. What was broken

`tools/hub_ledger_export.py --check` re-derives a row's published statistics from
the hub's own durable trade log and files every row under exactly one verdict.
For `t` it derived **two** estimators - the entry-date-clustered t and the
trade-level (iid) t - and called the published number drift when it matched
neither.

31 hub rows publish a **third** estimator. Their `evidence.t_source` says
`"overlap-adjusted (n_eff=... hold Xd vs Yd entry gap)"`, and their `evidence.t`
is `evidence.t_overlap`: the t over `n_overlap` non-overlapping vintages that
`strategy_hub.overlap_stats()` mints for a rule that re-enters every day and
holds through its own re-entries. On such a ledger `t_overlap` is *deliberately*
much smaller than the clustered/iid t (n=1859 daily entries held 21 days carry
about 21 copies of the same bet; `HERMES-CRYPTO-MTF20-50` publishes 2.71 against
a clustered 14.487). The reconciler could not derive that number, so it filed
the published t as drift - for 31 rows, permanently, while the numbers were
exactly right.

Measured before this change (snapshot pinned in the report):
`MATCH 205 / DRIFT 33 / SUBSET 0 / NO_LEDGER 0 / NO_CLAIM 58`, and
`t basis of the published t: {"clustered": 80, "None": 97, "both": 119}`.

Verified before writing any code: on **all 31** rows, `evidence.t ==
evidence.t_overlap` exactly, and re-running the hub's own `overlap_stats()` over
the flat export's trades reproduces both `t_overlap` and `n_overlap` (31/31, 0
mismatches). These were not disagreements; they were a missing basis.

## 2. What changed

`tools/hub_ledger_export.py`:

* **`overlap_stats()` is imported from the generator** (`tools/strategy_hub.py`)
  next to `clustered_stats()`, for the same reason: a second implementation would
  report its own arithmetic. `OVERLAP_STATS` / `OVERLAP_STATS_SRC` join the
  existing import guard and are pinned in the report's snapshot block.
* **`derive()` now re-derives the overlap block** into `t_overlap`,
  `n_overlap`, `overlap_factor`, `hold_days` (and `overlap_reason` when the
  ledger is not that shape, so an absence is stated rather than silent).
* **`compare()` holds a row claiming the overlap basis to that basis**: the
  candidate set becomes `{clustered, iid, overlap}` and `t_candidates` carries
  `overlap` for those rows. `t_basis` gains `overlap` (and `+` combinations),
  and `t_claimed_basis` records what the row says about itself.
* **The third candidate is gated on the claim.** `overlap_stats()` is the
  generator's *shape test*: on a daily-re-entering ledger it fires, elsewhere it
  returns `None`, and a matching published number is not evidence that the row
  was ever computed that way. Adding it for everyone would let a t that happens
  to coincide with an accidental overlap estimate pass as reconciled. The other
  265 rows' candidate sets are therefore unchanged.
* **`label_disagrees()` understands the third label**: an `"overlap-adjusted"`
  row whose t came out on the clustered basis is a label error (reported
  separately, as before), and an `"entry-date clustered"` row whose number is
  only reproducible on clustered/iid keeps its old behaviour.

### The honest failure path is kept

A row that *claims* overlap-adjusted does not get a free pass:

* `overlap_t_mismatch` - the ledger produces an overlap estimate and the
  published t differs from it. The gap reports the **overlap** numbers side by
  side (`rederived` = the ledger's `t_overlap`, `claimed_basis = "overlap"`),
  not a clustered number the row never claimed.
* `overlap_t_unreproducible` - the row claims the basis over a ledger that has
  no non-overlapping sample at all (`overlap_stats()` returns `None`). The claim
  was never measurable, which is a finding, not a match.

Both stay **DRIFT** with their own `drift_kind`. Tests:
`test_overlap_claim_whose_own_t_overlap_disagrees_is_still_drift`,
`test_overlap_claim_over_a_ledger_that_cannot_produce_it_is_drift`.

## 3. New census

```
VERDICT CENSUS (296 hub rows, 238 ledger row_ids, 106,909 ledger trades)
  MATCH      234   79.1%     (was 205)
  DRIFT        4    1.4%     (was 33)
  NO_LEDGER    0    0.0%
  SUBSET       0    0.0%
  NO_CLAIM    58   19.6%

t basis of the published t: {"clustered": 80, "None": 66, "both": 119, "overlap": 31}
rows that claim an overlap-adjusted t: 31 (reproduced on that basis: 31,
  still DRIFT: 2, ledger cannot produce it: 0)
rows whose t_candidates carry the overlap basis: 31
rows whose t_source label disagrees with the basis that reproduced it: 0
```

Pinned snapshot: `strategies_hub.json` sha256[:16] `f55efc4b430685f1`,
`trade_log.csv` sha256[:16] `b80f34a5fc7a3f2a` (106,909 rows),
`generated_at 2026-12-08T03:19:49Z`.

**31 overlap-claiming rows: 29 move to MATCH, 2 stay DRIFT on a different
statistic.** That is the one place the card's expectation needs stating
precisely: the parent card predicted "~31 rows move to MATCH", but two of the 31
(`HERMES-N01`, `HERMES-N04`) also publish a win rate that disagrees with their
own ledger, and that gap only became visible once their t stopped being filed as
drift. So the delta is +29 MATCH / -29 DRIFT, and the remaining red is exactly
the population the parent card named: the three win-rate claims plus the n=1
`t=0.0` row.

All 31, re-derived from the flat export (`published t` == ledger `t_overlap` in
every row; the two bases the reconciler already had are shown for contrast):

| row | n | published t | ledger t_overlap | n_overlap | clustered t | iid t |
|---|---|---|---|---|---|---|
| `EQ-03` | 211 | 0.59 | 0.59 | 40 | 2.98 | 3.138 |
| `ETF-SWEEP-1` | 765 | 2.26 | 2.26 | 99 | 5.605 | 6.892 |
| `ETF-SWEEP-2` | 753 | 2.75 | 2.75 | 98 | 5.433 | 6.486 |
| `ETF_MOM_126_3_42_21` | 249 | 2.16 | 2.16 | 33 | 3.048 | 3.968 |
| `FU-04` | 464 | 0.32 | 0.32 | 57 | 1.131 | 1.131 |
| `FU_MULTI_TREND` | 40 | 2.56 | 2.56 | 14 | 4.287 | 4.287 |
| `FX-07` | 166 | 1.33 | 1.33 | 58 | 0.128 | 0.298 |
| `HEN-ETF_MOM_126_21_42` | 372 | 1.9 | 1.9 | 52 | 3.672 | 4.935 |
| `HEN-TAC-CRY-MOM12` | 361 | 3.04 | 3.04 | 143 | 3.601 | 3.69 |
| `HEN-TAC-EQ-MOM12` | 1191 | 5.22 | 5.22 | 444 | 6.607 | 6.653 |
| `HEN-TAC-ETF-MOM12` | 948 | 1.86 | 1.86 | 318 | 3.312 | 3.849 |
| `HEN-Z_FADE_200_09_VIX25` | 144 | 0.44 | 0.44 | 37 | 2.811 | 2.848 |
| `HERMES-07` | 160 | 0.03 | 0.03 | 30 | 0.292 | 1.508 |
| `HERMES-CRYPTO-MTF20-100` | 1697 | 3.28 | 3.28 | 120 | 14.137 | 14.137 |
| `HERMES-CRYPTO-MTF20-50` | 1859 | 2.71 | 2.71 | 127 | 14.487 | 14.487 |
| `HERMES-CRYPTO-VOLTREND20` | 4412 | 1.36 | 1.36 | 211 | 10.346 | 10.346 |
| `HERMES-EQUITY-BRKOUT-NVDA10` | 990 | 3.11 | 3.11 | 259 | 6.593 | 6.593 |
| `HERMES-EQUITY-BRKOUT-TSLA20` | 605 | 3.0 | 3.0 | 169 | 7.044 | 7.044 |
| `HERMES-EQUITY-RSI-LLY14-30` | 410 | 2.56 | 2.56 | 90 | 7.657 | 7.657 |
| `HERMES-EQUITY-RSI-PM14-25` | 269 | 2.53 | 2.53 | 66 | 6.312 | 6.312 |
| `HERMES-N01` | 841 | 3.71 | 3.71 | 314 | 5.258 | 5.496 |
| `HERMES-N02` | 386 | 2.57 | 2.57 | 154 | 4.959 | 4.919 |
| `HERMES-N03` | 637 | 1.29 | 1.29 | 110 | 3.337 | 3.424 |
| `HERMES-N04` | 625 | 2.32 | 2.32 | 218 | 2.597 | 2.927 |
| `HRV-COM-1` | 289 | 0.9 | 0.9 | 77 | 1.84 | 1.652 |
| `HRV-EQU-1` | 233 | 3.81 | 3.81 | 69 | 6.048 | 6.02 |
| `HRV-ETF-1` | 417 | 3.35 | 3.35 | 37 | 7.722 | 10.093 |
| `HRV-FUT-1` | 218 | 0.92 | 0.92 | 74 | 1.675 | 1.824 |
| `PC-11_rsi50` | 3427 | 1.31 | 1.31 | 249 | 0.657 | 0.445 |
| `R13_meme_rev` | 53 | 3.53 | 3.53 | 17 | 5.941 | 5.97 |
| `R3-MIMO` | 329 | 3.37 | 3.37 | 94 | 4.152 | 4.879 |

## 4. The remaining four DRIFT rows, named row by row

| row | n | gap | published | ledger | verdict on it |
|---|---|---|---|---|---|
| `HERMES-N01` | 841 | win_rate | 61.2 | 60.642 | publishes the submission's claim (`winrate_claim_pct`); the hub's own ledger rate is `winrate_pct` 60.64 |
| `HERMES-N04` | 625 | win_rate | 33.4 | 33.44 | same class, display-magnitude difference at the tolerance edge |
| `HERMES-N07` | 407 | win_rate | 56.8 | 56.02 | same class (`winrate_claim_pct` vs `winrate_pct`); its t reproduces |
| `TLT_OVERSOLD_BOUNCE` | 1 | t | 0.0 | None | a one-trade ledger has no t; a legacy `t_stat = 0.0` is being read as a published statistic |

The three win-rate rows and the n=1 row are the sibling cards' scope
(t_08de36e6 and the `t=0.0` card); this card records them, it does not change
them. `tests/test_flat_export_hub_agreement.py::KNOWN_DRIFT` names these four so
a *new* kind of drift cannot hide behind them.

## 5. Verification

```
python tools/hub_ledger_export.py --check --no-sidecars     # rc 2, the 4 rows above
python -m pytest tests/test_hub_ledger_export.py -q         # 44 passed (9 new)
python -m pytest tests/test_flat_export_hub_agreement.py -q # 12 passed (3 new, real 25 MB export)
```

The three artifact-level pins added to `test_flat_export_hub_agreement.py` run
against the real committed export, not a fixture:

* every overlap-claiming row's published t equals its `t_overlap` **and** the
  ledger's own `overlap_stats()` reproduces that number and `n_overlap`;
* no DRIFT row is filed for publishing the overlap t it claimed;
* the reconciler's remaining red is a subset of the four rows named above,
  with `NO_LEDGER == 0` and `SUBSET == 0`.

## 6. Not done

* The three win-rate claims and the `t=0.0` row are still published as they were
  (sibling cards).
* The report was regenerated (`reconcile_2026-12-08.json` + `latest.json`); the
  per-row CSV sidecars were **not** rewritten (`--no-sidecars`), unchanged by
  this work.
