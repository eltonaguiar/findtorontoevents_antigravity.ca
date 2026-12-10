# `DB Sync: findtorontoevents.ca -> torontoevent.net` - a finding that was only a stray `|| true`

## What Q7 saw, and what was actually there

Q7 flagged `Verify export script deployed` as a silent gate. Reading it: the step **already exits 1** on HTTP `000/403/500/502/503` and on a non-JSON or `ping != true` body, and it has **no `continue-on-error`**. It was flagged solely for:

```bash
head -c 500 "$RESP_FILE" || true
```

A guard on `head`, not on the gate. `RESP_FILE` comes from `mktemp`, so it always exists, and `head -c` on an existing file returns 0 (verified: existing file rc 0, missing file rc 1). The `|| true` could never fire and could never hide anything.

## Change

Removed that `|| true`. Nothing else touched - the verdict path is unchanged.

## Why this is not "fixing the finding by deleting the token"

The other four Q7 findings in this batch were real: a step that exited 0 on every input, or a `continue-on-error` that erased a crash. This one was a substring match on a line with no gate semantics - the third such false positive this week, after `gate-compensated:` reuse and the `|| true` inside a comment. Each time the response was to make the *rule* precise (comment stripping, outcome-reader detection, acknowledged compensation), not to weaken it.

## Verification, and its limit

- YAML parses; the step still has zero `|| true` and no `continue-on-error`.
- The line's semantics were tested directly (`head` on an existing file returns 0; on a missing file 1) - so removing the guard changes no failure path.
- The step as a whole **cannot** be exercised on this host: it writes to `$(mktemp)` and then reads that path with the Windows `python3`, which cannot see an MSYS `/tmp` path. That is a local-path artifact, not a workflow defect, and it is stated rather than papered over.
- The workflow's own daily run at `06:58Z` will be the first end-to-end exercise.

## Corpus effect

| | before | after |
|---|---|---|
| Q7 findings | 5 | **4** |
| blocking violations | 12 | **11** |
| aggregate score | 97.8 | 97.8 |
