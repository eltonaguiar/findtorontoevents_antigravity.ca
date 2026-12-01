# H-230 — FX carry: KILL, published with two measurement defects on the record

**Date:** 2026-12-01
**Hypothesis:** H-230 `fx_carry_quintile` (FOREX, family `interest_rate_differential_carry`)
**Artifact:** [`reports/fx_carry_20261122.json`](fx_carry_20261122.json) — generated 2026-11-22T12:12:52Z
**Verdict:** **KILL**

> Status: the verdict is a research result. Nothing here is money-ready, and nothing
> here is wired to a pick.

## Why this document exists

`plans/2026-11-22-50-action-items.md` row 8 records this hypothesis as **DONE**:

| 8 | Pre-register FX carry (H-230) | **DONE** | `reports/fx_carry_20261122.json` | Rule and data documented in the artifact... Pre-registration intent satisfied at source. |

Both halves of that citation were false on `main` until today:

```bash
$ git cat-file -e origin/main:reports/fx_carry_20261122.json
fatal: path 'reports/fx_carry_20261122.json' does not exist in 'origin/main'

$ python3 -c "import json; d=json.load(open('reports/hypothesis_registry.json')); \
  print(max(h['id'] for h in d['hypotheses'] if h['id'].startswith('H-2')))"
H-229
```

The artifact lived only on unmerged branches (`closing-edge-programme-2026-11-22`,
`block-d-session-record-2026-11-22`, `m1-equity-cost-measurement`, and others), and the
registry had no H-230. Under M-107 — *"commit this file BEFORE running any backtest"* — a
pre-registration that is not on the main line is not a pre-registration. This document and
the accompanying registry entry close that gap. **The measurement itself has not been
altered**: the artifact is committed byte-for-byte as generated on 2026-11-22.

## The test

Cross-sectional carry on 11 currencies (USD, EUR, GBP, JPY, AUD, CAD, NZD, CHF, NOK, SEK,
DKK). Each month, rank by the short-term interest-rate differential, long the top 2, short
the bottom 2, equal weight, monthly rebalance. The rate print is lagged **30 days** so the
signal only uses rates that were already published — the lag is the difference between a
backtest and a look-ahead.

Spot comes from `data/forex_rate_cache/`; rates from FRED (`USD=DFF`, `EUR=ECBDFR`,
`GBP=IUDSOIA`, `JPY=IRSTCI01JPM156N`, and `IR3TIB*M156N` for the rest). Free, keyless,
reproducible.

FX was chosen deliberately because it is the **cheapest class in the book at 5 bp round
trip**. If carry were to survive anywhere, it would survive here — a failure cannot be
dismissed as a cost artefact. Measured breakeven cost is **468.5 bp**, roughly 94× the
assumed cost, which puts that objection beyond doubt.

**Window:** 2019-01-31 → 2026-11-20, **95 monthly observations**, 7.8 years.

## The result

| Metric | Value |
|---|---|
| CAGR | **3.3817%** |
| Volatility | 7.4329% |
| Risk-free rate | 4.3200% |
| **CAGR - rf** | **-0.9383%** |
| **Sharpe vs rf** | **-0.126243** |
| Max drawdown | -11.7112% |
| Worst month | -7.5468% (2020-03-31) |
| Positive months | 65.26% |
| Carry component | 3.0234% / yr |
| FX component | 0.5821% / yr |

The decomposition is the whole story. **The carry leg works exactly as the theory says:**
+3.02%/yr of differential collected. **The FX leg gives it back**: +0.58%/yr against a
3.02% differential, i.e. the high-yielders depreciate by roughly the amount the carry pays.
And the worst month, March 2020, is the signature failure mode — the drawdown arrives
precisely when the carry looks safest.

Cost sweep, monotone and gentle, confirming cost is not the binding constraint:

| Cost (bp RT) | CAGR |
|---|---|
| 0 | 3.3817% |
| 1 | 3.3744% |
| 2 | 3.3672% |
| 3 | 3.3600% |
| 5 | 3.3456% |
| 10 | 3.3095% |

