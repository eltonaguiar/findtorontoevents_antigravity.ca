# Two silent failures that mattered: the pick store and the live monitor

**Date:** 2026-12-08
**Source:** audit of all 289 `continue-on-error: true` steps, which separated
**98 hazard / 185 advisory / 6 unknown**, collapsing to 36 edit units.

The guard (`tools/silent_continue_on_error.py --verify`) was green, but only because its
baseline equals today's silent set exactly — so it can only catch *new* silence, not a
masked step that is a gate. Two of the 98 were worth fixing today, by blast radius.

## 1. `copy-trader-intelligence.yml` — the merge into `active_picks.json`

Step 3 is the only path by which a copy-trader pick reaches the single-owner store that
**40 workflows and 39 pages** read. It ran with `continue-on-error: true`, so a failed
merge left every reader serving a stale book while the run reported success.

The step directly above it (Step 2a) had already had its `continue-on-error` removed on
2026-12-08 for the same reason — this closes the pair.

**Fix:** `continue-on-error` removed; the guard baseline entry
`copy-trader-intelligence.yml::copy-trader-scan::7` deleted, so the ratchet shrinks.

## 2. `live-monitor-refresh.yml` — green during a live-trading outage

Every step was `continue-on-error: true` with `curl … || true`, including
"Fetch live prices", "Track positions", "Auto-execute signals" and "Check circuit
breakers". A total API outage therefore produced a **green** run that printed
`Error: …` and told nobody — the worst state for a monitor that watches real money.

**Fix:** only the canary step changes. "Fetch live prices" now:

* fails when the endpoint is unreachable (`curl --fail-with-body`),
* fails when the body is not JSON,
* fails when the API reports `ok: false`, naming the API's own error.

The other nine steps stay tolerant on purpose: they act on the book this step proves is
reachable, and turning every one into a hard gate would red the job for a single
transient blip without adding a signal. The baseline entry
`live-monitor-refresh.yml::live-refresh::0` is deleted.

## Verification

```
bash -n <extracted run block>                                            # OK
python tools/silent_continue_on_error.py --root .github/workflows \
       --baseline docs/silent_continue_on_error_baseline.json --verify   # 240 silent / 240 baseline
python -m pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py \
                 tests/test_schedule_guard_invariant.py -q               # 59 passed
```

## Left for the owner (ranked, not done here)

The audit's remaining hazards, by blast radius — each needs a per-pipeline decision
because "fail the job" and "keep going" both have real costs:

| Workflow | What is masked | Blast radius |
|---|---|---|
| `multi-asset-scanner.yml` | the whole pipeline including the bridge into `active_picks.json` and the only quality gate | same 40 workflows |
| `audit-dashboard.yml` | the producers of `/audit`'s payload (AI-challenge picks, `stock_prices.json`, regime pre-scanners, A/B history, trend detector) | every `/audit` surface |
| `sports-betting-refresh.yml` | fetch → analyze → daily picks → **auto-place** → settle; the intended trap writes `::error` into the step summary and never exits non-zero | live betting |
| `torontoevent-deploy-riseoftheclaw.yml` | the 50webs primary leg re-gained `continue-on-error`, against the repo's own 2026-05-23 rationale that only covered the GoDaddy leg | primary deploy |
