# `ueps_smoke_tests` held an unused `pull-requests: write`

**Date:** 2026-12-08

The workflow declares:

```yaml
permissions:
  contents: read
  pull-requests: write
```

but nothing in the job touches the API — it runs `pytest` and collects results. A
PR-triggered job that executes PR code should hold no more than read, so the unused
write scope is removed.

## Scope check (the other two flagged jobs are correct as they are)

The security review listed three PR-triggered jobs with write-capable tokens:

| Workflow | Verdict |
|---|---|
| `ueps_smoke_tests.yml` | **fixed here** — `pull-requests: write` unused |
| `quant-auditor-fast-pr.yml` | correct: `contents: read` + `pull-requests: write`, and it really does `gh pr comment` (line 157) |
| `sports-smoke-and-e2e.yml` | disabled on GitHub (not an active risk) |

## Verification

```
python -c "import yaml; print(yaml.safe_load(open('.github/workflows/ueps_smoke_tests.yml'))['permissions'])"
# {'contents': 'read'}
python -m pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q   # 21 passed
```
