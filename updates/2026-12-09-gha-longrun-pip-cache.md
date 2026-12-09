# Stable pip wheel caching for the 6 longest-running scheduled workflows

**Date:** 2026-12-09
**Scope:** 5 workflow files (1 more already cached — no change)

## Finding

The repo's longest-running scheduled workflows re-downloaded pandas/numpy/yfinance
wheels on every fire because they `pip install`ed inline packages with no cache.
The fleet already proves the fix in `copy-trader-intelligence.yml` and
`strategy-exploration.yml`: an `actions/cache@v6` step keyed
`pip-<slug>-py<ver>-v1` over `~/.cache/pip`, with a `restore-keys` prefix so a
package-line bump still warm-starts instead of cache-missing.

| workflow | avg runtime | fix |
|---|---|---|
| gainer-predictor.yml | 5,291m / 374 runs | cache `pip-gainer-predictor-py312-v1` |
| live_spike_trading.yml | 1,459m / 97 runs | cache `pip-live-spike-trading-py311-v1` |
| 2hour_challenge.yml | 733m / 6 runs | already `setup-python` `cache: 'pip'` + `requirements.txt` — no change |
| gha-queue-audit.yml | 647m / 53 runs | cache `pip-gha-queue-audit-py311-v1` |
| ueps-pick-runner.yml | 636m / 49 runs | cache `pip-ueps-pick-runner-py311-v1` + `fetch-depth: 0` → `1` |
| picks-now-refresh.yml | 365m / 24 runs | cache `pip-picks-now-refresh-py311-v1` |

## Change

`actions/cache@v6` step inserted between `setup-python` and the install step, using
the exact key/restore-keys shape of the two reference workflows (stable `-v1` key,
prefix-only restore — **no `github.run_id`**):

```yaml
      - name: Restore pip wheel cache
        uses: actions/cache@v6
        with:
          path: ~/.cache/pip
          key: pip-<slug>-py<ver>-v1
          restore-keys: |
            pip-<slug>-py<ver>-
```

`2hour_challenge.yml` already runs `setup-python@v7` with `cache: 'pip'` +
`cache-dependency-path: requirements.txt` and installs via `pip install -r
requirements.txt`, so it is left untouched.

`ueps-pick-runner.yml` also drops `fetch-depth: 0` to `fetch-depth: 1`. Nothing in
that workflow reads git history: `run_ueps_pickers.py` is a pure screener (no git
calls), `assert_no_conflict_markers.sh` only inspects the staged diff, and
`safe_push.sh` deepens a shallow clone itself (`git fetch --deepen=150`) when a
rebase needs it. The `fetch-depth: 0` full-history download (~371k commits,
blobless) was pure overhead — the same change `strategy-exploration.yml` made the
same day for the same reason.

## Verification

- `yaml.safe_load` over all 6 workflow files: parse clean.
- `python tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify`
  → exit 0 (235 silent / 47 annotating, baseline 235).
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q`
  → 22 passed (run with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`; the bare `pytest`
  invocation trips on an unrelated seleniumbase `--browser` argparse conflict in
  this environment, not on these tests).
- `actions/cache@v6` is the fleet floor (`MIN_MAJOR["actions/cache"] = 6`), so the
  action-pin ratchet stays green.

## Not touched

- `2hour_challenge.yml` (already correctly cached).
- No `concurrency`, permissions, triggers, or commit/push behaviour changed.
- No `[skip ci]` on this commit: it touches `.github/workflows/` and must be able
  to trigger CI.

## 2026-12-09 — secret-scan false positive cleared

The PR-diff Gitleaks job flagged `key: pip-live-spike-trading-py311-v1` as `generic-api-key`. It is a cache key, not a credential. Root cause was not the allowlist: `gitleaks-action@v3` does not auto-detect a repo-root config, so `.gitleaks.toml` was inert on PRs. Fixed on main (#1774, `1712bde6`) by setting `GITLEAKS_CONFIG: .gitleaks.toml`.
