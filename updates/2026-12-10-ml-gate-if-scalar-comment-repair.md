# Repair: my own fix put YAML comments inside the `if: >` scalar

**Date:** 2026-12-10 — repairs #2038, merged ten minutes earlier.

#2038 correctly changed the commit condition to require an explicit pass, but it inserted the explanatory comments **inside** the folded
scalar:

```yaml
if: >
  steps.check.outputs.needs_training == 'true' &&
  # Require an explicit pass ...
  steps.regression_gate.outputs.regression_passed == 'true'
```

Inside a block scalar a `#` is **literal text**, so the expression GitHub would evaluate became:

```
steps.check.outputs.needs_training == 'true' && # Require an explicit pass ... # unchecked. steps.regression_gate...
```

i.e. a condition with comment text spliced into it — the gate would have errored instead of deciding.

Found by parsing the merged file rather than trusting the diff: `yaml.safe_load` then printing the resolved `if` value of the step showed the
comment text inside the string. That is the check to run on any `if:`, `run:` or folded scalar edit.

## Fix

Comments moved above the `if:` key, scalar reduced to the two conditions. Parsed value is now exactly:

```
steps.check.outputs.needs_training == 'true' && steps.regression_gate.outputs.regression_passed == 'true'
```
