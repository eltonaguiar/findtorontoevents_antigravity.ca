# 2026-12-21 — ML Battleground System F: `pip install` hits an externally-managed (PEP 668) interpreter

## What was broken

`ML Battleground System F (Claws of Doom)` (`.github/workflows/ml-battleground-f.yml`,
hourly at `:29`) failed 4 times today on `main` — runs `50752341691`,
`50781557191`, `50791611848`, `50812239876` — at step
**Push Battleground F picks to Audit Trail**, with:

```
error: externally-managed-environment
    create a virtual environment using python3 -m venv path/to/venv.
See /usr/share/doc/python3.12/README.venv for more information.
```

## Root cause

This workflow has **no `actions/setup-python` step**, unlike 339 of the repo's 434
workflows. On the `gx10-arm64-linux-*` self-hosted runners a bare `pip` therefore
resolves to the operating system's Debian Python 3.12, which is PEP 668
externally-managed and refuses `pip install` into system site-packages. The
`pip install -q pymysql` at line ~236 fails, so `audit_push.py` cannot write to
MySQL and the step exits 1. (The `pip install -q requests` in the
**Send Discord Notifications** step is the same hazard; it is behind
`if: vars.DISCORD_ENABLED == 'true'` and has not fired today.)

The failure is not new code: it surfaces whenever the job lands on a runner
whose default `python3`/`pip` is the distro interpreter.

## What changed

Added the repo's standard interpreter step directly after checkout, copied
verbatim from the convention used in `ab_analysis.yml` and ~339 other workflows:

```yaml
      - name: Set up Python
        uses: actions/setup-python@v7
        with:
          python-version: '3.11'
```

`actions/setup-python` provisions a toolcache Python that is not externally
managed, so `pip install` works and `python`/`python3` resolve to 3.11 — the
same version the other ARM-runner workflows use.

No other line of the workflow changed. The file is CRLF and stays CRLF
(284 lines, 284 CRLF endings).

## Why not the alternatives

- `pip install --break-system-packages` — writes into the distro interpreter on
  a shared host; no other workflow in this repo does this (0 of 434).
- A per-job `venv` — a second convention when `setup-python` is already the
  repo's pattern.

## How this was verified

- `yaml.safe_load` parses the edited file; top-level keys `on/jobs/env/permissions/concurrency`
  each appear exactly once.
- Step order after the edit: `actions/checkout@v7` → `Set up Python` → `Sync Claws
  of Doom data`.
- Live proof is the next `:29` scheduled run after merge: step **Push Battleground
  F picks to Audit Trail** must show `pymysql` installing without the PEP 668
  error.
