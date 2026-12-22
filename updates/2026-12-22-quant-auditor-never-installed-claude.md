# quant-auditor-deep-nightly: install the CLI it requires

## What was broken

`quant-auditor-deep-nightly.yml` has failed **every night since 2026-12-16**, and passed every
night before it, with no code change of ours in between:

| run | date | runner | result |
|---|---|---|---|
| 48491305874 | 12-10 | ubuntu-latest (GitHub Actions) | success |
| 48732106753 | 12-11 | ubuntu-latest | success |
| 48943844086 | 12-12 | ubuntu-latest | success |
| 49078811467 | 12-13 | ubuntu-latest | success |
| 49232265309 | 12-14 | ubuntu-latest | success |
| 49483465838 | 12-15 | ubuntu-latest | success |
| 49737368347 | 12-16 | ubuntu-latest | **failure** |
| ... | 12-17 → 12-21 | ubuntu-latest | failure every night |

The failing step reports:

```
::error::claude CLI not available in this runner — quant-performance-auditor-deep cannot run
Process completed with exit code 1
```

## Root cause

The workflow never installed the CLI it requires. The step only **asserted** its presence:

```yaml
if ! command -v claude >/dev/null 2>&1; then
  echo "::error::claude CLI not available in this runner — ..."
  exit 1
fi
timeout 1320 claude code agent quant-performance-auditor-deep ...
```

So the job depended on whichever tools the hosted image happened to ship. Both the 12-15 success
and the 12-16 failure ran on `ubuntu-latest` with `runner=GitHub Actions`, which rules out the
runner-label offload as the cause: the image's contents changed, not our routing.

This is the same class as depending on a preinstalled `python` — a job should own the tools it
needs, because a mutable runner image can drop one without warning.

## What changed

A new step before the auditor, which is a no-op when the CLI is already present:

```yaml
- name: Install claude CLI
  run: |
    set -euo pipefail
    if command -v claude >/dev/null 2>&1; then
      echo "claude already present: $(claude --version 2>/dev/null || echo unknown)"
      exit 0
    fi
    echo "installing claude CLI"
    npm install -g @anthropic-ai/claude-code
    command -v claude >/dev/null 2>&1 || {
      echo "::error::claude CLI still missing after npm install"
      exit 1
    }
    echo "installed: $(claude --version 2>/dev/null || echo unknown)"
```

## How it was verified

- The npm package is real: `@anthropic-ai/claude-code`, `dist-tags.latest = 2.1.354`, and its
  `bin` map is `{"claude": "bin/claude.exe"}` — so `npm install -g` puts `claude` on PATH.
- The workflow still parses as YAML and the step order is
  `checkout → setup-python → validators → validate charter → sweep overrides → **Install claude CLI** →
  Run quant-performance-auditor-deep → validate result`, i.e. the install precedes its consumer.
- CRLF preserved, zero bare LF bytes.

## Risk

`npm install -g` adds roughly 20-40 s to the job. The job already carries a 22-minute outer guard
(`timeout 1320`) on the auditor itself, which is unaffected. If the image starts shipping the CLI
again, the step exits early and costs nothing.
