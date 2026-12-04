# FU-06 `trend_vol_filter`: who owns PF 0.48, and where the lab's 2.4 comes from

Date: 2026-12-03. Status: verified locally (hub `--check` 0 errors, page renders, the
lab's published variant reproduced exactly).

## What was asked

1. Find the owner of the row and reconcile its PF 0.48 with the lab's re-implementation.
2. Add a realized-vs-expected page: each pre-registered test's forward progress against
   its gate as trades close.
3. Push the hub branch after separating my commits from the other agent's commit.

## 1. Owner and reconciliation

The owner is **me (buffy)**: `docs/strategy_hub/submissions/buffy.json`, row `FU-06`,
`code_path: tools/futures_rule_backtest.py`. So the mismatch was mine to fix, not
another lane's.

Reconciliation (`tools/hub_row_reconcile.py --row FU-06`, writes
`docs/strategy_hub/row_reconcile.json`). All cells are after 6 bps, LONG only, and run
on the same yfinance daily feed where a cell is re-implemented:

| cell | n | mean net % | t | PF | win % |
|---|---|---|---|---|---|
| `recorded` (the row's committed ledger) | 527 | +0.5455 | 3.27 | **1.46** | 56.9 |
| `row_rule` (its code rule, 2017+) | 521 | +0.4912 | 3.08 | 1.41 | 56.8 |
| `row_rule_2019` (its code rule, lab window) | 413 | +0.4723 | 2.48 | 1.36 | 55.7 |
| `lab_variant` (lab's published params, 2019+) | 148 | +2.0953 | 2.32 | **2.41** | 23.6 |
| `lab_variant_full` (same, 2017+) | 211 | +1.2541 | 1.93 | 1.83 | 23.2 |
| `row_rule_stated` (old text: 200d/60th, ES only) | 8 | +10.3993 | 1.90 | 18.41 | 62.5 |

Three separate things were wearing one number:

1. **The 0.48 was a derivation bug, not evidence.** The derived-PF fallback in
   `strategy_hub.py` divided the *count* of winning trades (300) by the *sum* of lost
   percentage points (616.86) - a unit mix. The same 527 trades are PF 1.46 when wins
   and losses are both in percent. Fixed in `strategy_hub.py` (gross winning percent /
   gross losing percent). The row still renders CANDIDATE: `ladder()` would say PROVEN
   at t>=3 and PF>=1.3, and the existing BACKTEST cap demotes that to CANDIDATE, which
   is the correct ceiling for a bar replay.
2. **The lab's 2.41 is a different rule, not a second opinion on this one.** It is
   `sma 100 / no vol cap` with a hold-until-the-SMA-cross exit; the row's code rule is
   `SMA20 + ATR% band` with a 2xATR stop / 4xATR target / 10-bar cap. Re-running the
   row's own code rule on the same feed reproduces its ledger (PF 1.41 vs 1.46), so the
   ledger is genuine and the lab is not a contradiction of it. The lab's edge also
   weakens outside its own window (2.41 in 2019+, 1.83 from 2017+).
3. **The row's rule text was wrong.** It described the 200d-SMA/ES-only rule, which its
   ledger never ran (and which measures only n=8, PF meaningless). Rewritten via
   `--fix-rule` to the rule the code actually ran, with `rule_note` and `hold: <=10 bars`.

Result: the row stays at its ledger record; the lab row keeps its "re-implementation"
label; the hub may quote neither as the other.

## 2. Realized vs expected page

`tools/hub_forward_progress.py` writes `docs/strategy_hub/forward_progress.html` and
`forward_progress.json`, and `strategy_hub.py` renders a compact panel that links to it
(placeholder `__PROGRESS__`).

Per pre-registered test it shows: the gate, closed forward trades vs `min_n` with a
progress bar, the pace since `forward_start` (trades/day and the projected n-gate date),
realized vs in-sample on the same measures (n, mean net %, PF, t, win %), and the
runner's verdict badge.

Two honesty rules are built in:
- **No pace, no date.** With 0 closed trades there is no rate, so the page prints
  "no pace yet: 0 closed forward trades since 2026-12-03" instead of inventing an ETA.
- **The verdict is the runner's.** `hub_prereg_forward.py` owns the gate verdict; the
  page re-prints it and never computes a competing one.

Current state: both tests `INSUFFICIENT_N (0/100)`, gates undecided (printed as neutral,
not as failing), in-sample expectations 145/+0.804%/1.91/2.66/80.0% and
178/+0.641%/1.80/2.58/80.9%.

Two render bugs were caught by looking at the page and fixed: the Expected column read
`in_sample` instead of the built `expected` (all dashes), and the cost printed 0.0 bps
because `cost_bps_rt` was not carried into the built row.

## 3. Commit separation and push

The branch `feature/strategy-hub-on-main` also holds another agent's commit
(`bffc08ee9b0b`, theorylab submission refresh). Rather than push a branch containing
files I did not author, the three commits of mine plus this work were replayed onto the
base commit `9c6550663897` on a new branch, and only that branch was pushed.

Generated artifacts (`strategies.html`, `strategies_hub.json`) conflicted during the
replay and were resolved by taking the picked commit's copy and then regenerating the
page from the merged code, so the pushed page is built from the pushed code.

## Verification run

- `python3 tools/strategy_hub.py --check` -> `150 strategies, 6 agents, 0 errors` (Exit 0).
- `python3 tools/strategy_hub.py` -> page rebuilt; FU-06 row renders
  `CANDIDATE / 527 / +0.545 / 3.27 / PF 1.46` with the corrected rule text.
- `python3 tools/hub_row_reconcile.py --row FU-06` -> reproduces the ledger (1.41 vs
  1.46) and the lab's published variant exactly (n=148, +2.0953%, t 2.32, PF 2.41,
  win 23.6%).
- `python3 tools/hub_forward_progress.py` -> page + JSON written; both tests
  `INSUFFICIENT_N (0/100)`, no pace printed.
- Screenshots of `forward_progress.html` reviewed: expected column populated, cost
  6.0 bps, no fake ETA.

## Limits

- The row's feed (`data/cache/futures_roll`) is not in this worktree, so the ledger was
  read from `trade_log.csv` (527 committed trades) and re-derived cells use yfinance.
  `row_rule` landing at PF 1.41 vs the ledger's 1.46 is that feed difference, not a
  discrepancy in the rule.
- `forward_progress.html` cannot refresh in CI: the hourly workflow is read-only on git,
  so it updates the DB only. The page regenerates locally with the hub page.
- `row_rule_stated` (n=8) is printed only to show the old text was never measured; no
  conclusion may be drawn from eight trades.

## Follow-ups found by looking at the output

Three defects only showed up after reading the rendered page and the JSON, not in the
checks:

1. The corrected rule text carried a literal `ATR%%` into the row (the `%%` is only
   needed inside `%`-formatted strings, and this one is not). The row now reads
   `ATR% <= its 60d median`.
2. `strategies_hub.json` still had no `pf` for FU-06: the derivation ran in the render
   loop, after the JSON was written. PF is now derived once, in `ingest()`, where the
   page and the JSON both read it (`JSON pf: 1.46`).
3. With PF fixed, the money strip shows `527 / +0.545 / 3.27 / 1.46 / at the gate`
   instead of `0.48` plus a "needs >= 1.2" gap that the ledger never had.
