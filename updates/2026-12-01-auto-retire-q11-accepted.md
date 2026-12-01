# Q11 finding on auto-retire-daily.yml: accepted, not fixed — with the trap documented

**Date:** 2026-12-01
**Follow-up to:** PR #1284 (Q11 `dispatch-default-shadows-var`)
**Files changed:** `.github/workflows/auto-retire-daily.yml`, `tools/gha_quality_framework.py`
**Behaviour change:** none. Comment/docstring only.

## 1. The open question

#1284 left exactly one Q11 finding:

```
Auto-Retire — Daily Bleeder Check | dispatch input 'apply' defaults to '0', shadowing `apply || vars.*`
```

Q11 is advisory by design, so this did not block the merge. The question was whether
`auto-retire-daily.yml` is a second instance of the false-green bug or a legitimate use of
the same idiom. It had to be decided with evidence, not by pattern-matching.

## 2. The evidence

**The variable does not exist.** `gh api .../actions/variables` filtered to `AUTO_RETIRE`
returns nothing. So today the scheduled path resolves `'0'` from the final fallback.

**The scheduled path is the one that reads the variable.** `apply` is a
`type: choice` input over `["0", "1"]`, so on a dispatch `github.event.inputs.apply` is
*never* empty — it is always `"0"` or `"1"`. `vars.AUTO_RETIRE_APPLY` is therefore only
reachable from the cron, which is exactly the path that drives the automation.

**Six consecutive scheduled runs are clean dry-runs:**

```
2026-12-01T09:21:31Z  success  run=46615648245
2026-11-30T09:20:05Z  success  run=46389521048
2026-11-29T09:13:33Z  success  run=46246338510
2026-11-28T09:13:34Z  success  run=46129457811
2026-11-27T09:14:43Z  success  run=45972080899
2026-11-26T09:14:45Z  success  run=45790170660
```

**The default is the fail-safe direction.** `"0"` means dry-run. A dispatch someone forgets
to configure cannot start quarantining picks. Compare `sign-coherence-gate.yml`, where
`"367"` turned a real regression into a green light — the danger there was the *loosening*
direction, and the shadowed value *was* the gate threshold itself.

Verdict: **legitimate.** This is the case Q11 was deliberately made advisory to protect.

## 3. What was actually wrong — the comment

The header read:

> DRY-RUN by default — flips to apply only when AUTO_RETIRE_APPLY repo variable is "1"
> (set via repo settings or workflow_dispatch input).

That is true for the cron and misleading for a dispatch. The concrete failure it invites:
someone sets `AUTO_RETIRE_APPLY=1`, tests it by pressing **Run workflow** with `apply` left
at its default, sees a dry-run, and concludes the repo variable is broken. It isn't — the
input shadowed it. That is a diagnostic trap, and it is the same root cause #1284 fixed,
just without the security consequence.

So the fix is to make the file say what it does, in the place a debugger will look. The YAML
comment now states: the choice input always wins on dispatch; the variable governs the
scheduled path only; the variable does not currently exist; the default is deliberate and
fail-safe; and the Q11 finding is knowingly accepted, with the reason it differs from
`sign-coherence-gate.yml`.

The Q11 docstring carries the same note under **"Known accepted instance (reviewed
2026-12-01, do not 'fix' it blindly)"** so the next person to see `Q11 findings: 1` finds the
decision instead of re-litigating it or "fixing" it by clearing the default on a
`type: choice` input (which GitHub rejects unless `""` is added to `options`, and which would
remove the fail-safe).

## 4. Verification

Comment-only edits, so the check is that nothing moved:

```
$ python -m py_compile tools/gha_quality_framework.py
py_compile OK

$ python -c "yaml.safe_load(open('.github/workflows/auto-retire-daily.yml'))..."
default repr: '0'                      # workflow still valid, default unchanged

$ pytest tests/test_gha_quality_framework_q11.py -q
6 passed

$ python tools/gha_quality_framework.py --self-test
SELF-TEST PASS

$ python tools/gha_quality_framework.py --dry-run --no-runtime --json
Q11 findings: 1 | blocking: 101 | aggregate: 95.0

$ python tools/gha_quality_framework.py --check --no-runtime --baseline GHACTIONS_LIVE/gha_quality_baseline.json
--check (baseline): 0 NEW blocking violation(s) of 101 total
```

`Q11 findings: 1` is the expected end state. `blocking: 101` and `aggregate: 95.0` are
byte-identical to pre-change, confirming the docstring edit added no findings.

## 5. Reproduce

```bash
# the variable really is absent
gh api "/repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/variables" \
  --jq '.variables[] | select(.name|test("AUTO_RETIRE"))'     # -> (no output)

# the input is a closed choice, so a dispatch can never leave it empty
gh api "/repos/eltonaguiar/findtorontoevents_antigravity.ca/contents/.github/workflows/auto-retire-daily.yml" \
  --jq .content | base64 -d | sed -n '11,22p'

# scheduled runs, all clean
gh api "/repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/workflows/auto-retire-daily.yml/runs?per_page=6" \
  --jq '.workflow_runs[] | "\(.created_at) \(.conclusion) event=\(.event)"'

# the rule, and the one accepted finding
python3 tools/gha_quality_framework.py --self-test
python3 tools/gha_quality_framework.py --dry-run --no-runtime --json | python3 -c \
  "import json,sys; [print(f['workflow'],'|',f['detail']) for f in json.load(sys.stdin)['findings'] if f['rule']=='Q11']"
```
