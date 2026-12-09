# GHA cleanup: dead-script workflows stop no-op'ing; residue twins dropped (2026-12-08)

Source: a 442-file workflow audit (421 active, 15 `.disabled`, 5 `.retired`, 1 `.draft`).
Every claim below was re-verified against `origin/main` = `016da824928fd2a6b2d38af7212ba3ae99776f1d`
before touching anything.

```bash
git cat-file -e origin/main:<path>                 # does the script exist on main?
git show origin/main:.github/workflows/<file>      # what guard makes the miss invisible?
git ls-tree -r --name-only origin/main -- .github/workflows | wc -l   # 442
```

---

## A. Six active workflows invoked scripts that are not on main

Each one was guarded so a missing script produced a **green** run instead of a red one.
A green run that published nothing is indistinguishable from a working one, and it still
claims a runner slot.

| Workflow | Script referenced | On main? | Why it stayed green | Change |
|---|---|---|---|---|
| `algorithm-competition-refresh.yml` | `STOCKS/competition/run_competition.py` | **no** (lost in the 2026-05-23 history strip, INCIDENT #126) | `if [ -f … ]` → `::warning` | cron commented out; hard preflight `::error` + `exit 1` before `pip`; script called directly |
| `torontoevent-algorithm-refresh.yml` | `STOCKS/competition/run_competition.py` | **no** (same loss) | same `if [ -f … ]` guard | same treatment |
| `sports-betting-refresh.yml` | `tools/update_custom_sports_picks.py` | **no** | `if [ -f … ]` + `continue-on-error: true`, then a later step that only *warned* the picks were stale | `continue-on-error` removed; missing script is now `::error` + `exit 1` (job goes red); the compensating "Surface silent scraper failure" step deleted |
| `genome-daily-pipeline.yml` | `genome/dna_macd_mutations.py`, `genome/dna_pumpwatch_mutations.py` | **no** (neither name has ever been on main) | `python … || echo "::warning::…"` | the two dead steps removed |
| `ai-tournament-pipeline.yml` | `tools/ai_tournament/generate_diagnostics.py` | **no** — but `tools/ai_tournament/build_model_diagnostics.py` **is** on main and writes the same `audit_dashboard/data/ai_tournament_model_diagnostics.json` | `python … || echo "::warning::…"` | repointed at `build_model_diagnostics.py`; mask dropped so a failure shows as a failed step |
| `fast-stocks-competition.yml` | `STOCKS/competition/run_fast_competition.py` | **no** (never committed) | `if [ -f run_fast_competition.py ]` inside the run step | preflight step refuses the dispatch with `::error` + `exit 1` before `pip install`; script then called directly |

### Per-case choice (fail loudly vs disable vs remove)

* **The two competition workflows are dispatch-only now** (cron commented out, not deleted).
  Nothing in the tree can produce `competition-results.json` any more, so a weekly cron
  could only ever fail — a second kind of slot burn. The workflow file stays, the intent
  stays (`workflow_dispatch`), and a dispatch now dies in ~10 s naming the missing file
  and the archive to restore it from. Their "Create slim JSON" guard also flipped from
  `::warning` + `exit 0` to `::error` + `exit 1`: with the preflight in place, an absent
  results file can only mean "the run produced nothing", which is not a success.
* **`genome-daily-pipeline.yml` had its steps deleted, not made hard-failing.** It runs
  every 3 hours; turning two permanently-missing scripts into hard failures would paint
  an otherwise working pipeline red ~8×/day for code nobody has written. The scripts were
  renamed/removed at some point and no replacement producer exists. `Commit picks` still
  stages `macd_mutation_picks.json` / `pumpwatch_mutation_picks.json`, which
  `forward-tracking-v2.yml` still consumes — those files stay frozen rather than vanish.
  Note: the pipeline's *top-level* scripts (`dna_engine.py`, `dna_backtester.py`,
  `strategy_registry.py`, `quality_engine.py`, `picks_generator.py`) are **not** missing —
  those steps run with `working-directory: genome`, so they resolve to `genome/*.py`,
  which all exist. Only the two mutation names were stale.
* **`ai-tournament-pipeline.yml` was repointed, not disabled.** The step was never dead,
  only misnamed; `build_model_diagnostics.py` is the successor that writes the same file
  the page reads.
* **`fast-stocks-competition.yml` fails loudly on dispatch.** Its own header already says
  "KEEP DISABLED … do not dispatch it"; a dispatch that reports success while running
  nothing is exactly what an automated pass mistook for a passing run on 2026-11-26.

---

## B. Residue files

Main carries **22** residue files (15 `.disabled`, 6 `.retired`, 1 `.draft`) — the audit
said 21; `battle_test.yml.retired` was the one it missed.

### Deleted (7)

Five twins, where the active file is strictly newer/superset (checked with
`git diff --no-index <residue> <active>`; every difference is a `v6 → v7` action pin or
later logic — nothing the residue has that the active file lacks):

