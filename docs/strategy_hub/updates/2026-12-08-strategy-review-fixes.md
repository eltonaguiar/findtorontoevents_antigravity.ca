# Strategy review fixes — 2026-12-08

> **Superseded:** Anchor values recorded before 2026-12-08 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority.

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

## Cycle 70 (2026-12-08 01:32-01:50 EST) — one DSR basis for the gate AND its consumer; two false PROVEN withdrawn

**Finding 1 (high).** `docs/status_derivation.json` judged the 18 advertised CANDIDATE rows on
`docs/dsr_sensitivity.json:rows` (the cross-sectional sensitivity table) while `tools/pbo_dsr_policy.py`
— the policy of record — judges the table that artifact DECLARES (`gate_basis.field = rows_row_basis`,
row-variance, mirroring the hub's own `evidence.dsr`). On the same tree and the same inputs the two
official artifacts therefore contradicted each other: `status_gate_report.json` **PASS 18/18** beside
`status_derivation.json` "1 survives, 17 demoted, 13 ELIMINATED (best DSR < 0.5)" — with published
`dsr_best` values of 0.000-0.596 for rows the gate passed. The artifact recorded no basis at all, so a
reader could not tell which table produced the number.

**Finding 2 (high, same file).** `PROVEN` was granted from the registry-wide `summary.runnable` count.
On 2026-12-08 that was 8 runnable forward tests, **every one with `strategy_id: null`**, and the row it
published as PROVEN (`HERMES-N02`) is not in the registry at all. Two rows were published PROVEN this
way (`HERMES-N02`, `HERMES-CRYPTO-VOLTREND20`). Fixing finding 1 alone would have flipped 13 more rows
to PROVEN on the same global count — a re-rank bought by a bug, not by evidence.

**Finding 3 (medium).** `tools/build_status_html.py` typed its own claims: the live page shipped a
literal `{CANON}` banner placeholder (no generator substituted it) and the sentence "None survives the
derivation" above a KPI reading 1.

**Fix (review `aae02a3`).**
- `tools/derive_status.py`: reads `policy.gate_rows(dsr_doc)` (fails closed on an ambiguous artifact),
  publishes `inputs.dsr_basis` and the basis on every row, derives ELIMINATED from that same table, and
  adds an explicit branch: a gate-passing row below the 200-trade non-overlap floor is ACCUMULATING with
  the floor named — a thin sample is not a refuted edge. `PROVEN` now requires a registry test that NAMES
  the row (or the row's own `evidence.forward`) with closed trades, and stamps
  `forward_linked` / `forward_tests` / `forward_n_closed`. `--check` fails a committed artifact that
  disagrees with the current inputs.
- `tools/build_status_html.py`: banner and demotion-cause sentence are derived from the JSON.
- `tests/test_derive_status_basis.py`: 6 cases.
- `.github/workflows/gates.yml`: step 13 "Status derivation is judged on the gate's DSR basis and
  reproduces" runs `--check` plus the suite.

**Measured (same tree, same inputs).** Before: 18 advertised / 1 survives / 17 demoted; 13 of the 17
demoted rows derived ELIMINATED on cross-sectional DSR; 2 PROVEN; no basis recorded.
After: 18 / 1 / 17 — **0 new promotions** — 0 PROVEN, and every demotion cause is now the sample floor
(10 thin non-overlap samples, 7 rows with no non-overlap measurement). `inputs.dsr_basis =
"rows_row_basis (row-variance)"`. 79 of 296 derived labels moved, all toward the gate's own basis:
57 ELIMINATED->ACCUMULATING, 11 ACCUMULATING->ELIMINATED, 5 BLOCKED_ON_DATA->ACCUMULATING,
4 BLOCKED_ON_DATA->ELIMINATED, 2 PROVEN->CANDIDATE. Basis coverage: `rows[]` 195 ids are a strict
subset of `rows_row_basis` 224, so 29 ids that had no published DSR now have one.

**Proof both ways.** `tests/test_derive_status_basis.py` against the pre-fix tool (`git show
<sha>:tools/derive_status.py`): 5 of 6 cases FAIL — including a row with `dsr_best` 0.01 derived
PROVEN. Against the fixed tool: 6/6 PASS. `derive_status.py --check` returns 1 on the shipped artifact
before the fix (79 rows drifted, basis `''`) and 0 after.

**Gates.** Local on the deploy tree: derive_status --check, the new suite, test_dsr_basis 11/11,
test_gate_pbo_dsr, test_snapshot_banner 5/5, test_gate_phrases 7/7, test_reconcile_strategies_status
7/7, gate_pbo_dsr PASS 18/18, render_status_gate RENDER CLEAN, snapshot_banner --check (11/13 pages,
the 2 skips unchanged), check_gate_phrases, check_dsr_disclosure --strict (38 counts / 61 pages),
publish_gate PASSED, PLAN code-links OK (69 staged / 0 declared missing), PLAN ledger integrity
CRITICAL 0.

**Deploy + live proof.** review `aae02a3`; hardening gates run 48004219492 SUCCESS (31 steps, step 13
included) and Pages run 48004219594 SUCCESS. Live `status_derived.html`: `{CANON}` 0 occurrences,
"None survives" 0, banner "Advertised 18, 1 survives, 17 demoted", warn sentence "1 of them survives the
derivation (HERMES-N02)"; live `status_derivation.json` carries `inputs.dsr_basis` and
`forward_tests_naming_a_row: 0`.

**Now resolved from the cycle-69 open list: (b) the two DSR bases.** They agreed on the promotion gate;
what disagreed was a consumer reading a table the gate never used. Both artifacts now read the declared
basis, and the remaining 17-of-18 gap has one stated cause (the 200-trade non-overlap floor), which is a
different question from the DSR gate and is named as such.

**Still open.** (a) forward-gate MTM / max-age clause before promoting a high-win-rate mean-reversion
rule on closed trades (design decision); (c) FU_MULTI_TREND ledger regen; (d) 5,747 n/a-symbol fills;
(e) engines stamping `legs[]` for the three unverifiable pair cells; (f) rounds snapshot refresh at cycle
start; (g) T5 live-ledger drift note (110,809 trials over 293 pairs vs committed 106,385/287).
