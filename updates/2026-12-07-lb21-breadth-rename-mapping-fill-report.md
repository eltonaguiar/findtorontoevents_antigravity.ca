# Breadth beats horizon on lb21, rename mapping, and the cron key bug

**Date:** 2026-12-07 (23:25Z)
**Branch:** `d02-strategies-crossref-20261205` (local only, not pushed)
**Scope:** paper only — no orders, no capital

---

## 1. Is a better `lb21` rule possible? Yes — but it is breadth, not a new signal

`reports/forward/lb21_rule_sweep.md` scores **64 pre-declared cells** on the same
point-in-time membership universe and the same scoring as the published check
(clustered t ≥ 2.69, ≥24 trades and clusters, 10 bps round trip):
4 signals (`ret`, `vol_adj`, `resid`, `rev`) × 4 breadths (1, 2, 5, 10) × 2 holds
(21, 63) × market-regime gate on/off.

| signal | top_k | hold | n | mean % | clustered t |
|---|---|---|---|---|---|
| `ret` | 1 | 63 | 371 | 7.22 | 1.79 |
| `ret` | 2 | 63 | 742 | 5.31 | 2.30 |
| `ret` | 5 | 63 | 1855 | 4.84 | 4.10 |
| `ret` | 10 | 63 | 3710 | 4.18 | **5.04** |
| `vol_adj` | 2 | 63 | 742 | 3.18 | 4.48 |
| `rev` | 2 | 63 | 742 | 6.40 | 3.04 |

**The registered spec's problem is concentration, not the 21-bar horizon.** Holding
the signal and the hold fixed, clustered t runs 1.79 → 2.30 → 4.10 → 5.04 as breadth
goes 1 → 2 → 5 → 10 while the mean per trade *falls* (7.22% → 4.18%). A t-statistic
that rises as the per-name edge shrinks is diversification, not better prediction —
and it is monotone across the grid, which is what separates a structural effect from
one lucky cell.

**What this does not license.** The 64 cells are not 64 independent tests: they are
the same trades re-cut by breadth and hold, so 11 passes is one structural signal,
not eleven discoveries. An independence null predicts 0.23 passes, so the pattern is
not chance — but k=10 was still chosen after seeing the grid. The pre-registerable
hypothesis is the *mechanism* (equal-weight breadth on the same signal) and it needs
its own forward clock (24 trades starting after today) before promotion. The first
version of this report called the passes "indistinguishable from luck"; that was
wrong in the other direction and is corrected in `_verdict()` with the reasoning.

**Answer to "can `lb21` leave `UNIVERSE_DEPENDENT`":** not as registered (top-1/top-2),
and not by adding data. As a breadth-10 rule it clears the PIT gate on the same data —
which makes it a candidate to pre-register, not a promotable edge.

## 2. Rename mapping — and a correction to my own earlier finding

An earlier note said rename mapping was "tested and rejected as a lever". **That was
wrong**: the probe ran during quota exhaustion, so the empty responses were an error
body, not missing data. Re-tested properly (see §3 for the classifier fix):

| historical ticker | served by | rows | window |
|---|---|---|---|
| `ABC` | `COR` (mapped) | 5,811 | 2000-07-26 → 2023-08-30 |
| `BLL` | `BALL` (mapped) | 6,912 | — |
| `FBHS` | `FBIN` (mapped) | 1,910 | — |
| `WLTW` | `WTW` (mapped) | 1,516 | — |
| `CTL` | `LUMN` (mapped) | 5,685 | — |
| `UTX`, `SYMC`, `VIAB`, `HRS`, `DWDP` | own symbol | 2,966–6,383 | — |

`data/index_constituents/ticker_renames.json` is a curated table and it is
deliberately narrow: **only same-entity ticker changes are mapped.** An acquisition
is not a rename — holders received cash or the acquirer's stock, so substituting the
acquirer's series would fabricate a return. Rows for `COL`/`GE`, `ALXN`/`AZN`,
`AGN`/`ABBV`, `ATVI`/`MSFT`, `ABMD`/`JNJ`, `XLNX`/`AMD` are recorded with
`same_entity: false` and excluded, so the reasoning is visible rather than implicit.

