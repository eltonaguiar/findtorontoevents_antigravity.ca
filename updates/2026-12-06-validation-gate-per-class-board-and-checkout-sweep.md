# Validation gate: per-asset-class verdict board, dashboard flagging, and the blanket-checkout sweep

Date: 2026-12-06
Scope: `tools/copy_trading_validation_gate.py`, `audit_dashboard/`, `tools/guard_bare_git_add.py`,
six workflow files, plus one generated board.

## 1. What was missing

The validation gate (`tools/copy_trading_validation_gate.py`, added earlier today) could only be
run against one ledger and one optional `--asset-class` at a time. Two gaps followed from that:

- **No board.** The forward ledger carries three asset classes (CRYPTO 456 rows, ETF 19,
  COMMODITY 2). Running the gate per class by hand produced three separate JSON reports and no
  single artifact anyone could read, so the honest answer to "is any class viable?" stayed in
  terminal output.
- **No consequence.** Nothing on `/audit` consumed the gate, so a failing class could coexist with
  a dashboard that never mentioned it. The audit page reported aggregate PF while the forward
  ledgers were failing their promotion gates.

Separately, the earlier silent-revert work fixed `git add -A` in three workflows and added a guard
for that pattern. It missed the other half of the same incident.

## 2. What changed

### 2.1 `--by-asset-class` board mode

`run_gate_by_class()` groups the ledger by `asset_class` and runs the full gate once per class
(same thresholds, same honest handling of PBO: `null` + a written reason rather than fabricated
peer columns). The board verdict is the **worst** class verdict, so a class with six trades is
never carried by a class with four hundred.

**Multiple testing.** The forward ledger collapses CRYPTO into a single hypothesis key (`H-119`).
Counting ledger keys would give `n_trials = 1`, which makes the Deflated Sharpe Ratio flattering
(DSR 0.916 for H-119). `--by-asset-class` therefore defaults to `--trials-policy estimate`, which
uses the per-class distinct-variant counts recorded in the 2026-12-05 audit review
(`CLASS_TRIAL_ESTIMATES`, CRYPTO 49). Under that count H-119's DSR is **0.565**, and the class is
correctly rejected. `--trials-policy observed` reproduces the flattering number, and `--n-trials`
still overrides both. The policy used is written into the board JSON (`trials_policy`,
`n_trials_source`) so no reader has to guess which haircut was applied.

New CLI:

```
python3 tools/copy_trading_validation_gate.py \
  --ledger reports/forward_observations.jsonl \
  --by-asset-class \
  --out-board audit_dashboard/data/validation_gate_by_class.json
```

Exit codes are unchanged in meaning: 0 all tested classes pass, 1 a class fails, 2 nothing
testable, 3 usage/IO.

### 2.2 Live board (2026-12-06, current forward ledger)

| Class | Rows | Strategies | Trials | Verdict |
|---|---|---|---|---|
| COMMODITY | 2 | 1 | 24 | insufficient_data |
| CRYPTO | 456 | 4 | 49 | **reject** |
| ETF | 19 | 2 | 37 | insufficient_data |

CRYPTO `H-119` (n=438) fails four gates at once: DSR 0.565 < 0.95, max drawdown 52.3% > 35%,
annualised Sharpe 0.275 < 1.0, and bootstrap P(drawdown ≥ 35%) = 0.503 > 0.05. The other six
flagged strategies are all under the 100-trade minimum. This is the first per-class evidence that
the forward book is not promotable in any class, not just the aggregate.

### 2.3 Wired into the audit workflow and dashboard

- `.github/workflows/audit-dashboard.yml`: new step **"Run validation gate by asset class"**
  (after the anti-overfit sidecar, before the research sidecars). Non-fatal by design — a failed
  gate is a *finding*, not a pipeline error. If the forward ledger is absent on the checkout it
  writes an explicit empty board marked `insufficient_data` rather than silently passing.
- `audit_dashboard/data/validation_gate_by_class.json` added to the workflow's commit list, and the
  existing `data/*.json` FTP glob publishes it to all three sites.
