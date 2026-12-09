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

## Cycle 71 (2026-12-08 07:01-08:05 EST) — the trial registry now reconciles with the live ledger, and a red gate that could never run is fixed

**Finding 1 (high, published numbers): the trial-registry snapshot had drifted from the rounds ledger it
is supposed to summarise.** `docs/trial_registry_summary.json` published 790 rows / 287 (round_id, family)
pairs / 106,385 `trials_reported` while the live rounds ledger on this host already summed to **119,879
trials over 305 pairs**. T5 was PASS but its published evidence line carried the drift as a sentence
("live ledger has advanced to 110809 trials over 293 pairs ... refresh with tools/build_trial_registry.py
--from-live"), i.e. the state page advertised a registry the runner contradicts.
Fix (review **e6f8bf3**): `python tools/build_trial_registry.py --from-live` appended **45 rows** (18 new
round/family pairs, 790 -> 835, chain rebuilt and verified) and refreshed the committed snapshot
`data/edge_rounds/` from the live ledger (results.jsonl + 63 queue files; results sha
`f934f2c700c7...`). Then `tools/evidence_dedupe__e7b2.py` re-derived the dedupe view.
**The DSR denominator did not move: `n_distinct_family_params` stays 110** because every appended row
repeats an already-seen (family, params_hash) payload — verified before writing by enumerating the live
grid and diffing the payload set (0 new payloads). Therefore `gate_pbo_dsr` stays **PASS 18/18**,
`derive_status --check` reports **0 row(s) drifted**, and `verify_action_plan` stays at its previous
14 PASS / 1 FAIL (T4T, pre-existing P1). T5's drift sentence is gone: `rows=835 chain=recomputed
n_enumerated=835 trials_reported=119879 snapshot=f934f2c700c7`.

**Finding 2 (high, gate integrity): the hardening gate has been red on EVERY push because one test
imports pytest and nothing installs it.** `tests/test_class_benchmark_regeneration.py` is the only
pytest-native test run by `gates.yml`; the workflow installs no packages. Measured on run 48055981956
(commit 3ba8d5f): step 22 ends `Traceback ... ModuleNotFoundError: No module named 'pytest'` and
**steps 23-27 were SKIPPED**, including *Gate acceptance tests* and the *fail-closed render-time gate*
(`tools/gate_render.py --stamp`). The "Deploy GitHub Pages" workflow stayed green throughout, so the site
shipped for days with its render gate never executed. A gate that cannot run is not a gate.
Fix (review **210ccc5**): an *Install test dependencies* step (`python -m pip install --quiet pytest`)
right after `setup-python`. Verified locally against this tree: the test passes **10/10** with pytest
installed, and every previously-skipped step passes too — `gate_render.py --stamp` -> **CLEAN**,
`eq05_sector_proxy_audit.py --check` -> CLAIMS OK, `tests/test_live_picks_book.py` -> PASS (82 checks).

**Proof per asset class** (loop step 5; recomputed in the parent from the hub's own embedded ledgers,
296 rows / 106,781 closed trades = the published `closed_trade_count`; saved as
`diag/proof_per_class_cycle71.json`):

| class | rows | n | mean % | median % | t | PF | win % | compounded maxDD |
|---|---|---|---|---|---|---|---|---|
| BOND | 36 | 6,025 | +0.061 | -0.026 | 1.57 | 1.07 | 48.7 | 90.3% |
| COMMODITY | 20 | 4,241 | +0.590 | -0.043 | 3.42 | 1.23 | 47.7 | NAV<=0 |
| CRYPTO | 38 | 17,511 | +3.889 | +0.006 | 22.52 | 2.05 | 50.1 | NAV<=0 |
| EQUITY | 41 | 13,202 | +1.376 | +0.456 | 18.10 | 1.69 | 55.5 | 99.3% |
| ETF | 35 | 16,070 | +0.692 | +0.204 | 17.64 | 1.57 | 56.1 | 86.1% |
| FOREX | 25 | 19,483 | -0.016 | +0.002 | -0.89 | 0.97 | 50.7 | 100.0% |
| FUTURES | 18 | 24,232 | +0.095 | -0.060 | 3.35 | 1.10 | 46.7 | NAV<=0 |
| MEMECOIN | 8 | 618 | +3.993 | +0.041 | 3.46 | 1.96 | 50.8 | 87.3% |
| OPTIONS | 8 | 1,234 | +0.219 | +0.094 | 0.80 | 1.08 | 50.9 | NAV<=0 |
| PENNY | 8 | 4,165 | +0.563 | -0.300 | 2.10 | 1.15 | 47.1 | 100.0% |

Reading: every class mean except FOREX is positive, but the medians say what the means hide — BOND,
COMMODITY, FUTURES and PENNY are negative at the median, so those class "edges" live in a few large
trades (means are outlier-carried, matching earlier cycles). Compounding the per-trade series in entry
order drives NAV through zero in four classes and to 100% drawdown in two more, which means the
compounded drawdown column is NOT a portfolio statement — treat the median as the honest centre and the
class means as <uncertain> until the position-sizing/concurrency method is applied (the capital-scaled
method in the maintenance skill). `<uncertain>`: these are in-sample backtest ledgers, not forward marks.

**Still open (unchanged):** (a) forward-gate MTM / max-age clause; (c) FU_MULTI_TREND ledger regen;
(d) 5,747 n/a-symbol fills; (e) engines stamping `legs[]`; (h) DSR basis contract decision. Item (f)
rounds-snapshot refresh is now done once (this cycle) and must be re-run each cycle. Item (g) is closed
by finding 1 above.

**Finding 3 (high, published surface) — found by finding 2, because the gate finally ran: EQ-05's visible
rule cell was truncated mid-word.** `docs/strategies.html` published EQ-05's rule as **170 of its 309
characters**, ending `... This row does not t`. The row's `data-detail` payload already carried the full
text and its `data-q` search index was correct, which proves the visible cell was a TRUNCATION of the
hub's text rather than a competing claim. `tools/sync_render_rescope_rule.py` refuses to overwrite a third
text by design, so the gate could not self-repair and 2 of its own 11 acceptance tests failed. Fix
(review **9ceb8dd**): restored the `<span class='rule'>` cell to the hub's rule text verbatim (escaped),
no other byte touched. Verified: `sync_render_rescope_rule.py --check` -> **RENDER: OK**, its suite
**11/11**, `eq05_sector_proxy_audit.py --check` -> CLAIMS OK, `publish_gate.py` PASSED,
`gate_render.py --stamp` CLEAN, live page shows the complete sentence.

**Hardening gates are GREEN for the first time in days: run 48057641369 SUCCESS, 33 steps, 0 failures**
(first full chain — everything after the old step 22 now executes); Pages run 48057641363 SUCCESS.
Live probes: `trial_registry_summary.json` rows 835 / pairs 305 / trials 119,879 / chain true / sha
`f934f2c700c7`; `evidence_dedupe__e7b2.json` n_rows 835, n_fp 110; `action_status.json` T5 without the
drift sentence, summary 14 pass / 1 fail (T4T, pre-existing); `strategies.html` EQ-05 complete.


---

## Cycle 72 (2026-12-08 07:49-08:45 EST) — 2,714 fills named their instrument under another key; the flat CSV carried a pre-restatement cost

**Finding 1 (high, published data) — the n/a-symbol population was four different things, and two of
them were fixable without inventing anything.** 6,934 of 106,981 hub fills published `symbol: n/a`, so
no price test could ever apply to them (this is the open item (d) "5,747 n/a fills"). Reading the fill
dicts themselves: 2,345 name their instrument under `proxy` (the series the engine actually traded —
SPY, NG=F, GC=F, SI=F, HG=F, CL=F, USDJPY=X, GBPUSD=X, EURUSD=X, AUDUSD=X), 187 under `instrument`
(TLT, IEF, GC=F, NQ=F, ES=F), 43 under `ticker` (GORO, CAPR, APPS, ...) and 139 under a single-token
`position` (`FXA`, `LONG ES=F`) — 2,714 fills whose instrument was in the row all along. A further
1,186 recover from `_split_side_symbol()` (a `LONG_ETH`-style side). The exporter read only `symbol`.
Fix (fte `tools/strategy_hub.py::promote_symbol_aliases`, called from `_normalize_trade` so it travels
through every regen): symbol -> ticker -> instrument -> proxy -> single-token position, with
`symbol_source` (and `symbol_role: traded_proxy | position_label`) recording where the name came from.
Nothing is invented: a pair/direction label (`long_tlt_short_tip`, `short`) keeps `symbol` unset and is
counted under its own reason.

**Finding 2 (high, published data) — `docs/all_trades.csv` and `docs/all_trades.json` were not the same
ledger.** The CSV carried the PRE-restatement cost (5 bps flat) while the JSON carried each row's
declared round-trip cost, so 4,374 fills published a better return in the CSV than in the ledger of
record (HERMES-N01 44.5455 vs 44.4955 at a declared 10 bps; OP-10 0.826 vs 0.656 at 25 bps; HRV-EQU-1,
EQ-06, S1-MIMO, HERMES-N03/N07 alike). Against the hub, the JSON agrees on 105,014 of 105,029 keyed
fills and the CSV on 102,407 — the JSON is the restated ledger, the CSV was stale. Fix (review
**4a977b4**): `tools/flat_ledger_parity.py --check` is the gate (exits 1 on any net_pct/symbol
disagreement, resolving identity across `entry_ts`/`entry_date`/`entry_utc` so a key-family difference
is never reported as a missing row) and `--write` re-mints the CSV from the JSON. Measured: 4,374
disagreements -> **0**; of 4,139 re-keyed fills the stale CSV overstated the result by a **mean 0.128 pp
per trade** (4,126 up, 13 down, worst +27.995 pp).

**Applied in the review mirror (review 4a977b4):** hub trades 2,714 promoted, export rows 2,671, CSV
cells 2,153; n/a fills 6,934 -> 4,220 (3,197 `no_instrument_field` + 1,023 `pair_or_direction_label`,
399 of which name both legs and are the `legs[]` worklist) — `docs/symbol_attribution.json` carries the
per-row accounting and the rule. Reconciliation re-measured on the new symbols: fill containment
86,325 -> 86,502 fills (98.40% inside), `no_symbol_stamped` 1,898 -> 1,711,
`no_price_file_on_assigned_panel` 105 -> 68, convention fit 89.5% -> 87.4% on the wider population; all
five gate verdicts unchanged.

**Finding 3 (gate integrity, surfaced by the change) — `PLAN/tools/check_ledger_integrity.py` crashed on
a list-valued trade field** (`by_sig.setdefault(s, ...)` -> `TypeError: cannot use 'tuple' as a dict
key (unhashable type: 'list')` at line 90), which skipped EVERY check the gate performs, including the
cross-symbol fabrication test. `sig()` now hashes list/dict values. After the fix the gate runs and
reports 0 CRITICAL. The hub trade dicts were kept scalar-only for this reason: the pair instruments a
label names are recorded in `symbol_attribution.json`, not as a list inside a fill.

**Verification (local + CI):** review Pages run for 4a977b4; publish_gate PASSED, gate_pbo_dsr 18/18
PASS, render_status_gate --check CLEAN, check_code_links OK, ci_anchor_gate 4/4 anchors OK,
check_merged_page OK (45 tabs / 45 panes), tests/test_symbol_attribution.py 8/8; fte
tests/test_symbol_alias_promotion.py 6/6. fte regen NOT run on this host (a workstation render
rewrites price_reproduction/benchmarks and empties class_baseline_leaderboard) — the promotion takes
effect at the next full regen from the host checkout.

**Still open:** (a) forward-gate MTM/max-age clause; (c) FU_MULTI_TREND ledger regen — note its trades DO
carry `instrument` (ES=F), and its `code_path` (`alpha_engine/backtest_batch9_bond_futures.py`) does NOT
implement it, so "regen" needs a real engine, not a re-run; (e) engines stamping `legs[]` — 1,023 fills
now have their two legs NAMED in `symbol_pair_hint`; (h) DSR basis contract decision; (i) NEW: the 3,197
`no_instrument_field` fills split into single-instrument engines whose instrument the code names
(BOND_IEF_MR -> IEF 394, FU_ES_DONCHIAN -> ES=F 376, BOND_TLT_RSI -> TLT 160, ...) and genuine
multi-instrument rows — those can be attributed by engine + price containment, next cycle.

### Cycle 73 (2026-12-08 08:37-10:20 EST) - 1,196 instrument-less fills price-proved; the two flat ledgers were not the same ledger

**Finding 1 (published data).** 2,714 fills were attributed last cycle from a symbol alias field. The
rows left over carry NO instrument field at all (29 rows / 4,220 fills), so the fills' own prices are the
only evidence that remained. `tools/symbol_engine_attribution.py` (review repo) tests every local daily
panel with two predicates and stamps a row only when exactly ONE symbol clears 95%:

- **level containment** - entry_px inside the ENTRY bar's [low, high] and exit_px inside the EXIT bar's.
  The prototype required BOTH prices inside the entry bar, which made rows that match perfectly read as
  8% matches (an exit is priced on its own day); that bug is why the first pass found 0 attributable rows.
- **return identity** - the trade's own (exit_px/entry_px-1) equals the panel's close-to-close return over
  the same dates, so a total-return index or a rescaled proxy series is identified as the same underlying.

Result, all at 100% level containment: **BOND_IEF_MR 394 -> IEF, FU_CRUDE_MR 390 -> CL=F,
FU_ES_DONCHIAN 376 -> ES=F, HERMES-N08 36 -> SPY = 1,196 fills**. Three rows are only *probable*
(BOND_TLT_RSI 87% TLT, BOND_YIELD_TREND 87% TLT, BOND_FOMC_POSTMEETING_DRIFT 80% TLT) and 18 rows
carry no prices at all (2,551 fills): both are reported in `docs/engine_symbol_attribution.json` and
never stamped - a symbol is not invented from a guess.

**Held, not stamped.** FU_ES_TREND's 11 fills are also proven ES=F, but its ledger is *contained* in
FU_MULTI_TREND (11 shared fills). Stamping it turns the pair into a measured ledger twin, which
`tools/publish_gate.py` requires to be disclosed with a `ledger_twin` block on the row AND a chip on the
rendered page - and the page is an upstream-generator render. So the proof and the reason live in the
artifact's `held` block until the disclosure can travel upstream, rather than being silently stamped (or
silently dropped).

**Guard.** The artifact records each row's ledger fingerprint (economic identity of every fill, `symbol`
excluded so stamping cannot invalidate it). `tools/symbol_attribution.py` stamps only while the
fingerprint still matches, so a stale artifact can never stamp a ledger it did not measure. Tests: 6/6,
plus a negative control - remove the comparison and `test_stale_artifact_is_skipped` fails.

**Finding 2 (gate integrity).** `docs/all_trades.csv` and `docs/all_trades.json` were not the same
ledger: 106,781 vs 106,785 rows, 53 fills carrying the pre-restatement net_pct (FX-10 20, EQ-04 14,
ET-11 13). Cause: the mirror rewrites the JSON from upstream and never re-mints the CSV, and nothing
compared them - `tools/flat_ledger_parity.py` existed but no workflow ran it. Fix: re-minted the CSV from
the JSON (0 disagreements), made `tools/mirror_upstream_ledger.py` re-mint it after every merge, and added
a **Flat ledger parity** step to `.github/workflows/pages.yml` so the drift cannot ship again.

**Diff stayed reviewable.** Serialisation now mirrors each file's existing unicode convention (the hub and
export are ASCII-escaped on main; dumping them with ensure_ascii=False rewrote ~2,400 prose lines for a
1,196-fill edit). Verified semantically: 1,196 hub fills and 1,196 export rows changed and every change
is a symbol field; row metadata byte-identical.

**Proof per class** (hub embedded ledgers, 296 rows / 106,785 closed = closed_trade_count; recomputed this
cycle, `diag/proof_per_class_cycle73.json`): FUTURES 24,236 +0.095 med -0.060 t3.35 PF1.10; FOREX 19,483
-0.016 med +0.002 t-0.90 PF0.97; CRYPTO 17,511 +3.889 med +0.006 t22.52 PF2.05; ETF 16,070 +0.691 med
+0.204 t17.63 PF1.57; EQUITY 13,202 +1.375 med +0.456 t18.08 PF1.69; BOND 6,025 +0.061 med -0.026 t1.57
PF1.07; COMMODITY 4,241 +0.591 med -0.041 t3.42 PF1.23; PENNY 4,165 +0.563 med -0.300 t2.10 PF1.15;
OPTIONS 1,234 +0.219 med +0.094 t0.80 PF1.08; MEMECOIN 618 +3.993 med +0.041 t3.46 PF1.96. Medians are
negative in BOND/COMMODITY/FUTURES/PENNY, so those class means are outlier-carried (<uncertain>) and
compounded drawdown is not a portfolio statement.

**Gates (all run locally on the exact commit, review `5a745a7`):** publish_gate PASSED; ledger integrity
CRITICAL 0; code-links OK; render_status CLEAN; reconcile_status OK; merged-page OK; js-lint PASSED;
gate_pbo_dsr 18/18; remint_hub_clusters 0 violations; remint_hub_dsr 224/224; drilldown 296 cards 0
problems; flat-ledger parity OK; symbol tests 6/6.

**Still open.** (a) forward-gate MTM/max-age clause; (c) FU_MULTI_TREND needs a real engine, not a re-run;
(d) 2,001 fills still carry no instrument field and 1,023 are pair/direction labels; (e) engines stamping
`legs[]`; (h) DSR basis contract decision; (j) NEW: disclose FU_ES_TREND/FU_MULTI_TREND as a ledger twin
upstream so its ES=F stamp can land.

**Next candidates.** Re-run `tools/symbol_engine_attribution.py` each cycle (a regen changes fingerprints
and the stamps then stop applying); price-prove the 3 probable TLT rows once a total-return panel exists;
wire the same price test into the fte generator so the aliases never need a review-side pass.

### Cycle 74 (2026-12-08 09:24-10:30 EST) - 370 fills named their instrument in the label; 181 more price-proved TLT; the flat-ledger key was date-family blind
- FINDING 1 (published data): rule 5 of the symbol resolver refused every position label containing
  an underscore, so `long_tlt` (209 fills), `short_vxx` (136) and `short_tlt` (25) shipped as
  `symbol: n/a` although the engine named ONE instrument and a side. "pair_or_direction_label" was
  the wrong bucket: an underscore after LONG/SHORT separates a side from one ticker exactly like the
  space in `LONG ES=F`, while two tokens after the prefix (`long_tlt_short_tip`) still name two legs.
  FIX: review tools/symbol_attribution.py `_single_token_from_position` + fte tools/strategy_hub.py
  `_symbol_from_position` (mirror, so a regen stamps the same fills upstream; fte 192a0037d9dd).
  370 fills promoted from `position` (TLT 234, VXX 136); residual pair_or_direction_label 1,023 -> 653.
- FINDING 2 (published data, gate integrity): `hub_index()` keyed the hub side of the export bridge
  on `entry_ts`/`signal_ts` only, while the generator's `_trade_row()` promotes `entry_date` into
  `entry_ts`. Measured: 0 of the 1,881 export `n/a` rows matched on the old key; the date-family key
  (`_ts -> _date -> _utc`) matched 413. Every date-stamped promotion had stayed `n/a` in
  docs/all_trades.json and docs/all_trades.csv. FIX: `_fill_stamp()` + date-family key in
  `hub_index()`; export n/a 1,881 -> 1,287 and the CSV re-minted in the same pass.
- FINDING 3 (measurement scope): rule 6 (price proof) was unscoped, so the artifact counted fills a
  FIELD already resolves. 195 of the 376 fills in four TLT rows carried `long_tlt`, so
  docs/engine_symbol_attribution.json claimed 376 price-proven fills while rule 6 could only stamp
  181. FIX: the engine tool now scopes with `symbol_attribution.resolve` itself (one resolver, no
  drift) and reports `resolved_by_field_rows` (4) separately.
- PRICE PROOF left standing: BOND_TLT_RSI 160 + BOND_TLT_TREND 21 = 181 fills, 100% level AND return
  contained in the ADJUSTED TLT bars (raw basis 3.8% / 0.0% level) - the engines traded total-return
  TLT. Re-derived independently in the parent, not taken from the tool's own verdict; no ledger twins
  created (BOND_TLT_RSI/TREND share 0 fills with any other row; 1 of 139/56 coincidental between
  BOND_YIELD_TREND and BOND_FOMC_POSTMEETING_DRIFT).
- TOTALS (live): hub no-symbol 3,024 -> 2,473 (-551); symbol_source position 139 -> 509,
  price_containment 1,196 -> 1,377; export n/a 1,881 -> 1,287 (-594), CSV re-minted with it.
- REGRESSION SWEEP: hub and export semantically identical outside the symbol fields (asserted
  parsed-equal with symbol/symbol_source/symbol_role stripped); flat parity 106,785 = 106,785,
  0 net_pct/symbol disagreements.
- GATES: publish_gate PASSED (21 disclosed ledger twins unchanged, 0 new); ledger integrity 0
  CRITICAL; code links OK (69 with code_path, 0 missing); render_status_gate --check CLEAN;
  reconcile_strategies_status --check OK; check_merged_page OK (45/45); ci_anchor_gate 4/4
  (N07 8.6 LAGS, PC-09 10.7 BEATS, BOND_TLT_TREND -0.1 BEATS, ETF-SWEEP-1 9.0 BEATS);
  snapshot_banner 11/13 pages ok. Tests: review 17/17 (2 new, each proven to FAIL on the old code),
  fte 7/7 (1 new, same negative control).
- DEPLOY: review 89f128e -> Deploy GitHub Pages run 48083947631 SUCCESS; fte 192a0037d9dd.
- LIVE VERIFIED: symbol_attribution.json applied {hub 551, export 594, csv 594}; engine artifact
  {attributable_rows 2, fills 181, resolved_by_field_rows 4, ambiguous 0}; live hub 296 rows,
  gen_at 13:21:17Z, closed 106,785, no-symbol 2,473, and the four TLT rows +
  OPTIONS_VXX_CONTANGO_TREND + BOND_FOMC_RATE_DIRECTION_DRIFT carry their instrument.
- PROOF PER CLASS (diag/proof_per_class_cycle74.json, 106,785 fills): FUTURES 24,236 +0.095 med
  -0.060 t3.35 PF1.10; FOREX 19,483 -0.016 med +0.002 t-0.90 PF0.97; CRYPTO 17,511 +3.889 med +0.006
  t22.52 PF2.05; ETF 16,070 +0.691 med +0.204 t17.63 PF1.57; EQUITY 13,202 +1.375 med +0.456 t18.08
  PF1.69; BOND 6,025 +0.061 med -0.026 t1.57 PF1.07; COMMODITY 4,241 +0.591 med -0.041 t3.42 PF1.23;
  PENNY 4,165 +0.563 med -0.300 t2.10 PF1.15; OPTIONS 1,234 +0.219 med +0.094 t0.80 PF1.08;
  MEMECOIN 618 +3.993 med +0.041 t3.46 PF1.96. Negative medians in BOND/COMMODITY/FUTURES/PENNY ->
  class means are outlier-carried (<uncertain>); a compounded class NAV is not a portfolio statement.
- NO CHILDREN DISPATCHED: every number recomputed in the parent.
- CLOSED: the cycle-73 lead "price-prove the 3 probable TLT rows" - closed by BOTH paths (195 fills
  by their own label, 181 by price). No new panel was needed: the TLT panel already carried raw OHLC
  + adjclose, so the earlier 87% readings were the RAW basis failing on adjusted-price fills.
- STILL OPEN: (a) forward-gate MTM/max-age clause; (c) FU_MULTI_TREND needs a real engine;
  (d) residual 1,820 no-instrument fills + 653 pair labels (399 pair hints); (e) engines stamping
  legs[]; (h) DSR basis contract decision; (k) NEW: 2,376 fills across 16 rows carry no entry_px/
  exit_px at all (FX_CARRY_LONG_HIGH_YIELD 414, HERMES-CRYPTO-ALT-CROSS-MOM 361,
  CR_BTC_DOMINANCE_ROTATION 335, BOND_CREDIT_MOMENTUM 254, COMMODITY_USO_RSI2_MR 254), so no price
  test can ever apply to them.

- CYCLE 74 ADDENDUM (same cycle, after the first deploy): the deploy's own gates caught two
  consequences of the symbol fix that could not be seen before it landed, and both were fixed inside
  this cycle rather than deferred.
  (1) T3 failed closed in hardening run 48083947713: PC-01's two 2025-04-02 fills are NOT duplicates
  - they are SPWH (entry 1.91) and TTEC (entry 4.99), both published `n/a`. Stamping their tickers
  dropped the ledger's duplicate count 1 -> 0 against a quarantine artifact that still counted one.
  Re-minted docs/quarantine/duplicate_trades.json (tools/canonicalize_ledger.py: raw=106785
  canonical=105033 undated=1752 duplicates=0 identity=True) in the same commit as the dispersion
  measurement the coupling gate requires (tools/measure_dsr_dispersion.py: tracked-flat SD
  0.1734994090294762/106,781 -> 0.17357989880435423/106,785, V 0.030130).
  (2) The re-mint moved the published DSR basis (canonical SD 0.1651132 -> 0.1652035, V 0.0272624 ->
  0.0272922) and five surfaces still quoted the superseded figures, so the disclosure gate went red
  (18 of 36 counts). Restated: docs/DSR_PBO_CONTRACT.md (source of the binding block),
  docs/contracts.html (rebuilt by tools/build_contracts_html.py, never hand-edited),
  strategies_audit.html + strategies_financial_audit.html (2 x 3 lines), strategies_quality_picks.html
  (SD=0.1651 -> 0.1652, SD=0.1735 -> 0.1736), docs/dsr_sensitivity.json rebuilt
  (tools/build_dsr_sensitivity.py; check_dsr_pins OK), and tests/test_dsr_disclosure.py fixtures now
  DERIVE the basis from measurements.canonical_ledger instead of pinning it (55 checks, 0 failed) -
  the old hard-coded literal is why ten acceptance cases failed on the re-mint rather than on a rule.
  FINAL STATE: hardening gates SUCCESS on 1b56b6a (run 48086943082), Pages deploy SUCCESS, disclosure
  gate 36 counts across 61 pages, gate_render --stamp CLEAN, T3 PASS (dups=0 == quarantine=0).
  Review commits: 89f128e (data+tooling), 176ecbe (quarantine+dispersion re-mint), 307a785 (basis
  restatement), 1b56b6a (test fixtures). fte: 192a0037d9dd (generator), docs 881cd52996 + this.


---

### Cycle 75 (2026-12-08 10:31-16:0x EST) - the instrument was in `side`: 1,111 fills stop publishing n/a; the 674 "unpriced" fills are labelled rejections, not a gap

FINDING 1 (published data; hub vs flat export disagree about one fill). The symbol
resolver's rule 5 consulted only `position`. Six ledger rows name their instrument in
`side` instead (`LONG_HYG`, `LONG_TLT`, `LONG_ETH`, `LONG_USDCHF=X`, `LONG IEF`), and the
flat export's own render path (`_split_side_symbol`) resolves exactly those labels - so
the hub (the ledger of record) published `symbol: n/a` for 1,111 fills whose instrument
the export names on the same fill. Two publications of one ledger disagreed about the
instrument on 1,111 fills, and every audit that reads the hub saw no instrument at all.

FIX: rule 5b reads `side` with the same single-token parser used for `position`
(`tools/symbol_attribution.py`), mirrored in `tools/strategy_hub.py`
`promote_symbol_aliases` so both implementations share one vocabulary. A pair side
(`LONG_ETH_SHORT_BTC`, 75 fills) still names no ONE instrument: symbol stays unset and
both legs are recorded as a pair hint for engines that must stamp `legs[]`. A bare
direction (`LONG`) resolves to nothing. Promoted 1,111 fills across 6 rows:
ETH 335, USDCHF=X 207, USDJPY=X 207, HYG 167, TLT 160, IEF 19, IWC 11, EURGBP 5.
Hub fills without a symbol: 2,473 -> 1,362 (478 no_instrument_field + 884
pair/direction labels). The flat export's n/a count is unchanged at 1,287: the 75 pair
fills there carry the export's composite convention (`ETH/BTC (pair LONG SHORT)`), which
is a deliberate representation difference, not a defect.

FINDING 2 (a hypothesis I had to withdraw after measuring it). I first extended the same
alias logic to prices: `entry_price`/`exit_price` -> `entry_px`/`exit_px` (674 fills
across OPTIONS_PC_CONTRARIAN 40, COMMODITY_USO_RSI2_MR 254, FOREX_ZSCORE_REVERSION 244,
OPTIONS_VXX_CONTANGO_TREND 136). `tools/publish_gate.py` refused the result:
"price_coverage.n_priced=0 but the embedded ledger re-prices 254 of 254 fill(s)". The
generator had already labelled those families REJECTED, and the block says why:
the alias prices reproduce the row's own recorded return on only 65.0% / 46.5% / 59.4% /
5.1% of fills (threshold 90%), median gaps 0.71 / 1.42 / 0.18 / 12.84 pp. Promoting them
would have published fill prices that the row's own returns contradict on 35-95% of
fills, and every price test built on them would have been testing a different trade.
REVERTED in both repos: no price column was stamped anywhere. Backlog item "2,376
unpriced fills" is therefore partly ANSWERED - for 674 of them the engine did publish
prices and the exporter is not dropping them: the prices do not reconcile with the row's
own returns, which is an engine/provenance question, not an export bug.

GATES (regenerated artifacts, review worktree off origin/main): publish_gate PASSED
(fill prices 93.22% re-priced; 27 rows / 7,239 fills labelled unpriced); code links OK;
ledger integrity 0 CRITICAL; canonicalize duplicates 0, identity=True (raw 106,785 =
canonical 105,033 + undated 1,752 + duplicates 0); render_status CLEAN; reconcile OK;
gate_pbo_dsr 18/18 valid; flat-ledger parity 106,785/106,785 with 0 net_pct and 0 symbol
disagreements.
TESTS: review 12/12 (2 new), fte 8/8 (1 new). Each new test was proven to fail on the
origin/main code: the old resolver returns `no_instrument_field` for `{"side": "LONG_ETH"}`
and the old `promote_symbol_aliases` returns no symbol.
DEPLOY: review d585dff -> main (4 files: hub 1,111 trade stamps, symbol_attribution.json,
tool, tests). fte: tools/strategy_hub.py + tests + this document.
PROOF PER CLASS: diag/proof_per_class_cycle75.json - per-class n / mean net_pct / t_iid /
PF, per-row capital-scaled max drawdown (median per class), and the published gated
holdout verdicts (OOS_FAILS 55, OOS_WEAK 97, OOS_HOLDS 30 across 182 rows). A class-level
compounded return is deliberately NOT published: rows overlap on the same capital, so a
pooled curve reads in the millions of percent and is not a portfolio return.
STILL OPEN: (a) forward-gate MTM/max-age clause; (c) FU_MULTI_TREND needs a real engine;
(d) residual 1,362 hub fills with no single instrument (478 no field + 884 pair labels);
(e) engines stamping legs[] for pair rows; (h) DSR basis contract decision; (k) unpriced
fills - 674 explained as non-reconciling, the rest carry no price field at all.

## Cycle 76 (2026-12-08 ~12:10-13:10 EST) — a pair fill now publishes BOTH legs instead of nothing

**Defect (published data).** 1,362 fills across 13 rows published no instrument at all after
cycle 75's `side` promotion. 835 of them name BOTH legs inside the very same trade dict:

| how the fill names its legs | fills | rows |
|---|---|---|
| `long` / `short` fields | 361 | HERMES-CRYPTO-ALT-CROSS-MOM |
| `position` label `long_tlt_short_tip` | 195 | BOND_TIPS_BREAKEVEN_MOMENTUM |
| `position` label `long_lqd_short_hyg` | 125 | BOND_AGGREGATE_CREDIT_MOMENTUM |
| `position` label `long_gld_short_uso` | 79 | COMMODITY_CROSS_SECTIONAL_MOMENTUM |
| `side` label `LONG_BTC_SHORT_ETH` | 75 | HERMES-CRYPTO-ETHBTC-RATIO-MR |

The hub published `symbol: n/a` on all 835, so no price test, no instrument join and no reader
could attribute them. The fte surface published a composite pseudo-symbol instead
(`ETH/BTC (pair LONG SHORT)`), which is a display label no join can use — so the two surfaces
disagreed about how a pair is even represented.

**Fix (additive, both surfaces).** A fill whose own record names two instruments keeps `symbol`
unset (a pair has no single instrument) and publishes `symbol_legs` = `LONG|SHORT` — two scalar
tokens, CSV-safe, ordered by SIDE rather than by however the author wrote the label — plus
`legs_source` (`long_short_fields` / `pair_label`) and `symbol_role: "pair"`.
* review `tools/symbol_attribution.py`: new `resolve_legs()` / `stamp_legs()`, applied to the hub
  (`docs/strategies_hub.json`, 835 fills), the flat export (`docs/all_trades.json`, 760 rows) and
  `docs/all_trades.csv` (two APPENDED columns, so positional consumers keep their offsets).
* fte `tools/strategy_hub.py`: the same rule in `promote_symbol_aliases()` / `_split_side_symbol()`
  and `ALL_TRADES_COLS` (appended `symbol_legs`, `legs_source`), so the next regen carries it.
* `--check` is now a gate: any fill that names both legs but publishes neither `symbol` nor
  `symbol_legs` fails with `CHECK FAIL ... run --apply`. It failed before the edit (835) and passes after.

**Verified.** The hub diff is exactly three appended keys on 835 fills — no row, no evidence block
and no top-level key changed (audited field-by-field vs HEAD: `{'symbol_legs': 835, 'legs_source': 835,
'symbol_role': 835}`, everything else identical). The export diff is the same three keys on 760 rows.
`flat_ledger_parity` 106,785/106,785 (0 net_pct / 0 symbol disagreements).
Gates: publish_gate PASSED; ledger integrity 0 CRITICAL; code links OK; js-lint PASSED;
render_status CLEAN; reconcile OK; gate_pbo_dsr 18/18 PASS; check_dsr_disclosure PASS (36 counts / 61 pages);
`measure_dsr_dispersion --check` OK (the tracked-ledger sha was refreshed, SD unchanged 0.17357989880435423).
Tests: review 18/18 `test_symbol_attribution.py` (6 new, each proven to FAIL on the previous code);
fte 12/12 `test_symbol_alias_promotion.py` (4 new, 2 proven to fail on the old module) + 4/4
`test_strategy_hub_all_trades.py` + 37/37 `test_hub_ledger_export.py`.

**Still unexplained (no instrument source in the record — an engine fix, not a resolver fix):**
527 fills over 8 rows: BOND_RATE_ANTICIPATION 156 (bare `side: LONG/SHORT`, no price columns),
COMMODITY_USO_RSI2_MR 254 (row name says USO; ledger carries `position: long/short` only, and its
prices reproduce the recorded return on just 46.5% of fills), BD-CREDIT-SPREAD-V2 72, VIX_MEAN_REVERSION_SPY 16,
FU_NQ_TREND 14, FU_ES_TREND 11, TREASURY_DURATION_MOMENTUM 2, COPPER_GOLD_RATIO_MR 2.
<uncertain> for the last six: the row NAME names an instrument, but no field in the ledger does, and
inference from a name is not evidence. 410 of these fills are bare direction labels; 478 carry no
instrument field at all.

## Cycle 77 (2026-12-08 13:22-18:40 EST) - the published forward hurdle was 2.50 while the runner enforced 2.58

- FINDING (published gate number, plus a stale mirror): `docs/forward_progress.json` in the review repo
  is a MIRROR of this repo's `docs/strategy_hub/forward_progress.json` (written by
  `tools/hub_forward_progress.py` from `prereg_forward.json`). Nothing in the review repo regenerated it
  and nothing synced or checked it. On the deployed copy:
  * z_fade's gate read `t_min 2.50` over `trials 4` while the registry mirror - gated byte-for-byte
    against this repo by `tools/registry_sync_gate.py` - declares five z_fade trials (KYT-05R retired but
    counted in `multiple_testing.retired_trials_counted`) and `tools/hub_prereg_forward.py` enforces
    `max(filed, bonferroni_t(5)) = 2.58`. A forward t of 2.52-2.57 was published as a PASS there and
    measured as FORWARD_FAILED here.
  * the same weak hurdle had propagated into the review repo's `docs/preregistry.json` (the
    pre-registration chain of record) for PR-2026-12-03-01, PR-2026-12-03-02 and KYT-05.
  * the mirror was a day stale: every open leg's `mark_date` was 2026-12-07 while this repo's artifact
    was at 2026-12-08T17:29:13Z, and the "open now" rows showed yesterday's prices with no age disclosure.
- FIX (review repo, `antigravity_review_Nov192026` commit b265f20):
  * `tools/forward_progress_parity.py` - `--check` gates the artifact against the registry-derived
    denominator and enforced hurdle, requires mark/mark_date/unrealized_pct on every open leg with no mark
    older than 3 days relative to the artifact's own clock, refuses a frozen verdict (n >= min_n still
    reading INSUFFICIENT_N), and checks the `preregistry.json` chain built from it. `--sync` adopts the
    source of record (refusing an authority artifact that fails its own checks) and re-renders the two
    forward tables. Hurdle helpers are imported from `tools/refresh_forward_tables.py`, so the page and
    the artifact cannot disagree by construction.
  * `tools/preregistry.py` - a hurdle that moved because the family denominator GAINED a retired-but-counted
    trial is now published as CORRECTED with that reason (the old code could only explain a family LOSS and
    stamped MUTATED with no explanation). Both that record and an unexplained `moved` diff are carried
    across publishes instead of being overwritten with UNCHANGED on the next run.
  * `gates.yml` runs the parity gate; new `forward-progress-sync.yml` repairs the mirror every 6h and
    commits only the three forward paths.
- RESULT: artifact re-synced to 17:29:13Z (marks 2026-12-08); z_fade hurdle 2.50 -> 2.58 at 5 trials;
  chain regenerated (176 UNCHANGED / 3 CORRECTED with attribution / 1 SUPERSEDED / 1 MUTATED, the last
  being KYT-06's upstream-restated `expected.t` block, recorded with its moved fields and `moved_at`).
  Pins re-recorded deliberately (`preregistry.py --update`), so publish_gate's registry-integrity check
  passes on the new hashes.
- TESTS: `tests/test_forward_progress_parity.py` 8/8 (weak hurdle, dropped test, unpriced leg, stale mark,
  frozen verdict, chain, bad-authority refusal) and `tests/test_preregistry_retired_attribution.py` 3/3
  (retired gain named, unexplained move NOT attributed, record sticky). Case A of the attribution test was
  proven to fail on the pre-fix tool (it returned MUTATED).
- GATES (local, on the pushed tree): publish_gate PASSED; ledger integrity 0 CRITICAL; code links OK;
  render_status CLEAN; reconcile OK; merged page OK; js-lint PASSED; gate_pbo_dsr 18/18; cluster remint 0
  violations; DSR remint 224/224; drilldown 296 cards 0 problems; refresh_forward_tables --check OK;
  registry_sync_gate IN SYNC.
- PROOF PER CLASS unchanged (no trade or statistic touched): 106,785 closed fills; FUTURES 24,236 +0.095
  med -0.060 t3.35; FOREX 19,483 -0.016 med +0.002 t-0.90; CRYPTO 17,511 +3.889 med +0.006 t22.52;
  ETF 16,070 +0.691 med +0.204 t17.63; EQUITY 13,202 +1.375 med +0.456 t18.08; BOND 6,025 +0.061 med
  -0.026 t1.57; COMMODITY 4,241 +0.591 med -0.041 t3.42; PENNY 4,165 +0.563 med -0.300 t2.10;
  OPTIONS 1,234 +0.219 med +0.094 t0.80; MEMECOIN 618 +3.993 med +0.041 t3.46. Negative medians in
  BOND/COMMODITY/FUTURES/PENNY -> class means are outlier-carried (<uncertain>).
- UPSTREAM ITEM (this repo): `tools/hub_forward_progress.py` still writes whatever gate values it is
  handed; the parity derivation lives review-side. Porting the same assertion into the upstream writer
  (or into the exploration workflow's gate step) would catch the drift at the source instead of one repo
  later.
- STILL OPEN: (a) forward-gate MTM/max-age clause at the HORIZON level (no test declares a horizon, so
  "evidence kill at the fixed horizon" in docs/FORWARD_CLAIM_RULES.md remains unevaluable - the mark-age
  clause added this cycle bounds price staleness, not the clock); (c) FU_MULTI_TREND engine; (e) engines
  stamping legs[]; (h) DSR basis contract; (k) unpriced fills.

### Cycle 78 (2026-12-08 14:10 EST) — the writer now refuses to publish a forward gate the registry does not declare

- FINDING (source side, published artifact). `docs/strategy_hub/forward_progress.json` is written by
  `tools/hub_forward_progress.py`, which copied each measured `gate` block out of `prereg_forward.json`
  verbatim and never checked it against `kyt_preregistrations.json`. Cycle 77 fixed the MIRROR (review
  `tools/forward_progress_parity.py`) after the deployed copy published z_fade `t_min 2.50 / trials 4`
  while the runner enforced 2.58 over 5 trials — but the source writer still had no assertion, so a
  stale or hand-edited measurement could republish the weak bar and only be caught ~6h later by the
  mirror sync. Two further defects were live in the writer:
  1. it published RETIRED trials as if they were running: measured on origin/main (9050397f7448),
     `hub_forward_progress.py --check` prints 9 test(s) and the artifact it would write includes
     `KYT-05R` (superseded) — the review parity gate rejects precisely that row.
  2. nothing bounded an open leg's mark age at write time, so an old measurement's prices could be
     advertised as "open now" (the defect cycle 77 added a check for downstream).
- FIX (`tools/hub_forward_progress.py`):
  * `family_denominators()` / `expected_gates()` compute the Bonferroni denominator per family (live
    tests + `multiple_testing.retired_trials_counted`) and refuse when `multiple_testing.family_trials`
    disagrees with it, or when a family has no declared entry (UNKNOWN, never a default). The hurdle is
    `max(filed t_min, bonferroni_t(trials))` via `hub_variation_lab.bonferroni_t` — the ONE derivation
    the runner uses, imported rather than re-implemented.
  * `audit_measured_gates()` refuses to publish when `prereg_forward.json`'s own `gate.trials` or
    `gate.t_min` disagrees with the registry. It does NOT silently restamp: a measurement made against
    a different bar carries a verdict computed against that bar, so re-stamping would publish a verdict
    contradicting its own gate. The message names the test, both values and the repair
    (`re-run tools/hub_prereg_forward.py`).
  * Superseded / retired ids are excluded from the published rows (they stay in the denominator).
  * `audit_marks()` refuses an open leg with no mark/mark_date/unrealized_pct, an unparsable mark_date,
    or a mark older than `--max-mark-age-days` (default 3) relative to the artifact's own generated_at.
  * New `gate_provenance` block in the artifact (registry path, measured path, per-family declared vs
    computed trials, per-test filed/enforced hurdle, max mark age) so a reader can audit the bar without
    re-deriving it; JSON/HTML are written with `newline="\n"` so the Windows write cannot CRLF a blob.
- TESTS: `tests/test_forward_progress_source_gate.py` 7/7 (weak measured hurdle, declared-vs-computed
  mismatch, missing denominator, stale mark, retired-trial leak, and the live registry bound to 5 z_fade
  trials / 2.58). Proven on origin/main code: the old module publishes 9 rows including KYT-05R, has no
  `expected_gates`, and rejects the new signature (`TypeError`). `tests/test_cost_readers_fail_loud.py`
  fixture updated to a gate-consistent registry (its old fixture carried no `multiple_testing` at all);
  30/30 pass across both files.
- NOT REGENERATED HERE: this host's `prereg_forward.json` (2026-12-07T14:52Z) is one measurement day
  behind the deployed artifact (marks 2026-12-07 vs 2026-12-08). Writing it from this checkout would
  regress the published marks by a day, so the artifact/page were left untouched; the scheduled writer
  emits `gate_provenance` on its next run and the review mirror (`--sync`) adopts it.
- PROOF PER CLASS unchanged (no trade or statistic touched): 106,785 closed fills; FUTURES 24,236
  +0.095 t3.35; FOREX 19,483 -0.016 t-0.90; CRYPTO 17,511 +3.889 t22.52; ETF 16,070 +0.691 t17.63;
  EQUITY 13,202 +1.375 t18.08; BOND 6,025 +0.061 t1.57; COMMODITY 4,241 +0.591 t3.42; PENNY 4,165
  +0.563 t2.09; OPTIONS 1,234 +0.219 t0.80; MEMECOIN 618 +3.993 t3.46 -> diag/proof_per_class_cycle78.json.
- CLOSES the upstream item recorded in the cycle-77 block ("port the same assertion into the upstream
  writer"). STILL OPEN: (a) horizon-level MTM/max-age; (c) FU_MULTI_TREND engine; (e) engines stamping
  legs[]; (h) DSR basis contract; (k) unpriced fills; (m) the deployed hub's forward artifact now needs
  one scheduled writer run to carry `gate_provenance`.
## Cycle 79 (2026-12-08 14:50-20:0x EST) - the mirror gate could not tell a stale forward artifact from a fresh one

- FINDING (published artifact): the FTE writer started publishing `gate_provenance` at
  2026-12-08T19:29:09Z (cycle 78), but the review mirror at 18:33:08Z and the live site at
  17:29:13Z carried no such block -- and `tools/forward_progress_parity.py --check` returned
  rc 0 / "PASS (8 tests)" on that stale artifact. The gate compared trials, hurdle, marks and
  verdict state, all of which the stale copy satisfied; nothing required the writer's own
  reconciliation, so a mirror one writer-run behind was indistinguishable from a fresh one
  and the family denominator the bar was derived from stayed unpublished.
- FIX (review `tools/forward_progress_parity.py`): new `check_gate_provenance()` wired into
  `check()` -- requires the block, requires `family_trials[family].declared == computed`,
  requires the computed count to equal the registry's denominator for that family, requires
  every registry test to appear (and no unknown test to appear), and requires each row's
  `trials` / `t_min` to equal the gate the runner enforces. `--sync` validates the authority
  through the same check, so a pre-contract upstream artifact is refused rather than adopted.
- BOTH-WAYS PROOF: on the stale 18:33:08Z artifact the gate exits 1 naming the missing block
  (and `test_clean_artifact_passes` fails, since the fixture was the stale copy); after
  `--sync` to 19:29:09Z it exits 0. `tests/test_forward_progress_parity.py` 11/11, including
  three new cases: missing block (I), block certifying a 2.50 bar while the runner enforces
  2.58 (J), declared 9 != computed 4 inside `family_trials` (K).
- SYNC: `python tools/forward_progress_parity.py --sync` adopted the 19:29:09Z artifact and
  page and re-rendered the tables; z_fade declared 5 / computed 5, KYT-05 and PR-01/02 publish
  `t_min 2.58` (filed 2.24-2.50), KYT-01..04 3.02. `docs/prereg_forward_audit.json` refreshed
  to the registry sha actually read (e673..., LF-normalised 273ff2f4..., 8 tests, IN SYNC).
- GATES local: forward_progress_parity rc0 (8 tests); publish_gate PASSED; js-lint PASSED
  (69 files); code-links OK (296 rows, 69 staged, 0 missing); merged page OK 45 tabs/panes;
  render_status CLEAN; reconcile OK (5 quarantined); registry_sync IN SYNC;
  refresh_forward_tables --check OK (8 forward tests).
- DEPLOY: review 6583f53 -> main; Pages run 48146914423 SUCCESS and hardening gates
  48146914491 SUCCESS. Live verified: docs/forward_progress.json generated_at
  2026-12-08T19:29:09Z WITH `gate_provenance` (z_fade 5/5, KYT-05 2.58); strategies.html
  carries "Generated 2026-12-08T19:29:09" and `need 2.58` on the three z_fade rows.
- PROOF PER CLASS unchanged (no trade or statistic touched): 106,785 closed fills; CRYPTO
  17,511 +3.889 PF 2.05; EQUITY 13,202 +1.375 PF 1.69; FUTURES 24,236 +0.095 PF 1.10;
  FOREX 19,483 -0.016 PF 0.97; ETF 16,070 +0.691 PF 1.57; BOND 6,025 +0.061 PF 1.07;
  COMMODITY 4,241 +0.591 PF 1.23; PENNY 4,165 +0.563 PF 1.15; OPTIONS 1,234 +0.219 PF 1.08;
  MEMECOIN 618 +3.993 PF 1.96 -> diag/proof_per_class_cycle79.json.
- CLOSES (m). STILL OPEN: (a) horizon-level MTM/max-age for FORWARD_CLAIM_RULES; (c)
  FU_MULTI_TREND real engine; (e) engines stamping legs[] on pair rows; (h) DSR basis
  contract; (k) unpriced fills (674 explained as non-reconciling).
- NEXT: re-run `tools/forward_progress_parity.py --check` each cycle (the 6-hourly sync can
  move the artifact); (e) legs[] stamping is the largest remaining hub-data item.


## Cycle 80 (2026-12-08 15:28-16:05 EST) - the evidence-kill rule had no date to fire at

- FINDING (item (a) closed). `docs/FORWARD_CLAIM_RULES.md` names an evidence kill: "at the
  fixed horizon, the sample minimum or the pre-declared criterion is unmet -> remain
  research-only; no post-hoc extension". No forward test filed a horizon, so the rule was
  unevaluable on every surface:
  * `kyt_preregistrations.json` fixed the gate (min_closed_trades/t_min/pf_min) per test but
    no date at which an unmet sample becomes a failure -- all 8 live tests, measured;
  * the only date any page could print was `progress.eta_date`, extrapolated from REALIZED
    pace (KT-05 prints eta 2030-08-30), so a stalling test postpones its own deadline every
    time it stalls and the kill can never fire;
  * the rules doc also says "extending a horizon after seeing the result is the failure mode
    these rules exist to prevent" -- with nothing filed there was nothing to extend.
- FIX (one derivation, both repos, frozen at registration):
  * NEW tools/forward_horizon.py: end_date = forward_start + clamp(ceil(min_n*span_days/n_insample),
    180, 1825); span from the FILED in-sample `first`/`last` or `window` "a..b"; a test filing
    no span gets the cap with method=default_cap and NO invented rate/implied figure. `check()`
    re-derives every block from the same filed inputs, so editing `in_sample` (or the deadline)
    after registration is a defect, not a new horizon. `state()` = N_MET/EVIDENCE_KILL/PRE_HORIZON
    evaluated at the artifact's own generated_at; `kill_verdict()` is the single kill wording.
  * Registry: `horizon` block stamped on all 8 live tests (declared_at 2026-12-08T20:31:48Z):
    PR-01 2031-10-15 (1777 d, rate_derived), PR-02 2030-11-24 (1452), KYT-01 2031-01-14 (1502),
    KYT-02 2031-04-12 (1590), KYT-03 2031-10-03 (1764), KYT-04 2031-12-03 (1825,
    rate_derived_capped: its own rate implies 2764 d), KYT-05 2031-06-18 (1825, default_cap: the
    manifest files no in-sample span), KYT-06 2031-11-06 (1794).
  * Writer tools/hub_forward_progress.py: publishes `horizon` + `horizon_state` per test and a
    `gate_provenance.horizons` map; refuses to publish a registry test with no/moved block; a
    test past its horizon below min_n gets the EVIDENCE_KILL verdict instead of INSUFFICIENT_N;
    the page prints "fixed horizon <date> (N d, method)" beside the pace projection so a
    projection and a deadline are never confused (today: 0 verdicts change, all 8 PRE_HORIZON).
- HONEST CONSEQUENCE: at their own filed trade rates these rules need 1452-2764 days to close
  100 forward trades, so the horizon caps at 1825 d (5 y) and every kill date lands 2030-2031.
  That is the measurement: a 100-trade forward gate on a ~21-40 trade/yr rule is a five-year
  clock, and the page now says so with a date instead of "insufficient n" forever.
- VERIFIED: fte tests/test_forward_horizon.py 7/7; tests/test_forward_progress_source_gate.py
  9/9 (2 new: no block -> refuse, moved block -> refuse; fixture now files a coherent block);
  writer --check rc0. Review tests/test_forward_horizon.py 6/6 (registry reproduces; missing
  block; artifact gap PENDING then fatal under --require-upstream-horizon; artifact horizon
  mismatch; past-horizon INSUFFICIENT_N is a defect while the kill verdict passes; page cell).
  28/28 across forward suites (parity 11, bar, open-book, horizon). Pre-existing red on this
  host: tests/test_registry_sync_gate.py::test_workflow_shell_maps_stubbed_exit_codes fails
  with WinError 5 on a clean origin/main worktree too (shell spawn, not this change).
- REVIEW GATES: forward_progress_parity --check rc0 (8 tests, 8 PENDING horizon notes until the
  hourly writer emits the block); --require-upstream-horizon rc1 naming all 8 (the flip-on
  posture, proven both ways); refresh_forward_tables --check rc0 after re-render; publish_gate
  PASSED; js-lint PASSED; code-links OK (296 rows/69 staged/0 missing); ledger integrity OK
  (0 CRITICAL); render_status CLEAN; reconcile OK; merged page OK 45 tabs/panes; DSR disclosure
  PASS (36 counts/61 pages).
- PROOF PER CLASS unchanged (no trade or statistic touched): 106,785 closed fills; CRYPTO
  17,511 +3.889 t22.52; EQUITY 13,202 +1.375 t18.08; FUTURES 24,236 +0.095 t3.35; FOREX 19,483
  -0.016 t-0.90; ETF 16,070 +0.691 t17.63; BOND 6,025 +0.061 t1.57; COMMODITY 4,241 +0.591
  t3.42; PENNY 4,165 +0.563 t2.10; OPTIONS 1,234 +0.219 t0.80; MEMECOIN 618 +3.993 t3.46 ->
  diag/proof_per_class_cycle80.json.
- CLOSES (a). STILL OPEN: (b) flip the review gate to --require-upstream-horizon once the
  hourly writer run publishes the block (next cycle verifies); (c) FU_MULTI_TREND real engine;
  (e) engines stamping legs[] on pair rows; (h) DSR basis contract; (k) unpriced fills.
- NEXT: verify docs/strategy_hub/forward_progress.json carries horizon/horizon_state after one
  writer run, then turn on --require-upstream-horizon in gates.yml and in --sync.

## Cycle 81 (2026-12-08 16:19-16:45 EST) — the frozen horizon was published to JSON and to nobody's eyes

**CLOSES (b) and a defect behind it.** Two findings, both measured on today's artifacts:

1. **The review gate could not require the horizon block it had just declared mandatory.** The
   registry files a frozen horizon per test (cycle 80) and `tools/forward_progress_parity.py`
   grew `--require-upstream-horizon`, but `gates.yml` and `forward-progress-sync.yml` still ran
   plain `--check`/`--sync`, and `--sync` had no way to pass the posture at all. A mirror that
   dropped the block therefore read as "pending adoption" while the evidence kill had no date.
   Measured before the change: `--check` rc0 with 8 `PENDING` notes, `--check
   --require-upstream-horizon` rc1 naming all 8 rows, and `--sync` accepting a pre-horizon
   authority.
2. **The writer printed the horizon into a function nobody calls.** Cycle 80 added the horizon
   line to `rows_html()` in `tools/hub_forward_progress.py`, but `render()` — the function that
   writes `docs/strategy_hub/forward_progress.html` — builds its own cards and never calls
   `rows_html`. Same JSON in, same JSON out: the pre-fix run at `2026-12-08T21:22:54Z` produced
   an HTML with **0** occurrences of "horizon"; the fixed renderer produces **8**, one per test,
   plus the explicit `fixed horizon UNKNOWN` marker for a test with no filed block. So the
   claim "the page prints the fixed horizon" held for the review-side table and was false for
   the page the writer itself publishes.

**Fixes**
- review `5813042`: `--sync` applies `require_artifact_horizon` (a pre-horizon authority is
  refused, not mirrored); `gates.yml` runs `--check --require-upstream-horizon`;
  `forward-progress-sync.yml` runs both `--sync` and the re-check with the flag; two new
  acceptance cases — L (missing artifact horizon is a named `PENDING` note by default and a
  per-row FAIL when required) and M (`--sync` refuses a pre-horizon authority). tests 13/13.
- fte `9a726766622e` (rebased onto main): one derivation `horizon_line(t)` used by **both**
  `rows_html()` and `render()`, so the table and the cards cannot disagree about the deadline or
  about its absence; new `test_render_prints_the_frozen_horizon` (HTML carries the filed date;
  the UNKNOWN marker appears when the block is removed). fte forward suite 10/10.
- mirror synced `19:29:09Z -> 21:30:17Z` (8 horizon blocks, all `PRE_HORIZON`), `strategies.html`
  re-rendered: every forward row now prints e.g. `2031-10-15 | 1777 d, rate_derived · PRE_HORIZON`
  beside the pace projection.

**Verification (all run in a clean worktree off `origin/main`)**
- `forward_progress_parity --check --require-upstream-horizon` rc0 (8 tests);
  `forward_horizon --check` 8/8 reproduce; `refresh_forward_tables --check` rc0;
  publish_gate PASSED; js-lint PASSED; code-links OK (296 rows / 69 staged / 0 missing);
  render_status CLEAN; reconcile OK; merged page 45 tabs/45 panes; DSR disclosure PASS
  (36 counts / 61 pages); anchors 4/4 OK (N07 8.6 LAGS, PC-09 10.7 BEATS, BOND_TLT_TREND
  -0.1 BEATS, ETF-SWEEP-1 9.0 BEATS).
- Upstream writer: `--check` rc0; write mode in a throwaway worktree regenerated the artifact
  with `horizon` on all 8 rows and `gate_provenance.horizons` populated.
- DEPLOY PROOF BY CONTENT, not by run status (the GitHub API answered 403 rate-limit for the
  whole verification window): the live `forward_progress.json` is **byte-identical** (30,210 B,
  sha256 `5a44fbc97adf…`) to the committed file, `generated_at 2026-12-08T21:30:17Z`, 8
  `PRE_HORIZON` cells and the date+method strings are live in `strategies.html`.
- PROOF PER CLASS unchanged (no trade or statistic touched): 106,785 closed fills; CRYPTO
  17,511 +3.889 t22.52; EQUITY 13,202 +1.375 t18.08; FUTURES 24,236 +0.095 t3.35; FOREX 19,483
  -0.016 t-0.90; ETF 16,070 +0.691 t17.63; BOND 6,025 +0.061 t1.57; COMMODITY 4,241 +0.591
  t3.42; PENNY 4,165 +0.563 t2.10; OPTIONS 1,234 +0.219 t0.80; MEMECOIN 618 +3.993 t3.46 ->
  `diag/proof_per_class_cycle81.json`.

**Still open**
- (n) the writer's horizon-printing HTML reaches the upstream artifact only on its NEXT hourly
  run, and the review mirror adopts it on the next 6-hourly sync — until then the mirrored
  `docs/forward_progress.html` still lacks the line while the review table has it.
- (e) engines stamping `legs[]` on pair rows (largest remaining hub-data item); (h) DSR basis
  contract; (k) unpriced fills (7,239 / 106,769 fills labelled unpriced, 93.22 % re-priced).
- (c) FU_MULTI_TREND engine.
<<<<<<< HEAD
=======

## Cycle 82 (2026-12-08 17:29-18:45 EST) — the frozen horizon was in the code, the JSON, and not on the page

- FINDING (the carry-over "confirm the writer page prints the horizon"): the committed artifact
  `docs/strategy_hub/forward_progress.html` (generated 2026-12-08T21:30:17Z, added by the 22:28Z bot
  commit) contained **0** occurrences of "horizon" while the `forward_progress.json` beside it carried
  8 `horizon` blocks and `gate_provenance.horizons`. Cycle 81 fixed `render()` at 21:36Z — six minutes
  AFTER that artifact was generated — and verified the fix with a unit test, so the reader-visible page
  kept printing only the realized-pace projection: the number that moves forward whenever a test stalls,
  which is exactly what the frozen horizon was filed to stop.
- The hourly `strategy-hub-db-publish` job repaired the page on its next run: origin/main now carries a
  regenerated page (gen 2026-12-08T22:30:01Z) with 8 `fixed horizon <date>` markers. Both halves of the
  bug are therefore real and observed within one hour of each other: the artifact could be published
  without the deadline, and nothing in the repo noticed.
- SECOND FINDING (provenance): the published marks are not reproducible from committed inputs. The
  committed `docs/strategy_hub/prereg_forward.json` is gen 2026-12-08T12:23:39Z, but the 22:30:01Z page
  and a local rebuild from that committed input disagree on **57 open-leg fields** (e.g. test[0]
  position 0 `mark` 0.658155 vs 0.657376, `unrealized_pct` -0.5869 vs -0.7045). The workflow runs
  `hub_prereg_forward.py --publish-db` in the same job and then committed ONLY the derived page, so the
  measurement the page was built from never reached the repository.
- FIX 1 (fte `tools/hub_forward_progress.py`): new `assert_page_horizons(page, tests)` — one
  `fixed horizon <end_date>` (or `fixed horizon UNKNOWN`) marker required per published test — and
  `main()` now renders, VERIFIES, then writes. A page missing a marker raises SystemExit naming the ids
  and writes NEITHER artifact (no JSON without the page that must describe it).
- FIX 2 (fte `.github/workflows/strategy-hub-db-publish.yml`): the measurement is committed with the page
  — `docs/strategy_hub/prereg_forward.json` added to both the change check and `safe_commit_push.sh`, and
  the header comment now says why (a derived page whose input is uncommitted cannot be reproduced).
- TESTS (fte `tests/test_forward_progress_source_gate.py`, +2): `test_published_page_prints_every_frozen_horizon`
  compares the two committed files (artifact-level, not code-level) and
  `test_main_refuses_to_write_a_page_without_the_horizon` proves a horizon-less render publishes nothing.
  BOTH WAYS: before the regen the artifact test FAILED naming all 8 ids (PR-2026-12-03-01 ... KYT-06);
  after adopting the regenerated page the suite is 19/19 (`test_forward_progress_source_gate.py` +
  `test_forward_horizon.py`).
- HORIZONS as published (unchanged by this cycle): PR-01 2031-10-15 (rate_derived), PR-02 2030-11-24,
  KYT-01 2031-01-14, KYT-02 2031-04-12, KYT-03 2031-10-03, KYT-04 2031-12-03 (rate_derived_capped),
  KYT-05 2031-06-18 (default_cap), KYT-06 2031-11-06 — all 8 PRE_HORIZON, KYT-05 the only test with a
  closed forward trade (9/100).
- <uncertain>: the exact CI run that produced the 0-marker page (GitHub API was 403 rate-limited for the
  whole window, so no run log was read). The artifact-level test and the writer guard now make that state
  fail on the next run instead of shipping silently.
- No statistic changed: hub row set, n, means, t, PF and DSRs are untouched. This cycle is a page /
  writer-guard / provenance fix.

## Cycle 83 (2026-12-08 18:19-19:20 EST) - a pair fill's prices were in the ledger and the page said "unpriced"

- FINDING (measured on the 296-row / 106,785-fill board): four rows and **760 fills** carried every
  leg's entry and exit price - `BOND_AGGREGATE_CREDIT_MOMENTUM` (125), `BOND_TIPS_BREAKEVEN_MOMENTUM`
  (195), `COMMODITY_CROSS_SECTIONAL_MOMENTUM` (79), `HERMES-CRYPTO-ALT-CROSS-MOM` (361) - under keys
  `entry_lqd_price`/`exit_hyg_price`, `entry_long_px`/`exit_short_px`. Every one published
  `price_coverage.n_priced = 0` with the note "no single entry_px/exit_px can be published without
  blending legs". The blend was correctly refused; publishing NOTHING was not: the prices exist, so a
  reader could not re-price a single fill of a pair strategy. Only `COMMODITY-GOLD-SILVER-Z60-MR` (136
  fills) carried a `legs` string, and that one had shipped with the submission.
- FIX (fte `tools/strategy_hub.py`): new `stamp_multi_leg_ledger()` called from
  `reclassify_from_trades()` right after `_fill_price_coverage()`. Each multi-leg fill gets
  `legs[]` = [{symbol, side, entry_px, exit_px, leg_return_pct, signed_return_pct, weight}] plus
  `legs_source="per_leg_price_fields"`, and the row gets `evidence.multi_leg` (fills, unresolved count,
  leg symbols, weighting, max |residual|, reproduces flag, note). Symbols/sides are read from the fill's
  OWN record (`long`/`short` fields, else a pair label in `position`/`side`); a family whose instrument
  the record never names is counted as `n_unresolved_fills`, never guessed.
- FACT vs MEASUREMENT: the leg prices are facts; the WEIGHT is a measurement. It is published only when
  one equal weighting reproduces the row's own PRICE return (gross_pct when the ledger carries it, else
  net_pct) within 0.05 pp on EVERY fill; otherwise `weight = null` with `<uncertain>` in the note.
  Measured result: `equal_half_notional` (0.5/leg) for both dollar-neutral BOND pairs (max |resid|
  0.0021 pp), `equal_full_notional` (1.0/leg, 200% gross) for the two cross-sectional pairs (0.0025 and
  0.0001 pp) - 760/760 fills reproduce, so the legs are auditable without blending them.
- GROSS-VS-NET TRAP CLOSED: `HERMES-CRYPTO-ALT-CROSS-MOM` summed to gross -4.2658 with net -4.4658, i.e.
  exactly its 20 bps cost. Comparing the blend to net read that cost as a 0.20 pp modelling failure and
  would have stamped the row "no weighting reproduces" (weight null) on a perfectly explicable ledger.
  The comparison is against gross when present; a test pins that case.
- EXPORT: `all_trades.csv`/`.json` gain a trailing `legs_px` column
  (`"LQD LONG 101.9072>102.2192 | HYG SHORT 60.5177>61.2886"`), appended after `symbol_legs`/`legs_source`
  so every existing positional consumer keeps its offsets. Verified on the two real BOND/crypto rows:
  486/486 export rows carry the column, header order matches `ALL_TRADES_COLS`.
- TESTS (fte `tests/test_multi_leg_ledger.py`, NEW, 9 cases): half-notional and full-notional conventions,
  the gross-vs-net cost case, unreproducible pair must keep weight null while still publishing legs,
  priced-legs-without-named-instruments (counted, not guessed), single-leg row untouched, the export
  renderer, plus two wiring cases asserting `reclassify_from_trades()` publishes `evidence.multi_leg` and
  `price_coverage.leg_priced_n` (and adds NEITHER to a single-leg row). `tests/test_strategy_hub_all_trades.py`
  updated for the appended column (its exact-header contract). Combined run: **50 passed**.
- INTEGRATION PROOF ON THE REAL BOARD: `reclassify_from_trades()` over all 296 published rows stamps 4
  `multi_leg` blocks and 896 fills with `legs` (760 new + 136 pre-existing gold-silver), and changes
  **0** rows' n / mean / PF / status - this cycle adds disclosure, it does not move a statistic.
- PROOF PER CLASS (unchanged, recomputed from the hub JSON this run): 106,785 fills; CRYPTO +3.889
  t22.52, EQUITY +1.375 t18.08, ETF +0.691 t17.63, COMMODITY +0.591 t3.42, PENNY +0.563 t2.09,
  MEMECOIN +3.993 t3.46, FUTURES +0.095 t3.35, BOND +0.061 t1.57, OPTIONS +0.219 t0.80, FOREX -0.016
  t-0.90. Saved to `diag/proof_per_class_cycle83.json` with per-class worst-row compounded max DD.
- <uncertain>: the publication date of the stamped artifact. This host does not regen the hub (a local
  render rewrites 159 `price_reproduction` blocks and 227 benchmark blocks it cannot reproduce without the
  panel cache), so the hourly `strategy-hub-db-publish` / exploration run emits `legs[]` on its next pass;
  the 4 rows / 760 fills above are the population measured now and re-verified by the integration run.
- STILL OPEN: (c) FU_MULTI_TREND engine; (h) DSR basis contract; (k) unpriced fills (7,239/106,769 =
  6.8% - 760 of those are now leg-priced and disclosed rather than silently unpriced); (e) engine-side
  `legs[]` stamping, now done durably at the generator for every ledger that carries per-leg prices.

## Cycle 84 (2026-12-08 19:00-19:40 EST) - the published DSR had a denominator its status was not judged on

- FINDING (published data): the hub mints `evidence.dsr` at the board's own variant count
  (`evidence.dsr_trials` = **237** on the 2026-12-08 13:21Z hub) while the promotion decision of record
  (`docs/DSR_TRIAL_DENOMINATOR_DECISION.md`) binds **N=110 and N=296**, and every `status_source` on a
  gated row quotes those two numbers. Nothing compared the two.
- MEASURED on the published hub (224 rows carry a DSR; all 224 reproduce from their own ledgers,
  `tools/remint_hub_dsr.py --check`): survivors at DSR >= 0.95 are **35 at N=110, 33 at the 237 headline,
  31 at the binding N=296**. Two rows fell in the gap - **KYT-04** and **HEN-TAC-CRY-VOLBRK** (one
  strategy filed twice; 157 shared fills) published 0.9519 ("pass") beside status **OBSERVE**, where the
  gate read **0.942198 at N=296**. `evidence.dsr_at_n` carried the gate value but nothing tied it to the
  headline, so a reader sorting by published DSR saw a pass on a row the gate had refused.
- FIX (review repo, `antigravity_review_Nov192026`): NEW `tools/dsr_denominator_contract.py` recomputes
  each row's DSR at N=110 / 237 / 296 from its own ledger and enforces four rules - (1) every published
  `evidence.dsr` reproduces at its published `dsr_trials`; (2) DSR is monotone non-increasing in the
  denominator; (3) CANDIDATE / FORWARD / PROVEN must clear 0.95 at the **binding** N=296; (4) a passing
  headline sitting on a failing N=296 value MUST carry an `evidence.dsr_gate` disclosure. It writes
  `docs/dsr_denominator_contract.json` (counts, per-denominator id sets, the disclosure set) and its
  `--check` is a `gates.yml` step, with `tests/test_dsr_denominator_contract.py` (5 cases, both
  directions) run beside it.
- APPLIED: `evidence.dsr_gate` stamped on the two rows (headline 0.9519, gate 0.942198 @ N=296,
  `passes: false`). No DSR, status, ledger or other field moved - the hub diff is **16 insertions /
  2 deletions** on those two rows.
- NOT CHANGED: the headline stays at 237. Re-minting all 224 rows at 296 would move 191 published numbers
  and invalidate page claims that name the 237 basis; the gate makes the difference visible instead and
  stops a passing headline being published alone.
- DOC: `docs/DSR_TRIAL_DENOMINATOR_DECISION.md` addendum names 237 as the published headline denominator
  and the 35/33/31 ladder.
- <uncertain>: when `docs/strategies.html` will PRINT the disclosure - upstream's row-detail whitelist in
  `tools/strategy_hub.py` does not carry `dsr_gate`, so the next regen after that key is added is what
  reaches the page. Until then the disclosure is machine-readable in the hub and in
  `docs/dsr_denominator_contract.json`.
- CYCLE-83 VERIFICATION (legs[]): still UNPUBLISHED, and now provably for a timing reason, not a code
  reason - the last hub commit (`deedd8ca0fb2`, 20:53Z) predates the fix commit (`eb2d5df7c80d`,
  23:24Z), so no upstream regen has run with the new generator. `origin/main`'s `tools/strategy_hub.py`
  carries the call site; the review mirror has no generator of its own and cannot emit it first.
- PROOF -> `diag/proof_per_class_cycle84.json` (106,785 fills): CRYPTO +3.889 t22.52, EQUITY +1.375
  t18.08, FOREX -0.016 t-0.90, FUTURES +0.095 t3.35, ETF +0.691 t17.63, COMMODITY +0.591 t3.42,
  PENNY +0.563 t2.10, MEMECOIN +3.993 t3.46, OPTIONS +0.219 t0.80, BOND +0.061 t1.57. No statistic
  touched this cycle.

## Cycle 85 (2026-12-08 21:40-22:45 EST) - DSR was in the payload and on no page, and the gate disclosure lived only in the mirror

- CLOSED (o). FINDINGS, both measured:
  1. `evidence.dsr` (DSR keys + `dsr_at_n`) was already carried into every row's `data-detail` payload
     (224 of 296 rows) and `panel(d)` never read it: the live `strategies.html` had 186 occurrences of the
     word DSR in prose and **zero** `d.dsr`. A reader who expanded a row could not see the number that
     decided its status.
  2. Cycle 84's `evidence.dsr_gate` existed ONLY in the review hub (2 rows). fte's source hub carried
     0, and the generator had no mint for it, so the next upstream regen + mirror would have silently
     dropped the disclosure - the exact "hand-patched mirror is overwritten" failure.
- FIX (fte `tools/strategy_hub.py`, commit d60b757353f6):
  * `mint_dsr_gate(ev, status)` stamps `evidence.dsr_gate {n, dsr, passes, hurdle, note}` when the
    headline DSR clears 0.95 while `dsr_at_n["296"]` does not, and REMOVES a stale block when the numbers
    stop supporting it. Runs at the end of `mint_evidence_dsr` (status-less) and again in
    `remint_dsr_rows` (with the row's status), so every mint path carries it.
  * row-detail whitelist gains `dsr_gate`; the panel prints "DSR x at N trials (hurdle 0.95) ... N=296
    reads y" plus an explicit GATE FAIL; drilldown v4 cards print the same line.
  * `tests/test_dsr_gate_mint.py` (5 cases: stamp, no-stamp when the gate clears, stale removal,
    idempotence, payload/render wiring). fte DSR suites 10/10.
- BOTH WAYS on the real 296-row hub (same tree, same rows, builder swapped):
  pre-fix render -> 0 drilldown DSR cards, 0 `dsr_gate` payloads, no JS branch; post-fix -> 224 DSR
  cards, 2 GATE FAIL, both gate payloads `n=296 dsr=0.942198`. Mint on real rows reproduces the review
  tool's values exactly (KYT-04 / HEN-TAC-CRY-VOLBRK 0.9519 @237 -> 0.942198 @296).
- DEPLOY: review 662d246 - `render_review_rows.py --drilldown` from the review hub with the patched
  builder; 224 of 296 cards changed (DSR lines only), `--check-drilldown` 296 cards / 0 problems.
  Gates: js_lint PASS, publish_gate PASSED, code-links OK, ledger OK (0 critical), snapshot_banner 11/13,
  DSR disclosure PASS (36/61), merged OK, render_status CLEAN. `ci_anchor_gate` rc1 "HUB FILE MISSING:
  docs/strategy_hub/strategies_hub.json" is pre-existing in the review repo (hub lives at
  `docs/strategies_hub.json`); unchanged by this commit.
- LIVE VERIFIED: https://eltonaguiar.github.io/antigravity_review_Nov192026/drilldown_v4.html serves
  224 "DSR <b>" cards and 2 GATE FAIL markers; KYT-04 reads "DSR 0.9519 at 237 trials (hurdle 0.95);
  N=296 reads 0.942198; GATE FAIL at N=296: 0.942198 below 0.95".
- <uncertain>: `strategies.html`'s ROW PANEL takes the same builder change on the next upstream regen
  (the panel JS is page-level, not row-level, so `render_review_rows --ids` cannot publish it). With the
  mint in place that regen will also write `evidence.dsr_gate` into the source hub, so the mirror no
  longer depends on a review-only annotation.
- PROOF -> `diag/proof_per_class_cycle85.json` (106,785 fills; CRYPTO +3.889 t22.52, EQUITY +1.375
  t18.08, ETF +0.691 t17.63, COMMODITY +0.591 t3.42, PENNY +0.563 t2.09, MEMECOIN +3.993 t3.46,
  FUTURES +0.095 t3.35, BOND +0.061 t1.57, OPTIONS +0.219 t0.80, FOREX -0.016 t-0.90). No statistic
  touched this cycle.
>>>>>>> origin/main
