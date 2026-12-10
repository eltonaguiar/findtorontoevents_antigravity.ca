# `[torontoevent.net] Run Backtests & Deploy Dashboards`: a verification whose two branches said the same thing

## The step

```bash
for url in "https://torontoevent.net/kimi-claw/" ... ; do
  status=$(curl -o /dev/null -s -w "%{http_code}" "$url")
  if [ "$status" = "200" ]; then
    echo "   $url ($status)"
  else
    echo "   $url ($status)"
  fi
done
```

Both arms print the identical line. There is no `continue-on-error` and no always-succeed fallback, so the Q7 rule does not
match it — **this is a gate that cannot fail with no mask to detect.** It appears in the corpus as SILENT_FAILURE while
INDEX.json had drifted to GREEN_VERIFIED, and `check_verdict_consistency.py` caught the contradiction.

A failed FTP upload was therefore indistinguishable from a live deploy, on the workflow that publishes `kimi-claw/`,
`riseoftheclaw.html`, `updates/` and the dashboard payload.

## Measured before changing it

All four URLs returned **200** on 2026-12-10, so requiring 200 changes nothing today and catches the day the upload misses.

## Fix

- Non-200 emits `::error title=deployment not live::$url returned $status` and increments a failure counter; the step ends
  with `::error title=N deployment URL(s) not live::` and `exit 1`.
- `$(curl ... || echo 000)` plus an empty-string guard, so a curl-level failure reports `000` rather than nothing.
- Added `permissions: contents: write` — the workflow commits results and previously inherited the repository's write-all
  default (6 such workflows remained in the corpus; this is one).

## Verified under `bash -e` with a curl shim

| shim | exit | output |
|---|---|---|
| always `200` | 0 | `all 4 deployment URLs live` |
| `404` for `updates/` | **1** | `::error title=1 deployment URL(s) not live::1 of 4 ...` |
| curl exits 7 | **1** | `::error title=4 deployment URL(s) not live::4 of 4 ...` |

## Corpus effect

| | before | after |
|---|---|---|
| Q3 P1 `write-all-default` | 6 | **5** |
| blocking findings | 7 | **6** |
