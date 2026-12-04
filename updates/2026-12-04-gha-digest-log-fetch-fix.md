# GHA Failure Digest log fetch — use `gh run view --log` (not `gh api .../logs`)

**Date:** 2026-12-04
**Files:** `tools/gha_raw_logs.py`, `tests/test_gha_raw_logs_escape.py`
**Consumer:** `.github/workflows/gha-failure-digest.yml` → issue #1389
**Related:** PR #1397 (first pass: probe `--allow-escape-sequences`); this follow-up replaces that path.

## What was broken

Every entry in the digest issue carried a **fetch error instead of a diagnosis**:

```
- **fetch error:** gh api /repos/.../actions/jobs/144769361741/logs... failed rc=1:
  the response contains terminal escape sequences; pass --allow-escape-sequences
  to output it anyway
```

PR #1397 patched `api_raw()` to probe for `--allow-escape-sequences` and append it
only on `/logs` endpoints. That still depends on a flag that **does not exist on
gh 2.45.0** and is easy to get wrong across the fleet.

## What changed (this follow-up)

`tools/gha_raw_logs.py`:

- **`fetch_job_log()`** calls `gh run view <run_id> --repo <repo> --log --job <job_id>`.
- **`fetch_job()`** uses that helper; the `gh api .../jobs/<id>/logs` path and the
  `_supports_escape_flag` / `--allow-escape-sequences` probe are **gone**.
- `clean_lines()` strips the `job<TAB>step<TAB>` prefix that `gh run view --log`
  adds, plus ANSI escapes and runner timestamps (kept from #1397).
- `extract_cause()` exit-code-only fallback from #1397 is unchanged: a bare
  `##[error]Process completed with exit code N` becomes the cause when nothing
  more specific survives the generic filter.

`.github/workflows/gha-failure-digest.yml` is unchanged — it already shells into
`tools/gha_raw_logs.py`; the fetch path lives in the tool.

## Verification

- `python3 -m py_compile tools/gha_raw_logs.py` → clean.
- `python3 -m pytest tests/test_gha_raw_logs_escape.py tests/test_gha_raw_logs_rate_limit.py -q`
  → pass (stubbed: proves `gh run view --log --job`, prefix strip, exit-code cause).
- Live smoke (gh 2.45.0): `gh run view <rid> --log --job <jid>` returns log text;
  `gh api --help` has **no** `--allow-escape-sequences`.

## Proof the fetch path is fixed

```text
fetch_job → fetch_job_log → ["gh", "run", "view", run_id, "--repo", repo, "--log", "--job", job_id]
```

No `gh api .../logs`. No `--allow-escape-sequences`.
