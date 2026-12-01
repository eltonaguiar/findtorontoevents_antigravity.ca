# Citation audit: does `research/` cite numbers it cannot produce?

**Date:** 2026-12-01
**Trigger:** an external review attributed three specific figures to "the COMS pack" that are not in the
pack (HAR R² 0.424 commodities / 0.407 bonds; "504 crypto direction tests, 1 hit vs 25.2 expected"; an
"FX Hammer" strategy). That raised the obvious follow-up: does this folder do the same thing?

## Method

Every `research/*.md` was scanned for (a) external literature citations — Bailey, López de Prado,
Politis, Romano, Harvey, arXiv, SSRN, "Journal of" — and (b) internal artifact citations (`T###` task
numbers). Each external hit was read to see whether it asserts an empirical *number* or only a *method*.

## Result: no unverifiable external numbers

- **51 files** cite internal `T###` artifacts. Those artifacts are in the repo and several have been
  independently rebuilt: `BLOCK_BOOTSTRAP_2026-11-30.md` re-derived the T471/T21 target labels to
  **100.0% (3,047/3,047)** and reproduced the T464 VRP Sharpes to the displayed precision;
  `CARRY_AUDIT_2026-11-30.md` reproduced "9.83%/yr, SR 6.62" to within 0.05pp before retiring it.
- **5 files** cite journals or arXiv, and every one is a **method** citation with no borrowed empirical
  number:
  - Bailey & López de Prado (2014) — the deflated Sharpe formula, with `n_trials` declared explicitly in
    each file (3, 8, 12–48, 28/84, 63)
  - Politis & Romano (1994) — the stationary bootstrap, block lengths 5/21/63 stated
  - Newey–West — the HAC t-statistic, lag set to the horizon

The distinction that matters: a method citation is checkable against the formula, and the trial count is
declared so a reader can recompute the deflation. A borrowed empirical number ("R² 0.424") is not
checkable at all unless the source is named.

## Conclusion

The three untraceable figures in the external review are an artefact of that review, not a pattern in this
folder. `research/` cites external work for formulas and internal work for results, and the internal
results have been rebuilt independently at least twice.

**Standing rule going forward:** a number attributed to "the pack" gets grepped against the pack before it
is quoted. Three of nine claims failing that check is enough to justify making it routine.
