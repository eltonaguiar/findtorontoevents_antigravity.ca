# A watchdog for the outage that happened three times today

**Date:** 2026-12-10 · follows #2088 and the live-monitor 500 work

## The pattern

Three times today `torontoevent.net` served `{"ok":false,"error":"Database connection failed","error_code":1045}`
because `TORONTOEVENT_DB_PASS` had been re-set to a 13-character value (correct: 21). Each time it was found by a
deploy failing at its own verify step — which only runs when someone deploys. Between deploys the site was simply down.

The deploy's probe is the wrong instrument for this: it runs *after* the damage and only on a push.

## What was added

`tools/deploy_health_watchdog.py` + `.github/workflows/deploy-health-watchdog.yml`, every 20 minutes.

**Liveness** — GET four endpoints across both hosts; `200` + `"ok": true` passes. `503` + `error_code` fails and names
the cause ("database credentials rejected"), a plain 5xx fails, a 200 with a non-JSON body fails (that is what a PHP
parse error looks like from the outside). Transport errors are retried three times, then **warn** — a blip must not
page anyone — and if every check is a transport error the exit code is 2, meaning "the watchdog itself is blind",
which is different from "the site is fine".

**Credential drift** — reads `updated_at` for the four `TORONTOEVENT_DB_*` secrets through the REST API and compares
against `config/endpoint_watchdog_baseline.json`. Drift alone is a warning (a planned rotation looks identical);
drift **plus** a 1045 failure prints the join explicitly: which secret moved, when, and the doc that holds the value
that last worked.

No new secret was created: this repo is already at the 100-secret cap. The workflow reuses the existing `GH_PAT`, and
if that PAT lacks `secrets:read` the metadata comes back `unavailable:` — which is deliberately **not** treated as
drift, so a permission gap can never masquerade as a rotation.

## Verification

```
$ python3 tools/deploy_health_watchdog.py          # live, from this machine
PASS net_pair_fingerprint         ok:true
PASS net_goldmine_maintenance     ok:true
PASS ca_pair_fingerprint          ok:true
PASS ca_spike_scanner             ok:true
rc=0
$ python3 -m pytest tests/test_deploy_health_watchdog.py -q
10 passed
```

The ten tests are the decision table, not the network: `1045` fails and names credentials, `500` fails, non-JSON 200
fails, `ok:false` fails, transport error warns, 200-without-`ok` warns, drift detects a moved timestamp, an unchanged
timestamp is not drift, and `unavailable:` is never drift.

## Cost

72 runs/day of a stdlib-only job that finishes in seconds. That is the price of noticing a 20-minute outage instead of
a same-day one.

## What this cannot do

It cannot tell a planned rotation from an accidental one — a human has to say. And it only covers the four endpoints
listed; the other `live-monitor/api/*` files are not probed.
