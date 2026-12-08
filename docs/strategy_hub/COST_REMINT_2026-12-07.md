# Cost re-mint of the hub export (task t_afb6841f)

**Verdict: the fte hub export now measures every one of its rows at the cost the row
declares.** DSR@296 recomputed from the fte export's own `evidence.trades` and from the
review hub's agree to **0.0 (≤ 1e-6) on all 9 ids** the two vintages disagreed on.
Artifact: `docs/strategy_hub/cost_remint_dsr_agreement.json`.

## What was wrong
Every published statistic (n, mean net %, t, PF, win-rate, DSR) is recomputed from
per-trade `net_pct`, but each engine emitted `net_pct` at *its own* cost assumption
while the row declared `cost_bps_rt`. E1-MIMO declared 30 bps and had charged a cost on
only 45 of its 169 trades (10 bps); HERMES-N05 declared 60 and had been charged 20;
HERMES-CRYPTO-ALT-CROSS-MOM declared 20 and had been charged 0.2. The trades themselves
were identical on both vintages — this was a cost-convention mismatch, not a ledger
mismatch (see `docs/review_2026-12-07/hub_vintages_costs_vs_ledgers.json` in the review
repo).

## What the re-mint does
`tools/remint_hub_at_declared_cost.py` calls the emitter's own minting point,
`strategy_hub.reclassify_from_trades()`, over the published rows:

* `basis = max(declared cost_bps_rt, measured applied bps)` (never lowers a declaration);
* `net_pct = gross_pct - basis/100` on **every** trade;
* n / mean / t / PF / win-rate / DSR are recomputed from those trades, and the evidence
  block now states the basis it was measured at (`evidence.cost_bps_rt`).

It deliberately does **not** re-run the ingest/ledger pipeline: a workstation render
recomputes the price-derived blocks from whatever panels it has and degrades real data.
Ledgers (106,781 trades before and after), `price_reproduction`, `price_coverage`,
`benchmark`, OOS blocks, `class_baseline_leaderboard` and every status label are passed
through unchanged — 0 status labels changed, 0 benchmark rows changed, 0 price blocks
changed.

## The 9 ids

| id | declared bps | evidence bps before → after | mean net % before → after | DSR@237 before → after | DSR@296 fte = review | Δ |
|---|---|---|---|---|---|---|
| E1-MIMO | 30 | 30 → 30.0 | 1.0078 → 0.7344 | 0.8097 → 0.4846 | 0.458778194 | 0.0e+00 |
| HERMES-N07 | 10 | 5 → 10.0 | 0.314 → 0.264 | 0.7675 → 0.5602 | 0.531498453 | 0.0e+00 |
| HERMES-N03 | 12 | 10 → 12.0 | 1.8011 → 1.7811 | 0.7638 → 0.7501 | 0.724496530 | 0.0e+00 |
| HERMES-N04 | 10.0 (was 6) | 10 → 10.0 | 1.3751 → 1.3751 | 0.5506 → 0.5506 | 0.517658141 | 0.0e+00 |
| HERMES-N05 | 60 | 20 → 60.0 | 8.0329 → 7.6329 | 0.1356 → 0.106 | 0.086407511 | 0.0e+00 |
| HERMES-CRYPTO-ALT-CROSS-MOM | 20 | None → 20.0 | 1.764 → 1.584 | 0.1205 → 0.0885 | 0.077218899 | 0.0e+00 |
| S1-MIMO | 30 | 30 → 30.0 | 2.5674 → 2.4674 | 0.9454 → 0.9254 | 0.915688799 | 0.0e+00 |
| ET-06 | 8 | None → 8.0 | -0.1535 → -0.1535 | 0.0 → 0.0 | 0.000020960 | 0.0e+00 |
| ET-08 | 8 | None → 8.0 | 1.0395 → 1.0395 | 0.3053 → 0.3053 | 0.281230118 | 0.0e+00 |

`DSR@296` is the row-variance convention the hub itself publishes
(`sr0 = bracket(296)/sqrt(n)`, `denom = sqrt(1 - skew*sr + (kurt-1)/4*sr²)`), recomputed
independently from each surface's embedded ledger by
`tools/verify_hub_cost_remint.py --n 296`; the artifact pins the exact bytes verified by
sha256 because the review hub is re-rendered several times an hour. HERMES-N04's declaration was itself stale (6 bps
declared, 10 measured); the emitter's rule corrects a declaration **up** to the measured
cost, so it now declares 10.

## Verification
* `python tools/check_cost_basis.py` → `OK: every measured row's statistics are on its
  declared cost basis` (182 verified, 55 unverifiable because their ledger carries no
  `gross_pct`, 0 violations).
* `python tools/verify_hub_cost_remint.py --n 296 --ids <the 9>` → `PASS`, focus max
  |Δ| = 0.0.
* Against the review hub's current `origin/main` vintage (2026-12-08T00:26:58Z render,
  sha256 `24b68d61…`), the two vintages agree on **210 of 224** rows with ≥10 trades. The
  14 residual rows are **not** cost: their ledgers differ beyond the cost convention
  (different stop-fill/basis, e.g. EQ-04 has trades whose `gross_pct` differs) or their
  `net_pct` rounding leaves a sub-basis-point residue (CH-B1: 7.995–7.998 bps measured vs
  8.0 declared). None of the 9 focus ids is among them; they are listed in
  `cost_remint_dsr_agreement.json → board.failures`.

## Why this cannot drift back
The emitter fix that applies the declared cost before minting statistics
(`tools/cost_basis.py`, commit 8386208) was only on a local branch; `origin/main` did not
carry it, which is why the 00:01Z artifact still published the stale numbers. This branch
lands that fix on `main`, so the next pipeline render re-mints at the declared cost by
construction, and `tools/check_cost_basis.py` fails the build if a row ever publishes a
statistic its declaration contradicts.
