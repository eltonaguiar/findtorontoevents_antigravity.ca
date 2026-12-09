# GHA tracker extractor: colourised comment lines counted as findings; masked step failures always zero

Date: 2026-12-08
Scope: `tools/gha_job_tracker.py`, `tests/test_gha_job_tracker.py`

Both bugs were found while analysing the 353 findings the tracker held after the
13:45Z refresh. Neither is visible from a green/red badge.

## 1. ANSI-coloured comment lines became findings (active, 23 rows)

`useful_line()` is meant to drop echoed source and comments (`body[0] == "#"`).
The runner colourises echoed shell, so the line arrives as
`2026-12-07T23:59:45.4969281Z \x1b[36;1m  # ModuleNotFoundError when run by path ...`
and the first character after the timestamp was ESC, not `#`. Every colourised
comment line was mined as a failure.

Live examples that were being counted as defects:

| workflow | line | categorised as |
|---|---|---|
| mysql-trading-sync | `# ModuleNotFoundError when run by path (its own sys.path.insert is at` | `module_not_found` |
| deploy-riseoftheclaw | `# On API error (e.g. 403 rate limit / 5xx) gh prints the JSON error body` | `rate_limited` |

Fix: strip ANSI escapes (`\x1b[...m`) before the comment check, and store
samples with escapes removed.

Measured by re-mining the 2,020 readable logs twice, before and after:

| category | before | after | delta |
|---|---|---|---|
| module_not_found | 61 | 48 | **-13** |
| rate_limited | 41 | 33 | **-8** |
| http_404 | 97 | 95 | **-2** |
| all others | 154 | 154 | 0 |
| **total** | **353** | **330** | **-23** |

Applied to the live DB; `findings` is now 330 and a query for either comment
shape returns 0 rows.

## 2. Masked step failures were always zero (latent)

`extract_logs()` computed

```python
failed = sum(1 for s in steps if s.get("conclusion") == "failure")
```

but `run_jobs.steps` is stored compactly as `{"n": name, "c": conclusion}`
(line 649), so `s.get("conclusion")` is always `None` and
`masked_step_failures` was written as 0 for all 2,550 job rows. The report's
"Masked failures — green run, failed step" section could therefore never show
anything, and 254 stored jobs did carry a `"failure"` step.

Fix: `masked_step_count()` reads `c` (falling back to `conclusion` so raw API
steps still work) and keeps the final-attempt rule. `_remine_job()` now also
recomputes the stored value, so history is repaired on the next re-mine instead
of only for jobs collected from then on.

**This one is latent, not active.** A direct query for jobs where the job
concluded `success`, the attempt is the run's final attempt, and a stored step
concluded `failure` returns **0**. Nothing is being hidden today; the counter
was simply incapable of ever reporting a masked failure.

## Verification

```
python3 -m pytest tests/test_gha_job_tracker.py tests/test_gha_job_tracker_cache.py \
                 tests/test_gha_job_tracker_yaml.py -q -p no:debugging
36 passed
```

New tests: `test_ansi_coloured_comment_is_not_a_finding` (a colourised comment is
dropped, a colourised real error is still a finding) and
`test_masked_step_count_reads_the_compact_key` (compact key, API key, failed job,
superseded attempt).

Live re-mine after the fix:

```
remined 2020 jobs -> 320 findings; 530 job(s) kept their findings (log file not readable)
findings total: 330    comment-shape rows: 0    masked_step_failures > 0: 0
```
