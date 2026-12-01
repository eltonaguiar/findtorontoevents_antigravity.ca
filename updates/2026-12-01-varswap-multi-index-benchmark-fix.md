# Four-market variance-swap test: benchmark window fixed, best-of-four framing removed

## What was broken

1. `tools/research/varswap_multi_index.py` computed each market's buy-and-hold Sharpe as
   `bh[(bh.index >= pd.Timestamp(oos.get("first", "2007-01-01")))]`. Its own `stats()` returns no
   `"first"` key, so `.get()` always returned the default: benchmark Sharpe covered **2007→2026**
   while the strategy Sharpe covered **2020-01→2026-10**. The comparison was invalid.
2. That script also evaluated **no gate clause at all** — it reported only "beats own buy-and-hold",
   and the write-up then used the single market that cleared `t ≥ 2` as evidence about the premium.
   That is a best-of-four selection presented as a replication.

## What changed

New `tools/research/varswap_multi_index_v2.py` (no change to the sealed engine, gate or cost model):

- Applies the **sealed five clauses** per market with that market's **own** buy-and-hold as benchmark,
  over the **identical** OOS window as the strategy.
- Reports the inference from the **count** of passing markets, plus **Bonferroni** over four markets.
- Adds an **equal-weight four-market sleeve** built as a strict intersection, so no month is silently
  carried by one market.
- Reports both benchmark conventions (monthly additive, and the sealed engine's daily/compounded mix)
  so any verdict change is visible rather than silent.

## Result

| Market | V2 Sharpe | MDD % | t | B&H Sharpe | Clauses | Bonferroni p |
|---|---|---|---|---|---|---|
| SPX | +0.99 | −65.38 | +2.53 | +0.85 | 4/5 | 0.046 |
| SX5E | +0.81 | −76.25 | +1.86 | +0.52 | 3/5 | 0.250 |
| RUT | +0.41 | −35.82 | +1.19 | +0.45 | 2/5 | 0.933 |
| NDX | +0.57 | −66.98 | +1.25 | +0.99 | 1/5 | 0.842 |

- **0 of 4 markets pass all five clauses.** The drawdown clause fails in every market.
- **2 of 4** beat their own buy-and-hold (SPX, SX5E) — not 3, as previously reported.
- Equal-weight sleeve: Sharpe +0.83, MDD −41.84 %, **t +1.94 — fails `t ≥ 2`**.
- Only SPX is individually significant after Bonferroni, at p = 0.046.

## A bug caught during this work, worth recording

The sleeve was first built with `mean(axis=1, skipna=True)`, giving 87 months where the constituents
each have 82 — 10 of those months were effectively a single market. That construction produced
Sharpe 1.03 / t 2.52 and a 5/5 pass. Requiring all four constituents per month (the definition of
equal weight) gives 0.83 / 1.94 and 4/5. **The pass was a construction artefact.** Any future
multi-market basket in this repo should use an intersection, and should write the dropped-month count
into its output.

## Changed files

- `tools/research/varswap_multi_index_v2.py` (new)
- `research/VAR_SWAP_MULTI_INDEX_V2_2026-12-01.{md,json}` (new)
- `tools/agent_ownership.json` (registered the new paths)

## How it was verified

- The harness reproduces the sealed SPX verdict exactly — 4/5 clauses, drawdown the failing one —
  under both benchmark conventions, which confirms it is the same gate and not a new one.
- `python3 tools/research/varswap_multi_index_v2.py` exits 0 and writes the JSON; every market's
  OOS window, month count and benchmark window are printed and stored.
- The sleeve's constituent count and dropped-month count are asserted in the output rather than
  assumed.

## Standing verdicts

- **V2: 4/5 CANDIDATE**, unchanged, now explicitly a single-market (SPX) result.
- The premium's **sign** replicates across four markets; its **tradeable form does not**.
- Ledger rows remain `pending`, expiry 2026-12-31.
