# GHA review 2026-12-08 — DB Freshness Guardian + DNA Genome Daily Pipeline reds fixed

## Scope

Full review of `eltonaguiar/findtorontoevents_antigravity.ca` Actions: 435 workflows on
`main` (442 workflow files in the tree), **343 with a `schedule:` block**, plus the
4 workflows that touch `gh-pages`.

Method: `gh api` census of every workflow's latest run on `main`, cross-checked against
the local tracker (`reports/gha_tracker/gha_job_tracker.sqlite3`) and the uploaded
artifacts/logs of each failing run. Tracker rows lag, so every candidate red was
re-verified live against the API before being called red.

## Live state at review time (2026-12-08T22:00Z)

| Workflow | Branch | Latest | Root cause |
|---|---|---|---|
| DB Freshness Guardian | main | FAIL | `status_standardization` RED — 2 rows with legacy `WON` |
| DNA Genome Daily Pipeline | main | FAIL | `pip install` unsatisfiable: pandas 3.1.2 needs numpy≥2.5.5, needs Python ≥3.12, job runs 3.11 |
| EQ forward tracker | main | FAIL | deliberate regression gate: EQ-04 replay pf 1.58 vs hub 1.54, mean 1.3945 vs 1.3423 |
| ETF forward tracker | main | FAIL | deliberate regression gate: ET-05 replay n=407/end 2026-12-07 vs hub n=406/end 2026-11-30 |
| CI Tests | `fix/gha-red-workflows-20261208` | FAIL | obsolete branch, superseded by `fix/gha-red-workflows-v2` (PR #1658); not on main |

Everything else on `main` was green. The 14 "scheduled but latest older than 72h" rows
are monthly/quarterly jobs or `battle_test.yml` (last run 2026-06-13, prune candidate),
not failures. The 4 gh-pages workflows were all green.

## Fix 1 — the writer behind the recurring DB Freshness RED

**Broken:** `alpha_engine/outcome_resolver.py` built its MySQL status with a nested
`_canonical_status()` that returned legacy `"WON"` for `exit_reason=TP_HIT_RESOLVED`.
Every resolver pass wrote a non-canonical row, and the sync's
`UPDATE ... WHERE status NOT IN ('WON','LOST','EXPIRED')` never revisits such a row, so
they persisted. Live DB showed 2 rows, both `strategy=inverse_luxalgo_confluence`,
`exit_reason=TP_HIT_RESOLVED`, `pnl>0` — exactly this path.

**Changed:**
- Lifted the function to module scope as `canonical_status_for_pick()` (importable/testable)
  plus `CANONICAL_PICK_STATUSES`.
- Emits canonical values only: `TP_HIT` / `SL_HIT` / `LOST` / `EXPIRED` / `TIME_EXIT`.
  Profitable close with no TP reason is `TIME_EXIT` (same WR/PF rule as
  `alpha_engine/mysql_trading_sync.py`), never `WON`.
- Sign-coherence behaviour unchanged (pnl sign wins on contradictory reason+pnl).
- The nested `_canonical_status` now delegates to the module function.

## Fix 2 — DB Freshness verdict message

**Broken:** `tools/db_freshness_verdict.py` rendered every data RED as
`minutes_stale=None (last=None)`. `status_standardization` checks carry counts, not
timestamps, so the annotation named the check but hid the finding.

**Changed:** `_detail()` renders `N non-canonical status row(s) in <table> (WON=1)`
for count-shaped checks, and keeps the staleness format for timestamp checks.

## Fix 3 — DNA Genome Daily Pipeline install failure

**Broken:** `genome/requirements.txt` left pandas unpinned; pandas 3.1.2 (now latest)
requires numpy≥2.5.5, whose wheels are Python ≥3.12 only. The genome workflow pins
`python-version: '3.11'`, so resolution failed before any step ran.

**Changed:** `genome/requirements.txt` → `pandas>=2.0.0,<3.0` and `numpy>=1.24.0,<2.5`,
with a comment explaining the cap. Chosen over bumping the workflow to 3.12 because
other genome steps are only validated on 3.11.

## Verification

- `python3 -m py_compile alpha_engine/outcome_resolver.py tools/db_freshness_verdict.py` → OK
- `pytest tests/test_outcome_resolver_v2.py tools/test_db_freshness_verdict.py` → 32 passed
- `tools/test_db_freshness_verdict.py` (standalone) → all verdict tests passed, including
  the new "names label / no `minutes_stale=None`" assertions
- New tests: `TestCanonicalStatusForPick` (TP/SL/time-exit/contradiction/empty inputs all
  canonical, never `WON`) and an e2e non-canonical annotation test.
- `tools/standardize_statuses.py` dry-run against live DB → exactly 2 rows, `WON → TP_HIT`,
  both `inverse_luxalgo_confluence`, confirming the writer diagnosis.
- Not yet verified: the genome dependency fix has not run in CI (the cron will prove it),
  and the two forward-tracker regression gates are deliberately left failing.

## Left for the owners

- **EQ/ETF forward trackers**: the regression gates did their job — replay no longer
  matches stored hub metrics. Someone must decide whether the hub stats are stale or the
  replay changed; do not "fix" by loosening the gate.
- **Backlog**: the 2 `WON` rows are cleaned by `mysql-trading-sync.yml` (`standardize_statuses
  --apply`, hourly at :54). The writer fix stops them coming back between :54 and the
  guard's :12 run.
- `battle_test.yml` has not run since 2026-06-13 — prune or retire.

## Landing (2026-12-08T23:15Z)

Landed on branch `fix/canonical-status-and-genome-deps` rebased directly onto
`origin/main` (98cbdc2be9). The original working copy predated main's row-identity
guards (`_identity_conflict` / `_quarantine_identity_conflicts`) and the
`_resolve_asset_class` stamping added 2026-12-06, so only the two intended changes
were re-applied rather than the whole file being copied; those guards are intact.
```bash
git diff --stat origin/main  # before PR
```
