# 2026-12-06 — Stop the silent-revert commits, and gate copy-trading strategies on statistics

Two separate pieces of work, both from the same review: the workflow audit found
the mechanism that has been reverting source files, and the copy-trading question
needed a decision layer rather than another backtest script.

---

## 1. `git add -A` on a stale checkout = silent revert of upstream files

### What was broken

Three automated commits in two days committed a **stale index**:

```
026bbdd934dc  "Prediction market signals ... [skip ci]"   reverts tools/build_forward_clock.py
b2dce5808ccd  "Signal Engine scan ... [skip ci]"           restores it
17e8f8d0c89b  "Gainer scan ... [skip ci]"                  reverts it again
```

All three also stripped `YF_TICKER` out of `tools/forward_tracker.py`, deleted
`tests/test_forward_tracker_cache.py` (13 tests → 11), and carried `.py`, `.yml`
and `.github/scripts/safe_push.sh` changes under a `[skip ci]` *data* message.

The mechanism: the job checks out a tree, runs for a while, then runs

```yaml
git add -A
git commit -m "... [skip ci]"
```

`git add -A` stages every difference between that checkout and HEAD — including
**deletions upstream made while the job was queued**. The commit then applies
those deletions as if the job had made them. Nothing goes red: the workflow
succeeds, and the damage only surfaces when a later job fails to import the
module that was quietly removed.

`forward-ledger-sync` and `forward-benchmark-ledger` were both red for exactly
this reason (`AttributeError: module 'forward_tracker' has no attribute
'load_plan'`) — fixed in #1526, but the generator of the problem was untouched.

### What changed

Three workflows had an unscoped add:

| Workflow | Line | Fix |
|---|---|---|
| `multi-asset-scanner.yml` | 69 | `git add -A -- alpha_engine/data copy_trader_intel/data` (the only dirs the job writes) |
| `master-automation-scheduler.yml` | 341, 392 | `git add -A -- data reports genome 2>/dev/null \|\| true` |
| `battleground-mass-backtest.yml` | 128 | line **removed** — the targeted `git add incubator/... battleground/data/... incubator/config/...` two lines below already stages exactly what the retry needs |

Plus a gate so it cannot come back:

- **`tools/guard_bare_git_add.py`** — scans `.github/workflows/*.y(a)ml` and
  `.github/scripts/*.sh` and exits 1 on `git add -A`, `git add --all`,
  `git add .` with **no pathspec**, or `git commit -a` / `-am`. Scoped forms
  (`git add -A -- data`) pass. Escape hatch: `# guard-bare-git-add: allow <reason>`
  on the line or the line above, so a genuine whole-tree refresh is still
  possible but has to say why.
- **`tools/test_guard_bare_git_add.py`** — 16 unit tests: bare forms flagged,
  scoped forms clean, `--` alone flagged, comment-only lines ignored, allow
  marker honoured only on its own line pair, and a scan of the **real repo**
  asserting zero violations.
- **`.github/workflows/guard-bare-git-add.yml`** — runs the tests + the guard on
  push/PR touching workflows or scripts, daily at 07:17 UTC, and on dispatch.

This complements `tools/guard_ops_workflows.py`, which catches a *landed*
revert by diffing a commit range. The new guard rejects the pattern before the
commit exists.

### Verified

```
$ python3 tools/guard_bare_git_add.py
OK: no bare `git add -A` / `git commit -a` in workflows or scripts.

$ python3 tools/test_guard_bare_git_add.py
Ran 16 tests ... OK
```

The guard was also run against the pre-fix tree states in unit-test fixtures
(`STALE_TREE_BLOCK`, line 11) and correctly flags them.

---

## 2. `tools/copy_trading_validation_gate.py` — a verdict, not a vibe

### What was missing

The repo had the statistics but no decision layer:

- `alpha_engine/anti_overfit_validator.py` — `cpcv_pbo`, `deflated_sharpe`,
  `reality_check_pvalue`, `align_returns_by_period`
- `alpha_engine/deflated_sharpe.py` — an independent DSR implementation
- `tools/cpcv_overfit_detector.py` — a lightweight PBO sidecar

…and nothing that read a ledger and answered *"promote this or not"*.

### What it does