| Residue | Twin that stays | Evidence |
|---|---|---|
| `ai-leaderboard-refresh.yml.disabled` | `ai-leaderboard-refresh.yml` | only diff: `actions/checkout@v6→v7`, `setup-python@v6→v7` |
| `battleground-mass-backtest-part2.yml.disabled` | `battleground-mass-backtest-part2.yml` | v6→v7 pins **plus** the active file adds `git diff --cached --quiet \|\|` before commit |
| `bt-backtest-trades-sync.yml.draft` | `bt-backtest-trades-sync.yml` | the draft is the older `import_at`-windowed version; active is the id-windowed rewrite with reconnect handling, stagger-safe cron and a 180-min timeout |
| `fast-stocks-competition.yml.disabled` | `fast-stocks-competition.yml` | active file adds the full "KEEP DISABLED" assessment header + the retirement rationale |
| `pick-flow-snapshot-fast.yml.disabled` | `pick-flow-snapshot-fast.yml` | only diff: `v6 → v7` pins |

Plus two un-triggerable one-shots:

| File | Why deleted |
|---|---|
| `ml-gatekeeper-ab-bootstrap.yml.disabled` | one-shot A/B bundle bootstrap; last run failed 2026-05-27 |
| `mysql-q001-sync.yml.disabled` | one-time 2026-05-24 MySQL Q-001 table creation + sync; its dated trigger passed |

**Correction to the audit:** these two are not missing an `on:` key. They carry
`on: {}` — an explicitly empty trigger map, so `on:` is present, nothing can ever fire
them, and "re-enable" means writing triggers either way. `on:` being present does not
make them dispatchable. Their own comments ask to "keep the file"; `git show` in history
satisfies that better than a 5 KB file that no reader can run. Both features are long
done (one is a bootstrap that already produced its bundles, the other a dated one-off).

### Kept (15)

`.disabled`: `alpha-engine-bond`, `alpha-suite-daily-refresh`, `daily-stock-refresh`,
`deploy-pages`, `fast-variants-master`, `forward-test-daily`,
`torontoevent-backtest-and-deploy-ROOCODE`, `track-quick-picks`,
`weekly-stock-simulation`. `.retired`: `battle_test`, `ml-battleground-a`,
`ml-battleground-abc-pilots`, `ml-battleground-b`, `ml-battleground-c`,
`paper-trading`. Each holds unique content with no active twin, so deleting them would
delete information, not residue.

---

## C. The fetch-movies duplicate

`kimi-fetch-movies.yml` deleted. The two files differ only in `name:` and one comment
line (1230 B vs 1219 B, body byte-identical): same `movies-database-refresh` concurrency
group, same `queue: max`, same single step calling `tools/run_movies_refresh.py` (which
exists on main), both `workflow_dispatch`-only. `fetch-movies.yml` is kept as the manual
entry point because its name and comment describe the shared DB path to `fetch-movies-v3.yml`;
`kimi-fetch-movies.yml` was a one-off "Kimi" copy. Its `concurrency.queue` exemption was
removed from `.github/actionlint.yaml` — the lint contract test requires the exemption
set to equal the set of workflows that use `queue`, and a deleted file cannot use it.

A 2026-11-14 deep-dive (`GA2_stale_workflows.md`) had already recommended retiring the
manual pair. This PR retires one of them; `fetch-movies.yml` stays until someone decides
the manual path itself is unwanted.

---

## D. Pre-existing red gate found while validating

`tests/test_workflow_lint_gate.py::test_the_exemption_set_equals_the_set_of_queue_users`
was already failing on `main`: `ci-tests.yml` dropped `queue: max` at 2026-12-08T21:57Z
(see the comment block at its `concurrency:` block) but its entry in
`.github/actionlint.yaml` stayed behind. One stale entry, one line, removed in its own
commit so this PR's lint gate means something. No workflow file was touched for it.

---

## Validation

```bash
python -c "import yaml,glob; [yaml.safe_load(open(p,encoding='utf-8')) for p in glob.glob('.github/workflows/*.yml')]"
# 419 *.yml files, 0 parse failures; all 7 edited files still declare a non-empty `on:`

python tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify
# exit 0 — 241 silent / 288 total, baseline 241 (the sports-betting entry was removed
# with the `continue-on-error` it named)

python -m pytest tests/test_workflow_lint_gate.py -q          # 12 passed
python -m pytest tests/test_action_pin_baseline.py -q         # 9 passed
python tools/gha_stagger_minute_zero.py --verify              # 0 crons at minute 0
python tools/gha_dead_endpoint_guard.py                       # OK, 419 active workflows
```

`actionlint` itself is installed by the `Workflow lint` gate (network download); it runs
on this PR because the change touches `.github/workflows/**`.

## Not touched

* The 15 unique residue files — they are documentation of intent, not duplicates.
* `docs/GITHUB_ACTIONS_INVENTORY_2026-05-15.md` and the other inventory docs that still
  list `kimi-fetch-movies.yml`. They are dated snapshots, not live registries.
* `fetch-movies.yml` (kept, see C) and any workflow with a real script.
