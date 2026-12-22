# 2026-12-22 — Reading GitHub Actions logs with a logged-in browser, zero API calls

## Why

The REST log endpoints (`/actions/runs/<id>/logs`, `/actions/jobs/<id>/logs`) need a token and
consume quota. During this triage that quota was the binding constraint: 443 workflows, ~99
failures, and every "read the log" step competed for the same budget.

## What the web UI actually does (reverse-engineered from the page, not guessed)

1. `/{owner}/{repo}/actions/runs/{run}/job/{job_id}` renders a **truncated** log view:
   "This step has been truncated due to its large size. View the raw logs from the menu once
   the workflow run has completed."
2. That menu item's href is **`/{owner}/{repo}/commit/{sha}/checks/{check_run_id}/logs`** —
   keyed by the **check-run id, not the job id**. This is why
   `/actions/jobs/<job_id>/logs` and `/actions/runs/<run>/jobs/<job_id>/logs` both return 404:
   they are the API's shape, not the web UI's.
3. That path 302s to
   `https://productionresultssa*.blob.core.windows.net/.../job-logs.txt?<signed SAS>`
   serving `text/plain`. A `fetch()` from the page is **CORS-blocked**; a tab navigation
   follows the redirect and the entire file lands in the DOM as body text.
4. Whole-run archive: `/{owner}/{repo}/suites/{suite_id}/logs?attempt=N`.

Net effect: an already-logged-in browser can produce the complete log text with no token, no
quota and no cookie handling — the session stays inside the browser.

## Tool

`tools/gha_logs_via_browser.py` implements 1→3 against a local BrowserOS neo MCP endpoint
(`http://127.0.0.1:9010/mcp`), so it is an operator tool, not a CI step (CI has no logged-in
browser). CLI:

```
python tools/gha_logs_via_browser.py --run 50591389955
python tools/gha_logs_via_browser.py --run 50591389955 --grep TypeError,Traceback
python tools/gha_logs_via_browser.py --url <run or job url> --outdir ./logs --json
```

It enumerates jobs from the run page, resolves each job's raw-logs href, follows it, strips the
`2026-12-22T05:25:51.8382211Z ` timestamp prefixes, writes one `.log` per job and reports
`--grep` matches. Exit 1 when a requested pattern matches nothing.

## Verification (real runs, this session)

- `--run 50972106060` (claude-gainer-ml-live, single job): 409 lines / 24,315 chars, found
  `TypeError: __cinit__() takes exactly 4 positional arguments (3 given)`.
- `--run 50591389955` (branch-large-file-dup-guard, multi-job): job enumeration + raw read in
  **7 s**, found `TypeError: findings.map is not a function` — independently confirming the
  defect fixed in 1672f31898f5.

## Why not `kalil0321/reverse-api-engineer`

RAE does the same job generically: drive a browser, capture a HAR, have an LLM write a client.
For this target the LLM step is unnecessary — the endpoint set is three paths and the auth is
"whatever the tab already has", so a 200-line deterministic script is smaller, reviewable and
has no model dependency, no Node toolchain and no HAR parsing. If Github's UI changes shape, the
failure is a missing selector (visible immediately) rather than a plausible-looking generated
client that silently returns nothing.

## Limits

- A step's on-page view is truncated; always prefer the raw-logs href (the tool does).
- Queued jobs legitimately show zero lines.
- The signed blob URL expires in ~3 h — fine for immediate reads, not for storing links.
