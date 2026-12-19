# GHA Workflow Census: network headroom for the push helper

**What was broken**
Run 50454097814 aborted in `Commit census` although the census itself succeeded:
`GIT_NET_TIMEOUT` (default 120 s) was consumed by two blobless fetches of this
371k-commit repo, then the 75 s rebase/merge caps, and the 480 s `MAX_TOTAL_SECONDS`
budget ran out before the push could retry successfully.

**What changed** (`.github/workflows/gha-workflow-census.yml` only)
`GIT_NET_TIMEOUT=240 MAX_TOTAL_SECONDS=900` for `safe_commit_push.sh`. The helper's
retry, jitter and fail-fast logic are untouched, and 900 s still fits the job's
20-minute timeout. Other workflows keep the defaults.

**Verified**
Patched YAML parses; the race is intermittent (7 of 8 recent runs were already green),
so the next scheduled run is the check that the change did no harm.
