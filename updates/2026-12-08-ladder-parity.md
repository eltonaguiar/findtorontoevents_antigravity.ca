# "73 ladder rungs changed" was a reporting defect: the remint tool read a different ladder

**Date:** 2026-12-08 · **Generator:** `tools/strategy_hub.py` · **Tool:** `tools/remint_hub_clusters.py`

## What was reported

`docs/strategy_hub/cluster_count_recompute.json` listed 86 rows under
`ladder_rung_changes_t_only`. Only 13 of them had a changed `n_clusters`. The
other **73 carried an identical `t_before`/`t_after`** — 60 of them "moved up",
11 to **PROVEN**. A rung cannot move on statistics that did not move, and a board
that silently gains 11 PROVEN rows is the largest verdict movement on the table,
so it had to be settled before anything shipped.

## What was actually wrong

Neither of the two candidate explanations was right. The published board is not
stale (it reproduces exactly), and the generator has no second ladder — the
**tool** was reading a different policy:

1. **`ladder()` called raw.** The hub publishes `ladder_of()`, which caps
   FORWARD/PROVEN at CANDIDATE on non-paper evidence and at OBSERVE for a
   `family-proxy` measurement. The tool skipped both caps. 54 of the board's 233
   ledger rows get a raw rung of FORWARD/PROVEN and are capped to CANDIDATE.
2. **`TRIAL_COUNT` unbound.** `ladder()` takes the PROVEN hurdle from
   `trial_hurdle(TRIAL_COUNT)`. In a fresh process `TRIAL_COUNT == 0`, so
   `max(3.0, 0)` silently restored the **retired fixed 3.0** threshold instead of
   this board's **3.30** (`TRIAL_COUNT = 233`). Three of the 11 PROVEN candidates
   only clear 3.0.
3. **Rung compared to status.** A rung is not a verdict: the DSR/PBO gate, the
   out-of-sample split, the staleness pass and the quarantine registry all run
   after the ladder. "rung != published status" is gate behaviour; the tool
   printed it as drift.

## Evidence

* Current main (`9c69a0cd1d5`) reproduces **296/296** published statuses by
  running the generator's own status pipeline over the hub's own ledgers —
  including **73/73** of the disputed rows. The published rungs are not stale.
* Under `ladder_of()`, **0 of the 73** rows change rung. Their published labels
  sit where they sit because a named gate holds them there (DSR 31 of the 73,
  out-of-sample split 7, PBO 6, staleness 3, withdrawal 2, falsifier 1, sample
  floor 1) — see
  `docs/strategy_hub/ladder_drift_reconciliation.md`.
* **#1565 is not implicated.** `9d26a99154dc` changed the E0.3 gate ordering and a
  *test's* expected published-DSR count (224 -> 220, four BD rows whose declared
  feed is not in the panel). It changed no ladder threshold, no `TRIAL_COUNT` and
  no `DSR_THRESHOLD`; none of those four rows is among the 73.
* **PROVEN dispositions: 0 promoted, 11 held.** 8 of the 11 clear the PROVEN
  statistics (n>=300, mean>0, t>=3.30, PF>=1.3) but are backtest evidence, which
  the generator caps at CANDIDATE; the other 3 do not clear the hurdle at all
  (t = 3.28, 3.28, 3.11).
* What the cluster fix DOES move (separate from the 73): 2 of the 13 cluster rows
  change rung (`OPTIONS_VXX_CONTANGO_TREND`, `CR_BTC_DOMINANCE_ROTATION`, both
  ACCUMULATING -> CANDIDATE) and 4 change status once their `t` is recovered.

## What changed

1. **`bind_board_trial_count()`** — the tool binds the board's multiplicity count
   (rows with a ledger, plus the `dsr_trials` the generator stamped) before any
   ladder read, so the ladder and the DSR gate are scored against the same number
   of trials.
2. **`ladder_rung()`** — the rung now comes from `strategy_hub.ladder_of()` on a
   falsifier-neutralised probe, so the tier cap, the family-proxy cap, the
   forward-ledger precedence and the hurdle cannot drift between the generator
   and the tool again. The kill switch is still re-evaluated separately.
3. **Rung movement is its own signal.** `ladder_rung_published -> ladder_rung_t_only`
   plus `rung_moves_t_only` say whether the rung moved; `status_held_by` names the
   gate that keeps the published label below it. The summary keeps the old
   status-level list under a name that cannot be mistaken for drift
   (`status_below_rung_t_only`), and the schema is bumped to
   `cluster-count-remint/2`.
4. **`tools/hub_ladder_drift_audit.py`** — reproduces the board from the current
   code and writes `docs/strategy_hub/ladder_drift_reconciliation.{md,json}`
   (the 73-row table, the PROVEN dispositions, the cluster fix's real blast
   radius).
5. **`tests/test_remint_ladder_parity.py`** — the gate: the tool's rung must equal
   an independently re-derived generator rung on every published row, a backtest
   row must never reach FORWARD/PROVEN, a family-proxy row is OBSERVE, and a rung
   move requires `t` to actually move.

## Verification

    python -m pytest tests/test_remint_ladder_parity.py -q          # 10 passed
    python -m pytest tests/test_cluster_count_invariant.py \
        tests/test_hub_dsr_remint.py -q                             # 77 passed, 2 skipped
    python tools/hub_ladder_drift_audit.py                          # 292/296 reproduce
                                                                    # 0 of 73 rung moves
                                                                    # 0 PROVEN

The new tests fail **8 of 10** against the previous tool (PROVEN where the
generator publishes OBSERVE/CANDIDATE; no `rung_moves_t_only` at all) and pass
10/10 after.

> Note: running the audit invokes the generator's own PBO CSCV producer, as
> `main()` does. The artifact committed at this revision predates #1565 and still
> counts 219 configurations; a fresh one counts 215 (BD-02/04/08/10 are
> BLOCKED_ON_DATA and excluded). Judging with the stale artifact demotes 29
> CANDIDATE rows -- drift the generator does not have -- so run
> `git checkout -- docs/strategy_hub/pbo_cscv*` afterwards unless you are
> regenerating the hub too.
