# `Meta-Strategy Permutation Engine`: the full pipeline has never run — a staggered cron outran the comparison that selects it

## The mechanism

`meta-strategy.yml` has two schedules and one step that decides which pipeline to run:

```yaml
on:
  schedule:
    - cron: '8 * * * *'            # hourly   -> validate
    - cron: '56 5,11,17,23 * * *'  # 4x/day   -> full
```

```bash
CRON="${{ github.event.schedule }}"
if [ "$CRON" = "0 5,11,17,23 * * *" ]; then   # <-- the cron used to be '0 ...'
  echo "mode=full" >> $GITHUB_OUTPUT
else
  echo "mode=validate" >> $GITHUB_OUTPUT
fi
```

The schedule was staggered from minute `0` to minute `56` and the comparison was not updated. `"$CRON"` is
`56 5,11,17,23 * * *`, the test never matches, and **`mode` is always `validate`**.

## What that disabled

Every step guarded by `steps.mode.outputs.mode == 'full'` has been skipped on every run:

- Run full permutation evaluation (`meta_strategy.permutation_engine`)
- Train ML meta-learner
- Train meta-label filter (Lopez de Prado)
- Run elimination cycle
- Update forward test matches (real price validation)
- Run unified performance loader (feed all sources to genome)
- Run evolutionary genome optimization
- Run swarm consensus optimization
- Run nightmare stress tests

Measured: **the last 12 runs (10 hours, including a 23:56 fire) all show `full-mode-step-ran=False`**, and
`git show origin/main~200:.github/workflows/meta-strategy.yml` still carries the same mismatch, so this predates the
runs I can see. The workflow stays green hourly because the validate path (signal validator + autopoietic monitor +
combo dashboard) still succeeds — the green badge describes a third of the file.

## Fix

Match the hour field instead of the whole string, so a future minute stagger cannot disconnect it:

```bash
case "$CRON" in
  *"5,11,17,23"*) echo "mode=full" >> $GITHUB_OUTPUT ;;
  *)              echo "mode=validate" >> $GITHUB_OUTPUT ;;
esac
```

Verified against four inputs: `56 5,11,17,23 * * *` -> full; `8 * * * *` -> validate; `workflow_dispatch` -> the
dispatch input.

## Also unmasked (the two gate-shaped steps)

`python -m meta_strategy.autopoietic_monitor || true` and
`python -m incubator.validation.update_forward_matches || true` now fail the run on a non-zero exit, with an `::error`
naming the module. `autopoietic_monitor` has **no `sys.exit` calls at all**, so `|| true` was only hiding crashes; the
hourly path was green today (`STATUS: REPAIRED — 1 anomalie(s) found`, `[CHATTERING]`, 894,075 trades), so unmasking
changes nothing on a healthy run.

The remaining five `|| true` masks (`meta_label_filter`, `strategy_genome`, `swarm_consensus`, `stress_test`) sit in
full-mode steps that have not executed in months — their current health is unknown, so they were left alone rather
than unmasked blind. They are the follow-up once the full path has run a cycle.

## New rule: Q12b, the same drift through a shell variable

Q12 only caught `if: github.event.schedule == '<cron>'`. This file used a variable, so the rule missed it. Q12 now also
detects `VAR="${{ github.event.schedule }}"` followed by `[ "$VAR" = "<cron>" ]` and flags any cron-shaped literal that
is not a live schedule.

Proof it works on the real instance: running the new rule against **unmodified** `origin/main` reports exactly one
finding -

```
Q12  Meta-Strategy Permutation Engine  if: names a cron the file does not schedule: '0 5,11,17,23 * * *'
```

- and none after the fix. Q12 21 blocking -> 18; score 97.4 -> 97.5.

## What is not yet proven

The full pipeline has not been observed running. The first opportunity is the next `05:56Z` fire; the fix is verified
at the mode-selection level (four inputs), and the workflow still runs on the validate path. Calling that "the pipeline
is fixed" before a 56-minute fire would be exactly the kind of claim this corpus exists to prevent.
