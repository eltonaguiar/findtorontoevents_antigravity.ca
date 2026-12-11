# Q5 counted `git add` as "writing the artifact" - 18 of its 19 findings were false

## The finding that exposed it

Last cycle's Q-rule report said:

> `data/freshpicks_gate_state.json` - **6** workflows write it

It does not. `cross_aggregation/freshpicks_gate.py` owns it
(`STATE_PATH = REPO_ROOT / "data" / "freshpicks_gate_state.json"`, docstring: *"State: … (persisted via git commit in
workflows)"*). The six workflows each run `git add data/freshpicks_gate_state.json` so that whatever the gate produced gets
committed. One producer, six committers.

The tool's own comment admitted the conflation: *"producer: the file is written **or staged**, e.g. `> out.json`,
`>> out.json`, `git add out.json`"*.

## Why the distinction matters

- **Two writers** = two sources of truth for one artifact. They can disagree, and the repo has been bitten by exactly that
  (`/audit` lagging `/audit3`, the `active_picks_store.py` single-owner work).
- **Several committers** = a commit race. Last push wins; nothing is duplicated and nothing diverges. Real, but a different
  hazard with a different remedy.

Reporting both as "N workflows write X" made the P0 count look five times its true size and buried the one real case.

## The change

`writes` (`> path`, `>> path`) and `stages` (`git add path`) are now tracked separately; `produces` stays the union so the
orphan-artifact rule (Q6) keeps seeing every file. Q5 counts only writers, and when an artifact also has distinct committers
it says so inside the finding rather than counting them as producers.

## Result on the live tree

| | before | after |
|---|---|---|
| Q5 findings | **19** | **1** |
| Q5 blocking keys | 52 total blocking | **34 total blocking** |

The single survivor is real and worth knowing:

```
2 workflows write tmp/audit/result.json - Quant Auditor (deep nightly), Quant Auditor (fast PR check)
```

Two variants of the same auditor writing the same path. `tmp/` is runner-local, so it is contention rather than divergence,
but it is the only genuine duplicate-producer in the repo by this rule.

## Verification

- Self-test: Q5 still fires on two workflows that genuinely write the same file (the `bad-wf2` fixture now computes
  `out.json` instead of only staging it).
- **New regression pin**: two workflows that only `git add` the same artifact must stay silent. Without it, a future edit
  could quietly restore the conflation.
- Baseline was **regenerated 103 → 34 keys only after proving this masks nothing**: `--check` against the **pre-change**
  baseline returned `0 NEW blocking violation(s) of 34 total`. Every one of the 34 was already known; the 18 that left are
  the false positives.

## What is now unreported

Staging contention itself. Eighteen artifacts have several committers and no rule reports that any more - Q6 still lists
them as produced, but the *race* is not counted. That is a deliberate trade to keep Q5 meaningful; if the race deserves
tracking it wants its own rule at P2, not a P0 duplicate-producer claim. Recorded rather than quietly dropped.
