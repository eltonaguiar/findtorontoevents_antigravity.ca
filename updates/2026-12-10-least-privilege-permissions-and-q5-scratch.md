# Five workflows inherited write-all; and the Q5 P0 was per-run scratch

## Q5: the P0 did not exist

`Quant Auditor (deep nightly)` and `Quant Auditor (fast PR check)` both write `tmp/audit/result.json`, which Q5 reported as
a duplicate producer (P0). It is not: each run gets its own checkout, and both workflows read the file in a later step of
the **same job**. Measured:

| fact | value |
|---|---|
| nightly's committed artifact | `reports/quant_auditor_deep/<DATE_ONLY>.json` — date-stamped, no collision |
| nightly's uploaded artifact | `quant-auditor-deep-${{ env.TIMESTAMP }}` — unique per run |
| any workflow `git add`-ing `tmp/audit/result.json` | none |

The parser already skipped **absolute** scratch paths (`/tmp/x`, `${RUNNER_TEMP}/x`) with exactly this reasoning. The
rule now applies the same test to relative `tmp/`, `.tmp/`, `tmpdir/` paths — **unless** some workflow stages the path,
which is what makes it a repo artifact.

Two pins added:

- two workflows writing `tmp/audit/result.json`, neither staging it -> **not** a finding
- the same, with one workflow `git add`-ing it -> **a finding**

Q5 still fires on its own bad fixture (`PASS (fires on bad, silent on good)`).

## Q3 P1 x5: write-all inherited

| workflow | needed | why |
|---|---|---|
| Benchmark Comparison Daily | `contents: write` | commits results |
| Strategy Genome Evolution | `contents: write` | commits results |
| Overnight Mutations | `contents: write` | commits results |
| Weekly Strategy Scorecard | `contents: write` | commits results |
| Claude Code Gainer ML Tracker | `contents: read` | its two working jobs already declare `contents: write`; only the `schedule-fields` reusable-call job inherited the default, and it computes dow/hour |

None uses `gh pr`, `gh issue`, or any other write scope — checked before setting the block, so this removes capability
nothing was using.

## Corpus effect

| | before | after |
|---|---|---|
| P0 | 1 | **0** |
| P1 | 5 | **0** |
| blocking findings | 6 | **0** |
| score | 98.1 | **98.3** |
