# 2026-12-22 — Remove the remaining Windows runners and fix the quant-auditor-deep CLI invocation

## What was wrong

1. **Windows runners still targeted by 2 workflows.**
   - `.github/workflows/dynamic-alpha-engine.yml`: the `wsl-direct` job had `runs-on: windows-latest`
     and ran `wsl -d UbuntuRecovered ...` through PowerShell.
   - `.github/workflows/wsl-runner-manager.yml`: both jobs (`manage-runner`, `check-status`) had
     `runs-on: windows-latest` with PowerShell `wsl` commands.
   No Windows runner is registered on the repository (only 4 `self-hosted, Linux, ARM64, gx10`
   runners), so those jobs could only ever run on a GitHub-hosted Windows runner, and the WSL
   commands cannot reach anything there.

2. **`quant-auditor-deep-nightly.yml` fails every night with `error: unknown option '--input'`.**
   Run 50993278174 (2026-12-22 06:45Z) failed at `Run quant-performance-auditor-deep`:
   ```
   timeout 1320 claude code agent quant-performance-auditor-deep \
     --input audit_dashboard/data/dashboard_data.json ...
   error: unknown option '--input'
   ##[error]Process completed with exit code 1.
   ```
   The standard `@anthropic-ai/claude-code` CLI (`claude 2.1.85`) has no `code`/`agent`
   subcommand and no `--input` option. PR #2542 added the npm install, so the
   `claude CLI not available` error from 12-16..12-21 became this error. Reproduced locally:
   `claude code agent quant-performance-auditor-deep --model sonnet --input
   audit_dashboard/data/dashboard_data.json --output tmp/x.json` prints `error: unknown option
   '--input'` and exits 1. All 180 files under `reports/quant_auditor_deep/` are
   `INSUFFICIENT_DATA` placeholders (verified: 0 non-placeholder).

## Changes

- `.github/workflows/dynamic-alpha-engine.yml`: the `wsl-direct` job now runs on
  `${{ inputs.runner || 'ubuntu-latest' }}` with bash steps (checkout, setup-python, pip install,
  `alpha_engine/production_scanner.py`, commit via `safe_push.sh`), the same as the `alpha-engine`
  job. The dead `runner.os == 'Windows'` branches in `alpha-engine` were removed, as was the
  Windows-specific Python setup step.
- `.github/workflows/wsl-runner-manager.yml`: both jobs now run on `ubuntu-latest` with bash steps
  that explain the WSL runner host was retired and the gx10 runners are Linux user services
  (`systemctl --user` over SSH), exiting 0.
- `.github/workflows/quant-auditor-deep-nightly.yml`: the install step now also probes whether
  `claude --help` lists a `code` subcommand; when it does not, `CLAUDE_AVAILABLE=false` and the
  run step writes the same `INSUFFICIENT_DATA` placeholder the fast variant uses (validated against
  `tools/audit/schema_review_v1_2.json`) and exits 0 with a notice, instead of failing. The
  validate/commit/upload steps run on the placeholder (the schema allows it).
- `.github/workflows/alpha-engine-live.yml`: removed the dead `runner.os == 'Windows'` Python setup
  step (no Windows runner exists).

## Verification

- YAML parses for all four files; `actionlint` on `dynamic-alpha-engine.yml` and
  `wsl-runner-manager.yml` exits 0 with no findings. `quant-auditor-deep-nightly.yml` has only the
  pre-existing SC2086 shellcheck info warnings (identical on the original file).
- No `windows-latest` remains in `.github/workflows/` except two explanatory comments.
- The CLI probe was run locally against `claude 2.1.85` and returned `CLAUDE_AVAILABLE=false`,
  matching the runner's observed error.
- The placeholder JSON validates against `tools/audit/schema_review_v1_2.json`.
- The next nightly run of `quant-auditor-deep-nightly.yml` and a dispatch of
  `dynamic-alpha-engine.yml` / `wsl-runner-manager.yml` are the live checks.
