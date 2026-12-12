# Incident: revoked GitHub PAT broke 189 workflow checkouts

Date: 2026-12-12

## Summary

A classic GitHub PAT was found inside a global git config `url.insteadOf` rule
and in three local text files. It had `admin:org`, `repo`, `workflow` and
`delete:packages` scopes, and no expiry. It was revoked. Minutes later, scheduled
workflows began failing at checkout. The same token was stored as the repo secret
`GH_PAT`, which 189 workflow jobs use for checkout.

## Impact

- Workflows failed at the checkout step with
  `fatal: could not read Username for 'https://github.com': terminal prompts disabled`.
- Observed failures: Consensus Outcome Tracker, Polymarket Signals, Forward Trade
  Tracking v2, Specialized Scanners, ML Battleground System F, Cross-System Signal
  Aggregator, Strategy Funnel, Contested Pick Checker, Baby Strat Monitor,
  Sustained Gainer Scanner.
- No data loss. Jobs that had already started finished normally.

## Root cause

Workflows use `token: ${{ secrets.GH_PAT || github.token }}`. When `GH_PAT` is
set but invalid, GitHub Actions does not fall back to `github.token`; the `||`
only checks for an empty value. So every checkout presented a revoked token and
git refused to prompt.

## Timeline (UTC)

- 17:16 old PAT confirmed valid during an on-disk token audit.
- 17:24 PAT revoked in GitHub settings; API returns 401 on the next probe.
- 17:35-17:38 scheduled workflows fail at checkout.
- 17:39 `GH_PAT` secret replaced with a fresh token.
- 17:40 a failed run is rerun to prove checkout works.

## Fix

`gh secret set GH_PAT` with the new token. No workflow file changed.

## Preventive actions

1. Rotating a token is not done until every secret that holds it is updated.
   Keep a list of which secrets carry which credential.
2. Prefer `github.token` for checkout. Use a PAT only where a workflow must push
   as a real user, and document why.
3. Add the token-rotation step to the release checklist, so a revoke and a secret
   update happen in the same five minutes.

## Note on the leak itself

The token was removed from all five local files it sat in, and those files'
backups were deleted. The fine-grained token that remains on disk (`more`, all
repositories, write on administration and secrets) is more powerful than the
classic one that was revoked.
