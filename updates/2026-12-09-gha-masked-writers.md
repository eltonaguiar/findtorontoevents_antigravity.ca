# GHA masked writers: make two silent failures loud (2026-12-09)

Two of the 16 HIGH-risk masked steps on `main` were checked against their last run's log.
One was a real silent failure producing wrong output; one was working but hiding its own failures.

## 1. `smart-money-tracker.yml` -- "Update showdown standings" was masking a parser mismatch

Last run `48291418843` (2026-12-09T11:27Z) reported `success`, and the step logged:

```
  Challenger rank: N/A/?
  Challenger win rate: N/A%
```

Cause: the step read `challenger_rank` / `total_algos` / `challenger_win_rate` at the top level of the
`action=update_showdown` response, while the endpoint returns standings nested under `challenger`
(the same workflow's "Print overview" step already reads `d['challenger']['rank']`). Every branch of the
inline python caught its own exception (`except: print('  Parse error')`) and the step carried
`continue-on-error: true`, so the workflow stayed green while writing no standings.

Fix:
- parse both shapes (`challenger_rank` top-level or `challenger.rank`), print the payload keys when
  neither is present;
- `sys.exit(1)` on `ok != true` or on missing standings;
- drop `continue-on-error: true`, drop the trailing `|| echo "  Showdown: $RESULT"`.

"Generate snapshot" keeps its mask but is now annotated `# silent-ok`: it is a cache warm whose
output nothing reads, and the next step queries the API directly.

## 2. `mega-mutation-tracker.yml` -- both masks removed (steps were working)

Run `48339613018` (2026-12-09T15:43Z) shows the work actually happening:
`[genome_sync] 1 OPEN picks in genome tracker` -> `synced=0 skipped...` and
`MySQL sync complete: {...}`. The masks were not hiding a current defect, but they would hide the next one:

- Bridge step: `continue-on-error: true` plus `python3 ... || echo "[genome_sync] skipped"` meant a broken
  bridge printed "skipped" and stayed green. Both removed; `pip install pymysql` is no longer `|| true`.
- MySQL sync: `continue-on-error: true` plus `except: print('MySQL sync skipped: ...')` removed; the
  handler now prints to stderr and exits 1.

## Verification

- `yaml.safe_load` on both files: `jobs` populated, no duplicate top-level key.
- `actionlint -no-color -oneline` on both files: the only findings are the two pre-existing
  `SC2086` infos in `mega-mutation-tracker.yml`'s "Build summary" step, identical on `origin/main`
  (baseline captured at the same commit), so this change adds none.
- The next scheduled run of each workflow is the acceptance test: `smart-money-tracker` must print a
  numeric `Challenger rank: N/Total` (or fail loudly), `mega-mutation-tracker` must stay green.

Corpus: the masked-steps report was regenerated against `origin/main` (see
`reports/masked-steps-2026-12-09.md` in GHACTIONS, commit `ed3d3679`), which supersedes the earlier
240-step / 28-HIGH figure that was computed from the stale corpus snapshot.
