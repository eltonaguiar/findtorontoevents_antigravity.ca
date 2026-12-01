# Replication pack — variance risk premium work, 2026-12-01

Everything below regenerates from scratch. If a number in a report cannot be reproduced with these
commands, the report is wrong and this file is how you find out.

## 0. Environment

```bash
cd /home/eaguiar2015/findtorontoevents_antigravity.ca
source .venv/bin/activate          # python 3.13
python3 -m pip install -r requirements.txt
python3 -m pip install lightgbm    # only needed for verify_gatekeeper_cv / gatekeeper_leakage_audit
```

Determinism: every script fixes its seeds in-module. `SEED = 7` (gatekeeper CV), `SEED = 11`
(robustness), `SEED = 23` (gate search). No script reads the clock for anything that affects a number;
`varswap_ledger_resolve.py` and `varswap_paper_trade.py` are the two that do, and both take `--asof`.

## 1. Data (gitignored — must be fetched)

| path | contents | how to rebuild |
|---|---|---|
| `data/cache/vol/*_close_1d.csv` | daily closes for ^GSPC, ^VIX, ^VIX3M, SPY, ^SKEW … | first `fetch()` call per ticker downloads from yfinance and caches |
| `data/cache/spx_chain/raw/*.parquet` | **168 real SPX option chains**, 2024-06-03 → 2025-03-13 | `gar-c/OptionData` (Hive-partitioned CBOE scrape). This is the one dataset that is not regenerable from a public API — it is committed to the cache and the credit work depends on it |
| `data/cache/vol/VIX_History.csv`, `VXN_History.csv`, `RVX_History.csv`, `V2TX_History.txt` | exchange history files for the multi-index work | CBOE / STOXX downloads |

The freshness guard (`vrp_forward._check_freshness`) warns if a cached series lags the as-of date by
more than 3 business days. It warns rather than raises so a holiday does not abort a backtest; pass
`strict=True` when a settlement depends on the data.

## 2. Run order

Cheap first, because a failure early invalidates everything after it.

```bash
# --- the two sealed engines -------------------------------------------------
python3 tools/research/vrp_forward.py            # C1-C6 put-spread candidates   -> VRP_FORWARD_2026-11-30.json
python3 tools/research/var_swap_forward.py       # V1-V5 variance swap           -> VAR_SWAP_FORWARD_2026-11-30.json

# --- measurement of costs from real chains ----------------------------------
python3 tools/research/spx_chain_repricing.py    # 168 chains, skew fit          -> SPX_CHAIN_REPRICING_2026-11-30.json
python3 tools/research/varswap_strip_multi.py    # strip cost per market         -> VAR_SWAP_STRIP_MULTI_2026-12-01.json
python3 tools/research/varswap_multi_index.py    # four markets, own B&H         -> VAR_SWAP_MULTI_INDEX_2026-12-01.json

# --- structure comparison and credit ----------------------------------------
python3 tools/research/varswap_structure_compare.py   # var swap vs put spread, 3 credit columns
python3 tools/research/varswap_credit_rebuild.py      # credit distribution over all 168 chains

# --- sizing and robustness ---------------------------------------------------
python3 tools/research/varswap_size_to_tail.py   # equal-drawdown comparison     -> VAR_SWAP_SIZING_2026-12-01.md
python3 tools/research/varswap_robustness.py     # permutation p + deflated Sharpe
python3 tools/research/varswap_gate_search.py    # 11 gates vs the permutation null

# --- ledgers ------------------------------------------------------------------
python3 tools/research/varswap_ledger_resolve.py --selftest    # must print 0.000e+00
python3 tools/research/varswap_ledger_backfill.py              # idempotent; preserves pending lines
python3 tools/research/varswap_paper_trade.py --status         # open 0, closed 0

# --- ML verification (needs MySQL read access) --------------------------------
python3 tools/research/verify_gatekeeper_cv.py        # 0.672 -> 0.6785, logistic 0.6801
python3 tools/research/gatekeeper_leakage_audit.py    # AUC with leakage zeroed
```

