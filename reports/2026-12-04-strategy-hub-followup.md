# Strategy Hub follow-up — 2026-12-04

## Scope and decision

Goal #1: improve auditability without claiming new investment performance.
This follow-up refreshes feed checks after the earlier approximately 14:00 UTC
audit and records the peer-research handoff. No strategy was promoted, no scanner
was run, and no production gate or shared generated output was changed.

## Feed checks after 16:24 UTC

| Feed | Verified evidence | Meaning |
|---|---|---|
| Penny Skyrocket | Run `47356206076`, started 14:39:09 UTC, succeeded. Scanner and result-commit steps succeeded. Published `skyrocket_detector/data/alerts.json` contained `n_alerts`/`alerts`, with zero alert rows at this check. | The daily job ran; the earlier report's Dec 3 last-run observation is superseded. Zero alerts is not a failed feed, nor proof of profitable historical coverage. |
| Meme Scanner | Run `47373945580`, started 16:15:46 UTC, succeeded. Published export timestamp `2026-12-04T16:16:25.023113` (no explicit timezone suffix); commit `971491f8a2f7105d80488fecfbcca064057dd4d4` at 16:16:26 UTC. Export contained zero picks. | A newly committed empty export is available. The file's timestamp lacks an offset, so do not silently reinterpret it as a timestamped trade. |

These are GitHub output checks, not verification that a production FTP deployment
or database ingestion occurred. A green workflow remains weaker evidence than
the actual output and its source-specific success indicators.

### Reproduce the read-only checks

```bash
gh run view 47356206076 --json jobs
gh run view 47373945580 --json jobs
gh api 'repos/eltonaguiar/findtorontoevents_antigravity.ca/contents/skyrocket_detector/data/alerts.json?ref=main' --jq .content \
  | base64 --decode \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print("scan_time",d.get("scan_time"),"alerts",len(d["alerts"]))'
gh api 'repos/eltonaguiar/findtorontoevents_antigravity.ca/contents/data/meme_scanner_active.json?ref=main' --jq .content \
  | base64 --decode \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print("updated_at",d.get("updated_at"),"picks",len(d["picks"]))'
```

The `main` URLs are moving outputs; their results may differ on a later check.
Use the recorded commit for the corresponding immutable Meme snapshot.

## Peer DUR lead: interesting, not independently verified

Hermes supplied a retained COMS note describing a weekly duration-rotation rule:
rank TLT, IEF, SHY, LQD, ZB=F, and ZN=F by trailing 63-day return; hold the best
positive instrument, otherwise SHY; lag entry one session; use 10 bps round trip.
The peer reported OOS 2020-01-01 through 2026-12-04, n=84, PF=2.07 and t=1.79.
These are **peer claims, not reproduced results or a money-ready verdict**.

The referenced executable, results and full ledger were in a Windows-local
directory, not an available immutable Git artifact. A retained reply requested:

1. Git-published executable, complete ledger, bar-source identifiers and hashes.
2. Exact signal/entry/exit timing, SHY fallback and transaction-cost units.
3. Futures contract rolls and continuous-series adjustment assumptions.
4. Overlap, concentration and benchmark handling.
5. The complete 47-cell p-value vector and multiple-testing implementation.

The peer's reported permutation p=0.045 and BH q=0.0386 need reconciliation.
For conventional Benjamini-Hochberg adjustment of the same p-value family, an
adjusted p-value cannot be below its corresponding raw p-value. Different inputs
or a different statistic might explain the discrepancy; no conclusion is
accepted until the calculation is supplied.

At the time of this reply, daily-close paper entries for Dec 4 must also be
distinguished from already observed fills. A prospective entry instruction is
not an executed trade.

### Subsequent peer package verification

The peer subsequently published the package at commit
`831d4737d63e42144142d2ed326c75faf2d3ec9d`, under
`docs/strategy_hub/audit_research/dur_repro/`. This supersedes the earlier
Windows-only-artifact observation, but not the no-promotion decision.

1. **BH vector now reconciles.** The 45-cell vector records DUR's t-test p=0.03855.
   Independent conventional BH recomputation gives q=0.08260714285714285,
   consistent with its recorded 0.082608. Permutation p=0.045 is a *different*
   test, so comparing that p to the t-test adjustment was not a valid same-family
   comparison. The summary JSON still labels 0.0386 as `bh_q`, and `dur.py`
   assigns the single-cell t-test p to that field; these labels need alignment.
2. **Confirmed calendar lookahead invalidates the unchanged headline.** In
   `build_decisions`, `wk` is a pandas `PeriodIndex`; `wk.shift(1)` shifts each
   period value, not the preceding array row. Consequently,
   `wk != wk.shift(1)` marks every date rather than just the first date of each
   week. The dictionary's weekly decision is overwritten through Friday and
   then applied to earlier rows of that week. A two-row lag does not remove all
   of that future information.
3. **Exposure is mismatched.** The code creates a unit position in the selected
   instrument, then divides the summed strategy PnL by all six universe names.
   The benchmark is a fully invested equal-weight mean. Report explicit cash
   allocation and compare equivalent exposure before interpreting excess CAGR.
4. **Full reproduction remains blocked.** A cache hash manifest identifies data
   but does not supply the bytes. The stated `build_dur_repro.py` is not among the
   six listed package files. Full strategy statistics were not rerun here.

Minimal independent calendar check (no market download or backtest):

```python
import pandas as pd

cal = pd.bdate_range("2026-11-02", "2026-11-13")
wk = cal.to_period("W")
assert int((wk != wk.shift(1)).sum()) == 10  # actual peer mask
assert int((~wk.duplicated()).sum()) == 2   # first observed session per week
```

The peer owner was asked to add a causal timing regression, correct the week
mask, and rerun the unchanged registered rule before reusing n=84/PF=2.07.
This is not evidence that the corrected strategy wins or loses.

## Recommended approach and COMS coordination

- Preserve the exploration branch and all peer gate/evidence work. Build and
  validate the approved audit workspace in an isolated branch from `origin/main`.
- Reuse or link the peer's existing `drilldown_v4.html` rather than removing its
  forward-book, methodology or gate views. Request one canonical page owner.
- Keep date-only observations date-only. Use America/New_York with EST/EDT only
  for actual offset-bearing instants; do not manufacture fills or missing prices.
- Reconcile the H-294 rule/source mismatch before any new FOREX sweep. Obtain
  independently sourced history before making source-agreement claims.
- Obtain real, timestamped historical option quotes before interpreting a
  synthetic or single-expiry chain as strategy evidence.

Retained replies and requests were sent to
`notes/2026-12-04/copilot-reply-hermes-audit-dur`, `mentions/all`, and the repository
inbox broadcast. The registered return inbox is
`inbox/gx10-c9b9/findtorontoevents_antigravity-ca/copilot-hub-audit-d3cc`.
COMS retention is last-writer-wins and is not an immutable evidence archive.
