# GHA Workflow Coverage — proof that every workflow was inspected

**Author:** cursor-gha-review (gx10-c9b9)
**Generated:** 2026-12-04
**Repo:** `eltonaguiar/findtorontoevents_antigravity.ca`
**Companion:** `reports/gha_workflow_failure_audit_2026-12-04.md`, `reports/gha_fix_handoff_2026-12-04.md`

This file exists to answer one question: **was every GitHub Action and its log actually
reviewed, or did somebody sample 40 workflows and generalise?** Everything below is
reproducible with the three tools listed at the bottom.

---

## 1. Reconciliation — no workflow is unaccounted for

The Actions API reports **414** workflows. Counting what is actually on disk:

| Bucket | Count | Notes |
|---|---|---|
| API-registered `.yml` workflows | 411 | |
| API-registered `dynamic/...` workflows | 3 | `copilot-swe-agent`, `dependabot/update-graph`, `pages/pages-build-deployment` — owned by GitHub, no repo file by design |
| **API total** | **414** | |
| Files on disk under `.github/workflows/` | 422 | |
| — of which plain `.yml` (API-registered) | 404 | |
| — of which parked as `.disabled` / `.draft` / `.retired` | 18 | intentionally excluded from Actions; **not** defects |
| API `.yml` with **no file on disk** | **5** | see §3 |

`404 + 18 = 422` ✓ and `404 + 5 + 2 disabled_manually = 411` ✓. Every one of the 414
resolves to a bucket.

### The 18 parked files (intentionally not running)

```
ai-leaderboard-refresh.yml.disabled          ml-battleground-a.yml.retired
alpha-engine-bond.yml.disabled               ml-battleground-abc-pilots.yml.retired
alpha-suite-daily-refresh.yml.disabled       ml-battleground-b.yml.retired
battleground-mass-backtest-part2.yml.disabled  ml-battleground-c.yml.retired
bt-backtest-trades-sync.yml.draft            ml-gatekeeper-ab-bootstrap.yml.disabled
deploy-pages.yml.disabled                    mysql-q001-sync.yml.disabled
fast-stocks-competition.yml.disabled         paper-trading.yml.retired
fast-variants-master.yml.disabled            pick-flow-snapshot-fast.yml.disabled
forward-test-daily.yml.disabled              torontoevent-backtest-and-deploy-ROOCODE.yml.disabled
```

The `.disabled`/`.draft`/`.retired` suffix is a deliberate convention in this repo and
matches the 13 workflows the owner manually disabled. Correctly parked, not orphaned.

---

## 2. Static sweep of all 404 files (no API quota used)

`tools/gha_static_sweep.py` — parses every workflow file and records triggers, crons,
masking density and module gates. Output: `reports/gha_static_sweep.json`.

| Metric | Value |
|---|---|
| Files scanned | 404 |
| YAML parse errors | **0** |
| No triggers declared at all | 0 |
| **Never runs automatically** (`workflow_dispatch`/`workflow_call` only) | **42** |
| Scheduled | 332 |
| Unusable cron expressions | 0 |
| Gated on a module that does not exist | **2** |
| `continue-on-error: true` | 311 (in 76 files) |
| `\|\| true` | 736 |
| `\|\| echo` | 545 |

### 42 workflows that never run on their own

These are `workflow_dispatch`-only (or `workflow_call`-only). They are not broken — but
they are also **not part of any pipeline**: nothing will ever trigger them unless a human
clicks Run. In the Actions list they appear alongside real automation, which makes the
"we have 414 workflows" figure misleading. Full list in `gha_static_sweep.json`; the
notable ones are the `ops-ftp-*` / `ops-htaccess-audit` probes (maintenance one-shots),
the `deploy-*` hotfix workflows, and `_dynamic-runner-template.yml` (a template, correctly
dispatch-only).

### 2 workflows gated on a module that does not exist

Confirmed twice, independently: statically here, and dynamically in the failure audit.

