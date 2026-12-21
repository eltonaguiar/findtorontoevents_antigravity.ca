# 2026-12-21 — Daily Feed Summary: sparse checkout lists a file in cone mode

## What was broken

`Daily Feed Summary` (`.github/workflows/daily-feed-summary.yml`, hourly) fails at
`Run actions/checkout@v7` on every run since 12:15Z today — runs `50842882323`
(16:11Z) and `50819161255` (14:11Z):

```
[command]/usr/bin/git sparse-checkout set scripts daily-feed .github/scripts .github/notify-failure.sh
##[error]fatal: '.github/notify-failure.sh' is not a directory; to treat it as a directory anyway, rerun with --skip-checks
##[error]The process '/usr/bin/git' failed with exit code 128
```

Earlier runs today (08:16Z, 10:10Z) concluded `success` on the same workflow
content; from 12:15Z onward the checkout fails on every runner it lands on
(`gx10-arm64-linux-2` and others, git 2.43.0).

## Root cause

`actions/checkout` runs sparse checkout in **cone mode** by default
(`sparse-checkout-cone-mode` defaults to `true`). Cone mode only accepts
directory names. This workflow's `sparse-checkout:` list contains a bare file,
`.github/notify-failure.sh`, so git rejects the whole command and the job dies
before any step runs.

This is the only workflow of the 21 that use `sparse-checkout` that lists a
file. The file is there because of the last step:

```yaml
- name: Notify sandbox on failure
  if: ${{ vars.DISCORD_ENABLED == 'true' && failure() }}
  run: bash .github/notify-failure.sh ...
```

Reproduced locally with git 2.56 on a scratch repo: the same command → `fatal:
'.github/notify-failure.sh' is not a directory`, rc=128.

## What changed

One line on the checkout step:

```yaml
          sparse-checkout-cone-mode: false
```

In non-cone mode git treats each list entry as a path pattern, so the existing
four entries (`scripts`, `daily-feed`, `.github/scripts`, `.github/notify-failure.sh`)
materialise exactly the files the job needs and nothing else. The four entries
are unchanged.

## Why not the alternatives

- Drop `.github/notify-failure.sh` from the list — the `Notify sandbox on
  failure` step would then fail with "No such file" on any failure, masking the
  original error with a second one.
- Add the whole `.github` directory — checks out every workflow file (434 files)
  for a job that needs two directories; non-cone is the narrower change.

## How this was verified

- Scratch repo, git sparse-checkout in cone mode with the workflow's four entries:
  `fatal: '.github/notify-failure.sh' is not a directory`, rc=128 (reproduces).
- Same repo, `--no-cone` with the same four entries: rc=0, and the working tree
  contains exactly `.github/notify-failure.sh`, `.github/scripts/c.sh`,
  `daily-feed/b.txt`, `scripts/a.sh`; the out-of-scope file is absent.
- `actions/checkout` source (`src/input-helper.ts`) confirms the input name
  `sparse-checkout-cone-mode` and its default `true`.
- `yaml.safe_load` parses the edited file; top-level keys each appear once;
  file stays CRLF.

Live proof: the next hourly run after merge must pass `Run actions/checkout@v7`.
