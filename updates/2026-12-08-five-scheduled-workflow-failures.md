# Five scheduled workflows red: diagnosis and repairs (2026-12-08)

Trigger: the GHA job tracker reported five scheduled workflows whose latest run
was not a success. Each was pulled from the real job log (`gh api
/repos/.../actions/runs/<id>/logs`, plus `--log-failed`), not from the badge.

## 1. `gha-quality-framework.yml` — gate fired on 9 new violations

**Diagnosis.** The gate itself worked: `--check (baseline)` reported 9 NEW
blocking findings on workflows that had not been touched.

- **Q8 (7 findings, detector bug — not fixable at the call site).** Q8 flagged
  seven workflows whose `schedule-fields` job has no `timeout-minutes`. Those
  jobs call a reusable workflow with `uses:` — and GitHub **forbids**
  `timeout-minutes` on such a job (actionlint: "when a reusable workflow is
  called with \"uses\", \"timeout-minutes\" is not available").

  First attempt added `timeout-minutes: 2` to all seven call sites
  (`automated-reporting`, `claude-gainer-tracker`, `kimi-feb172026-live`,
  `smart-money-tracker`, `torontoevent-backtest-and-deploy`,
  `worldclass-intelligence`, `worldclass-pipeline`). `workflow-lint` rejected it
  with the actionlint `[syntax-check]` error above, and the invalid key also
  turned each job's output type into `{}`, producing a cascade of
  `property "dow" is not defined in object type {}` expression errors. The
  additions were reverted.

  Correct fix: the inventory now records jobs with `uses:` in
  `Workflow.reusable_jobs` and **excludes them from the timeout inventory** — the
  callee owns its own job timeouts (`_schedule-fields.yml` already sets
  `timeout-minutes: 5` on `resolve`), so their absence at the call site is not a
  defect. A negative fixture (`Q8-reusable`) locks this in: a reusable-call job
  with no `timeout-minutes` must stay silent.
- **Q7 (2 findings, false positive).** `full-suite-timing.yml` and
  `verification-tests.yml` have `continue-on-error: true` on steps named "Time
  the full suite (measurement, not a gate)" and "Measure the test tree
  (collect-only, nothing executed)". `GATE_WORD_RE` matched "test"/"gate" in the
  label and `TOLERANT_DECL_RE` had no way to say *measurement*, so a step that
  is explicitly not a gate was reported as a P0 silent failure. Added
  `measurement|measure the` to `TOLERANT_DECL_RE`.
- **Q5 (1 finding, detector bug).** "2 workflows write /issue_body.md": the
  producers are `> "${RUNNER_TEMP}/issue_body.md"` and `> /tmp/issue_body.md`.
  `ARTIFACT_RE` captured the basename path, producing the fake repo-root
  artifact `/issue_body.md`, so two unrelated per-run scratch files collided as
  a duplicate producer (P0). The inventory now skips a token whose 40 chars of
  context mention `RUNNER_TEMP`/`runner.temp`/`TMPDIR`, and tokens under
  `/tmp/`.

**Verification.** `python3 tools/gha_quality_framework.py --self-test` → PASS
(three negative fixtures: a self-declared measurement must not fire Q7, two
`${RUNNER_TEMP}` writes must not fire Q5, and a reusable-workflow call job must
not fire Q8). `--check --baseline GHACTIONS_LIVE/gha_quality_baseline.json` →
**0 NEW blocking violations** (77 total), 419 workflows parsed, 0 parse errors.
`actionlint -no-color -shellcheck= .github/workflows/*.yml` → exit 0 over 419
files (this is the CI gate that caught the first attempt). The baseline was *not*
widened to swallow the findings.

## 2. `eq-forward-tracker.yml` — regression gate refused to emit

**Diagnosis.** `EQ-04: replay n=218 vs hub n=218; end=2026-11-25 vs 2026-11-25;
mean=1.3945 vs 1.3423; pf=1.58 vs 1.54.` Trade count and window matched exactly;
only the mean was outside the 0.05pp tolerance by 0.002.

Diffed the replay against the hub's embedded 218-trade ledger: identical trade
set, 13 trades with a different `net_pct`, every one a STOP, every one *less
negative* in the replay — entry prices identical, exit prices higher. Cause:
`scan()` filled a stop at the stop price unconditionally, while
`tools/registry_measure.py:scan()` (which produced the hub ledger) fills
`min(stop, open)` when the bar gaps through the stop. The tracker's docstring
claimed "Verbatim from tools/registry_measure.py r_eq04()" — the fill rule was
not.