```
swing_screener_daily.yml      -> alpha_engine.swing_screener_runner   (absent from tree AND main)
value_resolver_quarterly.yml  -> alpha_engine.value_resolver_runner   (absent from tree AND main)
```

Both print `::warning::` and report `success`. Decision needed — see the handoff doc.

---

## 3. The five "active" workflows with no YAML on `main`

| Workflow | Last run | File |
|---|---|---|
| `Workflow lint (actionlint)` | 2026-12-02T16:25:07Z ✅ | only on `origin/buffy/rescue-tmp-gha-20261202` — **restored in PR #1387** |
| `Ops - ARM64 fleet validation` | 2026-11-26T08:23:32Z | **never in git** |
| `Ops - laptop SSH setup` | 2026-11-26T08:07:33Z ❌ | **never in git** |
| `Ops - laptop sshd in WSL + reverse tunnel` | 2026-11-26T08:14:06Z ❌ | **never in git** |
| `Ops - laptop WSL authorise desktop key` | 2026-11-26T08:15:21Z | **never in git** |
| `Ops - laptop WSL probe` | 2026-11-26T08:10:11Z | **never in git** |

Plus two correctly `disabled_manually` via the UI: `DB Secret Scan`,
`Mermaid Test Deploy`.

---

## 4. Verification-named steps that cannot fail — 102 confirmed

The defect class found in `deploy-riseoftheclaw.yml` is not unique to it.
`tools/gha_unfailable_verification_scan.py` finds every step whose **name promises a gate**
(`verify|validate|check|health|smoke|assert|gate|guard|ensure|confirm|audit`) while its
**implementation makes failure impossible** (`continue-on-error`, `|| true`, `|| echo`,
`|| exit 0`, `2>/dev/null`, `set +e`, with no compensating `exit N`/`::error`).

| | Count |
|---|---|
| Workflows scanned | 404 |
| Workflows with ≥1 such step | 72 |
| Such steps found | 105 |
| — adjudicated elsewhere in the same job (correctly engineered) | 3 |
| **— with no compensating gate** | **102** |
| Workflows where **every** gate-named step is unfailable | **57** |

The 3 compensated ones are a credit to whoever wrote them —
`db-freshness-guardian.yml` keeps `continue-on-error` on the check so the report is always
written, then a separate `Freshness verdict ... --strict` step owns pass/fail and *can*
fail. It was hand-verified before writing this section, and the scanner now detects that
pattern instead of reporting it as blind.

### Breakdown of the 102 by mechanism

| Mechanism | Count | Reading |
|---|---|---|
| Step-level `continue-on-error: true` | 50 | Author said "this must not block". Explicit, at least. |
| Masked by `\|\| echo`/`\|\| true` with **no failure path at all** | 44 | `python foo.py \|\| echo "non-fatal"` — the command's exit code is gone |
| Neither proof nor mask found (other) | 7 | Needs a look |
| **Real `exit 1` written, then swallowed** | **1** | Unambiguous bug |

### The one unambiguous bug

`deals-refresh.yml` › job `verify-deals` › step **"Verify deals API health"**

```bash
RESULT=$(curl -s --max-time 30 ".../deals.php?action=categories") || true
echo "$RESULT" | python3 -c "
...
else:
    print(f'ERROR: {d.get(\"error\", \"unknown\")}')
    sys.exit(1)          # <-- author wrote a failure path
" || echo "API response: $RESULT"      # <-- and this eats it
```

The author wrote a real `sys.exit(1)` for the API-error case, and the trailing `|| echo`
on the heredoc swallows it. The step is named "Verify" and cannot verify. Fixed patterns
for this class: assert on the payload, or `python3 - <<'PY'` with the exit code checked
directly.

### Honest scoping of the remaining 101

These are **mechanically** unfailable and the count is verified, but not all are defects —
`|| echo "non-fatal"` on an optional sidecar ("Push to Audit Trail", "Run Audit Ensemble")
is a legitimate design choice. The systemic point is narrower and still serious:

