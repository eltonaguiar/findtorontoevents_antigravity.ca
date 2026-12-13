# H-323 — 30-day forward pre-registration for 3-day equity mean reversion

**Date:** 2026-12-13
**Task:** kanban `t_eb6bebad`
**Branch:** `eq-mr3d-prereg-20261213`
**Theory source:** `C:\Users\zerou\diag\equity_theory_2026-12-13.json`

## What this adds

| file | purpose |
|---|---|
| `docs/preregistration/EQUITY_MR3D_FORWARD_2026-12-14.md` | the frozen pre-registration: universe, signal, 3-day hold, cost treatment, kill rule, power limits |
| `tools/equity_mr3d_forward.py` | screen / verdict / diagnostics harness; no `PROMOTE` path exists by construction |
| `tests/test_equity_mr3d_forward.py` | 30 stdlib tests pinning the arithmetic, the kill boundary, the look-ahead barrier and the fetch shape |
| `reports/hypothesis_registry.json` | appends `H-323` (234 → 235 ids, 0 removed) |

No strategy code and no pick pipeline was modified. Nothing in `alpha_engine/` was touched.

## Why the card's framing was tightened before execution

The card asked for a pre-registered 30-day test with a kill at net PF < 1.05. Two things had to be
settled *before* writing the rule, because settling them afterwards is what a pre-registration
exists to prevent:

1. **Which cost constant binds.** EQUITY round-trip cost is UNMEASURED in this repo and three
   constants disagree — 10 bp, 50 bp, 52 bp round trip. The kill is therefore evaluated at the
   **most optimistic** one (10 bp). If the strategy cannot clear PF 1.05 while being charged the
   cheapest plausible cost, no cost assumption rescues it and the kill is unarguable. This also
   honours the house rule that an unmeasured cost may gate a rejection but may never support a
   promotion.
2. **What the clock can actually resolve.** 30 calendar days is 21 trading days, which is **7
   non-overlapping 3-day windows** — at most ~350 trades, and only ~7 independent ones. 80% power
   for a 25–40 bp per-trade edge needs ~800–2,000 trades. The clock is therefore registered as a
   **refutation instrument**: it may kill, it may not confirm, and `SURVIVE` is explicitly
   documented as not-a-promotion.

## The arithmetic that decided the expected outcome

At the crosscheck's payoff ratio (b ≈ 0.63) [SRC: tools/equity_mr3d_forward.py:diagnostics]:

| round-trip cost | win rate needed for net PF 1.05 |
|---|---:|
| 0 bp (gross) | 62.50% |
| 10 bp (most optimistic) | 64.03% |
| 50 bp | 70.11% |
| 52 bp (card's own) | 70.42% |

The nearest measured comparand in this repo is H-250 at **53.85%**. The kill rule demands about ten
percentage points more win rate than the family has ever shown, so the pre-registered expectation
is that H-323 is killed. That is recorded in the doc (§0, §4, Appendix A.8) *before* the clock
starts.

## Defects found and fixed during verification

Three, all caught by actually running the thing rather than reading it:

1. **Float boundary could kill an exactly-threshold book.** A ledger with a true PF of exactly 1.05
   came out at 1.0499999999999998 after per-trade float accumulation and was killed. Fixed with an
   `isclose(rel_tol=1e-9)` guard so that tie goes to survival. Pinned by
   `test_kill_boundary_is_exactly_105`.
2. **A green test that could not fail.** The first look-ahead test passed against a deliberately
   barrier-removed tool, because the synthetic future bar was priced at $1.00 and the $5.00 price
   floor dropped it before the barrier mattered. Rewritten so the future bar is priced at $8.00
   with huge volume — only the as-of slice can exclude it. **Verified by mutation:** with the slice
   removed the suite now fails exactly one test, `test_screen_reads_no_bar_after_as_of`.
3. **Runbook called a CLI flag that did not exist.** §8 of the doc told the operator to run
   `--screen --as-of …`, but `main()` only handled `--diagnostics` and `--verdict`. `--screen` is
   now implemented with `--bars` / `--earnings` / `--out`, a SHA-256 of the emitted file, and a hard
   refusal to overwrite an existing entry file (so Monday's universe cannot be replaced after the
   fact).

## Verification evidence

- `python -m pytest tests/test_equity_mr3d_forward.py -q` → **30 passed**.
- Mutation check: barrier removed → **1 failed** (the look-ahead test), 27 passed. Restored.
- `--diagnostics` reproduces every figure printed in the doc (62.50 / 64.03 / 70.11 / 70.42 %,
  trials bar 1.388, 7 windows, ~350-trade ceiling).
- End-to-end `--screen --as-of 2026-12-11` on a 4-symbol fixture emitted **only** the one symbol
  that passed all four filters; the no-volume, sub-$500M-cap and earnings-blackout symbols were
  each excluded independently.
- End-to-end `--verdict` on a synthetic 100-row ledger returned **KILL** at PF 0.84 with the
  correct payoff-ratio diagnostic.
- **Live dry run** (2026-12-13, real bars via yfinance): 8/8 large caps fetched with cap figures and
  screened for `--as-of 2026-12-11`; 0 entries. z-scores ranged −0.06 to −2.07 and volume ratios
  0.74–1.36, so the empty result is a genuine "no signal" rather than a dead path — the strongest
  name (NVDA, z = −2.07) still failed the 1.5× volume gate. This is a plumbing check, not a result;
  no entry file for the real universe was created.
- `tools/check_registry_append_only.py` → `234 registered id(s) before, 235 after, none removed - OK`.

## Not done / open

- No prices were read and no signal was generated; the clock starts at the 2026-12-14 open, which is
  the point of pre-registering on a Sunday.
- The short leg is excluded (borrow cost UNMEASURED). Quoted spread and true intraday VWAP remain
  UNMEASURED — recorded as blockers B2/B4 in the doc rather than silently assumed away.
