# H-230 FX carry: pre-registration finally landed on main, with a KILL and two labellings fixed on paper

**Date:** 2026-12-01
**Type:** research record + registry correction. **No behaviour change**, no production code touched.

## What was broken

`plans/2026-11-22-50-action-items.md` row 8 marked H-230 (FX carry) **DONE**, citing
`reports/fx_carry_20261122.json` and the claim *"Pre-registration intent satisfied at
source."* Neither was true on `main`:

```bash
$ git cat-file -e origin/main:reports/fx_carry_20261122.json
fatal: path 'reports/fx_carry_20261122.json' does not exist in 'origin/main'

$ python3 -c "import json;d=json.load(open('reports/hypothesis_registry.json'));\
print(sorted(h['id'] for h in d['hypotheses'] if h['id'].startswith('H-22')))"
['H-220', ..., 'H-228', 'H-229']
```

The artifact existed only on unmerged branches (`closing-edge-programme-2026-11-22`,
`block-d-session-record-2026-11-22`, `m1-equity-cost-measurement`,
`m2-residual/fx-cost-overlap-scheduler`), and there was no H-230 in the registry. M-107
requires pre-registration to be committed **before** the backtest runs, so a hypothesis
whose pre-registration never reached the main line is not pre-registered — regardless of
what a plan table says.

## What changed

1. **`reports/fx_carry_20261122.json`** added, byte-for-byte as generated on 2026-11-22T12:12:52Z.
   The measurement is untouched. Only its location changed.
2. **`reports/hypothesis_registry.json`** — H-230 appended directly after H-229
   (`TESTED_KILL`, FOREX). Insertion is +67 lines, 0 deletions; every existing entry is
   byte-identical. Numbers in the entry are generated from the artifact by script, not typed.
3. **`reports/h230_fx_carry_verdict_2026-12-01.md`** — the verdict write-up.

## The verdict, in three numbers

| | |
|---|---|
| Sharpe vs risk-free rate | **-0.126243** |
| CAGR - rf | **-0.9383%** (3.3817% vs 4.3200%) |
| Null percentile (500 shuffles) | **98.2** |

The strategy loses 0.94 pp/yr against holding cash. The carry leg delivers exactly what the
theory predicts (+3.0234%/yr of differential) and the FX leg takes it back (+0.5821%/yr),
with the worst month landing in March 2020 — the carry trade's signature failure. Breakeven
cost is 468.5 bp against 5 bp assumed, so the result cannot be attributed to transaction
costs.

The null test is the durable finding: percentile 98.2 means the effect is **real, not
noise**, merely unprofitable. Future work should not re-run this on this sample expecting a
different answer.

## Two measurement defects, logged rather than dropped

1. **`spy_same_window` is not the same window** — 2021-11-22 → 2026-11-19 (5.0 y) versus the
   carry span 2019-01-31 → 2026-11-20 (7.8 y). `item19_excess_cagr` (-3.0415%) is a
   subtraction of CAGRs over mismatched spans. Not usable as written.
2. **`breakeven_cost_bp` is against zero, not against rf.** Against rf, headroom is
   negative.

**The KILL survives both.** `sharpe_vs_rf` is self-contained on the strategy's own window; a
negative Sharpe against the risk-free rate cannot be rescued by any benchmark. Fixing both
defects would not change the verdict, which is why the artifact is committed unmodified.

## Verification

```bash
$ python3 -c "import json;d=json.load(open('reports/hypothesis_registry.json'));\
ids=[h['id'] for h in d['hypotheses']];\
print('entries',len(ids),'| H-230 at',ids.index('H-230'),'| after H-229 at',ids.index('H-229'))"
entries 140 | H-230 at 138 | after H-229 at 137

$ git diff --stat reports/hypothesis_registry.json
 reports/hypothesis_registry.json | 67 ++++++++++++++++++++++++++++++++++++++++
 1 file changed, 67 insertions(+)          # insertion only, zero deletions

$ python3 -c "import json;h=[x for x in json.load(open('reports/hypothesis_registry.json'))['hypotheses'] if x['id']=='H-230'][0];\
print(h['status'], h['result']['verdict'], h['result']['gross']['sharpe_vs_rf'])"
TESTED_KILL KILL -0.126243
```

Registry parses, 140 entries, H-230 in the correct position, existing entries unmodified.

## What this does NOT fix

The `spy_same_window` defect lives in whatever code emits `item19_excess_cagr`, so **any
other artifact produced by that path carries the same mislabelled comparison**. That is a
separate, currently unmeasured item — worth a grep for the emitter before anyone cites
`spy_same_window` elsewhere. Not attempted here; not claimed as fixed.

## Reproduce

Full command block in `reports/h230_fx_carry_verdict_2026-12-01.md` § Reproduce.
