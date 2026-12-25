# ops-ftp-get exited 1 after a successful fetch when the file was <= 20 KB

**Date:** 2026-12-25
**Card:** Home-144
**Issue:** eltonaguiar/findtorontoevents_antigravity.ca#2744
**File:** `.github/workflows/ops-ftp-get.yml`

## What was broken

The `Fetch` step runs under `set -euo pipefail` and built the job summary with:

```bash
{
  echo '```'
  head -c 20000 "out/$REMOTE_NAME"
  echo
  echo '```'
  [ "$BYTES" -gt 20000 ] && echo "_truncated to 20 KB in the summary; full file is in the artifact_"
} >> "$GITHUB_STEP_SUMMARY"
```

When `BYTES <= 20000` the `[ ... ] && echo` compound is a failed test (exit 1), the brace
group's status is 1, and `set -e` aborts the step with exit 1 **after** the file was fetched.
8 consecutive runs on `main` failed this way (51713257245, 51713649843, 51713667407,
51713816873, 51713831106, 51713909099, 51713923297, 51713938460) despite logs such as
`fetched index.html (9771 bytes)`. Artifact upload still ran (`if: always()`), so each run
only burned a hosted-runner job and added to the main-branch failure list.

## What changed

Replaced the `[ ... ] && echo` shortcut with an `if`:

```bash
if [ "$BYTES" -gt 20000 ]; then
  echo "_truncated to 20 KB in the summary; full file is in the artifact_"
fi
```

Behavior for files > 20 KB is identical: the truncation line is still appended after the
closing fence.

## Other occurrences

Grepped the whole file for `&&`: line 94 was the only trailing-test compound. The other
`[ ... ]` uses are `if [ ... ]; then` conditions (lines 44, 50, 81), which do not set the
step exit status when false. The sibling `ops-ftp-*.yml` workflows were checked too; the only
`&&` matches are `ops-ftp-matrix.yml:99` (`[ ... ] && ucase=hasupper` inside a loop) and
line 125 (`same() { [ ... ] && echo yes || echo no; }`), neither of which is a trailing
statement under `set -e`.

## Verification

- `actionlint -shellcheck= .github/workflows/ops-ftp-get.yml` → rc 0 (and from `.github/`:
  `actionlint -shellcheck= workflows/ops-ftp-get.yml` → rc 0).
- `python -m pytest tests/test_workflow_lint_gate.py -q` → 13 passed, rc 0.
- Extracted the summary block and ran it under `set -euo pipefail` with a 5-byte file
  (rc 0, no truncation line) and a 25,000-byte file (rc 0, truncation line present).
