# schedule_guard_lint: a misspelled schedule output field is now a finding

## What was broken

`scripts/schedule_guard_lint.py` states in its docstring that a parsed-field
comparison's "field must be one of the outputs the resolver publishes". It did not
check that: the comparison loop skipped every field outside `SCHEDULE_OUTPUTS`, so
`needs.schedule-fields.outputs.hours == '6'` (a typo for `hour`) fell into the
"other job-output comparison" bucket instead of failing.

The lint exited 0 with "0 findings". The only tell was the census drifting
20 -> 19 parsed-field guards and 1 -> 2 "other" comparisons. The invariant suite
`tests/test_schedule_guard_invariant.py` caught the typo, but `ci.yml` and
`schedule-guard-gate.yml` both run the lint on its own — anyone reading that step's
exit code got a false all-clear.

## What changed

- `audit_text` now collects the jobs that call `_schedule-fields.yml` (a reusable
  workflow call job has no steps of its own, so the resolver's outputs are all it
  can expose). A comparison on any other field name of such a job emits an
  `unknown-output-field` finding naming the job, the field, and the declared set,
  e.g.:

  ```
  [unknown-output-field] schedule-fields.outputs.hours == '6': job 'schedule-fields'
  calls _schedule-fields.yml, so its outputs are [dom, dow, hour, is_sunday,
  is_weekday, is_weekend, minute, month, slot, valid] - 'hours' is not one of them
  ```

- The "other job-output" bucket is unchanged for genuinely foreign outputs
  (`needs.gate.outputs.run` on a job that does not call the resolver is still not a
  finding). Unknown resolver fields are counted separately in the census line
  (`N unknown schedule-output fields`), so they no longer inflate "other".

- `tests/test_schedule_guard_invariant.py` gains
  `test_lint_alone_rejects_a_misspelled_schedule_output_field` (writes a mutated
  workflow to a temp root and asserts the lint's own exit code is non-zero, naming
  the field) and `test_unknown_output_field_on_a_non_resolver_job_stays_other`.

## Verified

- Clean tree: `418 workflows scanned, 21 event.schedule guards, 20 outputs-form
  guards (20 parsed-field comparisons in text, 0 unknown schedule-output fields,
  1 other job-output comparisons), 0 findings`, exit 0.
- Sabotaged `claude-gainer-tracker.yml` (`outputs.hour` -> `outputs.hours`): lint
  exits 1 with the finding above.
- `pytest tests/test_schedule_guard_invariant.py -q` -> 38 passed.
- Deleting the new field check makes the regression test fail (verified locally),
  so the test pins the behaviour rather than the bucket count.
