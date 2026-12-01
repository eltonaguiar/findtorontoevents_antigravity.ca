# Sign-Coherence Gate reported a false green in a manual dispatch, and a quality rule now catches the class

**Date:** 2026-12-01
**Files changed:** `.github/workflows/sign-coherence-gate.yml`, `tools/gha_quality_framework.py`, `tests/test_gha_quality_framework_q11.py`

## 1. What was broken

`sign-coherence-gate` failed six consecutive nightly crons (2026-11-26 → 2026-12-01). The
last one, run `46578166289`, failed in `Gate decision`:

```
Sign-flips found: 1
Baseline (max allowed): 0
##[error]Sign-flip count regressed: 1 > 0 baseline. The resolver corruption is growing.
```

That verdict is **correct**. `vars.SIGN_FLIP_BASELINE` is `0` (the post-purge target), and
`reports/sign_coherence_2026-12-01.json` shows one genuine flip:

```
iso_dna_revival_AVAXUSDT_1289135247  genome / st_fear_greed_contrarian (Revival)
LONG AVAXUSDT  entry 8.74  exit 8.656   status WON
stored_pnl_pct 6.968   recomputed_pnl_pct -0.9611   flip_kind stored_positive_actual_negative
```

A LONG that exited 1% *below* entry was stored as a **+6.97% winner**. That is exactly the
class the gate exists to catch, and the gate caught it.

The defect is what happened next. A manual dispatch at 14:57 of the same commit
(`c6d1d7bcffae`) reported **success**:

```
2026-12-01T04:46:36Z  failure  event=schedule
2026-12-01T14:57:11Z  success  event=workflow_dispatch
```

Cause — `workflow_dispatch` declared a non-empty default:

```yaml
workflow_dispatch:
  inputs:
    baseline:
      default: "367"                                    # <-- wins every dispatch
...
BASELINE: ${{ github.event.inputs.baseline || vars.SIGN_FLIP_BASELINE || '367' }}
```

`github.event.inputs.baseline` is `"367"` on every dispatch, so the `||` fallback never
evaluates. `1 > 0` is a real regression; `1 > 367` is a green light. **Same commit, same
flip count, opposite verdicts, and neither log named which baseline it had used** — you
had to diff two runs' `Baseline (max allowed):` lines to discover it.

This is the failure mode that matters: a gate that a human can accidentally turn off by
pressing "Run workflow" is not a gate.

## 2. What I changed

**The workflow.** `default: "367"` → `default: ""`, with a comment recording the
2026-12-01 measurement so nobody restores it. An empty string is falsy, so the chain now
reaches `vars.SIGN_FLIP_BASELINE` exactly as the cron does; passing an explicit value
still overrides. The `Summary` step's identical expression is fixed by the same change.

**The rule, so the idiom cannot come back.** `tools/gha_quality_framework.py` gains
**Q11 `dispatch-default-shadows-var`** (severity P2 = advisory, weight 3):

- parses `on.workflow_dispatch.inputs.*.default`
- scans every string leaf in the workflow for `(github.event.inputs|inputs).<name> || vars.`
- fires when that name's default is non-empty
- stays silent when the default is `""`, when there is no `|| vars.` fallback, or when the
  input is not declared

It is deliberately **not** blocking. `auto-retire-daily.yml` has the same shape with
`apply: "0"` — a *fail-safe* default (dry-run unless explicitly told otherwise), which is
the correct use of a non-empty default. A rule that failed the build on that would be
wrong, so Q11 reports the pair and leaves the judgement to a reviewer. It is named in
`RULES`/`WEIGHTS`, merged in `build_report()`, and its self-test covers both the firing and
the silent case.

## 3. Verification

```
$ python tools/gha_quality_framework.py --self-test
Q11: PASS (fires on bad, silent on good) - 1 finding(s)
SELF-TEST PASS
```

All eleven rules still pass their fixtures, and `test_self_test_covers_every_declared_rule`
fails if a rule is ever added to `RULES` without a self-test.

Against the real repo, before the workflow fix:

```
Q11 findings: 2
 - Auto-Retire — Daily Bleeder Check | dispatch input 'apply' defaults to '0', shadowing `apply || vars.*`
 - Sign-Coherence Gate              | dispatch input 'baseline' defaults to '367', shadowing `baseline || vars.*`
```

After the workflow fix: **1 finding**, the `auto-retire` fail-safe. `sign-coherence-gate` is
clean, and `--check --baseline GHACTIONS_LIVE/gha_quality_baseline.json` still reports
`0 NEW blocking violation(s) of 101 total` — Q11 adds findings without moving the gate.

```
$ pytest tests/test_gha_quality_framework_q11.py -q
6 passed
```

| Test | Asserts |
|---|---|
| `test_non_empty_default_shadows_the_variable` | one finding, `evidence=default=367`, "shadowing" in detail |
| `test_empty_default_leaves_the_variable_reachable` | identical workflow with `default: ""` → no findings |
| `test_a_bare_input_without_a_vars_fallback_is_not_a_shadow` | no `|| vars.` → no findings |
| `test_q11_is_advisory_so_it_cannot_break_the_build` | P2 ∉ `BLOCKING_SEVERITIES` |
| `test_q11_reads_the_plain_inputs_context_too` | `inputs.x` spelling detected |
| `test_self_test_covers_every_declared_rule` | every `RULES` key has a self-test line |

## 4. What this does NOT fix

**The six nightly failures were correct and this PR does not make them green.** The gate
will keep failing while `n_sign_flips > 0`, which is the intended behaviour — the 1 flip
above is a real wrong-sign `pnl_pct` in `genome`/`st_fear_greed_contrarian`. The remedy is
the staged purge:

```bash
python3 audit_trail/sign_flip_purge.py            # dry-run, shows the rows it would rewrite
python3 audit_trail/sign_flip_purge.py --apply    # rewrite them, then re-run the gate
```

What this PR removes is the **false green**: a manual dispatch can no longer report success
by accident.

## 5. Reproduce

```bash
# the two opposite verdicts on one commit
gh api "/repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/workflows/sign-coherence-gate.yml/runs?per_page=3&branch=main" \
  --jq '.workflow_runs[] | "\(.created_at) \(.conclusion) event=\(.event)"'

# the baseline each run actually used
gh api "/repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/variables" \
  --jq '.variables[] | select(.name=="SIGN_FLIP_BASELINE")'      # -> 0
# ... versus the dispatch input default, which was 367

# the flip itself
gh api "/repos/eltonaguiar/findtorontoevents_antigravity.ca/contents/reports/sign_coherence_2026-12-01.json" \
  --jq .content | base64 -d | head -40

# the rule
python3 tools/gha_quality_framework.py --self-test
python3 tools/gha_quality_framework.py --dry-run --no-runtime --json | python3 -c \
  "import json,sys; [print(f['workflow'], f['detail']) for f in json.load(sys.stdin)['findings'] if f['rule']=='Q11']"
pytest tests/test_gha_quality_framework_q11.py -q
```
