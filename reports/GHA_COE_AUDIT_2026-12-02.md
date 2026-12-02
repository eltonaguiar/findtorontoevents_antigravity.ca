# `continue-on-error` audit — do scripts fail fatally behind a green step?

**Hypothesis under test:** the scripts invoked by `continue-on-error: true` steps can die
(geo-block, missing secret, absent input, empty result) while the job reports green, so the data
they produce goes stale invisibly.

**Result: not in the general case.** 172 scripts run inside `continue-on-error` steps across the
repo. Static analysis finds **zero provably fatal-while-green** scripts, 10 that hide exceptions
but need a human read, and **2 scripts that are referenced and do not exist** — one of which is
deliberately guarded. The real silent failures found today were elsewhere: a push-race guard that
can never retry (`reports/GHA_PUSH_RACE_AUTOSTASH_2026-12-02.md`) and a schedule gate whose cron
never matches (`reports/GHA_DEAD_GATES_2026-12-02.md`).

## Method

`tools/gha_coe_fatal_scan.py` parses each workflow, keeps only steps with
`continue-on-error: true`, extracts `python3 <script>.py` invocations, and scores the source:

| signal | strength | why |
|---|---|---|
| `os.environ["X"]` read with no default | strong | a missing secret becomes `KeyError` |
| `requests.*` with more calls than `raise_for_status`/status checks | strong | a 451/403 becomes data |
| `sys.exit(0)` within 6 lines of an emptiness test | strong | an empty result becomes success |
| `except Exception: pass` | weak | common and often legitimately cosmetic |

`FATAL_WHILE_GREEN` requires a **strong** signal *and* a write to a deployed path
(`audit_dashboard/data/`, `reports/`, `alpha_engine/data/`, `data/`). Swallow-only cases are
`SUSPECT`, never a verdict. Tests: `tools/tests/test_gha_coe_fatal_scan.py` — **9 passed**.

## Findings

```
172 scripts under continue-on-error steps
  SAFE              105
  LOW_IMPACT         50
  SUSPECT            10
  AMBIGUOUS_PATH      4
  MISSING_FILE        2
  NEEDS_INPUT         1
  FATAL_WHILE_GREEN   0
```

### 2 scripts referenced, absent from the repo

| script | invoked from | verdict |
|---|---|---|
| `tools/update_custom_sports_picks.py` | `sports-betting-refresh.yml:690` | **Handled.** The step wraps it in `if [ -f ... ]` and prints "not present — skipping". Intentional optional script; not a defect. |
| `tools/ai_tournament/generate_diagnostics.py` | `ai-tournament-pipeline.yml:194` | **Real defect.** No such file (nowhere in the repo), and the call is guarded only by `\|\| echo "::warning title=diagnostics::..."`, so every run emits a warning and the diagnostics panel never updates. Either restore the script or delete the call. |

### 1 script that genuinely needs a secret

`tools/deploy_to_ftp.py` (`taste-profile-scan.yml`) reads `FTP_HOST` with no default, so it raises
without the secret. Classified `NEEDS_INPUT`, not fatal-while-green: the absence is a deployment
configuration gap, not a data corruption path.

### 10 SUSPECT (swallow-only) — need a human read, not a machine verdict

`growth_stock_screener.py` (x3), `outcome_resolver.py` (x8), `pipeline_health_monitor.py` (x2),
`sync_all_picks_to_mysql.py` (x7), `export_tier_rating_algorithms.py` (x1), `db_health_check.py`
(x1), `deploy_audit_files.py` (x2), `generate_shap_report.py` (x2), `operator_status_check.py`
(x2), `top_n_rank_backtest.py` (x1).

Three were read as a sample and their `except: pass` blocks are benign:
`outcome_resolver.py:54` (reconfigure stdout encoding), `sync_all_picks_to_mysql.py:262`
(ZeroDivision in a ratio), `deploy_audit_files.py:244` (`ftps.mkd` on an existing directory).
That is why swallow alone is a `SUSPECT` and not a finding.

### 4 AMBIGUOUS_PATH — not findings

`hmm_regime.py`, `options_flow.py`, `scrapers/polymarket_scraper.py`, `worldquant_alphas.py` are
bare filenames that exist in several directories (`alpha_engine/`, `scripts/`, `predictions/`).
Which one runs is decided by the step's working directory, so calling them missing would be a
guess.

## False positives found before publishing (each now has a test)

1. `os.environ["FLAG"] = "1"` is a **write**, not a missing credential — it matched as a read.
2. `del os.environ["FLAG"]` likewise cannot raise `KeyError`.
3. `sys.exit(0)` after a successful `run()` is normal; only an exit following an emptiness test
   counts (`tools/audit_won_picks_auto.py` exits 1 on DB failure and 0 on success).
4. Swallow-only scripts are cosmetic far more often than fatal.
5. A missing script can be guarded by `if [ -f ... ]` — that is handled, not hidden.

The first pass reported 12 `FATAL_WHILE_GREEN`; every one collapsed under reading. The honest
number is 0.

## Why the hypothesis was wrong here

The repo does wrap most `continue-on-error` invocations with
`|| echo "::warning title=<x>::<x> failed"`, which GitHub turns into a run annotation. That is a
visibility mechanism, not a silent one: the failure is recorded on the run, in the log and in the
annotations list. The failure mode it *does* leave is human — nobody reads warnings — so the
defect above (`generate_diagnostics.py`) has been warning on every run without being fixed.

## Caveats

- Static analysis only. Nothing was executed, so a runtime-only failure (schema drift, 451) inside
  a script that looks clean statically would not be caught here.
- `AMBIGUOUS_PATH` and `SUSPECT` are explicitly *not* cleared; they are the residual list for a
  reviewer.

## Reproduce

```bash
python3 tools/gha_coe_fatal_scan.py --json /tmp/coe_fatal.json
python3 -m pytest tools/tests/test_gha_coe_fatal_scan.py -q
```
