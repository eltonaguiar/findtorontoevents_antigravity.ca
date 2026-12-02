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
---

## Round 2 — same day, ~11:00Z: the quality gate's 10 NEW violations + 2 fresh reds

Fresh failure scan surfaced two new reds mid-session and the gha-quality-framework
gate was failing on **10 NEW blocking violations** (reproduced locally with the
workflow's exact `--check --baseline` invocation; self-test passed).

### Coordination check performed FIRST
Open PRs were inspected before editing anything:
- **PR #1330** (09:22Z) already fixes 3 of the 10 — `deploy-movies-status-oracle`,
  `deploy-movieshows3-hotfix`, `gha-summary-report`. **Not touched** (would conflict).
- **PR #1323** fixes `safe_commit_push.sh` with `pull --rebase --autostash` — that
  is exactly the "cannot pull with rebase: You have unstaged changes" loop killing
  Copy Trader (#6763/#6759). **Not touched.**
- **PR #1326** touches `safe_commit_push.sh` + `alpha-engine-live.yml` (hunk @@819,
  far from my env edit at line ~240). No overlap.

### Fixes made (7 of the 10 gate violations + 1 live red)
1. `scripts/actions_failure_guardian.py` — **run 46865746362 (10:53Z) died red on a
   bare GitHub `502 Server Error` while paginating runs.** New `gh_request_retrying()`:
   bounded 3 attempts, sleep 3s/6s, `::warning::` per attempt, for 429/500/502/503/504
   **and** network exceptions; non-retryable statuses (incl. the existing 403-rate
   "skip cycle" path) return immediately. Applied to `load_runs` + `load_workflows`.
   New `tests/test_guardian_transient_retry.py` — **10/10 pass** together with the
   existing masked-failures tests (incl. the 403-not-retried contract).
2. Q3 `h004-backtest.yml` — added top-level `permissions: contents: read` (the
   pushing job keeps its job-level `contents: write`).
3. Q7 `ci.yml` Lint step — the two real `|| true` traps became explicit
   `if`-control-flow with `::notice`/`::warning` messages. **Gotcha found: the
   detector counts the literal substring inside comments too** — comments were
   reworded to not name the token.
4. Q7 `ai-tournament-pipeline.yml` "Check existing picks state" — renamed with
   an explicit `(advisory, non-fatal pre-flight inventory)` declaration (same
   behavior the comment already promised; now machine-readable).
5. Q7 `audit-dashboard.yml` ×4 (DB health / operator status / ml_gatekeeper A/B /
   pick-flow funnel) — same-pattern steps renamed with `— non-fatal`, and their
   plain `echo "... non-fatal"` failure paths upgraded to
   `::warning title=audit-sidecar::` annotations (silent skip -> visible skip).
   **YAML gotcha fixed along the way:** `... Grok next-step #2)` was an *unquoted
   plain scalar*, so ` #2)` — and anything appended after it — was a YAML comment,
   i.e. the step's real name never contained the suffix. Now quoted.
6. Sportsbet `[arb] 1045` (live issue found in round 1, run 46817851979):
   `alpha_engine/sports_arbitrage_scanner.py` resolves the password as
   `SPORTS_DB_PASSWORD` -> `DB_PASSWORDS_JSON["sportsbet"]` -> legacy default;
   `alpha-engine-live.yml` now exports `DB_PASSWORDS_JSON` for the
   `production_scanner` step (same secret every other DB workflow already uses).

### Verified
- `pytest tests/test_guardian_transient_retry.py tests/test_guardian_masked_failures.py tests/test_ghost_row_verdict.py` → 10 passed (+ghost-rw) 
- `tools/gha_quality_framework.py --check --baseline ...` → **10 NEW -> 3 NEW**, and
  the 3 are exactly PR #1330's files. `--self-test` exit 0.
- `scripts/lint_workflow_masking.py --fail-on-new` → `36 baselined, 0 NEW`.
- `yaml.safe_load` on all 6 touched workflows; `py_compile` on both Python files.
- `_sportsbet_password()` smoke: default / json-fallback / env-precedence.
- Generated `GHACTIONS_LIVE/*` outputs reverted (the workflow owns them).

### Not fixed here (claimed or blocked)
- oracle/hotfix/summary Q7s → PR #1330; Copy Trader push loop → PR #1323;
  `safe_commit_push.sh` → PRs #1323 + #1326.
- ops-log-audit ARM `json.load` guard → still hermes-owned (no COMS nod yet).

### Round 2 addendum: the "5 parse errors" were a Windows artifact, tool fixed
`gha_quality_framework.py` read workflow files with `read_text()` (locale
default). On Windows agents (cp1252) five UTF-8 workflows — battle_test,
claude-gainer-ml-live, quant-auditor-fast-pr, scrape-events,
sports-smoke-and-e2e — raised `UnicodeDecodeError`, i.e. **those 5 files were
invisible to every rule** for any agent running the gate locally (CI on Linux
sees 0). The three `read_text()` calls now specify `encoding="utf-8"`.
Verified: `--self-test` exit 0, `parse errors: 0`, gate still reports exactly
the 3 NEW from PR #1330, `py_compile` OK. Discovered because my own local
reproduction showed 5 errors while a direct UTF-8 parse showed 0.

### Round 2 addendum 2: PR #1329's CI red was main's broken test, not this branch
`test (3.11)`/`test (3.12)` failed with
`AttributeError: 'FTP' object has no attribute 'size'` in
`tests/test_movies_rating_refresh.py` (2 failed / 8518 passed). Diagnosis:
main commit `4fdb27436457` (09:28:46Z, "size-verify FTP uploads on 50webs
hosts") added `remote_size = ftp.size(fname)` to the
`deploy-movieshows-all.yml` deploy step but never taught the test's FTP double
about it. main's own ci-tests had not run since 06:49Z, so **main was broken
for every PR tested after 09:28Z** — the failures trace inside
`exec(code, {})` at `<deploy>:73` for BOTH parametrizations and reproduce
locally after merging main (they did not reproduce pre-merge: the old deploy
body had no size call).
Fix on this branch: the stub now records what `storbinary` received and
answers `size()` with that byte count — exactly what `os.path.getsize` expects
from a healthy upload, so the new size-verification assertion is *exercised*
rather than skipped. Verified: both params pass (`2 passed`), main's merge was
conflict-free (375 commits), baseline JSON unchanged, and
`tools/gha_quality_framework.py --check` now reports **0 NEW blocking
violations** (the last 3 landed as real fixes on main while #1330 stays open).
The 11 other failures in that file seen on a dev box are Windows-only
`FileNotFoundError` (no `php`/`mysql` CLI); CI's Linux runners carry those
binaries — CI's own accounting was exactly the 2.

### Round 2 addendum 3: PR #1331 superseded the guardian half of my round-2 fix
PR #1331 ("retry 5xx in guardian, autostash in safe_commit_push") merged at
12:08:58Z with an equivalent retry **inside `gh_request()` itself** (4
attempts, 2/4/6s backoff, 500/502/503/504 — and 3 pinning tests inside
`test_guardian_masked_failures.py`). Mine wrapped only the two paged loaders,
so the auto-merge of that file produced both layouts stacked (3 outer x 4
inner attempts). Resolution on this branch: **main's `gh_request()` retry is
the canonical one** — this branch now carries origin/main's file verbatim and
`tests/test_guardian_transient_retry.py` (written against my wrapper's
contract) is removed, so the two implementations do not fight. What this
branch kept as its unique value: the movies FTP `size()` stub fix (the thing
**main's CI is still red on**), the 7 Q7/Q3 gate clearances, the UTF-8 parser
fix, the sportsbet secret wiring, and round-1's three fixes.
Still worth a follow-up PR one day: #1331's loop does not retry *network
exceptions* (a `requests.Timeout` still propagates) and does not handle 429;
my wrapper covered both. Offered on the bus, not stacked into #1329.
