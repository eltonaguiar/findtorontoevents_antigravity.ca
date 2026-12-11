# 2026-12-11 — the watchdog red could not say what it got

`Deploy Health Watchdog` has now gone red five times on the same intermittent
condition — a hosted runner receives a `200` from `torontoevent.net` whose body is not
JSON, while probes from outside return JSON seconds later (runs `48692522596`,
`48714681485`, `48716639785`, `48774165536`, `48837464236`; 5 failures in 58 runs on
2026-12-11, every other run green).

`#2137` added the retry, so a single bad sample is no longer a verdict, but every one
of those reds still logged exactly one fact:

```
FAIL net_pair_fingerprint         200 but body is not JSON
FAIL net_goldmine_maintenance     200 but body is not JSON
```

That sentence cannot distinguish an HTML PHP error page (a real deploy defect), a
parked/redirected domain, a throttle or challenge page, and an empty body — the four
cases point at four different owners. The body, which the probe already has in hand,
was dropped.

**Changed.** `tools/deploy_health_watchdog.py` gained `body_excerpt()`, and the
non-JSON failure reason now carries it:

```
FAIL net_pair_fingerprint   200 but body is not JSON ('<html>502 Bad Gateway</html>')
```

`classify()` still fails, the reason still starts with the same text, and the verdict
table is untouched — this is diagnostic output only. The excerpt is one line
(whitespace collapsed, control characters dropped), capped at 120 characters, and an
empty body prints `empty body` rather than nothing.

**Tests.** `tests/test_deploy_health_watchdog.py` +3: the reason names the body and
stays single-line; the excerpt is bounded and names an empty body; control characters
are dropped. `python3 -m pytest tests/test_deploy_health_watchdog.py -q` → 17 passed.

**The body, identified.** While this was being written, run `48842561816`
(`[torontoevent.net] Rapid Validation Engine`, 18:00Z) printed what the page is, from a
different step of a different workflow:

```
Status response (unparseable): <!DOCTYPE html>
  <title>One moment, please...</title>
```

That is the shared host's bot/rate holding page, served to a GitHub-hosted runner while
the same endpoints answered this reviewer's probes with `{"ok":true,...}` seconds
earlier. So `challenge_note()` now appends `- host bot/rate interstitial, not the
endpoint` when that marker is present: the run still fails, because no data came back,
but the reason says which layer to look at, and the fix is host-side. The same run's FTP
uploads to that host also timed out three times per file, so the throttle is not limited
to these two endpoints. Other `torontoevent.net` workflows ran green at 18:09, so it is
intermittent throttling, not a blanket block.

**Not changed.** The retry budget and the pass/fail rule. Making a per-runner non-JSON
body a warning would hide a genuinely broken endpoint; the next red now names the body
instead, which is what was missing to decide that question.
