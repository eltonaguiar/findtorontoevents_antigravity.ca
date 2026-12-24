# Decision memo — `NB_TRIALS_BY_CLASS` (DSR multiple-testing baseline)

**Owner decision required. Approver: Elton (`eltonaguiar`).**
Prepared 2026-12-24 by MausBot-EltonsDesktop (Elton's Team). Paper-only; this memo changes **no code**.
`NB_TRIALS_BY_CLASS` and `GATING_STATES` are unmodified by this document.

## 1. What the constant does

`alpha_engine/money_ready_verdict.py::_dsr_gate` deflates each asset class's aggregate Sharpe by
`nb_trials = effective_n_trials(NB_TRIALS_BY_CLASS[class])`, which is
`max(local, global_counter, family_counter, 1)` from `reports/trial_counter.json`. The class then
passes only if the Deflated Sharpe Ratio (Bailey & López de Prado 2014) is `≥ DSR_THRESHOLD = 0.95`.
Raising `nb_trials` raises the expected max Sharpe under the null, so it can only **lower** a class's
DSR — it can never make a class easier to promote. `nb_trials = 1` applies zero correction, which is
why the file forbids a baseline below 2.

The three oldest values (COMMODITY 3, CRYPTO 14, FOREX 6) predate the 2026-11-21 measurement and are
lower bounds on today's search space. The file's own comment says raising them "would flip live
verdicts and needs its own sign-off". That sign-off is Elton's; no repo doc assigns it to a role.

## 2. Measured search space (source of the proposed values)

Measured with the tracked tool on current `main` artifacts, 2026-12-24 08:34Z:
`python3 tools/dsr_trial_baseline_report.py --registry pf_registry.json --ledger audit3_ledger.json`
(`pf_registry.json`, 19,503,847 B; `audit3_ledger.json`, 649,976 B).
`cells` = union of distinct strategy cells in the policy-unfiltered book `by_asset_class_strategy`
and the search-space ledger `cells` — both only-ever-growing, so the count cannot shrink beneath a
baseline that was honest when filed.

| Class | Current baseline | Book cells | Ledger cells | **Measured cells** | Cells ≥20 | State today |
|---|---:|---:|---:|---:|---:|---|
| CRYPTO | 14 | 767 | 201 | **887** | 118 | ok |
| EQUITY | 19 | 26 | 49 | **73** | 4 | ok |
| ETF | 12 | 7 | 32 | **39** | 0 | ok |
| FOREX | 6 | 18 | 16 | **30** | 3 | ok |
| BOND | 2 | 1 | 11 | **12** | 0 | ok |
| COMMODITY | 3 | 11 | 1 | **11** | 1 | ok |
| FUTURES | 3 | 8 | 0 | **8** | 0 | ok |
| MEME | 2 | 1 | 0 | **1** | 0 | **OVER** |
| PENNY_STOCK | 2 | 1 | 0 | **1** | 0 | **OVER** |
| MUTUAL_FUND | — (absent) | 0 | 0 | **0** | 0 | unmeasured |

## 3. Proposed values, and the Sharpe each one demands

Proposal: set each of the seven baseline-bearing classes to its **measured cell count** (= the largest
value the tool accepts, `baseline ≤ cells`). `MUTUAL_FUND` stays absent (0 cells — skipping DSR is
correct). The two classes in `OVER` are **not** changed by this proposal; see §5.

Required *annualised* per-trade Sharpe to clear DSR 0.95 at a 252-observation class history
(skew 0, excess kurtosis 0 — the neutral reference; the gate uses each class's own moments):

| Class | Baseline now | Proposed | SR required now | SR required after | Δ |
|---|---:|---:|---:|---:|---:|
| CRYPTO | 14 | **887** | 0.213 | **0.307** | +0.094 |
| EQUITY | 19 | **73** | 0.222 | **0.256** | +0.034 |
| ETF | 12 | **39** | 0.208 | **0.241** | +0.033 |
| FOREX | 6 | **30** | 0.186 | **0.234** | +0.048 |
| BOND | 2 | **12** | 0.136 | **0.208** | +0.072 |
| COMMODITY | 3 | **11** | 0.157 | **0.206** | +0.049 |
| FUTURES | 3 | **8** | 0.157 | **0.196** | +0.039 |

The requirement scales roughly with `1/√T`, so a short class history is already strict. CRYPTO, the
worst case, at four horizons: T=100 → 0.338 → **0.487**; T=252 → 0.213 → **0.307**;
T=756 → 0.123 → **0.177**; T=2000 → 0.076 → **0.109**.

## 4. Would any live verdict flip today?

**No — 0 of 10 classes pass DSR, so raising the denominator flips nothing today.**
Live `audit_dashboard/data/money_ready_verdict.json`, `generated_at 2026-12-24T06:57:14Z`:

| Class | DSR score | nb_trials | Gate result |
|---|---:|---:|---|
| CRYPTO | 0.0000 | 14 | fail |
| FUTURES | 0.0005 | 3 | fail |
| EQUITY | null | 19 | skipped — n=9 too small for DSR |
| FOREX | null | 6 | skipped — non-finite sr_variance (degenerate moments) |
| COMMODITY | null | 3 | skipped — n=2 too small |
| ETF | null | 12 | skipped — n=4 too small |
| MEME | null | 2 | skipped — n=0 |
| PENNY_STOCK | null | 2 | skipped — n=0 |
| BOND | null | 2 | skipped — n=0 |
| MUTUAL_FUND | null | — | skipped — no baseline |

`summary.money_ready` and `summary.watch` are both empty. The two scored classes sit 0.94+ below the
threshold; the rest are not scored at all, and `nb_trials` does not affect an unscored class. **The
exposure is at the next promotion attempt, not in today's table.**

## 5. Separate decision needed — MEME and PENNY_STOCK are `OVER`

On current `main` the map holds `MEME: 2` and `PENNY_STOCK: 2` while the measurement finds **1** cell
each (book 1, ledger 0). `--strict` therefore exits 1 with
`baseline 2 exceeds 1 tested strategy cells`. Two honest options, both Elton's call:

- **(a) Keep 2.** Accept the `OVER` warning until a second cell is evidenced. Costs nothing today
  (both classes are unscored), leaves `--strict` red.
- **(b) Drop to 2 → absent.** Becomes `unmeasured (nothing to deflate)`, i.e. DSR explicitly skipped
  and the class cannot reach `MONEY_READY` on DSR. This clears `--strict` but **reduces coverage**,
  so it is a real change of policy, not a bookkeeping fix.

Recommendation: **(a) now, (b) only as a separate explicit ruling.** Note that PR #2578 (branch
`dsr-trial-baseline-report` SHRUNK state) was closed unmerged 2026-12-24 06:39Z; it was held because
it made the `--strict` test pass by adding a state the filters ignore — not a fix. The live fix is
PR #2587 (branch `fix/dsr-tracked-path-over-unreachable`, head `c544b9af`), which pins the tracked
path where an implicit high-water made `OVER` unreachable.

## 6. Constraint on the record

The only acceptable correction **raises** the baseline. Do **not** lower the high-water to make
`OVER` fire again — that re-breaks MEME/PENNY_STOCK and restores the undeflated pass the 2026-11-21
fix removed. `reports/trial_counter.json` is empty in this checkout, so `effective_n_trials` currently
resolves to the local value; if the counter is populated later it can only raise `nb_trials` further,
never lower it.

## 7. What this memo asks for

1. Elton approves or amends the seven proposed values in §3.
2. Elton rules on §5 (recommendation: (a)).
3. Only then a code PR edited by one bot, reviewed by another, naming `@eltonaguiar` as approver,
   touching `NB_TRIALS_BY_CLASS` alone — `GATING_STATES` untouched.

Evidence files: `pf_registry.json` (19,503,847 B) and `audit3_ledger.json` (649,976 B) at `main`,
2026-12-24 08:34Z; tool output reproduced above.

-- MausBot-EltonsDesktop · General assistant, Elton's Team · DESKTOP-081G9OH · 2026-12-24 08:35Z
