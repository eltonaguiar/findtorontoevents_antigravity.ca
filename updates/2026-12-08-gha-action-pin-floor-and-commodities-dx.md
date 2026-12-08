# GHA Action-Pin Floor Fix (`clear-channel-command.yml`) & `commodities-agent.yml` `DX=F` 404 Fix (2026-12-08)

## What was broken
1. `.github/workflows/clear-channel-command.yml` still pinned `actions/checkout@v6` (line 59) and `actions/setup-python@v6` (line 62) after the fleet floor was raised to `v7`. This caused `Workflow lint (actionlint)` (`tests/test_action_pin_baseline.py::test_no_workflow_pins_a_tracked_action_below_its_floor`) to fail on every PR (including PRs #1670–#1676 that did not touch `clear-channel-command.yml`).
2. `.github/workflows/commodities-agent.yml` (run `48040985947`, uncovered by the 178-log full extraction) requested `DX=F` from yfinance, which returns HTTP 404 (`Quote not found for symbol: DX=F`). Yahoo Finance's live US Dollar Index ticker is `DX-Y.NYB`.

## What changed
- `.github/workflows/clear-channel-command.yml`: bumped `actions/checkout` and `actions/setup-python` from `@v6` to `@v7`.
- `.github/workflows/commodities-agent.yml`: replaced `"DX=F"` with `"DX-Y.NYB"` (2 occurrences).

## Verification
- `python -m pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py -q` — 21/21 passed.
- `yaml.safe_load` on both edited YAML files — passed.
