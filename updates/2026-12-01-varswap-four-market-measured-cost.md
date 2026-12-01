# Four-market variance-swap gate re-run at measured replica cost

## What was wrong

`research/VAR_SWAP_MULTI_INDEX_V2_2026-12-01.md` scored the four-market test against the sealed
**0.75 vol-point** dealer spread for every market. That assumption was measured the same day
(`research/VAR_SWAP_STRIP_MULTI_2026-12-01.md`) and found wrong in both directions: SPX 0.230,
NDX 1.350, RUT 0.699. The gate result therefore rested on a cost that was known to be wrong for two
of the four markets.

## What changed

`tools/research/varswap_multi_index_v2.py` now takes a per-market spread, runs **both** cost regimes,
and writes both to the JSON (`markets` = measured, `markets_at_sealed_0p75`). Nothing else changed:
same sealed gate, same per-market buy-and-hold over the identical OOS window, same Bonferroni over
four markets, same intersection sleeve. SX5E keeps 0.75 because no free chain exists for it, and is
labelled as an assumption rather than a measurement.

## Result (OOS 2020-01-31 → 2026-10-30, 82 months)

| Market | spread | Sharpe | Δ | MDD % | t | B&H Sharpe | 1.5× limit | Clauses | Bonferroni p |
|---|---|---|---|---|---|---|---|---|---|
| SPX | 0.230 | +1.18 | +0.19 | −60.11 | +2.98 | +0.85 | −39.71 | 4/5 | 0.0117 |
| SX5E | 0.750 *(assumed)* | +0.81 | 0.00 | −76.25 | +1.86 | +0.52 | −37.27 | 3/5 | 0.2497 |
| RUT | 0.699 | +0.44 | +0.02 | −34.91 | +1.25 | +0.45 | −45.64 | 2/5 | 0.8380 |
| NDX | 1.350 | +0.36 | −0.21 | −73.44 | +0.80 | +0.99 | −54.34 | 1/5 | 1.0000 |

Equal-weight sleeve at measured cost: Sharpe +0.82, MDD −41.52 %, **t +1.92**, 4/5, n = 77.

- **0 of 4 markets pass all five clauses; 2 of 4 beat their own buy-and-hold** — unchanged.
- SPX is the only market surviving Bonferroni, now at p = **0.0117**, clearing even the stricter
  0.05/4 = 0.0125 threshold it previously only scraped (0.046).
- NDX falls to t = 0.80 / p = 1.000: the 0.75 assumption was flattering it.
- The sleeve still **fails t ≥ 2** at 1.92, so diversification does not manufacture a pass.
- RUT is the only market clearing the drawdown clause, because the clause is 1.5× *its own*
  benchmark's drawdown and RUT's benchmark fell 30 % — a clause asymmetry now documented.

## Changed files

- `tools/research/varswap_multi_index_v2.py` (per-market spread, both regimes)
- `research/VAR_SWAP_MULTI_INDEX_V2_2026-12-01.{md,json}` (dated re-run section added; earlier figures kept)
- `tools/agent_ownership.json` (registered this doc)

## How it was verified

- The script prints both regimes side by side for every market, and the JSON stores both, so the
  effect of the measurement is auditable rather than folded into a single number.
- The 0.75 column reproduces the previously committed run exactly (SPX +0.99 / −65.38 / t 2.53;
  NDX +0.57; RUT +0.41; SX5E +0.81), confirming the refactor changed only the cost input.
- Script exits 0 and writes the JSON; sleeve constituent count and dropped months are asserted.

## Standing verdicts

- **V2: 4/5 CANDIDATE** on SPX, unchanged — stronger t (2.98) at a measured cost, still failing the
  drawdown clause by 20 vol points.
- **NDX: not a candidate.** **SX5E: unresolved**, cost unverified.
- The premium's **sign** replicates across four markets; its **tradeable form does not**.
- Ledger rows remain `pending`, expiry 2026-12-31.
