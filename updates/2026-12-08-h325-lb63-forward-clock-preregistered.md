# H-325 filed: the 63-bar lookback gets its own forward clock

**Date:** 2026-12-08 · **Branch:** `fix/consult-multi-key-repair` · **PAPER ONLY**

The 21-bar equity-momentum horizon was retired as a *promotion candidate* earlier
today on matched-universe evidence (`updates/2026-12-08-lb21-horizon-retirement-verdict.md`).
That decision left one question unfiled: if the 63-bar lookback replaces it, what
forward test decides whether the replacement actually works? This files that test.

## What was registered

| field | value |
|---|---|
| id | **H-325** |
| family | `equity_pit_membership_xs_momentum_lb63_top10_h63_resid_gate` |
| evaluation key | `lb63_top10_h63_resid_gate_forward` |
| status | `PREREGISTERED_FORWARD` (0 forward trades) |
| evidence | n 2790 · mean 5.60% · clustered t **7.59** · 279 entry-month clusters |
| grid | 43 of 64 cells cleared 2.69 · 0.23 expected false positives |
| artefact | `reports/forward/lb_rule_sweep_lb63_u808.json` |

The rule, frozen in the entry: at each month-end, **if SPY closes above its own
200-bar average**, rank the constituents in force that month with 65 bars of
history by *63-bar return minus beta × the market's 63-bar return* (beta an OLS
slope on the same 63-bar window), go long the top 10 at the next bar's open, exit
at the close 63 bars later. Equal weight, 10 bps round trip, no stop or target.

## Why a new clock instead of editing H-324

H-324 already tests residual + gate, but at the **21-bar** window. Rewriting a
pre-registered parent's criterion after the fact is the exact dishonesty M-107
exists to prevent, so H-324 is untouched. H-325 is filed as a *differential*:
it shares every entry month-end and every gate day with H-324, so it cannot add
independent evidence — it can only answer whether the longer window pays forward
where the shorter one did not. The entry says so in `m107_status`, and its
acceptance criteria require it to **beat H-324 on the same forward month-ends**,
not merely to beat zero.

## Evidence at registration, on one universe

Both rows below are the *same* k=10 / hold=63 / gate cell on the **same 808-name
universe**, so the only difference is the ranking window:

| lookback | clustered t | mean net % | n | clusters |
|---|---|---|---|---|
| 21 bars (H-324's rule) | 5.68 | 4.04 | 2790 | 279 |
| **63 bars (H-325)** | **7.59** | **5.60** | 2790 | 279 |
| 126 bars (not filed) | 6.22 | 5.11 | 2790 | 279 |

The ungated breadth cell tells the same story: t 5.45 (21 bars) → 7.08 (63 bars).
H-324's *registered* numbers (t 6.03, mean 4.27%) came from the earlier 775-name
universe; the entry records both, labelled, so the paired comparison is not read
off a mismatched universe.

## Kill criteria

Kill if, on entries opening after 2026-12-08: mean net ≤ 0 at ≥240 trades; or
clustered t < 2.69; or raw t < 2.69; or PF < 0.8; or fewer than 24 forward entry
months in 36 months (data gap → UNTESTED, never a pass); **or (f) it fails to beat
H-324's mean net on identical forward month-ends at ≥24 paired clusters.**

## Clock

```
python3 tools/lb21_rule_sweep.py --forward-since 2026-12-08 --lookback 63
```

writes `reports/forward/lb_rule_sweep_lb63_forward.json` and leaves the search
artefact alone. There are 0 forward trades today; a 63-bar hold means the first
one cannot resolve before roughly 2027-03, so this entry is expected to read
`UNTESTED` for a quarter.

## Two defects caught while filing (and fixed)

1. **The M-107 paragraph came out as H-324's text.** The variant-aware `_m107()`
   helper was written but the `m107_status` ternary that should have called it was
   never replaced, so H-325 was written claiming to be a subset of H-323 on 21-bar
   ranks. Caught by reading the written entry rather than trusting the filer's
   "wrote 1 entry" line; the ternary is gone and `_m107()` is keyed on the variant.
2. **The sibling numbers crossed universes.** H-325's cell came from the 808-name
   grid while the sibling row was read from the 775-name one (t 6.03 vs the matched
   5.68). Fixed with a per-variant `sibling_sweep` plus a recorded
   `sibling_registered_evidence` block, so both numbers appear, labelled.

The H-325 block was rewritten in place (brace-matched, not a whole-file
re-serialise, because other agents edit this registry).

## Verification

* `python3 tools/preregister_pit_breadth.py --check` → "already registered as H-323
  … as H-324 … already registered as H-325" (idempotent, one entry each).
* `tests/test_lb21_rule_sweep.py` gains two tests: the lb63 cell resolves to
  t 7.59 and its sibling to the **matched** 5.68, and H-325 exists exactly once.
* `reports/hypothesis_registry.json` parses with 237 hypotheses; the diff is the
  single appended block.

PAPER ONLY. No live orders, no capital, no registry verdict.
