# 13 HEN-TAC ledgers grounded; rigor gates read per asset class (2026-12-06)

Continues `updates/2026-12-06-pick-rigor-gates.md` and
`updates/2026-12-06-hub-single-cluster-t-and-ch-ledger-regeneration.md`.

## 1. The TA/candle family is grounded

`tools/ta_candle_sweep.py` already built one trade dict per fill and wrote them
into `reports/ta_sweep/results.json`, but the hub rows `HEN-TAC-*` shipped only
the aggregate — 13 rows with `n>0` and no ledger, classed `UNGROUNDED_N`.

`tools/hub_ta_ledger_export.py` (new) copies each (class, rule) cell's trades into
`docs/strategy_hub/submissions/hermes-ta-candle-survivors.json` under
`evidence.trades`, re-keyed for `_trade_row()`. Nothing is computed there; the
hub's own render writes `trade_log.csv`.

Two things had to be fixed first:

- **`tools/ta_candle_sweep.py` crashed on its last line.** It imported `scipy`
  solely for `-ppf(0.025/N)` to print the Bonferroni bar, so a machine without
  scipy ran the whole battery (8 s) and died before writing `results.json` — no
  progress, no output. Replaced with `statistics.NormalDist().inv_cdf`, same
  number, no new dependency.
- **Six submission names carry a class suffix** (`mom_12_1_h20_eq`,
  `rsi2_lt10_h5_etf`) that the sweep's rule keys do not have, so a bare-name
  match left 6 rows UNMATCHED. The matcher now strips `_eq`/`_etf`/`_cry`.

### Result

```
13 of 13 row(s) matched, 0 unmatched, 13 drift, 0 structural mismatch
INV-1 UNGROUNDED_N 25 -> 12    ledger 90,490 -> 106,258 rows
```

All 13 stay CANDIDATE and now publish a *clustered* t from 100–3,800 entry-date
clusters:

| row | n | t (clustered) | clusters |
|---|---|---|---|
| HEN-TAC-EQ-RSI2 | 3331 | 4.87 | 2722 |
| HEN-TAC-ETF-RSI2 | 5447 | 3.99 | 3779 |
| HEN-TAC-ETF-MOM12 | 2008 | 5.76 | 1605 |
| HEN-TAC-EQ-MOM12 | 1191 | 6.61 | 1126 |
| HEN-TAC-ETF-MACD | 1658 | 3.22 | 1281 |
| HEN-TAC-EQ-DONCH55 | 483 | 5.08 | 465 |
| HEN-TAC-CRY-MOM12 | 361 | 3.60 | 324 |

### The drift is real and worth reading

Every declared `n` is smaller than the regenerated one (`HEN-TAC-ETF-RSI2`:
888 → 5,447; `HEN-TAC-EQ-RSI2`: 663 → 3,331). The sweep's universe and history
have grown since the submission was compiled, so the aggregate the row shipped
is a stale snapshot of the same rule. The hub records this itself —
`evidence.headline` keeps the declared figure and `ledger_vs_headline` records
the difference — so the page shows both. `--check` treats this as DRIFT, and
only fails on a sign flip or an unusable cell.

### Falsifier gap this exposed

All 13 HEN-TAC rows report `falsifier_state: unparsed`. Their kill switches are
written as prose ("If OOS t does not stay above 3.0 at n>=100"), which
`falsifier_check()` cannot read. So they are grounded and still unguarded: a
promotion ladder reading them has no kill switch. Rewriting those falsifiers into
the machine-evaluable form (`t >= 3.0 at n>=100`) is the next cheap fix.

## 2. Rigor gates, read per asset class

```
rows 292 · HARDENED 4 · BLOCKED 288
```

| class | rows | hardened | no ledger | top blocker | best PSR |
|---|---|---|---|---|---|
| CRYPTO | 49 | 0 | 11 | DRAWDOWN_WITHIN_BUDGET | R6_crypto_rp_mom_top3 (1.000) |
| EQUITY | 49 | 2 | 9 | NO_SYMBOL_DOMINANCE | S1-MIMO (1.000) |
| ETF | 37 | 2 | 4 | NO_SYMBOL_DOMINANCE | HERMES-ETF-MOM126-T3 (1.000) |
| BOND | 34 | 0 | 0 | NO_SYMBOL_DOMINANCE | CH-C3 (0.983) |
| FOREX | 31 | 0 | 9 | PSR_GT_HURDLE | HERMES-02 (0.999) |
| COMMODITY | 24 | 0 | 5 | NO_SYMBOL_DOMINANCE | HERMES-N03 (1.000) |
| FUTURES | 21 | 0 | 5 | NO_SYMBOL_DOMINANCE | HERMES-N04 (1.000) |
| PENNY | 16 | 0 | 10 | PSR_GT_HURDLE | PC-11 (1.000) |
| OPTIONS | 16 | 0 | 9 | NO_SYMBOL_DOMINANCE | OPTIONS_VXX_CONTANGO_TREND (0.973) |
| MEMECOIN | 15 | 0 | 8 | NO_SYMBOL_DOMINANCE | R13_meme_rev (1.000) |

The four that pass every computable gate are all EQUITY/ETF: `EQ-04`, `E1-MIMO`,
`HEN-TAC-EQ-VCP` and `ETF_MOM_126_3_42_21`.

What the class split actually says:

- **CRYPTO: 0 of 49.** Drawdown is the blocker, not significance — 29 rows exceed
  a −50% realised drawdown (`CR-01` −91.7%, `CR-05` −83.6%, `BH-BTC` −72.6%).
  A high PSR on a book that halves repeatedly is not a viable pick.
- **FOREX: 0 of 31.** PSR is the blocker: lots of very large samples with a
  per-trade mean close enough to zero, and several drawdowns over −70%
  (`FX-05` −99.1%). This is the classic FX pattern — 3,000 trades, no effect.
- **BOND: 0 of 34 despite zero ungrounded rows.** Every bond row has a ledger, and
  none clears symbol concentration: 5 instruments means one of them always
  carries >50% of trades. Either the concentration cap is wrong for bond books or
  bond rows need a different denominator (duration buckets, not tickers). That is
  a design question, not a data gap — flagged, not silently passed.
- **PENNY: 10 of 16 rows have no ledger at all.** `PC-11` shows PSR 1.000 on a
  sample that no admissible ledger supports; the number is meaningless until the
  ledger exists.

## 3. Not done, deliberately

- No status was changed by the gates. They measure; the ladder decides.
- `HAS_LEDGER` still fails 70 rows and `STAMPS_PRESENT` 30 (7,318 trades with no
  `entry_utc`). Those are data-side work, family by family:
  `tools/harvest_results_repro.py` (6 HRV rows), `scripts/pc01_pc11_measure.py`
  (2), `tools/etf_momentum_sweep.py` (1), `tools/hub_variation_lab.py` (1),
  `tools/registry_measure.py` (1), and `HERMES-02-RULE` which has no `code_path`
  at all (demote to `n=0`/OBSERVE rather than synthesise).
- The gates stay a report. Arming `--check` now means CI red on 288 rows.