Runtimes: the two sealed engines are ~1 min each; the multi-index run is the slowest at ~2-3 min
(it refetches four markets); the gate search is ~1-2 min (2,000 permutations × 11 gates); the
leakage audit is ~4 min (120 model fits).

## 3. Numbers to check against

If these do not match, something upstream changed.

| number | value | source |
|---|---|---|
| months in the variance universe | 238 (2007-01-31 → 2026-10-30) | `var_swap_forward` |
| ungated mean month | 5.411% | `VAR_SWAP_SIZING_2026-12-01.json` |
| ungated Sharpe / additive MDD | 0.586 / −366.21% | same |
| gate permutation p | 0.2449 | `VAR_SWAP_ROBUSTNESS_2026-12-01.json` |
| deflated Sharpe (14 trials) | 0.8452 | same |
| gates surviving Bonferroni | none of 11 | `VAR_SWAP_GATE_SEARCH_2026-12-01.json` |
| median executable/modelled credit | 0.5653 | `VAR_SWAP_CREDIT_REBUILD_2026-12-01.json` |
| swap vs spread at −50% MDD | 8.86% vs 2.06%/yr | `VAR_SWAP_SIZING_2026-12-01.json` |
| gatekeeper CV AUC (pooled, my folds, post-mask-fix) | 0.678 | `GATEKEEPER_CV_VERIFICATION_2026-12-01.json` |
| gatekeeper logistic AUC | 0.679 | same |
| gatekeeper time-ordered 70/30 | 0.62 | same |
| gatekeeper pooled, unmasked vs masked | 0.7057 vs 0.6842 | `GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.json` |
| CRYPTO per-class, unmasked vs masked | 0.758 vs 0.7083 | same |
| per-class gates in production (pre-fix) | 0.5619–0.6299 | `ml_gatekeeper/data/per_class_gates.json` |
| variance gates surviving Bonferroni | none of 11 | `VAR_SWAP_GATE_SEARCH_2026-12-01.json` |

## 4. Invariants a reviewer should try to break

1. **No look-ahead.** Every gate input is observable at the entry close. The one forward-looking
   quantity (`rv_close`) is used only for evaluation. To test: shift any feature forward one month and
   confirm the reported numbers get *worse*, not better.
2. **Own-market benchmark.** Every market is compared with its own buy-and-hold over the identical
   window. Comparing to zero would make any positive Sharpe look like skill.
3. **Additive metrics.** Monthly returns are summed, not compounded, because one month can lose more
   than 100% of posted capital. A compounded equity curve goes negative and the drawdown is undefined.
4. **Pending rows are never marked.** `varswap_ledger_resolve.py` refuses to settle before expiry. The
   238 resolved rows are backfill with `prospective: false` — they are not forward evidence.
5. **Costs are measured, not assumed.** The credit column uses bid for the short leg and ask for the
   wing, i.e. two crossings of the spread, from 168 real chains.

## 5. Known limitations, so nobody has to discover them

- The chain calibration window is nine months (VIX 11.9–38.6, SKEW 128.7–183.1), so the credit ratio is
  a bound. 61.8% of backtest months fall outside that range; predictions are clipped to the measured
  p1/p99.
- `SX5E` strip cost is unmeasurable from free sources (`^STOXX50E` returns no expiries), so it is
  excluded from conclusions rather than assumed.
- No free 2007–2019 SPX chains exist (12 sources tried), so the long backtest is calibrated, not
  measured.
- The paper ledger has zero tickets. The gate is off. There is no forward evidence.

## 6. If you find a bug

Reproduce it with the smallest script above that shows it, then check whether the number it produces
appears in a committed JSON. Two real bugs were caught this way on 2026-12-01 (a credit multiplier
applied as a model-overstatement scale, and a percentile comparing mismatched quantities); both are
documented in `updates/2026-12-01-varswap-credit-rebuild.md`.
