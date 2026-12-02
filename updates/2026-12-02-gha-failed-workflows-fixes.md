# GHA failed-workflow investigation — code fixes (2026-12-02)

Investigation: root causes for all 28 workflows with failures in the operator's
job/workflow CSV exports (see COMS notes `deepai-mimo-gha-fleet-audit-2026-12-02`
and `deepai-mimo-gha-failed28-investigation-2026-12-02` for the full table).
This doc covers the code changes this session actually made. Several other issues
found in the same investigation were **already fixed on main by other agents**
(confirmed by re-checking, listed at the bottom — nothing was re-fixed).

## 1. GHA Failure Digest died on API 403 (was still red)

**What was broken** (runs `46828875962` 06:59Z, `46829843096` 07:06Z): the
digest's first call, `gh run list --limit 300`, executed with
`GH_TOKEN: ${{ secrets.GH_PAT || github.token }}`. The PAT is the account-wide
5000/hr bucket shared with the whole fleet; on 2026-12-02 it sat at 0/5000 for
hours, so the *reporter itself* went red exactly while everything else was
failing, and `tools/gha_raw_logs.py` raised `RuntimeError` on the first non-zero
exit.

**What changed**

- `.github/workflows/gha-failure-digest.yml` — the heavy sweep step now uses
  `${{ github.token }}` (own 1000/hr per-repo bucket, ~6% used per the
  ops-log-audit budget notes). The issue-posting step keeps the PAT by design:
  low volume, already `continue-on-error` with a `::warning` trap.
- `tools/gha_raw_logs.py` — `sh()` now recognises rate-limit errors, waits out
  the current window (reads the reset epoch from `gh api rate_limit`, sleeps 5s
  if the window already recovered, capped at 480s total / 2 retries so the
  `timeout-minutes: 20` job still fails cleanly instead of getting cancelled),
  emits `::warning::` lines for the Actions annotation, and only then raises.

**How it was verified**

- `python3 -m pytest tests/test_gha_raw_logs_rate_limit.py -q` → **5 passed**
  (new test file; stubs `subprocess`, no network): transient 403 retried →
  success, non-rate error raises immediately with no sleep, persistent 403
  gives up after exactly `_MAX_RATE_RETRIES` bounded waits with a `::warning`,
  binary mode unchanged, far-future reset falls back to the 60s polite wait.
- `python3 -m py_compile tools/gha_raw_logs.py` OK; workflow parses with
  `yaml.safe_load`.

## 2. crypto intraday sim: reporting step red-flagged a successful tick

**What was broken** (run `46805357247` 03:49Z): step `tick / Summarise` did
`json.load(open("/tmp/bridge.json"))` and crashed with
`JSONDecodeError: Expecting value: line 1 column 1` when the bridge pipeline
wrote an empty/non-JSON file. The tick and bridge had already done their work;
the *summary* step then marked the whole run red **and skipped the state commit
step**, so paper-sim state stops persisting on the next tick failure.

**What changed** — `.github/workflows/crypto-intraday-sim.yml`: `Summarise`
loads bridge + guardrail state through a tolerant `load()` (empty file, missing
file, non-JSON banner text → `::warning title=crypto-intraday-sim::` + defaults),
and guardrail fields use `.get()` so a partial schema warns instead of
`KeyError`ing. Nothing is silently swallowed — every degrade path annotates.

**How it was verified** — the embedded heredoc was extracted from the YAML and
executed against four scenarios: empty bridge (old crash case) → exit 0 with
warning; non-JSON bridge → exit 0 with warning; healthy bridge + HALTED
guardrail → identical output to the old code incl. the guardrail `::warning`;
missing state file → exit 0 with warning. Both `yaml.safe_load` and the step's
`- name: Commit` boundary intact.

## 3. safe_push.sh: racing tip rejected as "Cannot force-push" failed permanently

**What was broken** (volatile-alt-scanner run `46668479142` 12-01 14:32Z; same
class behind the Unified Audit Dashboard push-lock red `46821992719`): the job
rebased onto tip `896847f` at 14:32:45 and pushed at 14:32:53 — main had moved
again in those 8 seconds, so the push was merely non-fast-forward. GitHub's rule
engine declined it as

```
remote: error: GH013: Repository rule violations found for refs/heads/main.
remote: - Cannot force-push to this branch
! [remote rejected] HEAD -> main (push declined due to repository rule violations)
```

PR #1280 (12-01 09:48) had already taught the retry loop to treat plain
`non-fast-forward` as transient; this is the *rule-engine spelling* of the same
race and still landed on the permanent-rejection branch → fail-fast, no retry.

**What changed** — `.github/scripts/safe_push.sh`: before the permanent
fail-fast check, GH013 / "push declined due to repository rule violations" is
re-classified as transient **only when the sole violation listed by the remote
is `Cannot force-push`** (then backoff + `continue`, i.e. the loop's existing
pull --rebase replays onto the new tip and the next push is a fast-forward).
Any other listed rule (signed commits, required checks, GH001 large file) or no
violation detail keeps the old fail-fast behaviour.

**How it was verified**

- `bash -n .github/scripts/safe_push.sh` → syntax OK.
- Classification matrix run against the real log output + 4 synthetic cases:
  only-force-push → TRANSIENT (retry); force-push + "Commits must be signed" →
  PERMANENT; GH006 pre-receive → PERMANENT; plain non-fast-forward → falls to
  the pre-existing transient branch; GH013 with no detail lines → PERMANENT
  (conservative).

## Issues found in the investigation that were already fixed on main (no action)

| Issue found | Already fixed by |
|---|---|
| `outcome-resolver` `NameError: blacklisted_skipped` (run `46625635618`) | was a workflow_dispatch test on fix-SHA `d8c456813d37` (PR #1262); #1263/#1264 on main, AST check shows loads only inside `resolve_outcomes`, later runs green |
| CI strict-JSON `NaN` in `feature_signals_latest.json` (run `46595162539`) | PR #1272 (12-01): strict writer + `tools/sanitize_json_nan.py` + guard test |
| masking-lint 4 NEW silent maskers (`breakout-arena`, `deploy-riseoftheclaw`, `ml-battleground-f`, `signal-engine`) | removed by 04:28Z; local `scripts/lint_workflow_masking.py --fail-on-new` → `36 baselined, 0 NEW, rc=0` |
| deploy-rise artifact poll 403 (the 07:05Z red) | commit `5e0c35a01f3c` (12-02 02:43): per-repo token for the poll |
| DB Freshness Guardian 93.98% failures | gate was *correct* (197-day-stale backtests DB); green since ~03:12Z; kilo's `BACKTESTS_DB_*` alias patch pending owner action |

## Explicitly NOT fixed here (need owner/host action)

- `fetch-movies-v3` / Refresh Movies — server-side MySQL 1045
  (`ejaguiar1_tvmoviestrailers`), still red 07:24Z; verify OPTIONS 204 before
  rotating any password.
- `db-sync-to-mirror` — two server-side faults (lftp 530 wrong account, 1044
  import grants missing for 7/8 DBs on torontoevent.net); kilo's patch ready.
- `gha-summary-report` — kilo's silent-unpushed-commit patch pending rebase.
- `audit-dashboard` anti-overfit tolerance — kilo's patch, owner decision.
- `ops-log-audit` non-JSON crash on the self-hosted ARM runner — file header
  marks ownership `hermes-desktop`, reported via COMS instead of edited.