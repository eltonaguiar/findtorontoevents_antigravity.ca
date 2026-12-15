# 2026-12-14 CLV capture universe fix: poll only Pinnacle-covered sports

## What was broken
The `Sports CLV Closing Capture` workflow (run `49414138654`) failed its
fail-loud guard: 1 WNCAA event sat in the 15-minute close window, Pinnacle
offered no line for it, so `events_in_window=1` with `events_captured=0`
tripped the post-capture `sys.exit(1)` check.

Getting a red run for this is wrong twice:

1. The pre-registered CLV test (2026-12-13) is scoped to **NBA + NHL main
   lines only** — the P markets where Pinnacle reliably has a two-way h2h
   main line (venue guard V1/V2).
2. The universe was polling college basketball (`basketball_wncaab`,
   `basketball_ncaab`), NFL/NCAAF, MLB, soccer, and Swedish hockey — sports
   where Pinnacle main lines are absent/erratic on the Odds API free tier.
   A sport with no Pinnacle line is *out of scope*, not a capture failure.

## What changed
- `live-monitor/pinnacle_closing_capture.py`: `DEFAULT_SPORTS` reduced to
  `("basketball_nba", "icehockey_nhl")`. Added a comment: this list is
  additive only after confirming Pinnacle main lines exist for a sport.
- `tests/test_pinnacle_closing_capture.py`: new regression test asserting
  the default universe equals the pre-registered scope and does not silently
  re-add college sports (`basketball_wncaab`, `basketball_ncaab`,
  `americanfootball_ncaaf`).

## Verification
- `pytest -q tests/test_pinnacle_closing_capture.py tests/test_sports_clv_writer.py tests/test_sports_clv_freshness.py`
  → **50 passed** (before adding the new test; 25 passed in the capture file
  after). No network, no DB — offline.
- The fail-loud guard in the workflow is unchanged: an in-window event that
  truly has Pinnacle absent still exits 1. This fix only keeps out-of-scope
  sports out of the window.

## Why not weaken the guard
Doing this by making `pinnacle_missing` non-fatal would hide a real capture
breakage. Restricting the universe is the honest fix: the guard stays strict
for the sports we actually pre-registered.