This is an optimistic-fill bug, not a tolerance problem: a gap-down through a
stop is filled below the stop in reality.

**Fix.** `tools/eq_forward_tracker.py:scan()` now fills `min(stop, open)` for
longs, matching the ledger it is gated against.

**Verification.** `python3 tools/eq_forward_tracker.py` (fresh `--fetch` panel,
2026-12-08) → `EQ-04: replay n=218 (hub 218) end=2026-11-25 (hub 2026-11-25) OK`,
`EQ-05 ... OK`. No gate tolerance was changed.

## 3. `etf-forward-tracker.yml` — stale hub snapshot

**Diagnosis.** `ET-05: replay n=407 vs hub n=406; replay end=2026-12-07 vs hub
end=2026-11-30.` Re-running locally against the current hub and panel:
`ET-05: replay n=407 (hub 407) end=2026-12-08 (hub 2026-12-07) OK` and every
other row OK. The failing run raced the hub refresh: the panel advanced, the
committed hub row had not. No code change.

## 4. `weekly-stock-simulation.yml` — endpoint never existed

**Diagnosis.** Batch 0 returned an Apache 404 HTML page from
`https://findtorontoevents.ca/findstocks/api/exhaustive_sim.php?key=...`
(confirmed live: HTTP 404 today). No `exhaustive_sim.php` exists in the
repository, so the endpoint was never deployable.

**Resolution.** Already retired on `main` by `1ad7188cb8643 chore(gha): retire
weekly-stock-simulation — its endpoint was never in git`. Nothing to change.

## 5. `backfill.yml` — cancelled, not failed

Run 48083820251 reached `attempt=3 conclusion=cancelled` at 15:58Z (job
`backfill` cancelled after starting 15:24Z). Every prior attempt in the window
succeeded (12:41Z). Recorded as cancelled infrastructure, no repo defect.

## 6. The two dormant schedules: re-enable or retire

The coverage fix surfaced two cron workflows that are `disabled_manually` on
GitHub and had not fired since June. Both were investigated before deciding.

### `ai-tournament-pipeline.yml` — keep disabled, and document the switch

- Last 8 runs (through 2026-06-04) all succeeded, so the code is not broken.
- It has **two** off switches: the GitHub workflow state, and a job-level gate
  `if: ${{ vars.AI_TOURNAMENT_PIPELINE_ENABLED == 'true' }}` on the only job.
- The repo variable `AI_TOURNAMENT_PIPELINE_ENABLED` is `false`, last updated
  **2026-06-05T05:00:36Z** — the day after the last run. This was a deliberate
  shutdown with a purpose-built switch, not drift.
- Its consumer is still alive: `ai-tournament-price-tracker.yml` resolves picks
  daily, and `audit-dashboard.yml` still deploys `ai-tournament.html`, so the
  page currently shows a frozen June pick set being re-priced.

**Decision: leave it disabled.** Re-enabling it is a one-line, reversible
operation — set the variable and enable the workflow — but doing it on a guess
would restart daily multi-model generation (AI spend + DB writes) that someone
stopped on purpose. Handing the switch to whoever owns that cost is the correct
move; the workflow itself needs no code change.

### `battle_test.yml` — retired

The workflow's own report text settles it:

> ⚠️ **SIMULATED INPUTS — NOT A LIVE TEST.** Funding rates are hardcoded
> literals; the survivor/eliminated lists are a STATIC analysis with period
> ending **2026-02-17**, re-stamped each run. Do not size or cite.
> (INCIDENT#137; workflow disabled 2026-06-13.)

An hourly job whose output is a re-stamped static table with hardcoded funding
rates has no path back to being correct. Renamed to
`.github/workflows/battle_test.yml.retired`, matching the repo's existing
convention (`fast-stocks-competition.yml.disabled`,
`ml-battleground-*.yml.retired`): the file is preserved in git, it stops being
registered as a workflow, and it stops appearing as a dormant schedule.

After the rename the quality framework scans 419 workflows (was 420), 0 parse
errors, 0 NEW blocking violations.

## Outcome

| Workflow | Status after this change |
|---|---|
| `gha-quality-framework.yml` | 0 NEW blocking violations, self-test PASS |
| `eq-forward-tracker.yml` | EQ-04 and EQ-05 pass the regression gate |
| `etf-forward-tracker.yml` | passes with the current hub snapshot (transient race) |
| `weekly-stock-simulation.yml` | already retired on main |
| `backfill.yml` | cancelled run, not a defect |
| `ai-tournament-pipeline.yml` | stays disabled; two-layer switch documented |
| `battle_test.yml` | retired (renamed `.yml.retired`) — simulated output |
