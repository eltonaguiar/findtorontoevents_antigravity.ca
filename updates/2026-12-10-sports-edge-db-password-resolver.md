# sports_edge_finder was reading a password nothing exports

**Date:** 2026-12-10 · Issue #1917

## The 1045, correctly diagnosed this time

Issue #1917 assumed the grant was host-scoped and asked for a `GRANT ... TO 'user'@'%'`. A probe run on the
self-hosted `gx10` runner disproved that:

```
hostname: gx10-c9b9
egress public IP: 142.181.219.3
resolves to: 162.210.101.70          # same address everyone resolves
TCP 3306: OK
user=ejaguiar1_stocks ... LOGIN: OK
  USER()         = ejaguiar1_stocks@10.123.0.229
  CURRENT_USER() = ejaguiar1_stocks@%          <-- wildcard, not host-scoped
```

Same DNS, same server, and the grant is `@'%'`. Then the same probe with the user that actually fails:

```
user=ejaguiar1_sportsbet ... LOGIN: FAIL
  error: 1045 (28000): Access denied for user 'ejaguiar1_sportsbet'@'142.181.219.3'
```

The rejected host is the runner's **own public IP**, so this is not a firewall or grant-scope problem at all:
`ejaguiar1_sportsbet` is being offered the wrong password on every host, GitHub-hosted and self-hosted alike.

## Root cause in code

`alpha_engine/sports_edge_finder.py` read only `SPORTS_DB_PASSWORD`, which no workflow exports, and fell
through to the legacy hardcoded default:

```python
"password": os.environ.get("SPORTS_DB_PASSWORD", "eltonsportsbets"),
```

Its sibling `alpha_engine/sports_arbitrage_scanner.py` hit exactly this on 2026-12-02 and was fixed with a
resolver that prefers the consolidated secret:

```python
pw = os.environ.get("SPORTS_DB_PASSWORD")
if pw: return pw
pw = json.loads(os.environ.get("DB_PASSWORDS_JSON") or "{}").get("sportsbet") or ""
if pw: return pw
return "eltonsportsbets"
```

`sports_edge_finder` never got that fix, so the +EV sports edge scan has been cross-referencing an empty odds
table while every job reported success.

## Change

Port the resolver into `sports_edge_finder.py` as `_resolve_sports_db_password()` and use it for
`DB_DEFAULTS["password"]`. No new credential scheme — it mirrors the sibling that already works, and
`DB_DEFAULTS` is what both `connect()` call sites read.

## Verification

`tests/test_sports_edge_finder_db_password.py` — **6 tests**: dedicated env var wins over JSON; consolidated
JSON used when the env var is absent; legacy default when nothing is set; malformed JSON falls back instead of
raising; JSON without a `sportsbet` key falls back; and `DB_DEFAULTS["password"]` follows the resolver on
module reload (with the user left at `ejaguiar1_sportsbet`).

`py_compile` clean.

## Not claimed

Whether `DB_PASSWORDS_JSON["sportsbet"]` holds a currently-valid password is a secret I cannot read. If it is
also stale, the module now reports the real credential path instead of silently using a hardcoded default —
which is the diagnosable state we want.
