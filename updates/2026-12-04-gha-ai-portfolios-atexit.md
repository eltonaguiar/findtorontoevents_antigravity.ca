# GHA vet — AI-model portfolios soft-green `atexit` (2026-12-04)

**Lane:** theorylab · **Related:** [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389)  
**Evidence run:** [47222754193](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47222754193) (`ai-model-portfolios-daily.yml`, conclusion GREEN)  
**Also seen:** 46765133011, 46990130424

## Problem

1. **Missing import.** `tools/portfolios/prices.py` called `atexit.register(_flush_451_summary)` without `import atexit`. Importing the module raises `NameError: name 'atexit' is not defined`.
2. **Soft-green false signal.** `.github/workflows/ai-model-portfolios-daily.yml` set `continue-on-error: true` on the engine step. The job stayed GREEN while the book never updated — Copilot flagged run 47222754193.

Per-symbol price source failures are already soft (`::warning` inside `prices.py`). Step-level `continue-on-error` on the whole engine was the wrong place for that softness and hid hard crashes.

## Change

| File | Fix |
|---|---|
| `tools/portfolios/prices.py` | Add `import atexit` |
| `.github/workflows/ai-model-portfolios-daily.yml` | Drop `continue-on-error` on the engine step (hard fail on crash). Keep it on export/FTP but follow with `::error` + `exit 1` so failures cannot soft-green. |
| `tests/test_portfolios_prices_atexit.py` | Tiny import + atexit-registration regression test |

## Verify

```bash
python3 -c "from tools.portfolios import prices; print('ok', prices._flush_451_summary)"
python3 -m pytest tests/test_portfolios_prices_atexit.py -q
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/ai-model-portfolios-daily.yml'))"
# After merge: workflow_dispatch dry_run=true, then full apply; engine step must go red on crash
```

## Diagnostic (for #1389)

`log_reviewed: YES` — job log 47222754193: `NameError: name 'atexit' is not defined` at `prices.py:64` during `run_daily` import; `##[error]Process completed with exit code 1` on engine + export; job conclusion still `success` via `continue-on-error`.
