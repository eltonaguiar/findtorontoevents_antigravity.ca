# Pre-registration — T251b: earnings acceleration, exactly non-overlapping cohorts

Sealed before running (`tools/research/equity_persistence_accel.py --t251b`). This is the re-test
that `research/T250_T251_RESULTS_2026-11-30.md` named in advance as the only legitimate follow-up to
T251: the T251 out-of-sample half was +187.5 bp excess with t = +3.05, but its 44 monthly cohorts of
60-trading-day holds overlap, so ~15 independent observations were being counted as 44.

## Why this is not a re-run after seeing the answer

- The defect (overlap inflating t) was recorded *in the T251 report* before this prereg was written.
- The signal, cost, split, direction and gate are **unchanged** from T251. Nothing is re-tuned.
- The only change is the observation set: cohorts are now selected so their holding windows do not
  overlap in calendar time.

## Definition

- Signal: `accel = g(t) - g(t-4)`, `g = NI_q(t)/NI_q(t-4) - 1`, point-in-time by `filed_date`
  (identical to T251).
- Entry: close of the first trading day on/after `filed_date`; exit: 60 trading days later.
- Book: within a filing-month cohort (>= 10 names) long top third / short bottom third, equal weight;
  also reported: long-only, equal-weight universe, long minus universe.
- **Non-overlap rule:** walk cohorts in date order and keep a cohort only if every one of its entry
  dates is strictly after the latest exit date of the previously kept cohort. The first cohort is
  always kept. The stride is therefore variable but the holding windows are disjoint by construction.
- Cost: 12 bp per leg (24 bp pair), as in T251.
- Split: chronological 60/40 on the *kept* cohorts, boundary cohort purged.

## Gate

PASS iff, for the long/short book and for long-minus-universe:

- `|t| >= 2.8` in **both** halves, and
- `n >= 20` observations in each half (T251 used 24; quarterly-spaced cohorts are ~4x rarer, so 20
  is the floor that still leaves the split with a usable out-of-sample half — stated here, before the
  run, rather than after), and
- the sign agrees across halves, and
- the long-minus-universe leg is positive out of sample (a long-only book that merely tracks the
  equal-weight universe is beta, not skill).

Anything else is recorded as REFUTED. Trial count rises 571 -> 572; the Bonferroni/DSR bar is
essentially unchanged (~3.92).

## What a pass/fail would mean

- A **pass** would make earnings acceleration the first surviving equity line and justify a forward
  paper pilot with a sealed ledger — not live capital (survivorship-biased panel, 572 trials).
- A **fail** closes the "beat their earnings" direction for this data cache, since the acceleration
  proxy would then have failed both with and without the overlap correction.
