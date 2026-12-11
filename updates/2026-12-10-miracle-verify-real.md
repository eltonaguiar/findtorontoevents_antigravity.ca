# `Daily Miracle DayTrades Scan`: the dashboard verification could not fail

## The step

```yaml
- name: Verify miracle dashboard
  continue-on-error: true
  run: |
    STATUS=$(curl -sS -o /dev/null -w "%{http_code}" ... 2>&1) || true
    echo "miracle.html: HTTP $STATUS"
    if [ "$STATUS" != "200" ]; then
      echo "WARNING: miracle.html returned $STATUS"
    fi
```

Three ways to miss a dead page: the trailing always-succeed fallback on the curl, the print-only WARNING branch, and
`continue-on-error` on the step.

## Measured before changing it

`miracle.html` returns **200** (checked 2026-12-10T06:37Z), so requiring 200 changes nothing today and only bites the day
the deploy stops landing.

## Fix

Non-200 is now `::error title=miracle dashboard not live::` and exit 1. The status is initialised to `000` and re-defaulted
after the assignment so a curl-level failure reports a value rather than an empty string, and `|| rc=$?` (not `; rc=$?`)
records the exit code without tripping `bash -e`.

## Verified under `bash -e` with a curl shim

| shim | exit | output |
|---|---|---|
| prints `200` | 0 | `miracle.html: live (HTTP 200)` |
| prints `404` | **1** | `::error ... returned 404 (curl rc=0)` |
| prints nothing, exit 7 | **1** | `::error ... returned  (curl rc=7)` |

## Corpus effect

Q7 **1 -> 0**.
