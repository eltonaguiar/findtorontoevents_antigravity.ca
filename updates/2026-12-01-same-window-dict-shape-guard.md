# Same-window guard could not read 7 of 8 artifacts it was supposed to police

**Date:** 2026-12-01
**Follows:** PR #1287 (`92413fc73310`), which introduced `tests/test_same_window_labels.py`
**Files changed:** `tests/test_same_window_labels.py`, `tools/h236_h201_pit_universe.py`

## What was broken

PR #1287 shipped a guard whose whole purpose is: *any `*_same_window` label must
name a window you can check against the artifact's own observed series.* It
passed. It also could not see almost anything it was meant to police.

`_observed_window()` understood exactly two shapes:

```
1. monthly[].d1
2. data.spot_range
```

Seven artifacts in `reports/` declare their measurement window as a third shape,
a `window: {start, end}` object:

```
h236_h201_pit_universe_2026-11-23.json        2021-11-22 .. 2026-11-19
per_class_edge_2026-11-22.json                2012-01-02 .. 2026-11-22
per_class_edge_seriesrun_2026-11-22.json      2012-01-02 .. 2026-11-22
pit_equity_universe_20261122.json             2021-11-22 .. 2026-11-19
strategy_bt_crypto_2026-06-11.json            2025-12-12 .. 2026-06-10  (timestamps)
strategy_bt_crypto_handoff_v2_2026-06-11.json 2025-12-12 .. 2026-06-10  (timestamps)
turn_of_month_2026-11-22.json                 1993-01-29 .. 2026-11-20
```

`_observed_window()` returned `None` for every one of them, so the loop in test 2
skipped them (`if observed is None: continue`). Two consequences:

- Coverage was **1 artifact of 375 scanned**, not 8. The rule was one artifact
  wide and nobody knew it.
- `_declared_window()` was equally shape-blind: it accepted a list pair and an
  `"A..B"` string, but not the `{start, end}` object. A block using that shape
  was silently skipped by `if declared is None: continue` even when the artifact
  window *was* derivable.

This is the same class of defect as the one the guard exists to catch. A claim
goes unverified not because it is wrong but because the checker does not
implement the shape the claim was written in -- and nothing reports the skip.

Two of the seven (`strategy_bt_crypto*`) record full timestamps
(`2025-12-12 06:00:00+00:00`), which also breaks `dt.date.fromisoformat`. Date
normalisation was a prerequisite, not a nicety.

## The specific artifact this surfaced on

H-236's `mega10_same_window_mean_bps = 9.54` was flagged while investigating
whether it repeated the fx_carry defect. It does **not**. Measured on
`reports/h236_h201_pit_universe_2026-11-23.json`:

| | |
|---|---|
| `window` | `2021-11-22 .. 2026-11-19` (identical to the PIT artifact it copies from) |
| `books.PIT_44.n` | 1254 |
| `books.MEGA_10.n` | 1254 |
| `symbols_loaded` | 44 vs 10 |

Equal session counts across a 44-name and a 10-name book is the internal
evidence that both were masked to the same sessions. `tools/h236_h201_pit_universe.py`
applies one mask, `m=(net.index>=s0)&(net.index<=e0)`, to each book. The window
originates at `tools/pit_equity_universe.py:119-122` as
`max(first)` / `min(last)` over the 44-name universe -- an intersection, which is
the honest choice.

So the label is sound. **The gap was in the guard, not the artifact.** That is
worth stating plainly because the obvious "fix" here is to go edit an artifact
that is already correct.

## What changed

**`tests/test_same_window_labels.py`**

1. New `_as_date()` normalises `2025-12-12 06:00:00+00:00`, `2021-11-22T00:00:00Z`
   and `2021-11-22` all to `2021-11-22`, returning `None` for anything that is
   not a date.
2. `_observed_window()` gained `window: {start, end}` as preference **#3**,
   after `monthly[].d1` and `data.spot_range`. Preference order is preserved
   deliberately so `fx_carry` keeps deriving from its actual observations.
