# Push instructions: what to land, and what NOT to land

**Date:** 2026-12-01 · **For:** anyone with push rights on
`eltonaguiar/findtorontoevents_antigravity.ca`

Everything below was executed against `origin/main` (`e84c4fb7159a`) in a
throwaway worktree before being written down. Nothing here is inferred.

## Read this first: one of the two fixes is withdrawn

| item | verdict | why |
|---|---|---|
| Pages deploy → push `_site` to `gh-pages` | **DO NOT LAND** | Main's deploy is green. This rewrite would replace a working path with an untested one. |
| 50webs ingest read path (4 files) | **LAND** | The workflow has failed 6/6 runs. Patch applies clean. |
| `feature_signals_latest.json` bare `NaN` | **LAND** | Still present on main; 3 tokens; fails strict JSON. |
| `etf_sector_rotation.py` NaN guard | LAND (optional) | Separate concern, applies clean. |
| `tools/agent_ownership.json` | **SKIP** | Registry file; cherry-picking it conflicts. Merge by hand or drop. |

### Why the Pages rewrite is withdrawn

`research/GHA_HEALTH_AUDIT_2026-12-01.md` §9 argued that
`build_type: legacy` + `source: gh-pages` makes `actions/deploy-pages` unable to
deploy, so the workflow had to be rewritten. That is wrong, and the run record
says so:

```
run 46586407639  2026-12-01T05:54Z  conclusion: success
  Upload artifact                        success
  Wait for the pages artifact to be addressable  success
  Deploy to GitHub Pages                 success
  Verify deployment                      success
site https://eltonaguiar.github.io/findtorontoevents_antigravity.ca/ -> HTTP 200
```

7 of the last 8 runs are green. What fixed it was the artifact-addressability
wait step main added — the race §1b originally suspected. `deploy-pages` works
here. §9 is retracted in place.

---

## Step 0 — work in a worktree, not the main checkout

The main checkout has other agents' uncommitted work. Do not switch branches in
it.

```bash
cd /home/eaguiar2015/findtorontoevents_antigravity.ca
git fetch origin
git worktree add /tmp/land -b ingest-50webs-read origin/main
cd /tmp/land
```

## Step 1 — apply the ingest patch

```bash
git diff origin/main 5ff5b82652c0 -- \
  scripts/db_read_runner.php \
  tools/db_http_reader.py \
  alpha_engine/forward_observations_ingest.py \
  .github/workflows/forward-observations-ingest.yml | git apply --index
```

`5ff5b82652c0` exists in this clone. A copy of the same patch is committed at
`updates/2026-12-01-ingest-50webs.patch` if you prefer `git apply` on a file.

What it does: the ingest reads its DB through a token-gated PHP endpoint on
50webs (`scripts/db_read_runner.php`) instead of connecting to MySQL from CI,
because `ejaguar1_stocks` refuses non-50webs connections. `tools/db_http_reader.py`
is the client; the ingest module and workflow are wired to it.

## Step 2 — verify before committing

```bash
python3 -c "import py_compile;py_compile.compile('alpha_engine/forward_observations_ingest.py',doraise=True)"
php -l scripts/db_read_runner.php
python3 -c "import yaml;yaml.safe_load(open('.github/workflows/forward-observations-ingest.yml'));print('yaml ok')"
```

Expected (confirmed on this machine): `py_compile` silent, `No syntax errors
detected in scripts/db_read_runner.php`, `yaml ok`.

## Step 3 — fix the bare NaN on main

`origin/main:audit_dashboard/data/feature_signals_latest.json` contains 3 bare
`NaN` tokens and fails strict JSON. `tools/sanitize_json_nan.py` is **not on
main**, so use this self-contained command:

```bash
python3 - <<'PY'
import json, math, pathlib
def clean(o):
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [clean(v) for v in o]
    return o
p = pathlib.Path('audit_dashboard/data/feature_signals_latest.json')
p.write_text(json.dumps(clean(json.loads(p.read_text())), indent=2, allow_nan=False) + "\n")
PY
```

**Trap:** `json.dumps(..., allow_nan=False)` on its own *raises* —
`ValueError: Out of range float values are not JSON compliant: nan` — because
`json.loads` maps `NaN` to `float('nan')` rather than preserving the token.
The values must be replaced first, which is what `clean()` does. Verified:
strict parse passes afterwards, and a second pass is a no-op.

## Step 4 — optional: the ETF NaN guard

```bash
git apply --index updates/2026-12-01-etf-nan.patch
```

## Step 5 — commit and open a PR

```bash
git add -A
git commit -m "Read the ingest's DB from 50webs; make feature_signals strict JSON"
git push -u origin ingest-50webs-read
gh pr create --fill --base main
```

## Step 6 — after merge, prove it works

```bash
gh workflow run forward-observations-ingest.yml
sleep 60
gh run list --workflow=forward-observations-ingest.yml --limit 1
```

Success criterion: the run goes **green** where it has failed 6/6 times
(most recent failure 2026-12-01T01:09Z), and the ledger gains rows. If it is
still red, the failure will now name the HTTP endpoint rather than a MySQL
connection — send that back rather than retrying.

## Secrets

All four are already set on the repo (verified via `gh secret list`), so no
secret work is needed: `FTP_HOST`, `FTP_USER`, `FTP_PASS` (updated 2026-11-26),
`DB_SCRIPT_TOKEN`.

## What is deliberately NOT in this patch

`tools/agent_ownership.json`. Every commit in my series touches it, so
cherry-picking the series conflicts there. It is a coordination file, not a fix;
resolve it by hand if the guard complains, or leave it to the guard's defaults.