A mapped series is filed under the **historical** ticker (the symbol the membership
snapshots reference) and clipped to that ticker's membership window, so a successor
that kept trading after the index exit contributes nothing extra.

## 3. Four defects found by running it for real

1. **Quota answered as HTTP 200.** Already fixed earlier today (`BudgetExhausted`);
   this run confirmed it stops the batch instead of recording a verdict.
2. **`[]` treated as an error.** Tiingo renders "no bars" as the literal `[]`; the
   first classifier raised `RuntimeError`, which skipped the rename fallback entirely
   — so `ABC` could never map to `COR`. `[]` is now a real empty result.
3. **Cron has no environment.** The hourly job logged `no TIINGO_API_KEY in env` and
   would have written 40 tickers as FAILED without ever asking. The key existed only
   in the interactive session; nothing on disk defined it. Fixed on both sides:
   `fetch_one_keyed` returns `NOKEY` and the batch aborts without a record, and the
   crontab now sources `~/.config/keyed_source.env` (600 perms, `export …=…` only —
   `~/dbpasses.txt` is free-form text and is NOT shell-safe to source).
4. **Post-hoc clip did nothing** because Tiingo honours the requested window; the
   client-side filter is therefore defence-in-depth against a server that does not,
   and it is what the new regression test pins.

## 4. Fill progress and verdict movement

`reports/forward/keyed_fill_report.md` is now the standing report (baseline recorded
at 22:30Z, deltas on every run):

| metric | at baseline | now | change |
|---|---|---|---|
| priced constituents | 774 | **789** | +15 |
| unpriced ex-members | 435 | **420** | −15 |
| rename-mappable | 11 | **0** | −11 |
| median monthly coverage | 73.8% | **75.9%** | +2.1 |
| worst month | 56.1% | **56.9%** | +0.8 |

Verdicts did not move, and the direction is the predicted one:

| spec | clustered t (before → after) | verdict |
|---|---|---|
| `lb21_top1` | 1.79 → **1.81** | UNIVERSE_DEPENDENT |
| `lb21_top2` | 2.30 → **2.24** | UNIVERSE_DEPENDENT |
| `lb63_top1` | 3.44 → **3.24** | HOLDS_ON_PIT_UNIVERSE |
| `lb63_top2` | 4.68 → **4.62** | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top1` | 3.68 → **3.71** | HOLDS_ON_PIT_UNIVERSE |
| `lb126_top2` | 5.54 → **5.53** | HOLDS_ON_PIT_UNIVERSE |

Filling the delisting hole adds the names that mostly lost (`lb21_top2` 2.30 → 2.24,
`lb63_top1` 3.44 → 3.24). Coverage closes a bias; it does not create an edge.

The fill is **not complete**: 420 names remain and the free tier answers ~30/hour, so
roughly 14 hours of wall clock. The hourly cron now fetches 40 and then re-renders the
report, so `reports/forward/keyed_fill_report.md` stays current without intervention.
Check progress: `tail -3 reports/forward/keyed_fetch.log` and
`python3 tools/keyed_fill_report.py`.

## Verification performed

| Check | Result |
|---|---|
| `pytest tests/test_index_constituents.py tests/test_forward_clock_pit.py -q` | **30 passed** (4 new: quota body, `[]`→rename fallback, missing key, window clip) |
| live rename test under `env -i … /bin/sh -c '. keyed_source.env'` | `ABC → COR`, 5,811 rows, clipped 2000-07-26 → 2023-08-30 |
| cron-like env key propagation | prints `SET`; batch runs without `NOKEY` |
| quota exhaustion mid-batch | `STOP: … out of hourly quota after 17/30`, no record written |
| `pit_universe_check.py` re-run | `rc=0`, verdicts unchanged |
| `lb21_rule_sweep.py` | 64 cells, 32 scored, 11 clear 2.69; `--reuse` re-renders in <1 s instead of 7.5 min |

**PAPER ONLY. No capital, no orders.** Nothing was pushed.
