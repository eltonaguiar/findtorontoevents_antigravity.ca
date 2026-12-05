# Private repo history purge — 2026-12-05

The three private repos that carried a copy of `dbpasses.txt` as `.env` were
rewritten and force-pushed, with the user's explicit go-ahead.

## Method

`git filter-repo --invert-paths --path .env --path-glob '*.env' --path-glob
'.env.*' --path dbpasses.txt --path-glob 'dbpasses*'`, then
`git push --force origin --all` and `--tags`. A `git bundle` of each repo was
taken first, then deleted once the push verified — a rollback artefact holding
plaintext credentials is itself a copy of the leak.

## Result

| Repo | Commits before → after | Branches | `.env` objects left |
|---|---|---|---|
| `stock_quickpicks` | 2 → 1 | main | 0 |
| `brandnewstocks` | 5 → 3 | main, fix-web-interface-20250414 | 0 |
| `stock_quickpicks_april152025` | 8 → 5 | main, eltonaguiar-patch-1, private_branch | 0 |

Verified against GitHub, not the local clone: `.env` returns 404 on every
branch of all three repos.

## What a rewrite does not remove

1. **`refs/pull/1/head` in `stock_quickpicks_april152025` still serves the
   4,422-byte `.env`.** PR #1 is closed, its head commit (`641abb0301`) has no
   common ancestor with the rewritten history, and the ref survives the
   force-push. The API refuses deletion: `refs/pull/* is read-only`. Only
   GitHub Support can purge it — that is the one outstanding request.
2. **Unreachable objects.** The old commit SHAs no longer fetch over the git
   protocol (`git fetch origin 6dfe98cc79` → "couldn't find remote ref"), but
   the REST contents API still resolves them from the object store. GitHub GCs
   these on its own schedule; support can force it.
3. **Clones.** Every clone taken before today still has the file — this
   machine's `rw_*` clones included, which is why the bundles went.
4. **Forks.** These three repos have zero forks, so nothing to chase here.

## Consequence for anyone using these repos

Their clones are invalid: every commit SHA after the first `.env` commit
changed. Re-clone before pushing.

## Still open

- GitHub Support request to purge `refs/pull/1` and force GC on
  `stock_quickpicks_april152025`.
- Rotate Finnhub `cvstlk…0j80` — still live, still the last unrotated leaked
  key.
- The non-API credentials from the same file: ServiceNow admin and mid-server,
  GoDaddy cPanel/FTP/DB, ten MySQL passwords, GitHub PATs, Cloudflare
  AI-gateway token `cfut_44ih…`.
