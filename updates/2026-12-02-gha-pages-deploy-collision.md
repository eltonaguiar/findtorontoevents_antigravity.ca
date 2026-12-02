# 2026-12-02 — pages-build-deployment collision with deploy-riseoftheclaw

Run 46926959310 (`pages-build-deployment`, 16:35Z) failed at Deploy to GitHub Pages:

```
HttpError: Deployment request failed for 95faeeda... due to in progress deployment.
Please cancel bd5657c6... first or wait for it to complete. (status: 400)
```

`bd5657c6...` was the `deploy-riseoftheclaw.yml` run started 16:31:49; it held the
`github-pages` environment until 16:37:10. The built-in branch build tried to deploy at
16:36:18, inside that window. Pages allows only one in-progress deployment per environment.

The 13:33Z failure (46892849269) is the same shape with the 13:30 custom deploy.

## What this change does

`deploy-riseoftheclaw.yml` ran at :19 and :49. The :19 run takes 15-27 min, so it is
still deploying at :33-:35 when the GitHub-managed branch build runs. Moved the first
tick from :19 to :02: it finishes by ~:29, and the :49 run finishes by ~:16. Both are
clear of the :33-:35 branch-build window.

## Permanent options (not applied)

- Remove the `actions/upload-pages-artifact` + `actions/deploy-pages` steps from
  `deploy-riseoftheclaw.yml`. It does not push to `gh-pages`; its scanner data is
  committed to `main` and mirrored. That leaves the branch build as the only deployer.
  Caveat: `_site` also contains files fetched from the live site at build time
  (e.g. `_site/audit/data/dashboard_data.json`), so removing the Actions deploy can
  make those Pages paths stale unless they are also mirrored.
- Or set Settings -> Pages -> Source = "GitHub Actions" and route every writer through
  one Actions deployer. Larger migration; do not do both at once.

The collision is self-healing: the 17:31 run succeeded. Re-run 46926959310 only if a
green check is required.