```
python3 tools/copy_trading_validation_gate.py \
    --ledger reports/forward_observations.jsonl \
    --asset-class CRYPTO --n-trials 42 \
    --out reports/validation_gate_forward.json
```

1. **Loads** both ledger schemas in use — `reports/forward_observations.jsonl`
   (`entry_px`/`exit_px`/`side`/`hypothesis_id`) and
   `state/forward_test/ledger.jsonl` (`ret_pct`/`pnl`/`notional_usd`/`strategy`)
   — plus any `.json` list or `{"trades": [...]}` wrapper.
2. **Per-trade metrics**: n, win rate, profit factor, max drawdown,
   per-trade Sharpe, bootstrap P(drawdown ≥ 35%).
3. **Deflated Sharpe** via `anti_overfit_validator.deflated_sharpe`, with an
   explicit trial count (`--n-trials`; defaults to the number of strategies and
   records which it used, because the true count is unknowable).
4. **PBO** over the *real* peer matrix from `align_returns_by_period` — same
   calendar grid, purge/embargo — never synthetic peer columns.
5. **Annualized Sharpe** from the shared period grid, or from the strategy's own
   daily buckets (flat days counted as 0.0) when it is the only variant.
6. **Verdict** per strategy and overall, with every failing reason listed.

Gates: `min_trades=100`, `min_profit_factor=1.30`, `min_dsr=0.95`,
`max_pbo=0.20`, `max_drawdown=0.35` (cumulative return-sum units, ≈ 35% of
capital at 1% risk/trade), `min_annual_sharpe=1.0`, `max_ruin_p=0.05`.
All overridable by flag.

Exit codes: 0 pass · 1 reject · 2 nothing testable (no strategy reached
`min_trades`) · 3 IO error. A single-strategy ledger reports `pbo: null` with a
reason and `insufficient_data` rather than manufacturing a peer to compare
against — a fake pass is worse than an honest "cannot test".

### First run on the live ledger

```
VERDICT: REJECT (PBO=None, 4 strategies)
strategy               n     WR     PF    DSR    aSR   MaxDD         verdict
H-119                438  43.1%  1.31  0.916   0.28  52.26%          reject
    - dsr=0.9163 < 0.95 (multiple-testing haircut)
    - max_drawdown=0.522645 > 0.35
    - annual_sharpe=0.2752 < 1.0
    - bootstrap P(dd>=0.35)=0.5034 > 0.05
H-2026-11-19-02        8  25.0%  4.15  0.632      -   1.84% insufficient_data
H-2026-11-19-07        8  50.0%  0.39  0.015      -   8.51% insufficient_data
H-2026-11-19-01        2   0.0%  0.00      -      -   2.51% insufficient_data
```

The useful part: H-119 has a *positive* profit factor (1.31) and 438 trades, and
still fails — a 0.28 annualized Sharpe with a 52% drawdown and a 50% bootstrap
chance of exceeding the drawdown limit is a coin flip with extra steps.

### Verified

```
$ python3 -m pytest tests/test_copy_trading_validation_gate.py -q
36 passed
```

Coverage includes both ledger schemas, short-side sign handling, fee/notional
math, cost-bps applied only when the ledger has no `cost_model`, the
insufficient-sample path, a genuine edge passing, pure noise rejected by DSR,
`pbo: null` for single-variant ledgers, that sparse trading does not get a
higher annualized Sharpe than dense trading, and all four exit codes.

---

## Known limitations (stated, not hidden)

- **Trial count.** `--n-trials` defaults to the number of ledger strategies.
  The real count is "every variant anyone ever tried", which the ledger cannot
  know. Pass the real number or the DSR is optimistic.
- **Costs.** Ledgers that carry `cost_model` are taken at face value. On a
  ledger with no cost field, pass `--cost-bps`; the default of 0 double-counts
  nothing and under-counts nothing, which is only correct for a pre-costed file.
- **PBO needs variants.** One strategy per ledger means no PBO. Group by
  parameter set or family if you want the test to run.
- **The commit habit itself.** Scoping the add stops the reverts from *these*
  three workflows; any data job still checking out long before it commits can
  revert files it never read. `guard-bare-git-add` makes that pattern visible
  in review, and `guard_ops_workflows` catches the landed result.
