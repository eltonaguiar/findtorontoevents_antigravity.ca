# Strategy review fixes — 2026-12-08

Cycle 68 (00:07–00:30 EST). Review repo commit `49804ef` (antigravity_review_Nov192026, main).
Evidence artifact: `docs/review_2026-12-08/t1_forward_books.json`.

## T1 reported only what had CLOSED, never what was RUNNING

`tools/verify_action_plan.py::check_T1` returned `fresh=True closed_tests=0`. That is true and
reads as "nothing is happening". Measured from `docs/strategy_hub/forward_progress.json`
(generated 2026-12-07T20:29:32Z, fte commit `b6491820fab7`):

| leg | before | after |
|---|---|---|
| closed forward trades | 0 | 0 |
| **open legs (marked, not returns)** | **not reported** | **13** (PR-2026-12-03-01: 6, PR-2026-12-03-02: 7) |
| **never-served registered id** | **not reported** | **KYT-05, 171 days, 6/6 symbols "0 bars for a 200-bar lookback"** |

The PASS condition did not move: T1 still requires a CLOSED forward trade, so T1 remains FAIL.
What changed is disclosure — the verdict string now reads
`fresh=True closed_tests=0 open_legs=13 unserved=KYT-05(171d); registry runnable=8/9 blocked=1`,
with `open_legs=`/`unserved=` appended AFTER the `closed_tests=`/`runnable=` fields that
`tools/gen_readiness.py` and `tools/verify_readiness.py` parse (their strict regexes would have
died on a reshaped string; a test feeds the real string back through `parse_t1()`).

## Stale stamps that contradicted the board

* `docs/gate_stamp.json` was 11/3 blocking **[T1, T4, T5]** — T5 on
  "trials_reported=81911 but results.jsonl sums to 97851", a failure that no longer exists
  (T5 PASS, 790 rows, 106,385 trials). Re-stamped: **12/2, blocking [T1, T4]**.
* `docs/status_derivation.json` was `advertised_live 0 / surviving 0`, generated 00:05:24Z —
  before the 18-row DSR basis restoration re-labelled the board. T12 had been reporting
  "advertised=0" for a hub carrying 18 CANDIDATEs. Regenerated: **advertised 18 / surviving 1
  (HERMES-N02) / demoted 17**.
* `docs/forward_progress.json` (the review mirror) was generated 14:55:54Z, 5.6 h behind the
  hourly source of record. Refreshed from fte `b6491820fab7` (sha256 `f61a7274…`), byte-identical
  to the source after copy.

## Typed prose replaced by a derived clause

`tools/build_state.py` typed "T1 (outcome: fresh=True, closed_tests=0; registry 8 of 9 runnable)"
plus a timestamp and a CI run id. The research-gate sentence is now read from
`docs/action_status.json` at build time (pass/fail, generated_at, failing ids and their evidence),
so the page cannot disagree with the gate it quotes.

## Tests and gates

`tests/test_t1_forward_books.py` (7 cases, both directions): the 4 disclosure cases fail on the
pre-fix `check_T1`; the 3 semantics cases pass on both implementations; the real
`gen_readiness.parse_t1` consumes the new string; a pre-2026-12-08 artifact still parses
(absent legs are `None`, never a hard fail).

verify_action_plan rc0 (12/2) · gate_pbo_dsr PASS (18/18, pbo_valid) · render_status_gate RENDER
CLEAN · publish_gate PASSED · gen_readiness --check byte-identical · verify_readiness RD-1..RD-4
PASS · code-links OK (69 staged, 0 declared missing) · ledger integrity CRITICAL: 0 ·
test_gate_render 14/14 · tools/test_verify_readiness 9/9 · test_stamp_stale_copies 3/3 ·
test_snapshot_banner 5/5.

## Unresolved (published, not papered over)

Two DSR bases still disagree on the same 18 CANDIDATEs: `tools/gate_pbo_dsr.py` reads 18/18
passing while `tools/derive_status.py` demotes 17 of 18 (survivor: HERMES-N02). Both are printed
side by side on their own artifacts; this cycle does not pick a winner. T1 also remains FAIL by
its own acceptance: no registered forward test has closed a trade — 13 legs are open, and
KYT-05R / KYT-06 started 2026-12-08.
