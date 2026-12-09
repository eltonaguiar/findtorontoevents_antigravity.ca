# dashboard-pick-trader: last two silent-failure paths closed

Task: `t_a0dfa543` (follow-up to `t_04a8fb73`).

## What changed on main since the original fix

The original branch (`fix/dashboard-pick-trader-fail-loud`, local `4bbac910ff4`)
was never pushed, and main moved 450 commits ahead in the meantime. Main had
already picked up most of the intent independently:

- the `|| echo "::warning::…"` on the payload fetch is gone (a bare `curl -fsS`
  inside a `run:` block fails the step under Actions' implicit `bash -e`),
- a new step *Gate — dashboard payload must carry active picks* hard-fails on a
  missing / non-JSON / empty `picks.active` payload — stricter than the
  `payload ok: N active picks` print the old branch added.

So the old branch, rebased, would have been a regression in places. Two real
gaps survived on main, and this branch closes exactly those.

## Change 1 — `Commit portfolio changes`: drop the trailing `|| true`

```diff
-git diff --cached --quiet || git commit -m "Dashboard pick trader: ${TIMESTAMP} [skip ci]" || true
+git diff --cached --quiet || git commit -m "Dashboard pick trader: ${TIMESTAMP} [skip ci]"
```

Measured in a throwaway repo whose `pre-commit` hook exits 1, running the exact
line under `bash -lc 'set -e; …'` (how Actions runs a `run:` block):

- with `|| true`  → **rc=0**, `REACHED_END` printed — the job reports green
  while the portfolio commit was thrown away
- without it      → **rc=1**, `hook refuses` — job goes red

## Change 2 — `Fetch dashboard payload`: `--remove-on-error`

```diff
-curl -fsS --retry 3 --max-time 180 "https://findtorontoevents.ca/audit/data/dashboard_payload.json" \
+curl -fsS --retry 3 --max-time 180 --remove-on-error \
+  "https://findtorontoevents.ca/audit/data/dashboard_payload.json" \
   -o audit_trail/data/dashboard_payload.json
```

A clean 404 leaves no file either way (verified: `curl: (22)`, file absent).
The flag matters for an **aborted transfer**, which `curl` otherwise leaves as
a partial file on disk. Measured with `--max-time 2 --limit-rate 20k` against a
4 MB body:

- without `--remove-on-error` → rc=28, **40,960-byte truncation left on disk**
- with it                     → rc=28, **no file left**

Both cases still exit 28/22 and fail the step; the flag removes the window where
a later step could read a half-written payload as "present".

## Verification (all run in worktree on `origin/main` 7f19445a1d8)

- `python scripts/lint_workflow_masking.py` → `70 workflows with continue-on-error;
  28 silent (28 baselined, **0 NEW**)`, rc=0
- `dashboard-pick-trader` still absent from `.github/masking_manifest.yaml` (grep: no match)
- YAML parses; 8 steps in `trade-dashboard-picks`
- commit-swallow simulation: old rc=0 / new rc=1 (above)
- truncated-transfer simulation: 40,960 bytes left vs none (above)
