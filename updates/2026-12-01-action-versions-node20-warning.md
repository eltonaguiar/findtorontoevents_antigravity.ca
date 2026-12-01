# Action refs bumped off Node 20 — the only warning class left on green runs

**Date:** 2026-12-01
**Scope:** 20 workflow files, version numbers only

## Finding

Scanning the logs of 12 recent runs, every `##[warning]` came from one source:

```
Node.js 20 is deprecated. The following actions target Node.js 20 but are being forced to
run on Node.js 24: actions/checkout@v4, actions/setup-python@v5, actions/upload-artifact@v4
```

Counts before the change: `checkout@v4` in 18 workflows, `setup-python@v5` in 19,
`upload-artifact@v4` in 5, `setup-node@v4` in 1 — while 348 already ran `checkout@v6`
and 307 ran `setup-python@v6`.

## Change

Mechanical, version numbers only, to the version the repo already proves works:

| from | to |
|---|---|
| `actions/checkout@v4` | `actions/checkout@v6` |
| `actions/setup-python@v5` | `actions/setup-python@v6` |
| `actions/upload-artifact@v4` | `actions/upload-artifact@v6` |
| `actions/setup-node@v4` | `actions/setup-node@v6` |

No inputs, steps, triggers or concurrency blocks were touched. `@v6` was confirmed to
exist as a ref for all four actions (`repos/actions/<name>/git/ref/tags/v6` → 200) rather
than assumed; v7 exists too but v6 is what 348 workflows here already use.

## Verification

- 0 remaining matches for the four old refs across `.github/workflows/*.yml`.
- `yaml.safe_load` over all 390 workflow files: no parse errors.
- Runtime confirmation comes from each workflow's next scheduled run; the deprecation
  warning disappears from their logs, and any breakage would surface there rather than
  in this PR's checks.

## Not touched

`gitleaks/gitleaks-action` is pinned by commit SHA and also targets Node 20. Moving it is a
supply-chain decision (new SHA = new code), not a version bump, so it is left for a human
to approve.
