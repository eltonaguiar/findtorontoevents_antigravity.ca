# The 7 clustered frontier survivors are registered — as forward tests, not as discoveries

**Date:** 2026-12-07
**Rule:** M-107 · **File:** `reports/hypothesis_registry.json` (+7 entries, H-316…H-322)
**Tool:** `tools/preregister_frontier_survivors.py` (new, idempotent)
**Source of truth for specs:** `reports/frontier/survivors.json`

## What was asked

Pre-register the 7 frontier specs that still cleared the entry-month clustered gate
(`reports/frontier/survivor_reaudit.md`: 7 of 28).

## The honest framing, first

These 7 were **found by a search over 1,069 specs**. The historical window is already
consumed, so no entry here can be an ex-ante pre-registration, and each one says so in
`m107_status: "POST_HOC_SURVIVOR ... must never be cited as one"`.

What *is* pre-registered is the **forward test**: rule, universe, cost, gate and kill
criteria are frozen before the first forward observation exists. `status` is
`PREREGISTERED_FORWARD`, `result.verdict` is `UNTESTED`, and the historical numbers sit
under `evidence_at_registration` labelled `BACKTEST_SEARCH_ARTEFACT` so they cannot be
mistaken for evidence of the forward claim.

## The seven entries

| id | spec | family | backtest OOS (search evidence only) | clustered t | clusters |
|---|---|---|---|---|---|
| H-316 | `851aaabb5510` | `frontier_drawdown_recovery_single_gld_dd7_h5` | n=15, mean 2.41% | 7.85 | 12 |
| H-317 | `05f6860122a4` | `frontier_xs_momentum_equity_us_lb21_top1_h63` | n=96, mean 11.93% | 5.07 | 96 |
| H-318 | `bd29d6d102df` | `frontier_xs_momentum_equity_us_lb21_top2_h63` | n=192, mean 9.55% | 5.68 | 96 |
| H-319 | `e924022875cf` | `frontier_xs_momentum_equity_us_lb63_top1_h63` | n=96, mean 11.29% | 5.14 | 96 |
| H-320 | `97053e7b46c8` | `frontier_xs_momentum_equity_us_lb63_top2_h63` | n=192, mean 9.90% | 5.66 | 96 |
| H-321 | `c58a33d5c5b3` | `frontier_xs_momentum_equity_us_lb126_top1_h63` | n=96, mean 12.74% | 5.05 | 96 |
| H-322 | `46ccf109b304` | `frontier_xs_momentum_equity_us_lb126_top2_h63` | n=192, mean 9.78% | 5.66 | 96 |

Gate frozen for the forward test: **t ≥ 2.69 on both the raw and clustered legs** —
two-sided α=0.05 over the 7 registrations, normal approximation — plus mean net > 0,
≥24 forward trades, ≥24 entry-month clusters, PF ≥ 0.8, all in 36 months.

## Two reasons these seven are not seven independent ideas

1. **Nesting.** `xs_momentum` with `top_k=2` holds the top-1 name *plus* the second, so
   each `top_k=1` spec is literally a subset of the `top_k=2` spec beside it at the same
   lookback. Six registrations, three lookbacks, and the top-2 sets contain the top-1
   sets. Treating them as six trials is the same overlap error the gate was fixed for, one
   level up, so the entries state **effective independent trials = 2** (one xs-momentum
   family, one GLD drawdown rule) and the stated gate is the one that corresponds to that.
2. **Universe survivorship.** `equity_us` is AAPL/MSFT/NVDA — a 2026 mega-cap set, not a
   point-in-time universe. Every backtest number above is biased upward by selection. A
   forward PASS therefore still cannot promote these rules on its own; the economic prior
   field says this explicitly rather than leaving it to be discovered later.

GLD is the one entry without either problem: single instrument, 20+ years of history, and
its clustered t (7.85) is *higher* than its raw t (5.11), so it is not a case of
within-month variance being hidden — though n=15 OOS trades in 12 clusters is thin, which
is why the forward clock, not the backtest, decides.

## What changed on disk

* `reports/hypothesis_registry.json` — 7 entries appended to `hypotheses` (**322 added
  lines, 0 removed**). Appended textually, not via `json.dump`: re-serialising the whole
  file rewrote 162 unrelated lines on the first attempt, which was reverted.
* `tools/preregister_frontier_survivors.py` — builds entries **from `survivors.json`**, so
  a spec cannot drift from what was tested; skips already-registered specs by
  `surviving_spec_id`; never reuses an id (`max + 1`); refuses to write if the
  `hypotheses` array boundary is not found exactly once.

## Verification

| check | command | result |
|---|---|---|
| Compile | `py_compile tools/preregister_frontier_survivors.py` | OK |
| Dry run | `preregister_frontier_survivors.py --check` | 7 live survivors, 0 already registered, 7 to add |
| Write | `preregister_frontier_survivors.py` | 7 entries written, re-parsed by the tool |
| Registry parses | `json.load` | 234 hypotheses, numeric ids unique, max H-322 |
| M-107 gate itself | `loop_preflight.check_prereg()` on all 7 families | **PASS ×7** |
| Do-not-relitigate | `loop_preflight.check_dnr()` on all 7 families | **PASS ×7** |
| Diff shape | `git diff --numstat` | `322 0` — insert-only |
| Idempotency | second run | "nothing to do" (no duplicate entries) |

## Limitations

* No forward observations exist yet; every entry is `UNTESTED` by construction.
* The forward gate is a human-declared rule, not the `edge_stability_harness` eff path
  used by older entries. That harness takes a resolved-pick series with ≥5 windows of
  ≥80 picks, which monthly entries cannot produce for years; the clustered-t rule is the
  repo's current standard for overlapping holds, so it is what was frozen.
* Registering the six nested variants separately is honest bookkeeping, not six bets.
  Anyone scoring the family must use the single gate stated in each entry's
  `m107_status`, not average the seven p-values.

PAPER ONLY. No capital, no orders, and nothing here is a tradeable claim.