3. `_declared_window()` gained the `{start, end}` dict branch. All three shapes
   now route through `_as_date()`.
4. New test 5 `test_window_derivation_covers_every_artifact_that_declares_a_window`
   pins the covered set (`WINDOW_DECLARING_ARTIFACTS`, 8 names) by **set
   membership, not dates** -- dates rotate on regeneration, but an artifact
   falling out of the set means the parser regressed. This is the guard on the
   guard.
5. New test 6 `test_h236_same_window_claim_reconciles_against_its_source_artifact`
   verifies h236's label offline: its `window` must still equal
   `pit_equity_universe_20261122.json`'s `window` (a stale copy is the real
   failure mode), and both books must report `n == 1254`.
6. New test 7 `test_h236_generator_masks_both_books_with_one_shared_window` pins
   the two source lines that *make* the claim true, and requires the generator to
   record each book's span.

**`tools/h236_h201_pit_universe.py`** -- 5 added lines:

```python
idx_m=net.index[m]
st["window"]=[str(pd.Timestamp(idx_m[0]))[:10], str(pd.Timestamp(idx_m[-1]))[:10]]
```

Because the verdict's `same_window` claim was otherwise a bare float with no
recorded span. fx_carry is the precedent: an unrecorded window is a claim nobody
can confirm or refute from the artifact alone. New test 6 asserts
`declared is None or declared == observed`, so this is forward-compatible with
the artifact as committed and self-enforcing on the next regeneration.

## Verification

```
$ $PY -m pytest tests/test_same_window_labels.py -q
7 passed in 0.24s
```

Coverage, measured by the same walk the tests run:

```
artifacts scanned:                            375
artifacts with derivable window:  1  ->  8
checkable *_same_window blocks:                1   (unchanged, see below)
*_same_window keys total:                     76
```

**On the unchanged `1`.** Only one `*_same_window` block in the corpus declares a
`window` at all (`fx_carry.spy_same_window`); the other 75 are bare floats, a
defect-descriptor string, or a dict with no window recorded. Fixing the artifact
parser does not manufacture windows that were never written down. What changed is
that the rule now *can* see 8 artifacts and the guard fails if that shrinks.
h236's label is now independently verified by **test 6** using reconciliation
against its source artifact, which is a different and stronger route than
test 2 -- two labels are now checked, not one.

Negative controls, each run against the real helpers with one thing broken:

| Control | Result |
|---|---|
| Revert `_observed_window` to the pre-fix two-shape version | test 5 fires: `missing (was covered, now None): ['h236_..., 'per_class_edge_...']` |
| Corrupt h236 `window` to `2020-11-22..2025-11-19` | test 6 fires: `h236 copied window ... but the PIT artifact now says ...` |
| Set `books.MEGA_10.n = 1233` (books masked differently) | test 6 fires: `Session counts differ or moved: PIT_44 n=1254, MEGA_10 n=1233` |
| Unmodified artifacts | positive control passes |

`fx_carry` still derives `('2019-01-31', '2026-11-20')` from `monthly[]`, proving
preference #3 did not hijack the artifacts that already resolved.

## What this does NOT do

- **Does not fix the 75 unchecked labels.** They have no recorded window, so no
  test can check them. Only the generators can close that, one artifact at a
  time, by recording the span they measured -- as done here for h236.
- **Does not regenerate `reports/h236_h201_pit_universe_2026-11-23.json`.** The
  committed artifact has no per-book `window`; the generator now writes one on
  the next run. Test 6's `declared is None or declared == observed` accepts both.
- **Does not change H-236's verdict** (`REFUTED`, `pit_44_passes: false`) or
  H-230's (`TESTED_KILL`, `sharpe_vs_rf = -0.126243`, self-contained). No picks,
  no capital, nothing promoted.
- **Does not fix the `fx_carry` violation** pinned in `PINNED_VIOLATIONS`. Its
  generator was never committed (`git log --all -S "fx_carry_quintile" -- '*.py'`
  returns 0 hits), so the remaining remedy is a regeneration, not a code edit.