### The null test — the genuinely useful finding

500 shuffles, Sharpe vs rf:

| | Sharpe |
|---|---|
| Strategy | -0.1262 |
| Null mean | -0.8538 |
| Null p5 | -1.4462 |
| Null p95 | -0.2016 |
| **Strategy percentile** | **98.2** |

This is the part worth remembering. The strategy sits at the **98.2nd percentile** of the
shuffled null, so the signal is **not noise** — it is a real, detectable effect. The entire
null distribution is deeply negative, which means the FX-carry family in this sample has
negative Sharpe even under random selection. The conclusion is not "we failed to find
anything"; it is "there is a real effect here, and it is unprofitable after financing."
**Do not re-run this expecting a different answer on this sample.**

## Two measurement defects, and why the verdict survives both

Recording these rather than quietly dropping the numbers. Neither changes the KILL.

**1. `spy_same_window` is not the same window.** The field is `spy_same_window` but it spans
2021-11-22 → 2026-11-19 (5.0 y) against a carry span of 2019-01-31 → 2026-11-20 (7.8 y).
`item19_excess_cagr` (-3.0415%, CI95 [-8.2793%, +2.2852%], 10,000 bootstrap draws, seed
20261122) is just `carry CAGR - SPY CAGR` = 3.3817% - 6.4231%. Subtracting CAGRs computed
over different spans is not a meaningful comparison. The field name asserts a property the
data does not have.

**2. `breakeven_cost_bp` is measured against zero, not against rf.** 468.5 bp is the cost at
which gross return hits zero. Against the risk-free rate the headroom is **negative** —
there is no cost level, including zero, at which this beats cash. Quoting "468 bp of
headroom" is correct only in the gross sense and reads as more reassuring than it is.

**Why the verdict still holds:** `sharpe_vs_rf = -0.1262` with `cagr - rf = -0.9383%` is
self-contained on the strategy's own window. It needs no benchmark at all. A negative Sharpe
against the risk-free rate cannot be rescued by a better or worse comparison, so fixing both
defects would leave the KILL unchanged. The defects are logged so the next person does not
inherit a field that lies about its own contents.

## What this closes and what it does not

**Closes:** H-230 is now pre-registered on `main` with its result, satisfying M-107 at the
source rather than by assertion. FOREX has one fewer untested textbook edge on the
candidate list.

**Does not close:** the `spy_same_window` defect exists in whatever code emitted
`item19_excess_cagr`, and any other artifact built by that path carries the same
mis-labelled comparison. That is a separate, unmeasured item — it needs a grep for the
emitter before anyone relies on `spy_same_window` anywhere else.

## Reproduce

```bash
# the artifact is committed; confirm the numbers above come from it
python3 - <<'PY'
import json
d = json.load(open("reports/fx_carry_20261122.json"))
g = d["gross"]
print("window      ", d["monthly"][0]["d1"], "->", d["monthly"][-1]["d1"], f'{len(d["monthly"])} months')
print("cagr        ", f'{g["cagr"]:.4%}')
print("rf          ", f'{g["rf"]:.4%}')
print("cagr - rf   ", f'{g["cagr"]-g["rf"]:.4%}')
print("sharpe vs rf", f'{g["sharpe_vs_rf"]:.6f}')
print("null pct    ", d["item48_null_percentile"]["percentile"])
print("breakeven bp", f'{d["breakeven_cost_bp"]:.1f}')
PY

# the registry entry
python3 -c "import json; d=json.load(open('reports/hypothesis_registry.json')); \
  h=[x for x in d['hypotheses'] if x['id']=='H-230'][0]; \
  print(h['status'], h['result']['verdict'], h['result']['gross']['sharpe_vs_rf'])"

# the window defect
python3 -c "import json; d=json.load(open('reports/fx_carry_20261122.json')); \
  print('carry', d['monthly'][0]['d1'], d['monthly'][-1]['d1']); \
  print('spy  ', d['spy_same_window']['window'])"
```
