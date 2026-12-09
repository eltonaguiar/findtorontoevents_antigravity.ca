# GHA High-Frequency Workflow Optimizations (2026-12-09)

## What was broken / wasteful
Usage export analysis (`157,170` total runner-minutes) showed high-frequency scheduled workflows burning avoidable compute and colliding on triggers:
1. `.github/workflows/torontoevent-deploy-riseoftheclaw.yml` (641 runs, 2,833 min, 4.4m/run) fired on `push:` to `KIMI_RISEOFTHECLAW/**` and `tools/**` on top of its 30-min cron (`17/30 * * * *`), causing cancel-cascade mid-FTP deploys.
2. `.github/workflows/meme-scanner-v2.yml` (1,174 runs — #1 most frequent in the repo) scheduled `6-59/10 * * * *`, `26 */3 * * *`, and `26 * * * *`, all colliding 2–3-wide at minute `:26` every hour.
3. `.github/workflows/signal-engine.yml` (388 runs, 1,376 min) installed `crypto_signal_engine/requirements.txt` uncached on every 30-min run.
4. `.github/workflows/regime-terminal.yml` (389 runs, 1,248 min) ran a redundant `pip install --upgrade pip` on every 30-min run.

## What changed
- `torontoevent-deploy-riseoftheclaw.yml`: removed redundant `push:` trigger (30-min cron + `workflow_dispatch` remain) and added `fetch-depth: 1`.
- `meme-scanner-v2.yml`: staggered resolve/health crons from `:26` to `:28 */3` and `:29 *` (updating all 4 matching `github.event.schedule` guards in lockstep) and added `fetch-depth: 1`.
- `signal-engine.yml`: enabled `cache: 'pip'` with `cache-dependency-path: crypto_signal_engine/requirements.txt`.
- `regime-terminal.yml`: removed redundant `pip install --upgrade pip`.

## Verification
- `yaml.safe_load` on all 4 edited workflows: passed.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py`: passed.
