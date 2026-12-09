# Strategy review fixes — 2026-12-09 (cycle 87)

> **Superseded:** Anchor values recorded before 2026-12-09 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority.

## The published hub was frozen by an anchor the pipeline could never reproduce

**Symptom.** `docs/strategy_hub/strategies_hub.json` on `origin/main` still carries
`generated_at 2026-12-08T12:15:39Z` — 12 hours stale — although the strategy-exploration
runs in between concluded `success` (run `48222099705`, head `f44ad5d482a8`, 03:35Z→04:24Z).

**What the run actually did.** The regen itself was healthy: `tools/strategy_hub.py` exited 0,
wrote `296 strategies from 52 agent(s)` and republished all seven class panels
(`BTC-USD, ES_F, EURUSD_X, GLD, IWC, SPY, TLT`). Then the gate step refused it:

```
PC-09 | MISMATCH | Stored Bench 9.4 | BEATS_BENCHMARK | Expected Bench 10.7 | BEATS_BENCHMARK
##[warning]anchor gate failed — restoring canonical hub artifacts from HEAD
Restore verified — hub canonical again; stale hub excluded from this run's commit
```

So the hub was restored from HEAD and excluded from the commit: the board cannot move while
`tools/ci_anchor_gate.py` pins a value the pipeline does not produce. Cycle 86 fixed the
previous freeze (a fail-closed class-panel gate on `ES=F`/`IWC`); this is the same freeze
with a different cause, and it surfaced only after that fix let the regen run to completion.

**Root cause: one class panel changed price BASIS.** PC-09 is a PENNY row benchmarked against
`IWC` (micro-cap buy-and-hold). yfinance serves two different series for the same ticker:

| basis | fetch | IWC close 2005-08-16 | annualised over the row's own window 2009-12-28..2026-01-30 |
|---|---|---|---|
| dividend-adjusted (total return) | `auto_adjust=True` | 39.467827 | **10.72 %/yr** |
| price-only | `auto_adjust=False` | 49.84 | **9.41 %/yr** |

The class-panel refresh that feeds every regen (`tools/cron_explore_strategies.py`) fetches
`auto_adjust=False` — price-only — and **every other published class panel is price-only**
(SPY 43.9375 on 1993-01-29, TLT 81.52 on 2002-07-30, GLD 44.38 on 2004-11-18, ES_F, EURUSD,
BTC). Every strategy's own return is measured on the same price-only closes. The one
exception was `docs/strategy_hub/class_benchmarks/IWC_1d.csv`, rebuilt on 2026-12-08 from a
local fetch that used the adjusted series, and the PC-09 anchor (10.7) was pinned to it. The
pipeline has been producing 9.4 ever since; the anchor gate has been refusing it ever since.

**Reproduce (both numbers, one command each):**

```
python -c "import yfinance as yf, datetime as d; s=yf.download('IWC',period='max',auto_adjust=False)['Close']; print(s.loc['2009-12-28'], s.loc['2026-01-30'])"
# 39.29 -> 165.78  =>  ((165.78/39.29)**(365.25/5877)-1)*100 = 9.41  price-only
# auto_adjust=True reads 32.21 -> 165.78 => 10.72  dividend-adjusted
```

**Fix (this commit).**

1. `docs/strategy_hub/class_benchmarks/IWC_1d.csv` re-published **price-only** — the basis of
   the other six panels and of the fetch path.
2. `tools/ci_anchor_gate.py`: PC-09 anchor `10.7 → 9.4`, `AUTHORITY_CHANGED 2026-12-08 → 2026-12-09`,
   with the basis arithmetic recorded in the comment so the next reader can recompute it.
   The verdict does not turn on the basis: PC-09's 11.2 %/yr BEATS under both (excess
   +1.8 pp price-only, +0.5 pp adjusted); only the published benchmark figure moves, by
   -1.3 pp/yr ≈ IWC's dividend yield.
3. `tools/anchor_canon.pin.json` moved with it (the pin/test ratchet stays closed).
4. **Durable guard:** `tools/check_class_panel_pins.json` pins each published panel's first
   date and first close; `tools/check_class_panel_pins.py` fails when a panel's first bar
   moves (a basis change always moves the FIRST bar, never only the middle) or when a new
   unpinned panel appears. `tests/test_class_panel_pins.py` proves it both ways. Wired into
   `.github/workflows/strategy-exploration.yml` **before** the regen, so a basis change costs
   one second instead of a 30-minute regen and a restored hub.
5. The fetch now writes `data/cache/hub_scan/PANEL_BASIS.json` next to the panels and
   `tools/strategy_hub.py` publishes that basis into `class_benchmarks.<CLASS>.basis`
   (`price_only_close (auto_adjust=False; dividends excluded)` today), so the basis travels
   with the verdict instead of living in a rebuilder's memory.

**Local end-to-end proof.** Full regen in a clean worktree of `origin/main` with price-only
panels: `296 strategies`, and the anchor gate reads

```
HERMES-N07 | OK | 8.6 | LAGS_BENCHMARK
PC-09      | OK | 9.4 | BEATS_BENCHMARK
BOND_TLT_TREND | OK | -0.1 | BEATS_BENCHMARK
ETF-SWEEP-1    | OK | 9.0 | BEATS_BENCHMARK
```

i.e. 4/4 anchors and the hub is publishable. (`--check-evidence-regression` exits 1 on this
Windows host with `cannot read the baseline hub (HEAD: [WinError 5] Access is denied)` — a
local git-invocation defect, not a data one; the same flag set passes in the CI run.)

**Also unblocked by the same run.** The regen carried cycle-83's `legs[]` work and cycle-85's
`dsr_gate` mint: the produced hub carries `evidence.dsr_gate` on KYT-04 and
HEN-TAC-CRY-VOLBRK and `evidence.multi_leg` on the 4 pair rows — closing cycle 86's items
(p) and (q) as soon as a run publishes.

**Test changes that follow the canon.** `tests/test_anchor_canon_prose.py` hardcoded the
previous canon (10.7 / `2026-12-08`) in three places — updated. Its
`test_every_historical_anchor_log_carries_the_superseded_notice` required the *current*
`AUTHORITY_CHANGED` in every historical log, which would force every future canon move to
rewrite 20+ historical logs with a date they were not written under; it now requires each log
to date its own supersession (`before <date>`), which is what the notice actually claims.
