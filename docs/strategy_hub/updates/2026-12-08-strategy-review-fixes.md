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

## Cycle 69 - the retired filing is in the bar, and the prose now says so

The cycle-68 blocker (FTE `d04ad904bf` replaced filed `KYT-05R` with an in-place
`tests.KYT-05.universe_correction`, moving z_fade 5 -> 4 filed trials and the bar 2.58 -> 2.50)
was answered correctly by FTE `e4bc598`: `multiple_testing.retired_trials_counted` declares
`KYT-05R: z_fade`, `family_trials.z_fade` is 5, and `tools/hub_prereg_forward.py` adds the retired
entry back before `bonferroni_t`. The enforced bar is 2.58. **Decision: keep it** - a filed
hypothesis keeps its slot in the multiplicity count.

What was still wrong was the document answering its own question twice:

| field | said | enforced |
|---|---|---|
| `tests.KYT-05.universe_correction.why_in_place` | "superseded ... and is **not counted as a separate trial**" | counted: z_fade 5, bar 2.58 |
| `superseded_entries[KYT-05R].superseded_reason` | "would double-count ... in the trial denominator. Preserved here for the record; **not a trial**" | counted once, via `retired_trials_counted` |

No verdict moves today (every z_fade test is `INSUFFICIENT_N`), but a reader or a tool keyed on
the sentence quotes 2.50 while the runner judges at 2.58.

**Fix (this repo, `b9a7957f60bc`):** both sentences now say the filing is no longer *measured*
but stays in the z_fade denominator (2.58, not 2.50), and the superseded entry carries the
machine-checkable `counts_in_bonferroni_denominator: true`. **Guard (review repo):**
`tools/registry_sync.reregistration_invariants()` now requires that flag on every retired entry
and scans every string field of the retired entry and of the correcting row for exclusion
phrasing (`not counted`, `does not count`, `excluded from the denominator`, `not a separate
trial`, `not in the denominator`), naming the field that disagrees; `tests/test_registry_sync.py`
adds five cases and the shipped mirror must pass its own invariant. Guard proved both ways:
pre-fix document -> `ok=False` naming both fields; fixed -> `ok=True`, 27 tests pass.

Mirror re-synced from FTE `b9a7957f60bc` (sha256 `95700bf6...`, 22,225 B, 8 tests) and the audit
re-measured (`registry_in_sync` true, registry sha == source sha). Deployed: review `83f3d92`;
hardening gates step 4 green where the peer's run at 05:57:05 had correctly failed on the drift my
FTE push created mid-run.

### Measured while closing it: KYT-05 now has a forward record, and it is not what it looks like

`docs/forward_progress.json` (05:18Z) shows KYT-05 runnable with **9 closed forward trades,
mean +1.93%, 100% wins, t 14.18**, first 2026-07-07 last 2026-11-04, and **5 open legs all
underwater** (-1.67% to -6.06%, marked 2026-12-08). Independent parent recompute (yfinance daily
closes, z=(close-SMA200)/std200, entry at |z|>=1.0, exit when z crosses 0, entries strictly after
2026-06-19) reproduces the direction and magnitude: **6 closed trades, mean +1.88%, 6/6 winners**
(the count differs by bar/std convention, not by verdict).

The 100% win rate is not a data defect - it is what the exit rule guarantees: a position closes
only when z returns to 0, which from an extreme entry *is* the profit. Losers do not close, they
stay open, and the open book is where the drawdown is. Consequence for the forward gate: a
closed-trade sample of this rule is endogenous, so `n>=100 closed, net>0, PF>=1.2` can be met by a
rule that never closes a loser. T1's new `closed_tests=1` means one registered test has at least
one closed trade - not that any gate passed. Open item (not fixed here): the forward gate needs a
mark-to-market or maximum-age clause before a high-win-rate mean-reversion rule can be promoted on
closed trades alone.
