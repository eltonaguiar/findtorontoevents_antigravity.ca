# Correcting #1804: five of the six "new" pip caches were duplicates

## What was wrong

#1804 added `cache: 'pip'` + `cache-dependency-path: requirements.txt` to six
workflows. Five of them — `market_beating`, `self_optimizing_trading`,
`autonomous_trading`, `live_trading`, `ueps-pick-runner` — **already had a manual
`actions/cache@v6` step** over `~/.cache/pip`, named "Cache pip packages". So the
setup-python change added a second cache layer over the same directory: two restore
calls, two archive entries, two save paths, for one cache.

The first post-merge run shows it directly (`market_beating`, run 48329981685,
14:58Z):

```
Cache restored successfully
Cache restored from key: setup-python-Linux-x64-24.04-Ubuntu-python-3.11.18-pip-9dd13…
Cache hit for: Linux-pip-9dd13e…
Cache restored successfully
```

## What changed

Removed `cache: 'pip'` and `cache-dependency-path` from those five workflows only.
`verification-tests.yml` had no manual step, so its cache is genuinely new and stays.

Ten deleted lines, no other edits. The pre-existing manual steps and their keys are
untouched, so the cache entries that already restore keep restoring.

## Verification

- `yaml.safe_load` parses all six files.
- `actionlint` on the five: only the pre-existing `SC2129` style diagnostic in
  `self_optimizing_trading.yml` (identical on `main`).
- Measured on the merge run before this correction: `Install dependencies` 18s with
  both layers vs 21–28s with the manual layer alone — the duplicate saves no time,
  it only spends cache quota (repo total 7.45 GB of 10 GB after #1804).

## Checked, not changed

Setup-python's own cache step is equivalent for these repos, so removing the manual
steps instead would also have worked. Rejected because it would churn the cache keys
that are currently warm and measurable; the manual keys are already restoring.
