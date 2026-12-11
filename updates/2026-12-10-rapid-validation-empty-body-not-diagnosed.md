# The fix worked, and the first honest failure could not say why

**Date:** 2026-12-10 · **Follow-up to** #1997 · **Evidence:** run 48539116485

## What the run showed

#1997 removed the masking, so the dispatch after it failed — correctly. The log said:

```
=== Triggering Validation on torontoevent.net ===
Response (unparseable):
##[error]Process completed with exit code 1.
```

Two gaps opened the moment the workflow became honest:

1. **An empty body was reported as "unparseable" with no HTTP status.** `curl -s … || echo '{"ok":false,…}'` only fires on a
   non-zero exit; a `200` with an empty body (or a PHP fatal that emits nothing) returns rc 0 with `RESP=""`, so the parser got
   an empty string and printed nothing useful. Whether the server answered **500**, **404**, **403** or **200-with-nothing** is
   the whole diagnostic, and it was thrown away.
2. **`Check deployed status` was skipped.** It has no `if:`, and GitHub implicitly ANDs every step with `success()`, so once the
   trigger step failed, the one step that reads the engine's own state never ran — precisely when it was most informative. (Same
   class of defect as the third-attempt ladder fixed in `genome-daily-pipeline`.)

## What changed

```bash
HTTP=$(curl -s -o /tmp/run_validation.json -w "%{http_code}" -m 120 --connect-timeout 30 "…?key=$VALIDATION_KEY" || echo "000")
RESP=$(cat /tmp/run_validation.json 2>/dev/null || true)
echo "run_validation.php returned HTTP $HTTP, ${#RESP} bytes"
if [ -z "$RESP" ]; then
  echo "::error title=rapid-validation::empty response from run_validation.php (HTTP $HTTP)"
  exit 1
fi
```

and `if: always()` on `Check deployed status on torontoevent.net`.

## Why this is not scope creep

The previous cycle's verdict was `PENDING_VALIDATION` because no run existed. The run that resolved it also demonstrated the
next two defects. Recording only "the fix worked" and leaving a failure that cannot name its own cause would repeat the original
problem one layer down: a red badge that does not say what broke.

## What the next run must show

`run_validation.php returned HTTP <code>, <n> bytes` — with `n > 0`, followed by `Status: SUCCESS` or `Status: FAILED`; or, if
the endpoint is still empty, `::error title=rapid-validation::empty response from run_validation.php (HTTP <code>)` naming the
status code. The status step must also run and print `Initialized:` / `Last updated:` even when the trigger failed.
