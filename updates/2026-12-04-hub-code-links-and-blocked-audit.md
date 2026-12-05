# Hub code links: 74 rows pointed at a file that does not implement them

Date: 2026-12-04
Files: `tools/hub_code_links.py` (new), `tools/strategy_hub.py`, `docs/strategy_hub/code_links_override.json`, `docs/strategy_hub/registry_blocked.json`

## What was broken

Three separate defects, all in the same column of the page.

1. **The blanket default.** `registry_measure.py` stamps `code_path:
   "tools/registry_measure.py"` on every strategy record it emits. The hub has 95
   rows pointing there; only **43** had an `r_<id>()` in that file. The other **52**
   linked a reader to code that does not contain their rule — which reads as
   provenance and is not.
2. **A directory passed as a file.** `os.path.exists()` returns True for
   `tools/ml_lab_poc/`, so S1-MIMO, E1-MIMO and R3-MIMO each rendered a "source"
   link that opens a directory listing. The check never asked whether the target
   was a file.
3. **Records and docs posed as code.** T-CONTROL-SPY linked `theory_lab/METHODOLOGY.md`
   and T-ETF-ALPHA_ENGINE linked a catalog JSON. Neither is code.

After the fix the page has **105 code links, all of them regular files** (15 distinct
engines), and **51 rows honestly say "no impl"** with the registry's reason in the
tooltip instead of a plausible-looking path.

## How the link is now decided

`tools/hub_code_links.py` resolves, in order, and records *why* for each row:

1. registry marks the feed missing and there are no trades → **no link** (the cause
   is a missing feed, not a missing file);
2. the theory-lab ledger that measured the rule names its script → that script
   (provenance, not a default — it cannot be right by accident);
3. control sleeves → `tools/buyhold_baseline.py`, the ledger that produces them;
4. a declared directory → the implementation module inside it (`ml_lab_poc/poc.py`);
5. the declared file names the rule → keep it;
6. the declared file is a **parametric engine** — one file, N parameterisations,
   detected by a `def ...(asset_class|strategy_type|cls|spec|params)` or a
   sweep/trial/backtest/scan/harness filename → keep it, because a parameterised
   rule never appears verbatim in its own engine;
7. `def r_<id>()` in registry_measure → that;
8. a file defining a function named after the rule → that;
9. any file that spells the rule id out, preferring backtesters over prose;
10. otherwise **empty** — never a plausible-looking path.

Garbage candidates are excluded up front: `scratch/`, the `theorylab-clear-channel/`
copy, `gen_*.py`, `*todo*.py`, `catalog/`, `submissions/`, `strategy_hub.py`.

The hub applies the override after the ledger merge, and `linkable()` now requires
`os.path.isfile()` plus a code extension, so defect (2) cannot come back.

## Three latent crashes found while rebuilding

Rebuilding the page with corrected statuses reached rows that had never been
rendered and exposed three real bugs. Each one took the whole page down:

| bug | fix |
|---|---|
| `DEFAULT_SLIPPAGE_PCT` used but never imported — any row with an asset class outside `SLIPPAGE_PCT` raised `NameError` | added to the import from `alpha_engine.audit3_tribunal` |
| gate notes formatted gate values that can legitimately be `None` (`excess_ci_lo`, `dsr`, `q_value`, concentration shares) and raised `TypeError` | every note goes through `_n()`, which prints `n/a` |
| the binomial tail used `comb(n,k)*0.5**n`, which overflows float at hub sample sizes (one row has 666 trades) and raised `OverflowError` | `_binom_sf()` sums the tail in log space (lgamma) and exponentiates once |

None of these were suppressed; each is the correct computation or the correct
display, and the page now builds and reports rather than crashing on the row that
carries the most evidence.

## Verification

- `python3 tools/strategy_hub.py` → `156 strategies from 11 agent(s)`; statuses
  `ELIMINATED 24, ACCUMULATING 39, BLOCKED_ON_DATA 47, OBSERVE 24, CANDIDATE 16,
  GATE 4, FORWARD 2`.
- `python3 tools/strategy_hub.py --check` → `0 errors`.
- Page parse: 105 `/code/` links, **0** pointing at a missing file or a directory,
  51 `no impl`, 0 dead links.
- `python3 tools/hub_code_links.py --write` idempotent on the second run.

Companion report on the blocked rows: `reports/hub_n0_blocked_fix_plan_2026-12-04.md`.
