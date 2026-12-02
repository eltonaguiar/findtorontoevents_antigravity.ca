# The same-window guard now reports the 75 labels it cannot check

**Date:** 2026-12-02
**Surface:** `tests/test_same_window_labels.py` (test file only - no generator, no
artifact, and no production code changed)
**Follows:** PR #1288 (`tools/h236_h201_pit_universe.py` window recording +
`dict`-shaped `_declared_window`)

## What was broken

`test_same_window_blocks_that_declare_a_window_match_the_observed_series` is the
test that polices the rule "a `*_same_window` label must name a window checkable
against the artifact's own observed series". It contains two guards:

```python
if declared is None:
    continue          # the label records no window
if observed is None:
    continue          # the artifact records no series
```

Both are correct - you cannot compare a window against a window that was never
written down. The problem is that a `continue` produces **no output**. A corpus
in which the rule reaches 1 label and a corpus in which it reaches all 76 print
the same result: `1 passed`.

Measured on the merged guard (`4e2435ab64c9`), the real split is:

| Bucket | Labels | Reached by |
|---|---|---|
| both sides present, compared directly | **1** | test 2 |
| artifact records `window`, label is a bare float | **1** | test 6, by reconciliation |
| no window recorded, no series to reconcile against | **74** | nothing |

So the rule was silently reaching 1 of 76 labels, and the 74 genuinely
unverifiable ones were indistinguishable from the 1 verified one in CI output.
An inventory pin (`SAME_WINDOW_INVENTORY`) already existed and would have caught a
label being *added* or *removed* - but not a label being *unverifiable*. Those are
different questions, and only the first was being asked.

## What was checked before calling the 74 unverifiable

`bench_cum_return_same_windows` (72 of them, all in
`reports/benchmark_ledger_proof_2026-10-19.json`) is the bulk of the bucket. In
`alpha_engine/benchmark_closed_ledger.py` the benchmark leg is compounded from
`_asof_close(bdates, bcloses, d0, d1)` where `d0`/`d1` are **that trade's own**
entry and exit dates. The label is therefore honest - it is a genuine same-window
comparison.

It is also uncheckable, and stays that way: the artifact keeps no
artifact-level date span, so any window written into it would be the generator
attesting to its own arithmetic. Recording one would be **self-attestation
dressed as verification** - the exact failure mode this whole guard exists to
prevent. The decision recorded here is to leave those 72 labels as they are and
say so out loud, rather than to make them *look* checked.

A declared window is only meaningful when the same artifact - or a linked
artifact, as with h236 and the PIT universe - holds an **independent** observed
series.

## What changed

`tests/test_same_window_labels.py`, one new test and its supporting pin:

1. **Four named cases**, replacing the implicit two:
   - `checkable` - both sides present.
   - `artifact_window_but_label_silent` - the artifact knows its window; the
     label does not record one. A generator edit can close this, because the
     evidence already exists in the artifact. **Highest-value bucket.**
   - `label_window_but_no_artifact_series` - the label names a window but the
     artifact holds nothing to compare it against. No code edit alone closes it.
   - `no_artifact_window` - neither side present.
   The fourth exists so a case cannot fall through the classifier unnoticed;
   it currently counts 0 and is pinned as such.
2. **`_label_checkability(doc, block)`** returns the case name rather than a
   boolean, so the report can distinguish a gap a generator can close from one
   no artifact can close.
3. **`LABEL_CHECKABILITY`** pins the measured split per artifact:
   `benchmark_ledger_proof` 72 x `no_artifact_window`,
   `fx_carry` 1 x `checkable`,
   `h236_h201_pit_universe` 1 x `artifact_window_but_label_silent`,
   `hypothesis_registry` 1, `strategy_bt_memecoin` 1.
4. **`test_every_same_window_label_is_classified_and_the_unseen_ones_are_named`**
   asserts the observed split equals the pin, then four separate numbers:
   - the four cases **partition** the 76 pinned labels (a fifth case fails here);
   - `checkable == 1`, so test 2's reach cannot shrink or grow unnoticed;
   - `outside test 2 == 75`;
   - `artifact_window_but_label_silent == 1`, and its failure message says how to
     close it.

The failure messages name the direction of travel, because the two directions
mean opposite things: a label moving **out** of an uncheckable bucket is a
generator recording its window (progress - update the pin), while a label moving
**in** is someone asserting a same-window comparison with no geometry recorded (a
regression - write the window into the artifact, do not pin it).

## A correction found while writing the negative controls

The first version of the h236 control added `window` to `books["MEGA_10"]` and
expected the label to become checkable. It did not. The label is
`verdict.mega10_same_window_mean_bps`, a bare float - so
`_declared_window(float)` is `None` regardless of what the book dict holds. That
is worth recording because **test 6's forward-compatible loop anticipates a
book-level window, and that shape would not close this gap.** The generator edit
that actually would is emitting the label as a dict carrying its window. Both the
pin's failure message and the test docstring now say so.

h236 is **not** an unknown: its claim is true and is verified by reconciliation
against `reports/pit_equity_universe_20261122.json` in test 6 (equal `window`,
both books `n == 1254`, 44 vs 10 symbols). It appears in the silent bucket only
because test 2 needs the window on the label, not on the book.

## Verification

Full suite, in a real worktree (`/tmp/wt-uncheck`, not a bare temp dir - the
fixtures resolve `REPORTS` relative to the file):

```
$ .venv/bin/python -m pytest tests/test_same_window_labels.py -q
........                                                                 [100%]
8 passed in 0.32s
```

Measured split behind the pin:

```
REASON COUNTS: {'no_art+no_blk': 74, 'checkable': 1, 'no_blk_window': 1}  total 76
PER ARTIFACT: {'benchmark_ledger_proof_2026-10-19.json': 72,
               'fx_carry_20261122.json': 1,
               'h236_h201_pit_universe_2026-11-23.json': 1,
               'hypothesis_registry.json': 1,
               'strategy_bt_memecoin_2026-06-11.json': 1}
```

Five controls, each with the corpus broken in exactly one way:

| Control | Injected | Result |
|---|---|---|
| positive | none | passes |
| new uncheckable label | 77th key `spy_same_window: 12.3` | fires, names the artifact |
| label gains a window | `verdict.mega10_same_window_mean_bps` -> dict + `window` | fires (progress reported, not swallowed) |
| second checkable label | memecoin artifact + label both carry a window | fires on `checkable == 1` |
| fifth case introduced | classifier returns `"some_new_case"` | fires on the partition assertion |

ASCII-only, verified:

```
$ grep -c $'\u2212' tests/test_same_window_labels.py
0
$ LC_ALL=C grep -n '[^ -~]' tests/test_same_window_labels.py
(no output)
```

## What this does NOT do

- **It does not verify any of the 74.** It reports them. Nothing is claimed
  about whether those labels are true - only that no artifact can confirm them.
- **It does not touch `alpha_engine/benchmark_closed_ledger.py`.** The 72
  `bench_cum_return_same_windows` labels keep no artifact-level window, by the
  self-attestation argument above.
- **It does not touch `fx_carry`.** That artifact's window mismatch is a
  regression needing a regeneration, recorded in `PINNED_VIOLATIONS` and
  `reports/h230_fx_carry_verdict_2026-12-01.md`. H-230's `TESTED_KILL` stands;
  `sharpe_vs_rf = -0.126243` is self-contained and unaffected.
- **It does not change h236.** `mega10_same_window_mean_bps = 9.54` is sound.
  The change here is that the test file now says *why* it cannot be checked by
  comparison, instead of just skipping it.
