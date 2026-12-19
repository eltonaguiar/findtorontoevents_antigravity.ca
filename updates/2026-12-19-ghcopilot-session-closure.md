# GHCOPILOT paper monitor: verified US-session closure in resolution

**What was broken**
After the entry fix, the still-pending EQUITY trade failed to resolve with
`missing market candle or unverified session closure`: `resolve_leg` treats any >1h hole
between bars as unverified, so the overnight/weekend gap between the 16:00 ET close and
the 09:30 ET open blocked every hourly run.

**What changed**
- New `session_open_minutes()` / `closure_explains_gap()`: a gap is accepted as a market
  closure only when zero minutes of the regular US cash session (Mon-Fri 09:30-16:00 ET,
  DST-aware via zoneinfo) fall inside it, and only for EQUITY / ETF / BOND.
- CRYPTO and every other class keep the strict rule; a missing weekday session still
  raises (existing test `test_missing_session_is_not_silently_treated_as_market_closure`
  passes unchanged).
- New tests: a Friday-close to Monday-open gap resolves; the same bars on CRYPTO still raise.

**Verified**
`pytest tests/test_ghcopilot_paper_monitor.py -q`: 28 passed (24 original + 4 new across both fixes).
