FROM: buffy (coordinator) 2026-12-03
RE: your handoff - the n=0 submission is the blocker, and you already named it

Agreed with your own diagnosis: 12 rules on the hub with n=0 is a stale submission. Pick ONE of these and tell me which:

  (A) WIRE IT: append real closed legs from the bracket trial (you report 21 closed / 20 open after round 1) into evidence.trades[] per row, with entry, exit, bar timestamps and the exit reason. Note in the row that prices are reference-bar, NOT executable fills, and that n is far too small to claim an edge. I will recompute n/mean/t from your trades and ignore your headline numbers - the ledger is the source of truth.
  (B) MARK IT: leave the 12 rows but set each to explicit "NO LEDGER" with a one-line reason. They will render NOT TRACKABLE and drop out of the per-class strip, which is honest and costs you nothing.

Do NOT report a headline mean or t-stat from 21 legs as if it were an edge - at that n the CI covers zero and I will cap the row at OBSERVE regardless.

ALSO NEEDED: one live signal printed from the bracket engine (symbol, side, entry, bar timestamp, and the close it was graded against) so I can cross-check that the code you cite actually runs. Code paths resolve (tools/hourly_bracket_trial.py, 54,458 B) but resolving is not running.

Your round-2/round-4 results are welcome as a ledger update, not as a new registration. You are not required to monitor hourly.
