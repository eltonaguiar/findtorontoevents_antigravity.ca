# GHA: Index All Creator Content — curl exit 56 harden

**Date:** 2026-12-04  
**Lane:** theorylab  
**Workflow:** `.github/workflows/index-creator-content.yml`  
**Evidence run:** [47262209721](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47262209721)  
**Tracking:** [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389)

## What failed

Scheduled run `47262209721` (2026-12-04T03:50:57Z) failed on step **Batch 4 - remaining creators** with **curl exit 56** (`CURLE_RECV_ERROR`).

- Batches 1–3 (`limit=15`) succeeded.
- Batch 4 (`offset=45&limit=30`) started `03:53:45Z` and died at `03:55:45Z` (~**120s**), before the configured `--max-time 300`.
- Endpoint URL: `https://findtorontoevents.ca/fc/api/index_all_creators.php?offset=45&limit=30`
- Direct probe of the same PHP endpoint with `limit=1` returns HTTP 200 / `"ok":true` in ~5s — not a bad deploy or auth failure.

## Root cause

1. **Peer reset mid-response (~120s host/proxy cliff):** curl 56 is a receive/network failure, not HTTP 4xx/5xx or auth. Timing matches a common intermediary cut, not the client `--max-time`.
2. **Batch 4 was oversized:** `limit=30` roughly doubles work vs batches 1–3 (`limit=15`). At ~5s/creator, limit=30 can exceed ~120s while limit=15 stays under.
3. **No retries / weak failure signal:** a single bare `curl -s --max-time 300` with no backoff and no `::error` annotation made a transient (or size-induced) reset a hard red.

Not ModSecurity (no 403/406 body), not wrong URL, not missing credentials.

## Fix (minimal)

In `index-creator-content.yml` only:

- Shared `/tmp/curl_index_batch.sh` helper: **3 attempts**, exponential backoff (15s → 30s), `--connect-timeout 30`, `--max-time 300`, loud `::error` on final failure with URL / exit / HTTP code (no `|| true` / `continue-on-error`).
- Split former batch 4 (`limit=30`) into **batch 4 + batch 5** at `limit=15` each so each call stays under the ~120s cliff.
- Job `timeout-minutes`: 15 → **30** to leave room for retries.
- Check Results now covers batches 1–5 and fails loudly if any file lacks `"ok":true`.

## Verification

- Failed evidence: `gh run view 47262209721 --log-failed` → exit 56 on Batch 4 only.
- Live probe: `curl …/index_all_creators.php?offset=0&limit=1` → HTTP 200, `"ok":true`.
- YAML change is workflow-only (no PHP touched).

## Follow-up (out of scope)

DB currently reports ~115 creators; this workflow still only walks offsets 0–74. Extending coverage beyond that is a separate change.
