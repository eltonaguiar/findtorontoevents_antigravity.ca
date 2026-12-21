# 2026-12-21 — Move the 4 script-DB workflows off the self-hosted gx10 runners to GitHub-hosted runners

## What was wrong

PR #2522 moved 151 workflows to `ubuntu-latest` and left 70 files on gx10. Four of them were kept for one reason
only: they pass no database secret, but a script they run reaches the MySQL host through a hard-coded default.
The note for that PR says a hosted runner "would hit the address restriction without a secret to explain it".

Read line by line, none of the four depends on that connection:

| File | Label lines | Script step | What the script does when the connection fails |
|---|---|---|---|
| `darwin-evolution.yml` | L28 | L84 `genome/revive_stale_systems.py` | Prints `[WARN] MySQL connect failed ...` and returns an empty history; the script falls back to local closed picks (`L225-227`, `L765-768`) |
| `worldclass-intelligence.yml` | L33 | L217 `scripts/onchain_analytics.py` | Never connects: its only coin address is the placeholder `'0x...'`, which the script skips before any store (`L104-108`). A store failure is caught and reported as `::error` (`L97-99`) |
| `worldclass-pipeline.yml` | L81, L120, L150, L294, L340 | L242 `scripts/onchain_analytics.py` | Same script, same behaviour as above |
| `academic-strategies-daily.yml` | L44 | none | No step reaches MySQL. `pymysql` is installed (`L64`) but the emitter's module-level import closure is 4 files, none of which imports a MySQL driver (`alpha_engine/priority_picks_emitter.py`, `eight_class_flagship_strategies.py`, `academic_strategies_emitter.py`, `protocol_layer25.py`) |

The `darwin-evolution` case is already live: run
[50850622380](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/50850622380)
(2026-12-21, gx10) logged `[WARN] MySQL connect failed ... (1045, "Access denied for user 'ejaguiar1_stocks'")` for
every stale system, and the step concluded `success`. The hard-coded password is rejected today, so moving the job
changes nothing for that call.

## What changed

For the 4 files, every `runs-on` line that read the variable now names a GitHub-hosted runner directly:

```
runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}   ->   runs-on: ubuntu-latest
```

8 `runs-on` lines replaced: 1 + 1 + 5 + 1. `worldclass-pipeline.yml` keeps its job `regime` on `ubuntu-latest`
as it already was.

No Python script is changed and no credential is written to a file: no script needed a new environment variable,
because each one already treats a failed connection as a non-fatal outcome.

None of the four has any other gx10 tie: no file transfer, no `/home/...` or `/mnt/...` path, no `docker` or
`services:`, no `Recover stale runner workspace` step, and no job time limit above 35 minutes. The two files that
commit generated JSON (`genome/data/*.json`, `alpha_engine/data/*.json`) read and write tracked files, so a fresh
hosted checkout has the state they need.

The repo variable `ACTIONS_RUNNER_LABEL` is not changed by this commit and stays `gx10`.

## How this was verified

Run on the edited tree and on unmodified `main`, with the same result on both:

- actionlint 1.7.7 over `.github/workflows/*.yml` with `-shellcheck=`: exit 0.
- `python -m pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q`
- `python tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify`
- `python tools/gha_stagger_minute_zero.py --verify`
- `python tools/gha_dead_endpoint_guard.py`
- `python scripts/schedule_guard_lint.py --root .`
- `python -m pytest tests/test_schedule_guard_invariant.py -q`
- `python tools/check_workflow_pythonpath.py`
- `python tools/guard_bare_git_add.py`
- `python tests/test_protected_path_guard.py`

The per-gate exit codes are in the pull request that carries this note.

Not verified: a run of these four workflows on a hosted runner. Their next scheduled run is that check.
