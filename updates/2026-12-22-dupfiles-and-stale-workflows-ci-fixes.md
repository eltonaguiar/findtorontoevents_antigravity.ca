# 2026-12-22 — Two CI defects found by reading run logs, not by trusting summaries

## 1. branch-large-file-dup-guard: `TypeError: findings.map is not a function`

**Broken:** the guard's scan step worked (run 50591389955: "scanned 54 branches, 20.0 MB
threshold", 32 findings, 7,329,218,631 bytes total). The job then failed in
"Update job health page with timestamped alert":

```
TypeError: findings.map is not a function
```

**Cause:** `.github/workflows/branch-large-file-dup-guard.yml` parsed
`branch_large_blob_findings.json` as a JSON **array**, but
`tools/branch_large_blob_guard.py` writes an **object** —
`{"findings": [...], "on_main_only": [...]}`. Lines 138/148/151 then called
`.map` / `.length` / `.slice` on a non-array. The guard was reporting a job failure
every run while its actual work succeeded, which is how "1064 MB across 33 branches"
got mistaken for the whole finding set (the real total is 7.3 GB across 54 branches).

**Fix:** accept either shape and degrade to `[]`:

```js
const raw = JSON.parse(fs.readFileSync('branch_large_blob_findings.json', 'utf8'));
const findings = Array.isArray(raw) ? raw : (raw && Array.isArray(raw.findings) ? raw.findings : []);
```

A future shape change can now only silence the alert page; it cannot crash the job.

## 2. gha-stale-workflows-audit: `gh` stderr swallowed, failure unattributable

**Broken:** run 50979385785 failed at
`tools/find_stale_github_workflows.py` line 28/62 with

```
CalledProcessError: Command '['gh','api','repos/.../actions/workflows?per_page=100&page=1']' returned non-zero exit status 1
```

The message names the command but not the API error, and `capture_output=True` discarded
the gh stderr — so a transient 502, a rate limit, and an auth failure were all
indistinguishable in the log.

**Fix:** `gh_api_json()` now retries 3× with 2s/4s backoff, treats a non-JSON body as a
failure (proxies can return partial bodies), and raises a `RuntimeError` carrying the
stderr text. Verified against a non-existent repo, which now reports:

```
RuntimeError: gh api repos/eltonaguiar/definitely-not-a-repo-xyz/actions/workflows?per_page=100&page=1
failed after 3 attempt(s): gh: Not Found (HTTP 404)
```

**Not verified:** whether the original 05:16Z failure was transient or a real quota
problem. The fix makes the next occurrence self-diagnosing rather than guessing.

## Verification
- `node --check` on the edited workflow's script body: the two new lines are plain JS
  (the extracted snippet still contains top-level `await`, which is valid inside
  `actions/github-script`'s async wrapper — not a syntax error in context).
- `py_compile` on the Python tool: clean.
- Behavioural test of the retry/error path against a bogus repo: shown above.
