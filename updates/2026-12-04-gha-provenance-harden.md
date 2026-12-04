# GHA provenance-verify harden — commit contention + false-green (2026-12-04)

**Lane:** theorylab · **Related:** [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389),
`updates/2026-12-04-gha-commit-contention-core.md` (listed provenance-verify as raw-push risk #7)

## Problem

`.github/workflows/provenance-verify.yml` had two honesty/contention gaps:

| Risk | Effect |
|---|---|
| Hand-rolled `git push` + deepen/rebase/`sleep $((i*3))` (5 tries, no jitter) | Push-rejected under main storm; intentionally bypassed `safe_push.sh` for a stale reason (helper no longer hardcodes `origin main`) |
| Resolve soft-mask: `\|\| echo "::notice::… (no data / empty ledger)"` | Network/API failure looked like an empty ledger — false-green signal next to a soft gate PASS |
| Commit step `if: always()` after a failed pick-chain verify | Could still attempt an anchor commit against a broken/missing status path |

Concurrency group was `provenance-verify` (fine) but not aligned with the shared writer template.

## Change

Minimal edit to `.github/workflows/provenance-verify.yml` only:

1. **Commit/push** → `bash .github/scripts/safe_push.sh` after local commit (same split as weekly-scorecard). `TOKEN_FOR_PUSH` + `SAFE_PUSH_BUDGET_SEC=270`.
2. **Concurrency** → `auto-commit-main-${{ github.workflow }}`, `cancel-in-progress: false`.
3. **Resolve soft-mask honesty** → `::warning::resolver pass failed (network/API/empty); gate still runs` (still non-blocking; gate remains the hard red).
4. **Anchor gate** → Commit only when `steps.verify.outcome == 'success'` so a broken pick chain does not get a `[skip ci]` anchor. Artifact upload stays `if: always()`.
5. **Job timeout** → `10` → `15` minutes so verify + resolve + push budget fit under load.
6. Header comment corrected (safe_push bypass rationale retired).

No changes to `tools/provenance_ledger.py`, `tools/provenance_resolver.py`, or emit paths.

## Verify

```bash
python3 -c "import yaml; yaml.safe_load(open('.github/workflows/provenance-verify.yml'))"
bash -n .github/scripts/safe_push.sh
# After merge: workflow_dispatch provenance-verify — commit step should log
# safe_push attempts; resolve failures should show ::warning, not "empty ledger".
```