- `audit_dashboard/validation_gate.html`: new read-only board page (`/audit/validation_gate.html`),
  registered in the three per-site page lists in the workflow and in `tools/deploy_audit_files.py`.
- `audit_dashboard/template.html`: new "🚦 Validation Gate — per asset class" panel. It names each
  failing strategy and its reasons, and **auto-expands when the board verdict is `reject`** so the
  failure cannot sit collapsed behind a summary row.

### 2.4 The sweep: blanket conflict-recovery checkouts

The remaining silent-revert vector was not `git add -A` (the guard already caught that) but its
partner in three workflows:

```
git checkout --theirs -- alpha_engine/data/   # pull origin's whole directory
git add alpha_engine/data/                    # stage it
```

Two of those jobs do not write `alpha_engine/data` at all — the block was copy-pasted. Checking out
origin's whole copy of a shared directory and staging it publishes a stale snapshot of files other
workflows own, which is exactly how a long-running job reverts another job's fresh commit on push.

| Workflow | Before | After |
|---|---|---|
| `claudes-test-portfolios.yml` (×2 fallback blocks) | blanket `--theirs` on `alpha_engine/data/` | plain merge; job writes only `claudes_test.html` |
| `luxalgo-signals.yml` (×2 fallback blocks) | same | plain merge; job writes only `battleground/data/luxalgo_*.json` |
| `multi-asset-scanner.yml` (retry fallback) | blanket `alpha_engine/data/` | scoped to `alpha_engine/data copy_trader_intel/data`, matching its scoped add |
| `weekly-strategy-scorecard.yml` | `git add tools/data/ updates/` | the four files it writes (results, prover log, drift report, dated scorecard) |
| `ml-model-autotraining.yml` | `git add reports/` | `ml_training_report.json` + `shap_summary_*` |

`fix-battleground.yml` (`git add battleground/` on the `gh-pages` deployment branch) was reviewed and
left alone: it mirrors a single directory onto a deploy branch and never touches a shared source
tree.

### 2.5 Guard regression cover

`tools/guard_bare_git_add.py` now also rejects `git checkout --theirs/--ours -- <dir>/` (a
trailing-slash directory recovery), with the documented rationale in the module docstring. The
scoped form `-- alpha_engine/data copy_trader_intel/data` and per-file recovery `-- "$f"` remain
allowed. The existing `# guard-bare-git-add: allow <reason>` marker still works.

## 3. Verification

- `python3 -m pytest tests/test_copy_trading_validation_gate.py -q` → **49 passed** (13 new board
  tests: class split, worst-class verdict, reject dominance, flagged reasons, estimate vs observed
  vs explicit trials, UNKNOWN class retained, empty ledger = insufficient not pass, CLI exit codes,
  CLI writes board).
- `python3 -m pytest tools/test_guard_bare_git_add.py -q` → **24 passed** (6 new: trailing-slash
  theirs/ours flagged, per-file recovery allowed, scoped directory list allowed, plain merge
  allowed, allow-marker honoured).
- `python3 tools/guard_bare_git_add.py` → exit 0 on the repo after the sweep.
- `yaml.safe_load` on all six edited workflows → parses.
- `bash -n` on every `run:` block of the five swept workflows → 0 syntax failures.
- `node --check` on every inline `<script>` in `template.html` (18 blocks) and
  `validation_gate.html` (1 block) → all parse.
- Live board reproduced from the real ledger: `reject`, 3 classes, 7 flagged strategies.

## 4. What this does not claim

- A passing class is **not** a money-ready verdict. This panel measures promotion gates only;
  blocklists, kill switches and the money-ready gate still apply.
- `CLASS_TRIAL_ESTIMATES` is a policy constant from the 2026-12-05 audit review, not a measurement
  of this ledger. It biases DSR *down* (conservative) where it errs.
- The dashboard panel was not viewed in a browser. It was verified by parsing the inline JS and by
  the data contract (board JSON fields) it reads.
