# 2026-12-14 — /audit4 v3: estimands, power, decay, live book, and the "proven" that is not

Edited `audit_dashboard/audit4.html` (single self-contained file). Deployed by `audit4-page.yml` on the next push
that touches the file. Paper only. Not advice.

## What was wrong with v2

The page's verdicts were right and its own limits were stated, but a reader could not check four things:

1. **No estimand on any table.** §02 mixed intrabar-truth PF (no costs inside) with /audit3 net PF, and §03 compared
   a challenger PF with an incumbent PF from a different population. Two numbers that look comparable were not.
2. **"0 / 10 classes" covered 6 classes.** The 10 is the canonical list; the measurement covers 6 (7 after H-MF-01).
3. **No power.** "UNDER-POWERED" was a word, not a quantity, so a reader could not see that no OOS row on the page
   could have proved anything.
4. **The DSR's trial count was not printed.** A deflated Sharpe whose N is hidden cannot be recomputed.
5. **An infinite PF cell travelled.** COMMODITY MA50200 printed `∞` at n=2 (annotated, still copyable).
6. **IS and OOS sat side by side** ("1.458 IS / 1.353 OOS"), which invites the reader to prefer the in-sample number.
7. **Cost was a footer.** Our cost of record differs from the page's cost on equity (12.07 vs 10 bp) and FX
   (7.53 vs 4 bp).
8. **Nothing said what would change a verdict**, and nothing read the **live book** — the page judged backtests while
   the site recommends picks.

## What changed (nine page changes + two new sections)

| # | change | where |
|---|---|---|
| 1 | estimand + benchmark + n printed under every table | §§01,02,03,04,05,07,08,09 |
| 2 | header says `0 / 10 (canonical list) · 0 / 7 tested here` | masthead |
| 3 | power line per card: `n_req = 7.849·(sd/mean)²` from the printed CI | §§01,03 |
| 4 | `N_used_dsr = 56` + the full DSR formula printed | §06, footer |
| 5 | infinities replaced by `n/a (n<5)`; row kept so the exclusion is checkable | §03 |
| 6 | dumbbells read `OOS 1.353 (IS 1.458) · decay 0.105` | §01 |
| 7 | cost column per class on both surfaces | §02 |
| 8 | per-class falsifier table | §09 |
| 9 | page charges vs our cost of record, and the fact that no cell reached the line to be re-run at 2× | §06 |
| + | **§07 the live book**: what /audit, /audit2, /audit3 and /audit4 publish right now, the top strategy names in the open book, and the picks-now conflict | §07 |
| + | **§08 our own wide-universe board** with the circular-shift null (the null a random-entry test cannot give) | §08 |
| + | **H-MF-01 merged** (another agent landed the mutual-fund prediction test on main while this edit was in progress); §05 now carries its table, its pre-declared pass line and its result; §04 coverage and §09 falsifier updated to match | §05 |

## Two findings from reading the live data, both on the page

**1. The live picks-now board recommends the two worst-measured classes.** `picks_now.json` (2026-12-14 18:38Z) shows
23 STRONG_BUY out of 28 picks: **13 ETF and 6 BOND**. Intrabar truth for those two classes is ETF PF **0.080** (n=75)
and BOND PF **0.293** (n=43). They pass the picks-now gate because that gate blocks a class only at **n ≥ 100**, and
both sit below it. The gate therefore cannot fire exactly where the measurement is worst. This is a blind spot in the
recommendation path, not a scoring bug.

**2. /audit's tag-dimension board contradicts itself.** `top_edges_per_class.json` (2026-12-14 04:48Z) cuts ~3,000
closed picks into 674 tag cells. Its `top_edges_proven` list is **empty in every class**, but its per-cell flags mark
**90 of 200 EQUITY cells** as passing a Bonferroni bar of 7.4e-5 (CRYPTO 8, FOREX 9, COMMODITY 0). Both cannot be
right: the cells are nested and reuse the same rows (90 passes on 247 equity rows), and the top CRYPTO cells are all
subsets of one `conf 0.75–0.80` band of ~180 rows. Neither count is promotable — there are no forward rows. The page
prints both numbers and refuses to quote either as proven.

## Merge note (race on main)

