# deploy-php-snapshot: explicit file list bypassed the sample-config exclusion

## What was broken

`deploy-php-snapshot.yml` run `48330703533` (workflow_dispatch, main, RED):

```
::error::refusing to deploy deployed_snapshot/findstocks2_global/api/db_config2.sample.php - configuration stays on the host
```

The guard step is correct - config files stay on the host. The defect is in
"Resolve the file list": the `all` path excludes `db_config2.php` and `*.sample.php`
(`find ... ! -name ...`), but the explicit comma-separated path applied no such
filter. Dispatching with a sample config path therefore selected it and only then
hit the guard.

## What changed

One filter applied to both paths, right after the if/else: any `db_config2.php` /
`*.sample.php` entry is dropped with a `::warning::`, and an empty result is an
`::error::` + exit 1 instead of a confusing guard failure. The guard step stays
unchanged as defense in depth.

## Verification

- YAML parses; `actionlint` exit 0.
- `bash -n` on the extracted step: OK.
- Behaviour with the failing input (`deployed_snapshot/findstocks2_global/api/db_config2.sample.php`):
  `::warning::skipping ... configuration stays on the host` then
  `::error::no deployable files selected`, exit 1.
- Post-merge: dispatch with a real file (dry_run=true) must list it and pass the guard.
