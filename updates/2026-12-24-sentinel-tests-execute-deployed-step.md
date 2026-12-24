# #2636: the interpreter sentinel's tests now execute the deployed step

`tests/test_ci_interpreter_sentinel.py` used to keep its own `_SELECT_IDIOM` copy of
the sentinel's select step and test the copy. The copy had already drifted from the
program CI runs: no `-f "$MANIFEST"` guard, `sentinel files: N` instead of the
deployed `interpreter sentinel: N file(s)`, and no `/tmp/sentinel_files` handoff.
An edit to the workflow (dropping the trailing-space strip, say) would keep the
suite green while changing which files the 3.11 leg selects.

This ports PR #2642's two new tests onto current main. #2642 was opened before
#2633 and #2632 landed and no longer merges cleanly: applying it whole would have
deleted `_strip_comments`, `_job_level_if`, `_condition_clearly_allows_pr` and
`test_the_pr_guard_can_actually_fail` from main. Only the #2636 behaviour is taken.

What the tests now do:

- `_select_step_body()` extracts the `run:` body of the step named "Select the
  interpreter-sensitive files" straight from `.github/workflows/ci-tests.yml`,
  refusing to proceed if the block scalar shape changed or the body does not
  contain `mapfile`/`MANIFEST` - so a workflow edit cannot silently test nothing.
- `_bash_step()` runs a body the way Actions does, `bash -e -s` over stdin.
- `test_the_missing_manifest_guard_is_covered` executes the `-f "$MANIFEST"` guard,
  which no test reached before.
- `test_the_suite_executes_the_deployed_step_not_a_private_copy` is a negative
  control: it removes the trailing-space strip from the deployed body and requires
  the selector to start failing, proving the suite reads what CI runs.
- `test_no_second_copy_of_the_selector_is_kept_in_this_file` keeps `_SELECT_IDIOM`
  from coming back.
- `test_the_committed_manifest_passes_the_same_idiom` now checks the deployed
  step's own `/tmp/sentinel_files` handoff against the manifest, not a copy's
  stdout count.

Verified on this branch's bytes with a scaffold built from main: 19 passed. With
the trailing-space strip removed from `ci-tests.yml`, the mutation test fails
loudly, so the control is not vacuous.

No production code is touched. `ci-tests.yml` is unchanged.
