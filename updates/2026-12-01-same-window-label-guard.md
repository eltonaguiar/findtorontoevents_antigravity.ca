# Same-window labels: measured scope, and a guard that is not a prose note

**Date:** 2026-12-01
**Branch:** `fix/same-window-label-guard`
**Scope:** tests only (`tests/test_same_window_labels.py`). No artifact was modified.

## What was broken

`reports/fx_carry_20261122.json` carries a field named `spy_same_window`. The
name asserts that SPY is benchmarked over the same window as the strategy. It
is not:

| window | value | span |
|---|---|---|
| `monthly[].d1` (observed series) | 2019-01-31 .. 2026-11-20 | **7.80 y** |
| `data.spot_range` (declared input) | 2018-12-31 .. 2026-11-20 | 7.89 y |
| `spy_same_window.window` (compared) | 2021-11-22 .. 2026-11-19 | **4.99 y** |

A **2.81-year** difference. The 4.99 y span is the signature of a fixed ~5-year
lookback fetch, not the strategy's own dates.

The consequence is arithmetic, not cosmetic. `item19_excess_cagr.mean` is
`-0.030415`, and that is exactly `gross.cagr - spy_same_window.cagr`
= `0.033817 - 0.064231`. Two CAGRs measured over windows differing by 2.81
years, subtracted from one another.

The H-230 **KILL verdict is unaffected.** It rests on `gross.sharpe_vs_rf =
-0.126243`, a field computed entirely on the strategy's own window. The defect
is in the *comparison* field, not the *verdict* field. It was already recorded
as `measurement_defects.spy_same_window_is_not_the_same_window` in the registry
entry and in `reports/h230_fx_carry_verdict_2026-12-01.md`.

## Why the code site cannot be fixed

The generator was never committed:

```
$ git log --all --format='%h %s' -S "fx_carry_quintile" -- '*.py'
(no file hits, every ref)
$ git grep -ln "item19_excess_cagr" 1c15c5d7d079
1c15c5d7d079:reports/fx_carry_20261122.json
```

The only paths containing the field, at the generating commit and on `main`, are
the artifact itself and the three documents describing it. There is no `.py`
file to edit and therefore no generator a regression test could run.

## What this change does instead: pin the output contract

`tests/test_same_window_labels.py` — four tests, all read-only:

1. **`test_same_window_label_inventory_is_pinned`** — records the measured
   universe of `*_same_window` keys: **375 artifacts scanned, 76 keys across 5
   artifacts.** A 77th must be a deliberate act.
2. **`test_same_window_blocks_that_declare_a_window_match_the_observed_series`**
   — the general rule: if a `*_same_window` block declares a `window`, it must
   equal the artifact's own observed series.
3. **`test_pinned_fx_carry_mismatch_is_real_and_not_stale`** — pins the measured
   7.80 y / 4.99 y / 2.81 y and the `gross.cagr - spy.cagr == item19_excess_cagr.mean`
   identity. If the artifact is ever regenerated correctly this test fails and
   says to delete the pin, so the exception cannot outlive its reason.
4. **`test_capacity_model_derives_spy_from_the_artifacts_own_dates`** — pins
   `tools/capacity_model.py` as the *correct* reference. Line 498 builds its SPY
   fetch as `yf.download("SPY", start=first, end=last, ...)` from the
   resolved-picks dates, and line 523 assigns it to `spy_same_window` — so in
   that file the label is accurate. The test rejects any reintroduction of a
   hardcoded `period="5y"`/`"10y"` in that file.

## The finding the guard forced

Writing test 1 caught an error in my own first survey. I had hand-walked
`reports/*.json` sampling only the first three list elements and reported
**6 keys across 4 artifacts**. The real count is **76 keys across 5 artifacts** —
`benchmark_ledger_proof_2026-10-19.json` alone holds **72**
`bench_cum_return_same_windows` entries that the sampling missed. The pinned
inventory now carries the counted numbers, not the sampled ones.

The same walk also quantified the broader problem:

- **75 of the 76 keys carry no window at all** — floats, a defect-descriptor
  string, or a `{n, wr_pct, pf, avg_net_pct}` dict. Their "same_window" claim is
  unverifiable by construction: nobody can confirm *or* refute it.
- **Exactly 1 key declares a window**, and it is the one that is wrong.

That is the reusable lesson: the label is what makes a comparison look checked.
Only a declared window makes it checkable.

## Verification

```
$ .venv/bin/python -m pytest tests/test_same_window_labels.py -q
4 passed in 0.20s
```

Non-vacuity, measured rather than assumed. The general rule is proven to fire:

```
$ # synthetic artifact with window 2021-11-22..2026-11-19 vs observed 2019-01-31..2026-11-20
NEGATIVE TEST OK: rule fired -> Undeclared `*_same_window` mismatch:
$ # same artifact with a matching window
POSITIVE CONTROL OK: matching window passes
```

Coverage of the general rule today:

```
artifacts with no derivable window: 372
checkable same_window blocks: 1
   ('fx_carry_20261122.json', '/spy_same_window',
    ('2021-11-22','2026-11-19'), ('2019-01-31','2026-11-20'))
```

**n=1.** Stated plainly: the rule has one live subject and that subject is the
pinned violation. The value of the test is forward-looking — it makes the next
artifact that claims a shared window either checkable or explicitly unverifiable.

## What this does NOT do

- It does not correct `reports/fx_carry_20261122.json`. The artifact is a
  point-in-time measurement committed byte-identically; patching a window inside
  it would silently change a number that a report already cites. The correct fix
  is a regeneration by whoever holds the generator, after which test 3 fails and
  instructs the pin's removal.
- It does not make the other 75 labels checkable. Renaming them, or adding a
  `window` to each, is separate work and changes documents other reports cite.
- It does not re-open H-230. `TESTED_KILL` stands: `sharpe_vs_rf` is
  self-contained and negative regardless of the SPY window.
