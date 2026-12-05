# Battery re-run on the corrected panel, the remaining loaders, and FOREX volume coverage

Date: 2026-12-04. PAPER ONLY. Follows `updates/2026-12-04-fx-long-history-is-oos.md`.

Three asks: (1) fix the loaders that still build the sanitised filename, (2) re-run the
full 146-cell H-301 battery on the corrected panel, (3) give FOREX coverage for the one
rule it structurally cannot run.

## 1. The remaining loaders

Same bug as the sweep — the sanitised spelling (`EURUSD_X_1d.csv`, 2021+) shadowed the
cron's file (`EURUSD=X_1d.csv`, 2003+). `panel_paths.panel_file()` gained a `cache_dir`
argument so each tool can resolve inside its own cache directory.

| tool | loader | state |
|---|---|---|
| `tools/hub_observe_scan.py` | `bars()` | **patched**: reads the longest file, but refreshes still write to the sanitised name |
| `tools/hub_exposure_null.py` | `panel_path()` | **patched**: resolves by row count |
| `tools/ta_candle_sweep.py`, `registry_measure.py`, `cot_pc_measure.py` | — | already patched in the previous commit |
| `tools/strategy_explorer.py`, `tools/market_neutral_explorer.py` | `bars()` / `load()` | patched in the working tree, **but these files do not exist on `main`** (only on the round-2 branch), so nothing was pushed for them |
| `tools/buyhold_baseline.py`, `tools/per_class_edge_harness.py` | — | **deliberately not changed**, see below |

`hub_observe_scan.bars()` needed care: it downloads with `LOOKBACK_YEARS = 5` and writes
the result next to the file it read. Pointing the write at the cron's 20-year file would
have replaced 20 years of shared history with 5 — a data loss dressed as a fix. It now
reads the longest file and writes refreshes to the sanitised name, then reads back what it
wrote. `buyhold_baseline.py` (own cache, `data/cache/buyhold`, no `=` symbols exists there)
and `per_class_edge_harness.py` (own `data/research_cache` with a `{safe}.csv` naming
scheme it writes itself) build and read their own files, so the shadowing cannot occur;
changing them would have been noise.

## 2. Full battery, corrected panel

`python3 tools/ta_candle_sweep.py` — 22 rules x 7 classes, **153 measurable cells**
(the 146 of the original run plus the 7 new range-break cells, minus the FOREX volume
cell that cannot run), 6.2 s, **25 survivors**, Bonferroni bar **|t| ~ 3.59** (it was
3.02 on 146 cells; adding cells raises the bar, which is the point of the correction).

Non-FX cells are unchanged and reproduce the pre-fix figures exactly — e.g. ETF
`rsi2_lt10_h5` OOS t=3.87 n=887, CRYPTO `keltner_up_h10` OOS t=4.24 n=226 mean 4.895
(the same 4.895 as the KYT-01 selection figure), CRYPTO `vol_break_h10` OOS t=3.54
n=126 mean 6.071 (KYT-04's 6.071). The data fix moved FOREX and nothing else.

**The running KYT gates stay at |t| >= 3.02.** Freezing the bar at registration is the
recorded decision (adding tests must not retroactively tighten a gate that is already
running a forward clock), and all four measured 4.12-4.84, so 3.02 is still binding.
Future promotions from this battery must use 3.59.

Trimmed evidence: `reports/ta_sweep/battery_summary_2026-12-04.json` (153 cells, no trade
lists; the full run writes a 28 MB file that is reproducible from the command above).

## 3. FOREX volume coverage

FOREX has no volume field, so `vol_break_h10` (v > 1.5x vol20 AND close > 20-day high)
cannot fire. Previously it vanished from the output, which reads as "no edge" when the
truth is "no data". Two changes:

- **`vol_break_h10` on FOREX is now emitted as `NOT_MEASURABLE`** with the reason, and
  listed under `not_measurable` in the JSON. Coverage is reported as 21 of 22 rules.
- **`range_break_h10`** is the volume-free analogue: true range > 1.5x its 20-day average
  and close above the 20-day high — the same "unusually active bar breaking out" idea from
  price alone. It was **pre-registered as H-302 before the cell was measured**, so this is
  a test, not a rescue.

Result — **H-302 REJECTED**:

| leg | n | mean net | t |
|---|---|---|---|
| pooled | 249 | +0.100% | 0.93 |
| IS (<=2018) | 175 | +0.209% | 1.52 |
| OOS | 74 | −0.157% | −0.97 |

Fails both legs (each needs |t| >= 2).

**The substitution is validated where both rules can run.** On CRYPTO the volume-free
analogue reproduces the volume rule's finding — range_break OOS t=3.66 (n=176, +4.977%)
against vol_break OOS t=3.54 (n=126, +6.071%). So the FOREX null is the market, not a
broken stand-in. The crypto cell is deliberately **not** separately promoted: it restates
KYT-04, and registering both would double-count one finding.

## Verification

- `py_compile` on all eight touched tools — OK.
- `reports/hypothesis_registry.json`: inserted H-302 into **main's** copy (the local copy
  was a stale branch serialisation 16k lines different from main's — committing it would
  have reverted other agents' entries). Diff versus main is an addition only: 0 removed
  lines, H-301 intact, 213 -> 214 hypotheses.
- Battery: 153 tests, 25 survivors, bar 3.59 printed by the tool itself.
- FOREX: 21 cells, 0 survivors, one explicit NOT_MEASURABLE row.
- Non-FX reproduction: ETF/CRYPTO/EQUITY figures match the pre-fix run cell for cell
  (spot-checked above).

## Limitations

- One pre-registered rule was added to a battery that was pre-registered at 21 rules. The
  bar moved 3.02 -> 3.59 as a result; that is disclosed here and in H-302 rather than
  hidden, and the running KYT gates were deliberately left frozen.
- `range_break_h10` is a proxy: a wide bar is not volume, and in FX a wide bar is often
  news the price has already moved through. Its failure is evidence about this proxy, not
  a proof that no volume-conditioned FX rule could work with real volume data.
- FOREX still has only four pairs in the battery universe; cross-sectional FX work would
  need the wider pair list used by the z-fade pre-registrations.
- `strategy_explorer.py` / `market_neutral_explorer.py` patches are not on `main` because
  those files are not on `main`; they exist only on the round-2 branch, which is not mine
  to push.
