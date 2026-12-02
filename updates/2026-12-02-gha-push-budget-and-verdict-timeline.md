# GHA push budget + lab verdict timeline / hold clock (2026-12-02)

## 1. Why `safe_push.sh` was killing whole runs

`ALPHA ENGINE - Live Autonomous Scanner` (main) failed 2026-12-02T20:06Z with
`The action 'Commit results' has timed out after 30 minutes` — after it had
already built and committed a 48-file cycle. The scan was thrown away for a push
race, not for anything wrong with the data.

Worst case for one `safe_push.sh` call was:

```
8 attempts x (pull --rebase 90s + merge fallback 90s + push 90s + sleep 60s) ~ 36 min
```

The caller's commit step is capped at 30 min, so the script could not lose more
gracefully than by being killed mid-rebase. `Copy Trader Intelligence` (18:58Z,
"All 5 push attempts failed") and `OBI Hourly Snapshot` (19:45Z) are the same
class: write contention on a very hot `main`.

### Fix

`.github/scripts/safe_push.sh` now has a total wall-clock budget:

- `PUSH_BUDGET_S` (default **720 s**, env-overridable).
- Before every attempt: if ≤ 90 s remain, print the reason and exit 1 — the
  commit stays intact locally instead of dying inside a killed step.
- Each `git pull` / `git push` timeout is capped at the remaining budget
  (`NET_T`), and any backoff sleep is capped so it cannot outlive the budget.
- The attempt banner now prints the budget left, so a log reader can see the
  clock.

239 workflow call sites use this script, so the fix is repository-wide and needs
no per-workflow edits.

### Verified

Against a throwaway bare remote in `/tmp`:

| case | result |
|---|---|
| happy path (commit ahead) | `Pushed successfully on attempt 1` |
| remote-ahead race (another clone pushed first) | rebased and `Pushed successfully on attempt 1` |
| budget exhaustion (`PUSH_BUDGET_S=60`) | exits 1 in 0.02 s, `HEAD 95e4fc7` preserved, message names the spent budget |
| `bash -n` | clean |

Not verified: a real saturated-`main` run under GHA (needs the next contention
event). The change is bounded-wait only; it cannot make a push that would
otherwise succeed fail.

## 2. Verdict timeline and hold clock in the lab scorecard

`tools/hourly_multi_edge_lab.py` additions, both written to `performance.json`
and rendered in `PERFORMANCE.md`:

- **Verdict timeline** — for every `book|family|class`: closes so far, hours to
  the 30-close gate, `projected_gate_utc`, and the current verdict. It is a
  projection from the guaranteed hold-limit schedule plus observed picks/cycle,
  never a promise: a bucket that stops emitting stops its own clock.
- **Hold clock** — per book: closes, mean/max hours held, **overruns** (a close
  later than that row's own `max_hold_h`, with one bar of slack), and the exit
  mix. This is the check that answers "does the book exit on the clock it
  booked?", including for a book whose picks were written before the check
  existed.

### Live probe (no waiting required)

Replayed all 15 open g2 picks against real 1-minute bars from their entry:

- 15/15 still open, 0 touched TP or SL → no exit has been cut short;
- 11 picks (19:36Z cohort) have a guaranteed TIME exit at **01:36Z**;
- 4 picks (20:40Z cohort) at **02:40Z**;
- every one is intrabar-resolved, not sampled.

### Known artefact, stated rather than hidden

The 5 EQUITY picks in the 19:36Z cohort carry a 6 h hold that expires at 01:36Z
with the US market shut. They can only fill at the next bar (~13:30Z), so they
will show as overruns of ~12 h. Crypto and FX run through the hole. The hold
clock reports this rather than letting it pass silently; it is a property of an
hourly equity pick booked near the close, not a resolver bug.

## Verification summary

- `python3 -m pytest tests/test_hourly_lab_{scorecard,resolver,netting,coms,coms_standard}.py -q`
  → **54 passed** (2 new: hold clock overruns, projected gate time).
- `bash -n .github/scripts/safe_push.sh` → clean; three-case dry run above.
- Paper only. No orders, no capital, `money_ready: false`.