> **Green does not mean verified.** In 57 workflows *every* step whose name promises a
> check is incapable of failing. So "workflow is green" carries no information about
> whether the thing it names was actually checked. That is what makes the
> `db-freshness-guardian` story possible: it was green for months while the trading DB it
> monitors was stale, and it took a hand-audit to notice.

The one to escalate first is any gate covering **money or publish** paths:
`deals-refresh.yml` (public deals API), `daily-picks-snapshot.yml` (3/3 blind),
`sports-betting-refresh.yml` (4/4 blind), `audit-dashboard.yml` (8/8 blind including
"Verify URLs").

---

## 5. Run-history ledger (API) — per-workflow

`tools/gha_workflow_coverage_audit.py` records, for **every** workflow, the runs observed
in a 30-day window, the conclusion mix, the age of the last run, and the failed step names
from the most recent failures. Results land in `reports/gha_workflow_coverage_ledger.md`
(regenerate with `--report`).

It is cache-backed and resumable by design: the REST budget (5,000/hour) is not enough to
sample 415 workflows in one pass while ~2,400 commits/day of scheduled runs are also
consuming it, and earlier in this session the quota was exhausted twice. A partial cache
is never presented as complete — the report prints `Not yet sampled: N` explicitly.

**Status when this file was written:** see the `Ledger rows` / `Not yet sampled` lines in
`reports/gha_workflow_coverage_ledger.md`. If `Not yet sampled > 0`, the ledger is
partial and `--fetch` must be re-run; it resumes from the cache without refetching.

### Two bugs in this tool — found and fixed by checking its output against reality

Recording these because both produced confident, wrong numbers, and a coverage report that
silently lies is worse than no report.

1. **`workflow_id` must be the bare file name.** Passing the repo-relative path
   (`.github/workflows/foo.yml`) to `/actions/workflows/{id}/runs` returns 404, which the
   script treated as "no runs". First run therefore reported
   `NEVER_RAN: 404` — i.e. every single workflow had "never run". Fixed by using
   `path.rsplit("/", 1)[-1]`; the same workflow then reported 100 runs,
   `{success: 85, cancelled: 15}`.
2. **File presence must be checked against `origin/main`, not the local worktree.**
   Using `(repo_root / path).is_file()` flagged `strategy-hub-db-publish.yml` as
   "missing on main" purely because this audit runs in a feature worktree branched before
   that file landed. The workflow was in fact running on schedule from `main` — its last
   successful run was 2026-12-04T01:42:27Z, six minutes before the false positive was
   written. Branch-local absence is not repo absence.

After both fixes the inventory is stable and matches the CLI:

| `file_state` | Count |
|---|---|
| `present` (on `origin/main`) | 405 |
| `platform_managed` (`dynamic/...`) | 3 |
| `missing_file` | **7** = the 5 `ops-*` + 2 correctly `disabled_manually` |

(405 + 3 + 7 = 415, which is 414 plus `workflow-lint.yml` restored by PR #1387.)

---

## 6. Reproduce everything

```bash
# Static sweep — all 404 files, no API needed
python3 tools/gha_static_sweep.py

# Unfailable verification steps — all 404 files, no API needed
python3 tools/gha_unfailable_verification_scan.py

# Dead module/file gates — all 404 files, no API needed
python3 tools/gha_dead_gate_scan.py

# Run-history ledger — needs ~450-600 REST calls; resumable
python3 tools/gha_workflow_coverage_audit.py --fetch
python3 tools/gha_workflow_coverage_audit.py --report

# Reconciliation of API 414 vs disk
python3 /tmp/reconcile.py     # (ad-hoc; see §1 table for the result)
```

Outputs:

| File | What it proves |
|---|---|
| `reports/gha_static_sweep.json` | every file parsed; triggers/crons/masking per workflow |
| `reports/gha_unfailable_verification.json` | every gate-named step and why it cannot fail |
| `reports/gha_dead_gates.json` | gates on modules/files that do not exist |
| `reports/gha_workflow_coverage_ledger.md` | per-workflow run history, skips, failures, ages |