`origin/main` moved to `1cd63b4f3f2e` ("feat(audit4): first mutual-fund prediction test H-MF-01") after this edit
started. That change is **kept, not overwritten**: its H-MF-01 lede, card, table, pass line and sources are in §05,
and the page now says 7 of 10 classes challenged, 3 never challenged (BOND, MEME, PENNY_STOCK). The mutual-fund
falsifier in §09 was rewritten from "UNMEASURED" to the measured H-MF-01 result. No other file from that commit was
touched.

## What is still true after this edit

- **Nothing is money-ready.** `money_ready_verdict.json` 2026-12-14 21:03Z: `money_ready: []`, `watch: []`.
- **/audit3:** 9,867 rows, 378 cells, 0 PROVEN, 0 CANDIDATE, 60 WEAK, 7 KILL, 311 insufficient.
- **Forward gate:** 493 observations, 0 of 8 pods eligible. 12 registered pods: 8 observe, 3 declined, 1 post-hoc.
- **Live book:** 27 open picks, 15 COMMODITY / 8 FOREX / 4 EQUITY, **0 CRYPTO**, 19 long / 8 short.
- **Mutual funds:** H-MF-01 top-3 12-1 momentum gives +0.17% OOS monthly excess over equal weight, CI
  [−0.71, +1.10], ahead in 43% of 23 OOS months. Not proven, and under-powered by construction.

## Verification

- Ran the deploy workflow's own guards locally: file non-empty (53,038 bytes), both required markers present
  (`The Challenger Ledger`, `0 proven`), 14 `<table>` blocks, **no raw `inf`/`NaN`**, no `&infin;` left.
- Tag balance checked for `div`, `table`, `thead`, `tbody`, `tr`, `td`, `th`, `article`, `h2`, `p`: all balanced.
- Nine `<h2>` sections, numbered 01–09 in reading order.
- Every number on the page was read from a file at the timestamp shown, not typed from memory:
  `money_ready_verdict.json` 21:03Z, `intrabar_truth_by_class.json` 21:01Z, `audit3_ledger.json` 18:39Z,
  `picks_now.json` 18:38Z, `audit2_pods.json` 2026-11-27, `active_picks.json` 23:49Z,
  `top_edges_per_class.json` 04:48Z, plus the wide-universe board in
  `antigravity_review_Nov192026/docs/WIDE_UNIVERSE_TEST_2026-12-14.md`.
- Rendered headless (Chromium): desktop viewport 1280 px has **no horizontal overflow** (scrollWidth 1280 =
  innerWidth 1280), 14 tables, 9 sections, **no console or page errors**, and the theme toggle flips to dark. At
  390 px the first renders **did** overflow (536, then 436, then 866 as each cause was removed) from three separate
  causes: `.grid2`'s 420 px minimum, a nowrap first column in the screener tables, and the new H-MF-01 card's
  8-column table. Fixed by a `@media(max-width:640px)` block that collapses `.grid`/`.grid2`, lets table cells wrap,
  drops `table.wide` to `min-width:0`, and hides page-level horizontal overflow. Final mobile render:
  `scrollWidth 390 = innerWidth 390`. §07's three tables got a `.t7` class so their cells wrap at desktop width
  instead of clipping.
- Screenshots of the masthead, §07 live book and §08 board were captured to `diag/audit4_*_top.png`,
  `diag/audit4_desktop_live.png`, `diag/audit4_desktop_board.png`, `diag/audit4_desktop_dark.png`.
- **Not verified:** the deployed URL was not exercised this session (no push yet), so the FTP step and the
  post-deploy curl are untested here.

## Why the page keeps saying no

Three reasons, unchanged: the OOS window is ~5 months (largest cell 70 trades against ~353 needed at its own effect
size); 56 crypto trials deflate the winner (DSR 0.405 vs a 0.95 bar, PBO 0.20); and the crypto profit lived in 3 of
8 symbols. Cost is a fourth: this page is cheaper than our own cost of record on equity and FX, so a cell that needs
the cheaper cost has not cleared anything. No cell was re-run at 2× cost because none reached the admission line at
1×; the first one to reach it gets the 2× re-run and a one-bar delay before any other claim.
