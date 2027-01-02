# gx10 PR swarm decisions — 2026-12-29

**Status:** Accepted (2026-12-29)
**Context:** local gx10 swarm handling open PRs and issues; user approved proceeding and asked for decisions plus implications to be recorded.

## Merged PRs (2026-12-29)
- #2873 `fix(workflows): raise alpha-gainer-capture job cap`
- #2868 ccxt, #2867 pydantic, #2866 polars, #2865 onnxruntime, #2863 torch
- #2874 `deps(pip): bump numba 0.58.0 -> 0.68.1` (fresh branch from main; replaces conflicted #2864; #2864 closed; duplicate #2875 closed). Verified from PyPI: numba 0.68.1 requires Python >=3.10 and `numpy<2.6,>=1.22`, compatible with `numpy>=2.0.2`.

**Implications:** `trading_system/requirements.txt` now pins `numba==0.68.1`; no module imports numba. Dependabot PRs that conflict after sibling requirement bumps should be replaced by a fresh-branch PR rather than merged blindly.

## Open issues kept open (not closable by PR work) and why

### #2870 — GitHub Actions failure digest (edited in place by workflow)
The `Statistical Rigor Validation - Thousands of Signals` workflow fails because `statistical_validator.py --min-signals 1000` receives a closed pool capped at 500 (`alpha_engine/forward_validator.py:988` `CLOSED_PICKS_RETENTION = 500`, trimmed at line 1085). Raising the cap to 5000 would satisfy the count, but the full 2249-row history still has negative Sharpe (-2.76), PSR 0.000, so the validation legitimately fails on the statistics too.
**Decision:** do not lower `--min-signals`, do not disable the workflow, do not silence the digest. Keep the digest issue open; it updates in place and closes when the latest runs pass.
**Implications:** closing requires both a checked retention-cap change (raise cap only after confirming downstream consumers) and real strategy edge; the cap fix alone leaves the gate red.

### #2854 — Auto-Shutdown HARD_STOP (red since 2026-12-24)
The daily monitor gate is working as designed (`HARD_STOP` -> exit 1) and reports alpha_engine, bond_scanner, QuanEngine. A read-only block also found three logic defects in `max_drawdown_pct_of_profits()` (never-profitable source could not HARD_STOP; tiny peak exploded mdd to 1000; -500% rows were not clamped).
**Decision:** do not change trading positions, do not weaken the monitor gate. Keep the issue open with the operator decision noted (retire/replace/re-enable each source under risk limits). Any logic-fix patch must preserve the 20% threshold and be reviewed before landing.
**Implications:** the issue closes on the next monitor run after the sources clear; no automated swarm action can close it honestly.

### #2757 — Credential rotation due: DB_PASS_*
Registry: `DB_PASS_*` expired 2026-12-17; `GH_PAT` expires 2027-01-04 (`docs/secret_rotation_registry.json`).
**Decision:** workers do not read/write/generate secrets and do not touch the production DB; owner must rotate `DB_PASS_*` and `GH_PAT` before 2027-01-04 and update the secret store + registry. Keep the issue open until the daily check passes.
**Implications:** the exposure stays until rotation is done; do not paste new secrets in the issue.

## Status at close
Open PRs: 0. Open issues: 3 (#2870, #2854, #2757), each with a decision comment and this record.
