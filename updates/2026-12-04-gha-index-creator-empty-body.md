# Index All Creator Content: a 200 with an empty body, and a 5xx that exits 0

Follow-up to #1401, which hardened `.github/workflows/index-creator-content.yml`
against `curl exit 56` after run `47262209721`. That PR added a retry wrapper with
`-w '%{http_code}'`, `::error` annotations and a batch-4 split. Two holes survived.

## Hole 1 — HTTP 200 with a 0-byte body was treated as success

```bash
if [ "$RC" -eq 0 ] && [ "$HTTP_CODE" = "200" ]; then
  echo "✓ ${LABEL}: HTTP 200 on attempt ${attempt}"
  exit 0
fi
```

A `200` carrying an empty body passes this test: `curl` wrote the file from `-o`,
wrote nothing into it, and exited 0. The step prints `✓` and goes green. This is the
exact "accepts the request, produces nothing" case the original bug report was
about — the connection now succeeds but the indexing result is empty.

`Check Results` would later fail the job on the missing `"ok":true`, so it was not
fully silent, but the failing message named neither the HTTP status nor the fact
that the body was empty, and each batch's own step reported success.

## Hole 2 — a non-200 response exited **0**

```bash
exit "${RC:-1}"
```

`RC` is curl's exit code. For a reachable server answering `500`, curl exits `0`,
so this line ran `exit 0`: the step printed an `::error` annotation and then
**passed**. An annotation colours the log without failing the step; only the exit
code does that. That is the "unfailable step" class the #1389 audit counted 102
instances of — here it was created by the fix itself.

## What changed

- Empty body: a `200` with a 0-byte output file now counts as a failed attempt,
  retries like a network error, and after the last attempt emits
  `::error title=Empty response body::` and exits **1**.
- Non-200: the final exit is `1` whenever the status is not 200 (curl's own code is
  still reported in the annotation).
- Success line now states the body size (`(1234 bytes)`), so a suspiciously small
  batch is visible without reading the JSON.

## Verification

- `python3 -c "import yaml; yaml.safe_load(...)"` — the workflow parses.
- `tests/test_index_creator_workflow_curl.py` extracts the helper **out of the YAML**
  (not a copy), dedents the heredoc and drives it with a stub `curl` and a no-op
  `sleep` on `PATH`:
  - `200` + body → exit 0, `HTTP 200 on attempt 1`, byte count printed;
  - `200` + empty body → exit 1, `::error title=Empty response body::`;
  - `500` + body → exit 1 (not 0), three attempts, `last_http=500`;
  - `500` then `200` → exit 0 on attempt 2, so retries still work.
- The four cases above are the whole behavioural surface of the change; nothing in
  the workflow was altered beyond the helper body and the two exits.

## Not verified

The real endpoint was not re-hit from this session (the failure needs the host's
~120s proxy cliff to reproduce, and #1401's own test plan defers the live proof to
a `workflow_dispatch` run after merge). The next scheduled run at 03:47Z is the
end-to-end check.
