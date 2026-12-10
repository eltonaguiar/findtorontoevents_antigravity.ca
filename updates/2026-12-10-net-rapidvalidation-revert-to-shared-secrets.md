# Revert: keep reading the shared secrets, which is the design the endpoint needs

**Date:** 2026-12-10 — reverts the credential half of #2045; the real defect is in the secret values (see the SEV1 issue).

`torontoevent-rapid-validation.yml` reads `TORONTOEVENT_DB_USER` / `TORONTOEVENT_DB_PASS` again, with `localhost` / `ejaguiar1_stocks`
hardcoded — the pre-#2031 design that served 12,149 signals. The placeholder guard stays, and now matters: with the events credentials in the
secrets it **refuses to deploy**, which is correct. A green run that ships an unauthenticated config is worse than a red run that says so.

## Why not keep the hardcode

I hardcoded `ejaguiar1_stocks` and pulled the password from `DB_PASS_STOCKS` in #2045; the live endpoint answered
`Access denied for user 'ejaguiar1_stocks'@'localhost'`. That password belongs to the 50webs MySQL account, not the GoDaddy-local one, and
GoDaddy grants by source host so it cannot be probed from outside. Reading a shared secret is the right mechanism; the values are what broke.
