# Probe to turn the 1045 into an exact GRANT target

**Date:** 2026-12-10 · Issue #1917

## Why

`mysql.50webs.com` rejects GitHub-hosted runners with
`1045 Access denied for user 'ejaguiar1_stocks'@'172.171.15.94'` because the grant is host-scoped and
hosted-runner egress IPs rotate. The grant has to name a specific host, so the fix needs a **stable IP** —
and the repo already has one: three self-hosted `[self-hosted, gx10]` runners, all online and idle.

## What was added

`.github/workflows/ops-db-egress-probe.yml` — `workflow_dispatch` only, `runs-on: [self-hosted, gx10]`:

1. **Egress identity** — `hostname`, `ifconfig.me`, and Cloudflare's `trace` `ip=` line.
2. **TCP reachability** — a raw socket to `mysql.50webs.com:3306`, printing the source address.
3. **Login attempt** — connects with `secrets.MYSQL_PASSWORD`, prints `USER()` / `CURRENT_USER()` / `SELECT 1`
   on success; on failure prints the server's error text, whose `'user'@'<ip>'` is the exact GRANT host.

It never prints a password. `db_user` / `db_name` are dispatch inputs, so the same probe covers
`ejaguiar1_stocks` and `ejaguiar1_sportsbet`.

## Verification

- `yaml.safe_load` parses; `runs-on` is `['self-hosted', 'gx10']`; the three steps are present in order.
- Both embedded `PYEOF` heredocs compile.

Behaviour is only provable by running it on the runner, which is the next step (and the point of the probe).

## Scope

Diagnostic only — adds no gate and changes no existing workflow. It exists so the grant request in #1917 can
name a real, stable host instead of a range that may change.
