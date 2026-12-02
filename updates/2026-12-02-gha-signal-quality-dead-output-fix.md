# Signal-quality workflow referenced a step id that never existed (2026-12-02)

## What broke

`.github/workflows/signal-quality-monitor.yml` had:

- step `Analyze signal quality trends` writing `has_alerts`, `alert_count`, `win_rate`, `expiration_rate` to `$GITHUB_OUTPUT`;
- a later step `Alert on quality issues` gated on `steps.monitor-quality.outputs.has_alerts`;
- no `id: monitor-quality` on any step.

GitHub evaluates `steps.monitor-quality.outputs.has_alerts` to an empty string, so the alert step was skipped every run. The analysis ran and its warnings were silently discarded. This is a skipped step inside a green run, not a failed run, so the dashboard never saw it.

## What changed

Added `id: monitor-quality` to the `Analyze signal quality trends` step, aligned with the other step keys. No logic or thresholds changed.

## Verification

- `python -c "import yaml; ..."` loads the workflow and shows `jobs.monitor.steps` with `monitor-quality` in the id list.
- `git diff` is one added line.
- Next scheduled run will execute the alert step when `has_alerts == 'true'`; if no webhook is configured it exits 0 by design.

## Files

- `.github/workflows/signal-quality-monitor.yml`
- `updates/2026-12-02-gha-signal-quality-dead-output-fix.md`