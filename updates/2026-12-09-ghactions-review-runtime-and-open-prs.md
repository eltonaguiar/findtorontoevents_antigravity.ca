# GH Actions review — runtime states + open PRs (2026-12-09, 03:15–03:30Z)

Continued review of the GHACTIONS corpus
(<https://eltonaguiar.github.io/GHACTIONS/> and
`eltonaguiar/GHACTIONS/eltonaguiar/findtorontoevents_antigravity.ca`) against the
live state of `eltonaguiar/findtorontoevents_antigravity.ca`.

## Method (and the trap that had to be avoided first)

- `gh` is authenticated with `repo` + `workflow` scopes, so runs, jobs, PRs and
  failed logs are all readable directly.
- **Every run was scoped by branch.** `gh run list` without `--branch main`
  interleaves PR-branch pushes, and this repo has already been bitten by that
  (PR #1664: *"the 'latest run' is read from any branch, so 6 of 12 ACTIVE reds
  were not reds"*). Doing it unscoped here reproduces the same false alarm at
  larger scale.
- Annotations read with `tools/gha_run_annotations.py`, raw failed-step logs with
  `gh run view --log-failed`.

## Finding 1 — `main` has ONE red, not a dozen

Unscoped, the last 100 runs look alarming: `master-picks-health` failure ×8,
actionlint ×5, Protected Path Guard ×3, prereg-denominator-guard ×2.

Scoped to `main` (last 120 runs, 66 workflows): **1 failure — `CI Tests`.**

The 8 `master-picks-health` "failures" are PR-branch push runs:

```
48219348854  branch=fix/gha-active-picks-xauusd-and-discord-heartbeat-20261209
48219272619  branch=fix/prereg-guard-rebased-20261209
```

Reproducer:

```bash
gh run list --repo eltonaguiar/findtorontoevents_antigravity.ca \
  --branch main --limit 120 --json workflowName,conclusion
```

## Finding 2 — main's red is one test, and PR #1722 already targets it

Run `48217150313`, jobs `test (3.11)` and `test (3.12)`, both fail at
`Run all tests (gating — known-drift quarantined)`:

```
FAILED tests/test_workflow_pythonpath.py::test_real_repository_guard_fails_when_pythonpath_is_stripped
E   AssertionError: repo-package-as-script guard: 1 invocation(s) checked, 0 violation(s)
E   assert 0 == 1
```

The fixture strips `PYTHONPATH` and expects the guard to *find* a violation. On
`main` there is now only **1** candidate invocation, and it does not violate — so
the guard correctly reports 0 and the fixture's `assert 0 == 1` fails. This is a
**fixture that depends on live repository state**, not a product bug: it goes red
whenever the last offending invocation is cleaned up. PR #1722
("make the pythonpath guard fixture self-sufficient") is the right fix shape.

## Finding 3 — the PR-branch reds are one YAML defect, broadcast

Annotation for the PR-branch `master-picks-health` runs:

```
ERROR [Invalid workflow file:] (Line: 12, Col: 3): 'PYTHONPATH' is already defined
```

A duplicate `env:` key makes the workflow **invalid**, so the run is a startup
failure — nothing executes, and the report still shows a red workflow name.

Verified this is *not* a `main` defect: on `main`,
`master-picks-health.yml` line 12 is `PYTHONUNBUFFERED: 1`, and a duplicate-key
scan of all **410** workflow files on `main` returns **0** files.

```bash
# duplicate-key scan used (custom SafeLoader mapping constructor)
python3 - <<'PY'
import glob, yaml
from yaml.constructor import ConstructorError
class Dup(yaml.SafeLoader): pass
def cm(l, n, deep=False):
    seen = set()
    for k, v in n.value:
        kk = l.construct_object(k, deep=deep)
        if kk in seen: raise ConstructorError(None, None, f"dup key {kk}", k.start_mark)
        seen.add(kk)
    return yaml.SafeLoader.construct_mapping(l, n, deep)
Dup.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, cm)
for f in sorted(glob.glob('.github/workflows/*.yml')):
    try: yaml.load(open(f, encoding='utf-8'), Loader=Dup)
    except ConstructorError: print("DUP", f)
    except Exception: pass
PY
```

Blast radius is per-PR, not per-repo: #1723 and #1724 each fail the same trio
(`actionlint`, `guard`, `test (3.11)`, `test (3.12)`), and #1726 fails actionlint
alone. **PR #1725 fixes the duplicate-PYTHONPATH class**, so it unblocks the
others more than its own diff suggests.

## Finding 4 — masked and skipped work inside the green CI run

Main's `CI Tests` run carries debt that the eventual green check will hide:

| Signal | Count | Meaning |
|---|---|---|
| `WARNING … No files were found with the provided path: coverage.xml` (both jobs) | 2 | coverage has **never** been uploaded; the artifact step is decoration |
| `SKIPPED … could not import 'pydantic'` | 3 modules | schema tests never run in CI |
| `SKIPPED … could not import 'torch'` | 1 module | attention-sequence test never runs |
| `SKIPPED … dashboard_data.json missing` | 4 tests | live-data invariants never run in CI |
| `SKIPPED … feature/helpers removed` | 3 tests | dead fixtures |
| `NOTICE … known-drift test skipped at collection (payload-gated)` | 10 per job (20 total) | a whole quarantine tier is payload-gated off |

The `pydantic` skips are the cheapest real win: installing it turns 3 module-level
skips into actual coverage.

## Finding 5 — open PRs (19), and three that trigger nothing

19 PRs open, most opened in the last hour by parallel agents. All report
`mergeable: UNKNOWN` (GitHub had not yet computed mergeability — not a defect).

| PR | failing checks | note |
|---|---|---|
| #1726 | 1 (actionlint) | "Protected Path Guard crashes on every PR" |
| #1725 | 0 | fixes the duplicate-PYTHONPATH class |
| #1724 | 4 | XAUUSD→GC=F map + Discord heartbeat cron |
| #1723 | 5 | prereg Bonferroni denominator |
| #1722 | 1 | main's pythonpath fixture |
| #1668/#1646/#1620/#1572 | 4/4/4/3 | older, still red |

**#1694, #1666, #1656 report `NO CHECKS` at all** — their pushes triggered no
workflow. That is either a `paths:` filter or a `[skip ci]` token on a hand-written
source change, which this repo's AGENTS.md explicitly forbids:

> "A commit touching `tools/`, `tests/`, `.github/workflows/`, `docs/`, or any
> hand-written source **MUST be able to trigger CI**".

Worth resolving one-by-one, since a fix PR with no CI evidence cannot be trusted
on merge.

## Finding 6 — the GHACTIONS corpus is fresh, but its PR layer is nearly empty

- Corpus commits are current (`2026-12-09T03:15:54Z`, "add disabled-workflow state
  column + filter").
- The published page self-reports: 442 workflow files, 5,839 gzip log files,
  86 review stubs, 442 stored YAMLs, 414 run JSONs, **39 PR folders tracked**.
- Actual `PRS/` directory contains **2 entries**: `README.md` and `PR-1703`.
  PR-1703 is not among the 19 currently open. So PR coverage is ~1 of 19, and the
  one entry is stale.

The site's own disclaimer is accurate — *"the inventory is populated; the evidence
layer is partial"* — and the PR layer is the least populated part. Log/YAML/run
coverage is genuinely there; treat the "39 PRs tracked" line as an aspiration
until `PRS/` has folders for the current open set.

## Recommended order of operations

1. **Merge #1725** — removes the duplicate-`PYTHONPATH` class failure from every
   PR branch (unblocks #1723, #1724, #1726's lint).
2. **Merge #1722** — clears `main`'s only red, with the fixture made
   self-sufficient rather than by relaxing the assertion.
3. **Add `pydantic` to the CI test environment** — converts 3 module-level skips
   into coverage; decide separately on `torch` (heavy).
4. **Make `coverage.xml` absence fail the step** (or delete the upload step) —
   currently the artifact pipeline reports success while producing nothing.
5. **Investigate #1694/#1666/#1656's missing runs** — a source-touching commit
   that triggers no CI contradicts AGENTS.md.

## Verification commands

```bash
gh run list --repo eltonaguiar/findtorontoevents_antigravity.ca --branch main \
  --limit 120 --json workflowName,conclusion,createdAt
gh api repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48219348854 \
  --jq '.head_branch, .event, .conclusion'
gh run view 48217150313 --repo eltonaguiar/findtorontoevents_antigravity.ca --log-failed \
  | grep -E "FAILED|short test summary" -A 12
gh pr checks 1723 --repo eltonaguiar/findtorontoevents_antigravity.ca
```
