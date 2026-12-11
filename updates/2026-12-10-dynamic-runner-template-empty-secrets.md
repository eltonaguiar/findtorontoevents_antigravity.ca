# `_dynamic-runner-template.yml` failed on every push: a `secrets:` key left with only comments

**Date:** 2026-12-10 — 7 zero-job failures in one hour, each rendered as a red run named after the file path.

## Diagnosis

`actions/runs/<id>/jobs` returned `total_count: 0` — a **zero-job** run. That is what GitHub produces when it cannot validate a workflow
file: no jobs, no logs, conclusion `failure`, and the run's name is the file path because the `name:` key was never parsed.

The file's `on.workflow_call` block had been edited to disable Discord delivery and ended up like this:

```yaml
    secrets:
      # DISCORD_WEBHOOK_URL:  # Discord delivery disabled 2026-12-10 (owner directive)
      #   (workflow_call secrets require a mapping; declaration removed, not emptied)
        # required: false
```

Every child line is a comment, so YAML resolves `secrets:` to **null**. `workflow_call` requires a mapping there, GitHub rejects the whole
file, and every push therefore produced a red zero-job run. The comment even states the intent — "declaration removed, not emptied" — but the
key itself was left behind, which is the emptying.

This is the same shape as the empty `env:` sections that broke ~44 workflows earlier today: **commenting out children of a key leaves the key
present and null**, which is not the same as removing the key.

## Fix

Delete the `secrets:` line together with its comments. `workflow_call` treats `secrets` as optional, so the template is valid without it.

## Verification

```
parsed on.workflow_call keys: ['inputs']
parsed secrets:               <absent>
```

Push triggers are gone with it: the file only declares `workflow_call`, so it no longer produces a run (red or otherwise) on every push.

## Generalisation

Any block whose only remaining lines are comments is a null value, and several keys reject null in the Actions schema (`env`, `secrets`,
`with`, `strategy`). When disabling a feature by comment, remove the parent key too — or leave one real child.
