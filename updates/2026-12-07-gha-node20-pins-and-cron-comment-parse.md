# Two fleet-wide GHA hygiene defects: Node-20 action pins, and crons read out of comments

**Date:** 2026-12-07
**Files:** `.github/workflows/*` (8), `tools/_gen_gh_actions_doc.py`, `tests/test_gen_gh_actions_doc_cron.py`

## 1. Fourteen action pins still on Node-20-era releases

The runner logs the warning on every job that uses them:

```
Node.js 20 is deprecated. The following actions target Node.js 20 but are being forced to run
on Node.js 24: actions/checkout@v4
```

A whole-fleet count showed this is a tail, not a pattern — 422 workflows were already on
`actions/checkout@v6`, 371 on `actions/setup-python@v6`, 60 on `actions/upload-artifact@v6`:

| action | stale pin | count | fleet standard |
|---|---|---:|---|
| `actions/checkout` | `@v4` | 6 | `@v6` (422 uses) |
| `actions/setup-python` | `@v5` | 6 | `@v6` (371 uses) |
| `actions/upload-artifact` | `@v4` | 2 | `@v6` (60 uses) |

Bumped in the 8 files that carried them:

- `gha-skipped-run-gate.yml` (setup-python, upload-artifact)
- `gha-workflow-audit.yml` (upload-artifact)
- `gha-workflow-census.yml`, `gha-workflow-db-publish`/`strategy-hub-db-publish.yml`,
  `strategy-exploration.yml`, `panel-filename-guard.yml`, `hypothesis-registry-guard.yml`
  (checkout + setup-python)
- `protected-path-guard.yml` (checkout)

Targets are versions **already in use by the rest of this repo**, not a version guess. `checkout@v5`
and `setup-node@v5` were deliberately left alone: they target Node 24 already, so bumping them would
be churn for a warning they do not emit.

## 2. `_gen_gh_actions_doc.py` published disabled crons as live

`parse()` extracted schedules with a regex over the **raw file text**:

```python
cron = re.findall(r"cron:\s*['\"]([^'\"]+)['\"]", txt)
```

so a commented-out schedule counted. `.github/workflows/crypto-winner-scan.yml` is the clear case —
it carries its old every-15-minutes schedule commented out beside the live one:

```yaml
    # - cron: '*/15 * * * *'
    - cron: '2 */6 * * *'
```

Measured before the fix, on that file alone:

```
raw match  : ['*/15 * * * *', '2 */6 * * *', '2 3 * * 0']
stripped   : ['2 */6 * * *', '2 3 * * 0']
```

and the published inventory carried the phantom:

```
- **Cron:** `*/15 * * * *`, `0 */6 * * *`, `0 3 * * 0`
```

This is not cosmetic. Anything that measures "has this job run recently?" against the shortest
declared interval will report that workflow as **stale, expected every 15 minutes** while it is
healthy on a 6-hour cadence. That is exactly the false positive my 2026-12-07 census produced — 8
"stale" scheduled workflows, 0 of them real — before the parse was corrected. The bug was in my
throwaway script, and the same bug was sitting in the repo's own doc generator.

**Fix:** `strip_comments()` drops everything after `#` on each line before the cron regex runs. A cron
expression cannot contain `#`, so this is safe for the values extracted. `parse()` now also keeps the
raw text for triggers/scripts/JSON paths, which are unaffected. The module was given a `main()` guard
so `parse`, `strip_comments` and `build_document` are importable from tests.

`tools/gha_health_audit.py` and `tools/gha_quality_framework.py` were checked and are **correct
already** — they parse with `yaml.safe_load`, which discards comments. Only the doc generator used a
raw-text regex.

## Verification

```bash
python3 -m pytest tests/test_gen_gh_actions_doc_cron.py -q       # 6 passed
grep -rE "actions/(checkout@v4|setup-python@v5|upload-artifact@v4)" .github/workflows/ | wc -l   # 0
actionlint .github/workflows/<the 8 edited files>               # no new findings
```

The test that matters pins the defect itself:

```python
def test_raw_text_regex_would_have_matched_the_disabled_schedule(tmp_path):
    raw = _write(tmp_path).read_text(encoding="utf-8")
    assert "*/15 * * * *" in CRON_RE.findall(raw)
    assert "*/15 * * * *" not in CRON_RE.findall(strip_comments(raw))
```

so a future refactor cannot quietly reintroduce a raw-text parse.

## Not done here, on purpose

`docs/GITHUB_ACTIONS_INVENTORY_2026-05-15.md` is now regenerable correctly, but republishing it is a
**2,410-line diff** (415 workflows; the doc is stale by months and many cron minutes have been
re-staggered since). That is its own reviewable commit, not something to bury this fix inside.
