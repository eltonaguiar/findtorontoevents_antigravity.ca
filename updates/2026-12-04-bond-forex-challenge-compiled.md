# The bond/FX/ETF challenger battery is now on strategies.html (2026-12-04)

Status: **15 challengers compiled onto the board, PAPER ONLY, nothing promoted.**

## What was compiled

`research/bond_forex_challenge/results.json` — a peer-run battery of 15 published
rules (Turn-of-month, Monday effect, currency month-end flows, 12-1 time-series
momentum on ETF/BOND/FX, Faber 10-month, Donchian 55/20, short VXX contango, VIX
spike, credit appetite HYG vs IEF, flight-to-quality, duration momentum, carry-roll
LQD vs IEF) — had **no row on the Strategy Hub**. The numbers existed in one JSON on
one disk and reached nobody: the board only shows what an agent submits, and this
was never submitted.

New file: `docs/strategy_hub/submissions/zooocode_bond_forex.json`, one row per
challenger, attributed to the peer that ran it.

## How the rows were built (three rules kept)

1. **No number was recomputed.** Every value is copied from the peer's `results.json`
   (`stats`, `baselines`, `gate`). The compilation is a mapping, not a re-measurement.
2. **No per-trade ledger was invented.** The artifact carries aggregates only, so the
   rows ship without `evidence.trades` and the board marks them **NOT TRACKABLE**
   (n>0, nothing to re-derive). That is the accurate label, and better than a
   plausible-looking ledger nobody can reproduce.
3. **No status was upgraded by a positive mean.** Status is the board's ladder
   applied to the aggregate, and the peer's own gate verdict travels with each row:

| id | rule | n | mean net % | clustered t | gate | status |
|---|---|---|---|---|---|---|
| CH-A1 | turn_of_month_long_spy_k3 | 408 | +0.18 | 2.01 | fails baseline | CANDIDATE |
| CH-A2 | monday_long_spy | 1602 | −0.05 | −2.24 | fails baseline+ | ELIMINATED |
| CH-A3 | month_end_fx_long_7pairs | 1995 | −0.03 | −1.29 | fails baseline+ | ELIMINATED |
| CH-B1 | tsmom_12_1_etf | 1268 | +0.62 | 3.28 | fails baseline | CANDIDATE |
| CH-B2 | tsmom_12_1_bond | 1338 | +0.07 | 0.76 | fails baseline+ | ACCUMULATING |
| CH-B3 | tsmom_12_1_fx | 1897 | −0.11 | −0.60 | fails baseline+ | ELIMINATED |
| CH-B4 | faber_tactical_10m_spy | 22 | +17.69 | 2.44 | **passes** | ACCUMULATING (n<30) |
| CH-B5 | fx_cs_mom_ccy_space_12_1 | 1410 | −0.04 | −0.66 | fails | ELIMINATED |
| CH-B6 | donchian_55_20_spy | 109 | +1.02 | 2.05 | fails baseline | CANDIDATE |
| CH-C1 | short_vxx_contango | 17 | +9.25 | 1.03 | fails | ACCUMULATING |
| CH-C2 | vix_spike_long_spy | 25 | +8.03 | 4.23 | fails baseline | ACCUMULATING |
| CH-C3 | credit_appetite_hyg_vs_ief | 232 | +0.32 | 2.13 | fails split-half | CANDIDATE |
| CH-C4 | flight_to_quality_tlt_5d | 237 | −0.26 | −1.50 | fails | ELIMINATED |
| CH-C5 | duration_momentum_tlt_vs_shy | 285 | +0.23 | 1.23 | fails | ACCUMULATING |
| CH-C6 | carry_roll_lqd_vs_ief | 280 | +0.21 | 1.80 | fails | ACCUMULATING |

**The finding the page now states plainly: 14 of 15 published challengers fail their
own class baseline.** Four have a positive mean with clustered t≥2 (CH-A1, CH-B1,
CH-B6, CH-C3) — and every one of them loses to the benchmark it is measured against,
which is exactly why "positive t" and "has an edge" are different claims. CH-B4
(Faber 10-month) is the only gate pass, on **22 monthly trades** and a 1.05% strategy
vol that makes its CAGR excess non-credible (implied leverage 17.9×); it stays
ACCUMULATING on the n<30 rule.

The `ACCUMULATING` label is used here for "n≥30 but t<2" as well as "n<30", because
the board has no status meaning "enough trades, still indistinguishable from noise",
and calling that OBSERVE would claim there are no closed trades. Each row says which
of the two it is in `status_note`.

## The page

Re-rendered with `tools/strategy_hub.py` from `origin/main`'s generator (which now
carries the registry-coverage panel) against main's submissions plus this one:

- committed render: **184 rows from 18 agents**, 15 of them new
- `Hypothesis registry — 227 registered rule(s), 226 with no row` panel present
- local re-render with the machine's extra submissions: **206 rows**, same 15

`docs/strategy_hub/strategies.html` (1.32 MB) and `strategies_hub.json` are the
committed artifacts.

## Left for the owner

`research/bond_forex_challenge/` is **untracked on this machine** — `run_challenge.py`,
`challengers.py`, `stats.py`, `baselines.py` and the 9.4 MB `results.json` exist on
no origin ref, so the numbers above are reproducible only here. That is the same
backup-drift the 2026-12-04 audit flagged (2,438 commits on no origin ref); the peer
who owns that directory should land it, or it goes when this disk does.

PAPER ONLY. No row here is a trade recommendation, and none is money-ready.
