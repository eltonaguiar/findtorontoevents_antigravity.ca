# deployed_snapshot — PHP that GitHub Actions does not build

`daily_picks.php` and the `findstocks2_global/api/*` set are live APIs with no deployment pipeline.
Measured 2026-12-09:

* Neither file exists anywhere in the repository history (`contents` 404, `commits?path=` empty).
* No workflow uploads `.php` except `torontoevent-deploy-live-monitor.yml`, which globs
  `live-monitor/api/*.php` — a glob that cannot see a file absent from the repo.
* The live copies came from hand-run scripts (`tools/deploy_daily_picks.py`,
  `tools/deploy_miracle.py`) executed from a Windows `E:` drive: `FTP_TLS`, port 21, `prot_p()`,
  certificate verification disabled, credentials from local environment variables.

This directory is the missing provenance: the code as it was last deployed, with hashes in
`MANIFEST.json`. It is **not** under `live-monitor/api/`, because that path is auto-deployed on
push and a nine-month-old copy must not silently overwrite production.

`db_config2.php` is excluded — it contains a hardcoded database password. `db_config2.sample.php`
is the credential-free template, and the manifest records the sha256 of the deployed file so it can
be identified without publishing it.

To update a live file intentionally: deploy **code only** via `deploy-php-snapshot.yml`
(manual dispatch, `php -l` gate, fails loudly). Never deploy `db_config2.php` from git; the host
copy is the one with credentials.
