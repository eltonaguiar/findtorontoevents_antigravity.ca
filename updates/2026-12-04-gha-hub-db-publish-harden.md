# Harden strategy-hub-db-publish (safe_commit_push + ::warning)

Date: 2026-12-04 · Lane: theorylab · Branch: `theorylab/gha-hub-db-publish-harden`

## Problem

`strategy-hub-db-publish.yml` was on the [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389) top-10 raw-push list (`updates/2026-12-04-gha-commit-contention-core.md`). The commit step used a hand-rolled 3-attempt `git push` + `pull --rebase` loop with no shared jitter/budget, so under main contention it either soft-exited after three rejects or burned the short loop without the contention-aware helper other writers already use.

Earlier (#1375) the measure/refresh steps already dropped silent `continue-on-error` in favor of `if ! …; then echo "::warning …"; fi`. That masking-policy fix stays; this PR only hardens the git write path.

## Change

Workflow-only (no `hub/*.html`, no `tools/strategy_hub.py`):

1. Replace the raw push loop with `.github/scripts/safe_commit_push.sh` for `docs/strategy_hub/forward_progress.{json,html}`.
2. Pass `TOKEN_FOR_PUSH` (`GH_PAT || github.token`) and `MAX_TOTAL_SECONDS=480` (same shape as ETF month-end).
3. Keep soft-fail semantics: if `safe_commit_push` exits non-zero, emit `::warning title=forward-progress push blocked::…` and **do not** fail the job — DB publish already succeeded; next hour rebuilds the page.
4. Unchanged porcelain gate when the page files are clean.

## Masking baseline

**No `masking_manifest.yaml` change.** The workflow has zero `continue-on-error: true` steps; soft failures use `::warning` only. Local `scripts/lint_workflow_masking.py --fail-on-new` stays at `0 NEW`.

## Verify

```bash
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/strategy-hub-db-publish.yml'))"
python3 scripts/lint_workflow_masking.py --fail-on-new
bash -n .github/scripts/safe_commit_push.sh
rg -n 'safe_commit_push|::warning|continue-on-error|git push' .github/workflows/strategy-hub-db-publish.yml
```

## Out of scope

- Buffy-owned hub product paths (`hub/*.html`, `tools/strategy_hub.py`) untouched.
- Global git-writers concurrency group (deferred per #1389).
