# GHCOPILOT paper monitor: session-aware entry adjacency

**What was broken**
`tools/ghcopilot_paper_monitor.py` (`advance_trade`, PENDING_ENTRY) raised
`missing next-entry market candle or unverified session closure` whenever the first
completed bar after a signal was more than one hour later. That rule is right for
CRYPTO (24/7), but wrong for session markets: signal `1f44d51d` (EQUITY, PG) was
observed 2026-12-17 00:52 EST, so the next bar was the 09:30 open and the monitor went
red every hour until the seven-day auto-cancel.

**What changed**
- The strict >1h rule now applies only to `CRYPTO`.
- For session markets the wait is recorded as `entry_wait_hours` and entry is still the
  first tradable bar's open. Post-entry gaps remain strict: `resolve_leg` still raises
  on unverified session closures, so a missing session is never silently treated as a
  market closure.
- Two new tests: an overnight equity signal enters at the next session open; a crypto
  1h+ hole still raises.

**Verified**
- `pytest tests/test_ghcopilot_paper_monitor.py -q` in a sandbox of main: 26 passed
  (24 pre-existing + 2 new).
