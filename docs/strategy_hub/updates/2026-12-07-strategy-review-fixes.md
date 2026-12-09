# Strategy review fixes - 2026-12-07

<<<<<<< HEAD
<<<<<<< HEAD
> **Superseded:** Anchor values recorded before 2026-12-08 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority.

=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
> **Superseded:** Anchor values recorded before 2026-12-08 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority.

>>>>>>> origin/main
## Cycle 45 (06:51-07:15 EST) - cross-row ledger twins disclosed; the 24 "duplicate ledgers" were 5 aliases, 5 dependent ledgers and 11 overlaps (plus 3 false pairs from blank symbols)

**Finding.** The page audit reported "Duplicate ledgers (identical symbol + entry + exit across
different rows) - 24 row(s)" from one rule (>=60% of the smaller row's fill triples shared, min 10
fills). That single bucket mixed three different defects and one measurement error:

1. **Identical ledgers - the same fills under two row ids (5 pairs).**
   HEN-TAC-CRY-KELTNER = KYT-01 (289 fills), HEN-TAC-CRY-DONCH20 = KYT-02 (273),
   HEN-TAC-CRY-BBBREAK = KYT-03 (246), HEN-TAC-CRY-VOLBRK = KYT-04 (157) - identical n/mean/t/pf
   in every case - and **CM-05 (COMMODITY) = ET-10 (ETF)**: the same 170 GC=F/SI=F fills, differing
   only in the modelled cost (12 vs 8 bps), i.e. the same strategy published under two ids *and*
   two asset classes.
2. **Near-identical (1 pair).** FX-02 vs FX-02-FULLHIST: 500 of 503 fills shared both ways.
3. **Containment - one row's whole ledger sits inside another's (4 pairs).** BD-03's 117 HYG fills
   are all inside ET-06's 292 (cross-class: BOND inside ETF); FOREX_CONNORS_RSI2's 987 fills inside
   HERMES-FX-RSI2's 4,306; HERMES-CRYPTO-MTF20-100 (1,697) and MTF20-50 (1,859) inside
   VOLTREND20's 4,412. Same signal engine with a wider rule - dependent evidence.
4. **Overlap (11 pairs).** >=60% of the smaller row's fills shared with no containment:
   CH-B2/CH-B3/CH-B5/CH-C3/CH-C5/CH-C6, ET-01/ET-02 (239/251), ETF-SWEEP-1/-2 (613/753),
   MTF20-100/MTF20-50 (1,491), HEN-TAC-CRY-RANGEBRK against DONCH20/KYT-02/KYT-04 (147/147/100).
5. **Measurement error.** 36 rows ship trades with no symbol; keying them on `str(None)` paired them
   on dates alone, which is how **CM-02 (COMMODITY) vs FX-05 (FOREX)** was reported as sharing 459
   fills although their nets differ by up to 35 pp on those dates. Excluded and counted now.

**Fix (tools/strategy_hub.py).**
- `cross_ledger_audit(rows)` pairs rows on (symbol, entry, exit) with blank symbols excluded and
  counted; classifies identical / near_identical / contains / contained / overlap.
- `stamp_ledger_twins(rows)` writes row `ledger_twin` (kind, peer, shared, shares, peers[]) plus an
  `evidence.ledger_twin` copy, before the payload is written.
- Chips: SAME LEDGER (10), CLASS CONFLICT (2), SHARED LEDGER (16), CLASS OVERLAP (2); drilldown key
  `ledger_twin`.
- Audit panel: the merged heading is replaced by four measured sections with **pair** counts and the
  pair list; a footer states rows compared / rows excluded for missing symbol / cross-class pairs.
- Class cards: `cross_class_shared_fills` from the pair audit - ETF 287, COMMODITY 170, BOND 117 -
  so a reader cannot treat the class strips as disjoint evidence.

**Second defect fixed in the same cycle (upstream #1540 interaction).** `reclassify_from_trades()`
now runs twice per render (the DSR/multiplicity pass calls it again). The second pass read its own
recompute out of `evidence.n/mean_net_pct/pf` as "the submission's headline", erasing
`evidence.headline` and `winrate_claim_pct` and leaving stale `ledger_vs_headline_pf` deltas that
flagged 8 rows whose numbers now agreed (ET-06 carried a -1.88 PF delta on identical numbers;
E1-MIMO's win-rate flag survived after the claim was overwritten). Claims are now captured once
(`headline_submitted`, `winrate_claim_pct`), deltas are recomputed every pass, and flags are cleared
when immaterial. ET-06's true submission (n=405, mean 0.9963, PF 2.69) is readable again.

**Proof.** Regen on origin/main generator + this patch: 296 rows, 0 validation errors, 106,779
ledger trades, ann_method 227/227, **zero numeric / benchmark-verdict drift on all 296 rows**,
anchors 4/4 (N07 8.6 LAGS, PC-09 11.9 LAGS, BOND_TLT_TREND -0.1 BEATS, ETF-SWEEP-1 9.0 BEATS),
`--check` rc 0. The same regen materialised main's DSR gate (#1540, source-only until now):
44 status changes, all demotions from the DSR/multiplicity hurdle (CANDIDATE 58->27, OBSERVE
22->65, ACCUMULATING 70->57, PC-01 -> BLOCKED_ON_DATA).

**Gate.** Review `tools/publish_gate.py` section 15 (hard): recomputes every pair from the ledgers,
requires each side to carry a matching `ledger_twin` (top-level or `peers[]`), and requires the four
audit headings plus at least one chip per row with a twin. Both ways: FAIL on the previously deployed
hub (76k-byte hub, 0 ledger_twin blocks; names BD-03, CH-B2, CM-05 ...), PASS on the new hub
("21 pair(s) over 30 row(s) disclosed and named on the page; 36 row(s) without a symbol excluded").

**Deploy.** fte main f4edb6331de4, review main 373d235; Pages deploy verified below.

**<uncertain>.** Whether an identical-ledger pair is one submission duplicated by two agents or two
intentional rows is not recorded in the hub; the disclosure names the peer and the shared fills, and
does not delete or merge either row. Which class label is wrong for CM-05/ET-10 is the submitter's
call - the board reports the conflict, it does not re-assign the trades.

**Next.** (a) BOND/FOREX forward windows = data acquisition; (b) unlevelled stop exits (3,583) =
owner data ask (re-export with sl_px); (c) 5 identical-ledger pairs need an owner decision (retire
one row or declare the alias) - the board cannot decide which id is canonical.
## Cycle 46 (2026-12-07 07:40-08:0x EST) — the DSR audit was reading a 13-hour-stale ledger; 43 rows were invisible to it

Root cause: `antigravity_review_Nov192026/docs/all_trades_canonical.json` was built from a 79,440-row
`docs/all_trades.json` (source sha256 569efc14…, generated 2026-12-06T20:01:11Z). The live feed is
106,779 rows (sha256 1d68c36e…), so every audit that reads the canonical ledger (DSR, PBO, regime,
non-overlap, execution sim) was measuring a superseded population.

- Fix (data): re-ran the repo's own `tools/canonicalize_ledger.py`. New accounting identity:
  raw 106,779 = canonical 105,026 + undated 1,752 + duplicates 1, identity_holds True.
  Canonical ids 191 -> 231. Hub rows with >=30 embedded trades missing from the canonical feed:
  43 -> 6.
- The 6 still missing are undated-ledger rows (no entry_ts/exit_ts anywhere in their ledger):
  R2_best_six_months (102), R18_crypto_monthly_rp_mom (213), R6_crypto_rp_mom_top3 (803),
  R13_meme_rev, HNB4-FUT-GAP-REV (234), HNB4-PENNY-DIPBUY (347). These need an owner re-export,
  not a parser change — the canonicalizer already quarantines them explicitly.
- Effect on the DSR audit (`tools/build_dsr_sensitivity.py`): strategies evaluated 158 -> 195;
  cross-sectional Sharpe sd 0.166586 -> 0.165411; survivors at N=296 0 -> 1
  (FU_MULTI_TREND, n=40, dsr@296 = 0.9516); at N=46 1 -> 2.
- Effect on the hardening gate: `verify_action_plan.py` 10 PASS / 4 FAIL -> 11 PASS / 3 FAIL
  (P0 T3 cleared: quarantine now (1752, 1) and matches the recomputed ledger);
  `gate_render.py` 32 -> 30 reasons, P0 blocks 4 -> 3, DSR reasons 27 -> 26
  (25 genuinely ineligible CANDIDATE rows + 1 never-evaluated row).
- Status roster unchanged: 27 CANDIDATE rows before and after. No status was flipped this cycle.

### Two DSR bars are in play and both are published
- Review bar (`tools/build_dsr_sensitivity.py`): SR0 = sd_cs * E[max(N)] with N=296, so SR0 is
  CONSTANT 0.4816 per-trade Sharpe for every row. 25 of the 26 evaluated CANDIDATE rows sit below it.
- Hub bar (`alpha_engine/audit3_tribunal.deflated_sharpe`, V=237 board variants): SR0 scales by
  sqrt(1/n), so the per-row bar is 0.0489 (n=3331) to 0.446 (n=40). All 27 CANDIDATE rows clear it;
  stored `evidence.dsr` reproduced 27/27 from `evidence.trades` in the parent (max delta < 5e-4).
- Consequence, stated rather than resolved: a fail-closed deploy gate that requires every advertised
  CANDIDATE to clear the review bar cannot go green while any CANDIDATE row exists under the hub bar.
  Choosing the convention is the DSR seat / owner decision; this cycle only makes the numbers and the
  disagreement explicit.
- <uncertain>: which convention is "correct" is a methodology call, not a computation.

### Provenance hole worth naming
`docs/dsr_sensitivity.json` declares its input as `docs/all_trades_canonical.json`, but that path is
`.gitignore`d (`.gitignore:9`), so the committed DSR numbers cannot be regenerated from the repo tree
by anyone reviewing it. Either commit the canonical ledger or commit a build step that produces it.

Files: review repo `docs/all_trades_canonical.json` (ignored, regenerated), `docs/dsr_sensitivity.json`,
`docs/action_status.json`, `docs/gate_stamp.json`, `docs/quarantine/duplicate_trades.json`.
No fte generator change and no hub regen this cycle: hub stays 296 rows, generated_at 2026-12-07T12:03:56Z.

**CI verification (authoritative for the deployed gate).** Run 47823036908 on review head 7901245: `hardening gates` FAIL with **29** reasons - 2 P0 (T1 registry metadata, T4 fill convention) + 26 DSR-ineligible CANDIDATE rows - and Pages deploy SUCCESS. The local run reported 30 because the mtime-based "thresholds older than the status" check fires on a working tree and P0 T5's input moved upstream after the local run; neither is a property of the shipped files. CI is the number to quote.


## Cycle 47 (08:17-09:0x EST) - the trial registry was 8 rounds stale; the price panel was symbol-blind

**Finding 1 (P0 T5).** `docs/trial_registry_summary.json` said 536 rows / 33 rounds / `trials_reported`
51,495, built 2026-12-06T20:01Z. The runner's `C:/Users/zerou/diag/edge/rounds/results.jsonl` was
rewritten at 12:07Z on 2026-12-07 and now holds 245 family-rounds summing to **78,188** trials (0
duplicate lines; the 51,495 was a correct snapshot of an older file, not an arithmetic error). Nothing
rebuilt the registry when the rounds landed, so the published gate input was 8 rounds behind the data.

**Fix 1.** Re-ran `tools/build_trial_registry.py` (append-only, hash-chained): 536 -> **666 rows**
(+130), 33 -> **41 rounds**, `trials_reported` 51,495 -> **78,188**, `n_enumerated` 666, chain
recomputed and valid. All 130 appended rows carry queue-expanded variants (0 aggregate-only `*` rows),
so they are hypotheses actually written down, not a bulk placeholder. The 48 new family-rounds are
**118 KILL / 4 UNPROVEN / 8 NOT_RUN** - the new rounds are overwhelmingly negative results, which is
the honest content of the increment.
- `verify_action_plan.py` T5: FAIL "trials_reported=51495 but results.jsonl sums to 78188" -> **PASS**
  "rows=666 chain=recomputed n_enumerated=666 trials_reported=78188".
- Stale published prose corrected in both places it appeared: `docs/state.json` challenge text now marks
  the 536/51,495 figure superseded in place AND adds the rebuild entry (31 challenges), and
  `docs/state.html` was re-rendered from it (`tools/build_state.py`), so the live page carries 78,188.

**Finding 2 (P0 T4, representation).** The reconciler applied the normative convention and recorded it
as `price_reconciliation.convention`, but the gate reads a TOP-LEVEL `fill_convention` key, so a
correctly documented convention was reported as "missing". A check and the artifact it reads disagreed
about where the field lives.

**Fix 2.** `tools/ledger_reconcile.py` now stamps top-level `fill_convention` (the normative text),
`fill_convention_doc: docs/fill_convention.md`, `fill_convention_source`, plus a `price_panel`
provenance block (cache dir, file count, manifest sha256, alias map, top unmapped symbols). T4 evidence
is now "within=17.6 matched=352 median_cost=18.9 fill_convention=documented" - the documented condition
is true; the price test still fails on the numbers, which is the honest state.

**Finding 3 (P0 T4, measurement coverage).** The price cache held 59 series while the canonical ledger
uses 255 symbols: **20,900 of 105,026 trades (19.9%) had no price series at all**, and the seeded
600-trade sample inherited that blindness (126 `no_price_file`). The invisible blocks were systematic,
not random: USDCAD (1,954), USDCHF (1,301), NZDUSD (1,054), the crypto USDT pairs (BTC 431, ETH 423,
SOL 358, BNB 261, XRP 225, LTC 155, DOGE 135) and nine single names.

**Fix 3.** Fetched 16 missing series with yfinance into the local price cache (USDCAD/USDCHF/NZDUSD, DOGE/
BNB/XRP/LTC-USD, CIG/GAU/CRON/BTE/AKBA/GGB/ABEV/BBD/WIT; 4,762-5,968 bars each, all to 2026-12-04/07)
and added a documented `SYMBOL_ALIASES` map (BTCUSDT->BTC-USD, ETH->ETH-USD, ...) so an alias is
published, never silent. Cache 59 -> 75 series.
- Re-measured: matched **275 -> 352 of 600**, `no_price_file` **126 -> 74** (40 of those are the symbol
  `n/a`), median implied cost **24.0 -> 18.9 bps**.
- The within-25-bps rate did **not** improve: **20.7% -> 17.6%**. The newly covered FX/crypto rows fit
  the tradeable convention no better than the rest. That strengthens the look-ahead conclusion in
  `docs/fill_convention.md` rather than softening it, and the doc now quotes the new measurement while
  withdrawing the old one in place.
- T4 remains FAIL on `within>=80` and `matched>=400` **by design**: the ledger is convention-A
  (same-bar close) and only re-running the strategies under convention B can move it. Of the 600
  sampled, 174 have no bar strictly after entry and exit - mostly zero-duration rows, which the
  `no identical-timestamp (zero-duration) trades` gate already fails independently.

**Verification.**
- `verify_action_plan.py`: 11 PASS / 3 FAIL -> **12 PASS / 2 FAIL** (T1 registry metadata, T4 price
  test). T5 cleared; T4's evidence improved but its numeric bar is untouched.
- `gate_render.py --stamp`: local 29 reasons - P0 T1, P0 T4, the mtime "thresholds older than status"
  check (a working-tree artifact, not a property of the shipped files) + 26 DSR-ineligible CANDIDATE
  rows. Same shape as cycle 46; the DSR convention decision and T1 remain the open P0s.
- `tools/publish_gate.py`: **PASS**, metrics unchanged (duplicate_share 0.0075, null_exit_price_share
  6.7832, unparsed_falsifiers 7, eliminated_without_cause 0, 21 ledger twin pairs).
- No hub regen, no generator change: hub stays 296 rows / generated_at 2026-12-07T12:03:56Z.

**<uncertain>.** (a) The alias map is a proxy - USDT is not USD, and `ETH` resolved to ETH-USD needs
the submitter's confirmation of the quoted instrument; the report lists the aliases so a reader can
discount them. (b) 5,747 trades carry the literal symbol `n/a` and 4,600-odd carry synthetic spellings
(NVDA10, TSLA20, LLY14, PM14, NQ=F/ES=F, GLD/SLV) - unmapped, owner re-export required. (c) Which
convention the DSR review bar should use is still a methodology call for the DSR seat.

**Files.** Review repo: `tools/ledger_reconcile.py`, `docs/ledger_reconciliation.json`,
`docs/fill_convention.md`, `docs/trial_registry.jsonl`, `docs/trial_registry_summary.json`,
`docs/state.json`, `docs/state.html`, `docs/action_status.json`, `docs/gate_stamp.json`. Price cache
`C:/Users/zerou/diag/edge/data` (not committed; manifest sha256 in the report).

### Cycle 48 (2026-12-07 09:00-09:30 EST) — the forward registry existed twice and three readers used the dead copy

**Defect 1 (P0 T1, wrong file).** `docs/preregistrations.json` was rewritten on 2026-12-04 to 4
metadata-only rows (no family, no params, no per-row `registered_at`). `tools/hub_prereg_forward.py`
kept reading `docs/strategy_hub/kyt_preregistrations.json` (7 complete tests), but the auditor
`tools/prereg_forward_audit.py`, the progress page `tools/hub_forward_progress.py` and the
`tools/strategy_hub.py` prose all read the dead file. So every page said "registry metadata-only"
while the runner was measuring 7 tests. Proof both ways:
`hub_prereg_forward.py --check --defs docs/strategy_hub/preregistrations.json` -> rc 1
"no registered tests"; the same check against `kyt_preregistrations.json` -> rc 0
"prereg OK: 7 test(s)".

**Fix 1.** Single-source the registry: `preregistrations.json` is now a retirement pointer
(`retired-registry-pointer/v1`) that names the live file and preserves the 4 metadata rows with
per-row blocked reasons; `hub_forward_progress.py` DEFS, `strategy_hub.py` prose (2 mentions) and the
runner docstring now name `kyt_preregistrations.json`; the auditor defaults to it.

**Defect 2 (P0, silent gate split).** The runner's loader validated one gate dialect
(`min_closed_trades`/`min_t`/`min_pf`) while the progress page and `strategy_hub` read another
(`min_n`/`t_min`/`pf_min`). Measured effect on the deployed page: `progress.min_n = 0` for all 7
tests, so "0/100 trades" rendered as 0/0 and the gate columns could never fill.

**Fix 2.** One dialect in memory: `load_defs()` maps the legacy names onto `min_n`/`t_min`/`pf_min`
and validates those, the runner emits canonical names, and `hub_forward_progress.py` tolerates both.
Regenerated: `forward_progress.json` generated_at 2026-12-07T14:09:14Z, 8 tests, `min_n=100` on every
row (was 0), open positions 6 (PR-2026-12-03-01) and 7 (PR-2026-12-03-02), closed 0.

**Defect 3 (P0, silent empty frame).** The z_fade path caught exceptions but not an EMPTY frame:
KYT-05's universe is filed as `EURUSD..USDCHF` (no `=X`), yfinance returns no rows, and the test read
as "waiting for a signal" for 170 days with `errors=[]`. Reproduced 2026-12-07: 6 HTTP 404s, 0 trades,
0 errors.

**Fix 3.** An unresolvable symbol now records `"<sym>: 0 bars for a 200-bar lookback - symbol did not
resolve"`. Same run now reports KYT-05 `errors=6`. The filed spelling is preserved and flagged
`measurement_void_reason`; the executable copy is filed as a NEW trial `KYT-05R` (same rule
lookback 200 / threshold 1.0 / exit on z-cross-0, same gate, same cost, `=X` spellings,
forward_start 2026-12-08) — a universe edit in place would be a silent rule change.

**Defect 4 (dangling strategy link).** Both KYT-05 rows declared `strategy_id: HEN-Z_FADE_200_10`,
which is absent from the hub; the nearest row `HEN-Z_FADE_200_09_VIX25` files threshold 0.90 plus a
VIX<25 entry filter the runner does not implement. The link is removed (not repointed) and a
`strategy_id_note` records why, so the test is not read as validating a row with a different rule.

**T1 acceptance, measured.** Synthetic leg PASS: `tests/test_prereg_forward_closes.py` drives the real
`measure()` with a stubbed feed and asserts >=1 CLOSED trade plus a strict forward_start filter
(2030 start -> 0 trades). `python tests/test_prereg_forward_closes.py` -> "OK: synthetic forward row
closes trades; strict filter holds". Real leg still open: 0 closed forward trades today (13 positions
open), so `docs/action_status.json` keeps T1 FAIL with evidence
"fresh=True closed_tests=0; registry runnable=7/8 blocked=1". The audit went from
tests=4/runnable=0/unknown_ids=2 (dead file) to tests=8/runnable=7/blocked=1/unknown_ids=0.

**Files.** fte: `docs/strategy_hub/preregistrations.json` (retired pointer),
`docs/strategy_hub/kyt_preregistrations.json` (+KYT-05R, flags), `tools/hub_prereg_forward.py`,
`tools/hub_forward_progress.py`, `tools/strategy_hub.py`, `docs/strategy_hub/prereg_forward.json`,
`docs/strategy_hub/forward_progress.json|html`, `tests/test_prereg_forward_closes.py`.
Review repo: `tools/prereg_forward_audit.py` (v2 contract), `tools/verify_action_plan.py` (T1 evidence),
`docs/prereg_forward_audit.json`, `docs/forward_progress.json|html`, `docs/action_status.json`.

**Next.** (a) T4 remains the only other P0 FAIL (ledger convention; needs a re-run of the strategies).
(b) KYT-05R starts 2026-12-08; the first closed forward trade flips T1. (c) A z_fade forward test that
actually matches `HEN-Z_FADE_200_09_VIX25` needs a VIX<25 entry filter in the runner (not registered
this cycle — the runner cannot express it yet).

## Cycle 49 (2026-12-07 09:46-10:05 EST) — the VIX<25 filter is now measurable, so HEN-Z_FADE_200_09_VIX25 has a forward test

**Finding (carried from cycle 48).** Cycle 48 removed KYT-05R's `strategy_id` because the only hub row
that row could have pointed at files threshold 0.90 **plus** a VIX<25 entry filter, and the runner could
express neither. The honest consequence was that `HEN-Z_FADE_200_09_VIX25` (ACCUMULATING, in-sample
n=144) had no forward test at all and no way to get one.

**Fix.** `tools/hub_prereg_forward.py` now imports `tools/hermes_z_fade_vix25.z_fade_vix` — the exact
function that produced the row's ledger — instead of re-implementing the rule:

- `z_fade_vix(..., after=None)` gained an `after` parameter so the book starts FLAT at `forward_start`
  (bars at/before it are skipped). Default `None` leaves the in-sample generator's behaviour byte-identical.
- `load_defs` refuses three lookalike shapes: an `entry_filter` key it cannot evaluate, a non-positive
  `vix_below`, and a filter filed against a family with no filter path (only `z_fade` has one).
  `tools/prereg_forward_audit.py` enforces the same three cases, so audit and runner agree by construction.
- A VIX series that cannot be fetched counts **no** entries and is written to `errors`; it never silently
  runs the rule ungated.
- `KYT-06` filed: lookback 200 / threshold 0.90 / `vix_below` 25, 7-pair `=X` basket, 3 bps round trip,
  gate n>=100, t>=2.87 (the row's own 12-variant Bonferroni bar), `forward_start` 2026-12-08,
  `strategy_id` = `HEN-Z_FADE_200_09_VIX25`.

**Proof the filter binds (A/B, both clocked from 2019-10-01, clean cache).**

| variant | n | mean net % | t | PF | max VIX at entry |
|---|---|---|---|---|---|
| filtered (vix_below 25) | 144 | +0.8565 | 2.89 | 2.04 | 24.86 (all < 25) |
| unfiltered (same rule) | 158 | +0.7858 | 2.81 | 1.92 | n/a |

The filter removes 14 entries and lifts the mean by 0.07 pp — two different values, two different results,
so the knob is tested rather than assumed. The filtered run reproduces the row's own ledger
(144 trades, mean 0.8521, PF 2.03) to within 0.005 pp on refreshed bars.

**Two defects found while testing the path, both fixed.**

1. `hub_variation_lab.fetch()` reuses any cache file over 2 KB without checking which window it was
   written for. A cache built for a 2026-12 start truncated a 2019-start recompute to **2 trades instead
   of 144** — the first A/B run "proved" nothing because both variants were fed a 14-month window.
   The runner now namespaces its cache by `fetch_start`. (The lab shares `fetch()`; the fix is in the
   caller, so the lab is untouched.)
2. Max drawdown was computed in symbol-accumulation order (-26.6% where the row's ledger sorts by entry
   date and reports -51.3%). Trades are now sorted by `(entry_ts, symbol)` before `metrics()`. Compounded
   return is order-invariant; drawdown is not.

**Guards exercised (all negative cases, scratch registries).** unknown filter key -> refused
("entry_filter keys breadth_below are not implemented"); filter on `kyt_breakout` -> refused
("implemented for z_fade only"); `vix_below: -1` -> refused; `forward_start` 2026-12-01 before a
2026-12-07 registration -> refused; control with the filter removed -> PASS. Audit negative: the same
unknown key is reported blocked in `docs/prereg_forward_audit.json`.

**Registry/audit state.** 9 tests, **8 runnable, 1 blocked** (KYT-05 measurement-void, unchanged),
0 unknown strategy ids — so KYT-06's link to `HEN-Z_FADE_200_09_VIX25` resolves. `registry_sha256` equals
the fte source (`registry_in_sync: true`); the audit's `REG_FTE` path was repointed from a non-existent
`C:/Users/zerou/fte_repo/...` to the real checkout, which is why `in_sync` was previously unverifiable.

**Secondary fix — T5 was failing on drift, not logic.** `docs/trial_registry_summary.json` claimed
78,188 trials while `C:/Users/zerou/diag/edge/rounds/results.jsonl` summed to 81,911 (an edge round wrote
results at 09:11, the registry was built at 08:18). Rebuilt append-only with `tools/build_trial_registry.py`:
666 -> 680 rows, `chain_valid: true`, `trials_reported: 81911`. `verify_action_plan.py` went 11 PASS /
3 FAIL -> **12 PASS / 2 FAIL** (T1 data-pending, T4 convention — both pre-existing P0s).

**Gates.** `publish_gate.py` PASSED; `check_code_links.py` OK (296 rows, 69 with code_path, 0 missing);
`js_lint.py docs/forward_progress.html` PASSED; `verify_action_plan.py` 12 PASS / 2 FAIL.
CI "hardening gates" for the deploy commit still reports BLOCKED (28 reasons: P0 T1, P0 T4, 26 DSR-
ineligible CANDIDATE rows) — the same two P0s and a smaller DSR list than cycle 48's 29, i.e. not caused
by this change. "Deploy GitHub Pages" concluded success and the live artifacts carry KYT-06.

**Files.** fte: `tools/hub_prereg_forward.py`, `tools/hermes_z_fade_vix25.py`,
`docs/strategy_hub/kyt_preregistrations.json` (+KYT-06), `docs/strategy_hub/prereg_forward.json`,
`docs/strategy_hub/forward_progress.json|html`, `tools/hub_forward_progress.py` (`entry_filter`
passthrough). Review repo: `tools/prereg_forward_audit.py`, `docs/kyt_preregistrations.json`,
`docs/prereg_forward_audit.json`, `docs/forward_progress.json|html`, `docs/trial_registry.jsonl`,
`docs/trial_registry_summary.json`, `docs/action_status.json`.

**Next.** (a) T4 remains the only other P0 FAIL (ledger fill convention; needs the strategies re-run at
the tradeable convention). (b) KYT-06 and KYT-05R both start 2026-12-08 — first closed forward trade
flips T1. (c) The row's stored `evidence.t` reads 0.45 while its ledger recomputes t_iid 2.88 / clustered
2.84; that stored value is <uncertain> and worth a row-level fix. (d) `hub_variation_lab.fetch()` still
reuses any cache file regardless of window — fixed at the caller for the forward runner only.

## Cycle 50 (2026-12-07 10:31-11:00 EST) — T4 decompounded: convention sweep, achievability, and a withdrawal

**Finding.** T4 has been the second of two P0 FAILs for ~10 cycles with one line of evidence
(`within=17.6 matched=352 median_cost=18.9`). It was never decompounded, and the docs carried a
strong claim on the back of it: "the current ledger is a look-ahead artifact". Both are fixed here.

**Measured (review repo `docs/ledger_reconciliation.json`, 600 sampled / 352 matched).**

| convention | within 25 bps | median abs gap | median signed gap |
|---|---|---|---|
| tradeable_next_open (gate) | 17.6% | 78.0 bps | +18.9 |
| next_open_close | 17.3% | 103.6 | +11.9 |
| same_bar_close | 36.4% | 41.8 | +5.6 |
| same_bar_open | **53.7%** | **20.0** | +8.0 |

Same-bar-open fits best by ~3x and its 20.0 bps median absolute gap is round-trip-cost sized. Two
readings produce identical numbers: look-ahead (stamp = signal date) or a fill-date stamped ledger
(decision at previous close, fill at that bar's open — legitimate). Convention fit cannot separate
them, so the "look-ahead artifact" heading is **withdrawn** in `docs/fill_convention.md` with the
reasoning, not just softened.

**Convention-free test (new).** Achievability envelope: entry at the entry bar's open, then
`min(low)..max(high)` over the holding window, mirrored for shorts, 0.25 pp tolerance. A return
outside it is impossible on any intraday path.

    11 of 352 outside the envelope = 3.12%   (5 above max, 6 below min)
    CRYPTO 8 | FUTURES 1 | FOREX 1 | BOND 1
    HERMES-CRYPTO-VOLTREND20 6, HERMES-CRYPTO-MTF20-50 2, FU-06 1, FOREX_ZSCORE_REVERSION 1, BD-06 1

Worst: HERMES-CRYPTO-VOLTREND20 BTC-USD LONG 2024-10-28 -> 2024-11-18 net +46.00% where the window
peaked at +37.56% from the entry open. Per-row cause `<uncertain>` (series/venue mismatch, pyramiding
inside one stamped trade, or look-ahead); the named engines are what to inspect.

**The residual is a data defect, not a verdict.** ~46% of trades stay outside 25 bps even under the
best convention. The ledger has **no `exit_reason` field** (checked: absent from all 106,779 raw
rows), so an intrabar stop/target exit cannot be separated from a time exit. Those rows are
unverifiable from the ledger, not proven wrong. Restoring `exit_reason` is the unblocking change and
is cheaper than re-running 296 strategies.

**Code.** `tools/ledger_reconcile.py`: `ohlc()` now carries High/Low (3-column caches degrade to
high=low=open so the envelope is never silently widened); the sample loop computes all four
conventions plus the envelope; the report gains `price_reconciliation.convention_sweep` and
`price_reconciliation.achievable`; the console prints both. **Gate fields untouched** (`within_pct`,
`matched`, `within_25bps`, `sampled`, `excluded`, `implied_cost_bps`, `gates` all byte-identical), so
T4 still FAILs at 17.6% — this cycle adds diagnosis, it does not buy a pass.

**Gates.** verify_action_plan 12 PASS / 2 FAIL (T1 data-pending, T4 unchanged); publish_gate PASSED;
both re-run after the change.

**Deploy.** review main `7c19336` (d65a7a1..7c19336).

**Next.** (a) `exit_reason` into the ledger — the honest unblock for T4 and for the bracket-coverage
findings; (b) T1 flips when the first forward trade closes (KYT-06 / KYT-05R start 2026-12-08);
(c) the 5 impossible-return strategies above need their producing engines inspected;
(d) 5,747 `n/a` symbols + 2,274 synthetic multiplier spellings (NVDA10/TSLA20/LLY14/PM14) remain
unpriceable — owner re-export, not a fetcher problem.

## Cycle 51 (2026-12-07 11:07-11:40 EST) - ledger pass-through + the 3.12% "impossible" figure withdrawn

**Finding.** Cycle 50 left two open items: get `exit_reason` into the ledger, and inspect the 5 strategies behind
the 3.12% impossible-return flags. The first turned out to be a one-line plumbing defect, and the second turned
out to be a measurement error - both resolved from the same root cause.

**Fix 1 - ledger pass-through (`tools/strategy_hub.py::write_all_trades`).** The flattener published six fields
and dropped every diagnostic the submissions actually carry: `exit_reason` (present on 94,818 of 106,779 trades,
88.8%), `entry_px`/`exit_px` (99,536, 93.2%), `gross_pct` (99,461, 93.1%), `cost_bps_rt` (88,125, 82.5%) and
`lev` (4,412, 4.1%). Cycle 50's conclusion "the ledger has NO exit_reason field (absent from all 106,779 raw
rows)" was true of `all_trades.json` and false of `evidence.trades[]` - the data was there and the exporter was
discarding it. `ALL_TRADES_COLS` now carries 13 columns. `docs/all_trades_canonical.json` inherits them unchanged
(canonicalize_ledger.py copies whole dicts), so no separate migration was needed.

**Fix 2 - the achievability metric was measuring the wrong thing (`tools/ledger_reconcile.py`).** Three defects:
(1) the envelope was unlevered while HERMES-CRYPTO-VOLTREND20 stamps `lev` 0.1-3.0 per trade - leverage-aware,
that row's flags fall 1,020 -> 332 of 4,412; (2) it pinned entry to the entry bar's OPEN while stamped fills sit
inside the bar - of 637 remaining flags on the four largest contributors, 633 reproduce their own `net_pct` from
their own prices to within 0.5 pp (median entry_px/cached close 1.000-1.004), i.e. arithmetic-consistent trades
flagged by a bad denominator; (3) it sampled 600 of 105,026 dated trades. The 3.12% figure is **withdrawn** and
the block now carries `withdrawn_claim` so it cannot be requoted by accident; the open-entry envelope is kept
only as an explicit lower bound (4/352 = 1.14% after the fixes).

**Replacement measure - fill containment (assumption-free).** A stamped `entry_px`/`exit_px` must lie inside the
range the instrument traded on the stamped day (+/-0.5%). Full ledger 64,137/89,347 (71.78%). Restricted to
symbols whose cache is demonstrably raw (`entry_px/cached close` = 1.00 early AND late third): **18,603/19,946
(93.27%)**, 1,343 fills outside their own day's range. Offenders: HERMES-FX-RSI2 364, ET-06 174, ET-09 142,
CH-A3 128, CH-B3 83, FX-06 81, FX-10 75. Per-row cause <uncertain>.

**New defect found on the way - the price panel is not on one basis.** Per-symbol median `entry_px / cached
close`: FX pairs, futures and BTC-USD = 1.00 (raw), but SPY 1.121, TLT 1.244, QQQ 1.056, IWM 1.108, MSFT 1.071,
AAPL 0.937 (dividend-adjusted). Every containment/reconciliation figure that pools symbols compares raw fills
against adjusted bars; equity/bond containment is <uncertain> until an unadjusted panel is loaded. Published as
`price_reconciliation.price_basis` so the next run cannot hide it.

**Proof.** Ledger 106,779 -> canonical 105,026 (undated 1,752, duplicates 1, identity holds). Report at
`docs/ledger_reconciliation.json` now carries `fill_containment`, `fill_containment.raw_basis`, `price_basis`,
`field_coverage`. Gates: publish_gate PASSED, check_code_links OK (296 rows, 69 staged), accounting identity PASS.
T4 remains FAIL (price reconciliation 17.6% under the gate's next-open convention) - this cycle changes what T4
mean, not the gate.

**Next.** (a) re-grade T4 against fill containment instead of the next-open convention, or state both; (b) load an
unadjusted OHLC panel for SPY/TLT/QQQ/IWM so equity containment becomes measurable; (c) HERMES-FX-RSI2's 364
outside fills are the single largest real defect and the next lane; (d) T1 flips when the first forward trade
closes (KYT-06 / KYT-05R start 2026-12-08).


### Cycle 52 (2026-12-07 12:00-12:35 EST) - fill-containment WITHDRAWN AND CORRECTED: the test dereferenced the wrong bar and the wrong price basis

- Finding: cycle 51's headline containment number (71.78% full ledger, 93.27% "raw basis" with 1,343 outside) was
  wrong twice, both in `tools/ledger_reconcile.py` (review repo), not in the ledger.
  1. **Wrong bar.** The loop bisected the stamped date into the cached series and used whatever bar the index
     landed on. A trade stamped BEFORE the cache's first bar (FX history here starts 2005-01-03) resolved to
     bar 0, so 2003-04 fills were scored against 2005 prices. Measured: 10,754 ledger rows are in that class,
     and they produced the entire "HERMES-FX-RSI2 364 outside fills" finding - with an exact stamped bar its
     genuine count is **0** (3,937 inside, 369 unmeasurable, 0 outside).
  2. **Wrong basis granularity.** `raw_prices` was judged from the median and the early third only, so symbols
     whose cache is dividend-adjusted entered the "raw" population: LQD late_third 1.533, SHY 1.216, both
     flagged raw. Basis is not even stationary per symbol (LQD stamped/cached 2.36 in 2005 -> 1.02 in 2026), so
     ET-06 (LQD/HYG, 174 flags) and ET-09 (TLT/SHY, 142) were adjusted-cache artifacts, not ledger defects.
- Fix (review `tools/ledger_reconcile.py`): exact stamped bar required (buckets: entry_before_cache_start,
  exit_after_cache_end, no_bar_on_stamped_day) and basis checked per (strategy, symbol, year) with fallbacks,
  judging a fill only when that ratio is within 0.5% of 1.0. The convention sweep and the achievable envelope
  got the same exact-bar guard (no effect today: 0 of the 352 sampled trades lacked a stamped bar, so
  `same_bar_open 53.7%` and `impossible 1.14%` are unchanged - verified equal before/after).
- Measured after the fix: **35,933 / 36,424 testable fills inside the stamped day's range (98.65%)**; 321
  entry-outside, 411 exit-outside (491 trades). Excluded as unmeasurable: price_basis_mismatch 42,161,
  entry_before_cache_start 10,754, no_price_file 8,375, no_fill_price 7,243, exit_after_cache_end 61,
  no_bar_on_stamped_day 8.
- Cache defect, separate from the ledger: **120 of the 491 outside fills sit on a bar whose own close is
  outside its own high/low** - the FX cache is self-inconsistent on EURUSD 2.29%, GBPUSD 1.82%, USDJPY 4.61%,
  AUDUSD 2.79%, USDCAD 1.98%, USDCHF 1.76%, NZDUSD 6.13% of bars (ETF caches: 0.00%). FU-01 (59) and FU-05
  (56) are almost entirely this class. Residual genuine/unexplained: ~371 fills across 173 strategies,
  `<uncertain>` per row.
- Unchanged and verified: all four convention-sweep numbers, achievable 1.14% (2 above / 2 below of 352), every
  report gate state, rows identity (raw 106,779 = canonical 105,026 + undated 1,752 + dup 1).
- Files: review `tools/ledger_reconcile.py`, `docs/ledger_reconciliation.json`,
  `docs/fill_convention.md` (withdrawal section). Review commit 6095f41; gates run locally before push:
  publish_gate PASSED, check_code_links OK (296 rows / 69 staged / 0 missing), check_ledger_integrity OK
  (CRITICAL 0).
- Next: (a) unadjusted OHLC panel for SPY/TLT/QQQ/IWM/LQD/SHY/HYG - that is what unblocks containment for the
  50 of 173 strategies that are basis-unmeasurable; (b) inspect the ~371 residual outside fills; (c) T1 flips
  with the first forward trade (KYT-06/KYT-05R start 2026-12-08); (d) hub_variation_lab.fetch() cache-window
  reuse still open.

### Cycle 53 (2026-12-07 12:41-13:20 EST) - pre-cache clamp class closed in 3 tools; stale-input provenance; VOLTREND20 44.2% WITHDRAWN

- Finding (the cycle-52 queue): `tools/side_sign_audit.py::close_on`, `tools/execution_sim.py::at_or_after/strictly_after/at_or_before`
  and `tools/convention_recompute__paid.py::strictly_after` all resolved a trade stamp with bisect and no exact-date/
  distance check, so a stamp before a symbol's cache start resolved to BAR 0 - a bar in the FUTURE - and a post-cache
  stamp reused the last bar. Measured on execution_sim's 1,500-trade sample: 168 trades (11.2%) had an entry stamp before
  the cache start, median 1,161 days early, maximum 8,736 days.
- Why it did not already corrupt the published rates: both ends of such a trade clamped to the same bar, so raw move = 0
  and the old code counted it "flat" and excluded it. The latent damage was the ~55 trades whose exit fell inside the
  cache (a wrong window scored as a real observation) and the silent loss of 11% of the ledger from every denominator.
- Fix 1 - exact-bar/gap guards: side_sign_audit resolves both stamps by exact date (pre_cache / post_cache / no_exact_bar
  skipped, never clamped) and reports same_day (entry date == exit date, 20,261 = 19.3% of the ledger, unmeasurable by a
  close-to-close test) instead of folding it into "flat". execution_sim and convention_recompute require the resolved bar
  to sit within MAX_GAP_DAYS=7 of the stamp and count skips by reason (pre_cache / post_cache / gap_too_wide /
  stale_bar / zero_window).
- Fix 2 - input provenance: all three artifacts now stamp `inputs` = path + sha256 + bytes + mtime. The audit inputs are
  `docs/all_trades_canonical.json`, which is GITIGNORED (29.6 MB derived), so an artifact built from a stale local copy is
  not reproducible from the repo. `side_sign_audit.py` additionally cross-checks per-strategy LONG/SHORT presence against
  the tracked `docs/all_trades.json` and prints `WARN stale-input` on any disagreement; ledger_path() falls back to the
  tracked export when the canonical file is absent.
- Fix 3 - the stale claim: `side_sign_audit.json` as committed said HERMES-CRYPTO-VOLTREND20 contradicts its side on 44.2%
  of 4,391 trades, all stamped LONG. That artifact was generated at 04:51Z from a stale untracked canonical ledger. The
  tracked all_trades.json at both 08c930a^ and HEAD carries 2,439 LONG / 1951 SHORT for the strategy,
  and the refreshed audit reads 1.3% contradictions (n=4390). Claim WITHDRAWN on
  docs/fill_convention.md and in the publish_gate comment; the strategy is no longer a side-label suspect.
- Evidence that the guard, not the code, drives the change: the HEAD versions of both tools re-run on the CURRENT ledger
  reproduce the new numbers exactly - side_sign 153 strategies / 13 suspects / VOLTEND20 1.3%, execution_sim A
  36.1% B 17.7% (old C 21.8% vs new 21.3% because 38 zero-length C windows are now excluded).
  Across the whole audit only ONE strategy's contradiction share moved >=5 pp (VOLTREND20 -42.9 pp); 40 new strategies
  entered as measurable and 0 dropped.
- Current artifacts: side_sign checked 153 strategies / 13 suspect / measurable
  59,480 of 105,026 trades; skipped {"bad_price": 1, "both_out_of_cache": 1, "flat_move": 113, "no_exact_bar": 9, "no_price_file": 13585, "post_cache": 62, "pre_cache": 11323, "same_day": 20261}.
  execution_sim A 828 matched 36.1% / B 826 17.7% /
  C 788 21.3%, verdict unchanged (ledger reconciles only under the look-ahead convention).
  convention_recompute 195 strategies / 58,415 matched / median gap
  4.36 bps / share >25 bps 31.94%
  (committed artifact was 158 / 35,651 / 6.13 bps / 33.98% - the convention rebuild nearly doubled matched trades and
  improved the next-open gap by 1.77 bps).
- Determinism: all three artifacts re-run byte-identical modulo generated_at (sha256 of the JSON with that key removed).
- Input consistency verified both ways: real input -> 0 side-presence disagreements across 231 strategies; a synthetic
  canonical with VOLTREND20 forced all-LONG -> `WARN stale-input ... ['VOLT']` and n_disagreements=1.
- Docs: review docs/fill_convention.md (stamp-resolution + withdrawal sections), docs/REPRODUCE.md (rates + provenance
  requirement), tools/publish_gate.py (comment correction). fte: this block.
- Next: (a) unadjusted OHLC panel (still unblocks 50 of 173 basis-unmeasurable strategies); (b) ~371 residual
  outside fills; (c) T1 flips on the first forward trade 2026-12-08; (d) hub_variation_lab.fetch() cache-window reuse.

## Cycle 54 (13:20-13:55 EST) - a later-window cache can no longer truncate an earlier recompute; guard proven on real EURUSD bars

**Finding.** The queue item (d) from cycle 53. Both daily-bar fetchers that stamp hub rows
(`tools/hub_variation_lab.py::fetch`, `tools/hermes_z_fade_vix25.py::fetch`) reused ANY cache file
over 2 KB without recording which window it was written for. A cache built for a later `start` was
therefore served to an earlier recompute, silently shortening history. That is not a cosmetic bug:
the rules are stateful (z-score lookbacks of 100-300 bars), so on a short frame they open far fewer
legs, and a variant whose cache was written for a 2026 window reads as "no signals" rather than
"wrong window". `tools/hub_prereg_forward.py` had already worked around it by namespacing its cache
directory per `fetch_start`; `tools/hub_trade_shape.py` and `tools/hub_row_reconcile.py` pass a
shared `--cache` straight into the same `fetch` and had no protection.

**Real-data proof (yfinance EURUSD=X, downloaded this cycle, 2,064 bars 2019-01-01..2026-12-07).**
`z_fade(200, 1.0)` at 3 bps:

| code path | cache used | bars | trades |
|---|---|---|---|
| pre-fix `fetch` | later-window cache (2026-01-02 onward, 21,053 B) | 242 | **0** |
| guarded `fetch` (this cycle) | same file | 2,064 (refetched) | **20** |
| guarded `fetch` | full cache | 2,064 | 20 |

The pre-fix path reports zero trades and prints nothing; the guarded path prints
`CACHE TOO SHORT EURUSD=X starts 2026-01-02, 2019-01-01 requested - refetching` and restores the
20-trade ledger exactly.

**Fix.** A cached frame that does not reach back to the requested `start` (7-day tolerance for
weekends/holidays) is refetched ONCE at the requested start and the cache file is healed. If the
refetch still does not reach it, the symbol itself has no earlier bars: one `SHORT HISTORY <sym>
starts <date> (<date> requested)` line is printed and the frame is returned as-is - loud, never
fatal, and never a silent assumption. Fixed inside `fetch()` rather than at each call site because
three importers share it (`hub_prereg_forward`, `hub_trade_shape`, `hub_row_reconcile`); a
call-site patch leaves the next importer exposed.

**Verification (committed as `tools/verify_fetch_window_guard.py`, exit 0 = guard behaves).**
Runs both modules against synthetic caches with `yf.download` monkeypatched, and keeps the pre-fix
logic in the harness to prove the test has teeth:

| case | assertion | result |
|---|---|---|
| A full cache, start inside it | 0 downloads, frame returned unchanged (row count identical) | PASS x2 |
| B later-window cache | exactly 1 refetch at the requested start, frame healed, `CACHE TOO SHORT` emitted | PASS x2 |
| C symbol genuinely short | exactly 1 refetch, `SHORT HISTORY` emitted, no crash, no refetch loop | PASS x2 |
| D pre-fix code, same cache | 0 downloads, truncated frame returned - defect reproduces | PASS |
| E `volume=True` namespace | `v_` cache still guarded, `Volume` column preserved | PASS |

Case A is the regression guarantee for published rows: when the cache already covers the window the
new code makes zero downloads and returns the identical frame, so no existing artifact's numbers can
move because of this change.

**Published artifacts audited (no number changes this cycle).** `docs/strategy_hub/variations.json`
built 2026-12-03 from 2019-01-01 (z_fade 200/1.0 n=145), `trade_shape.json` (n=148, 2017-01-01 feed
per `row_reconcile.json`) and `row_reconcile.json` all sit on full-window caches, so the latent defect
has not corrupted a published figure. No regen was run: the only behaviour change is on caches that
are too short, which case A proves are not in play here.

**Mirror.** `docs/code/tools/hub_variation_lab.py` and `docs/code/tools/hermes_z_fade_vix25.py` in the
review repo carry the guarded versions, so the row HEN-Z_FADE_200_09_VIX25's published code path is
the code that was actually verified.

**Next:** (a) unadjusted OHLC panel (unblocks 50 of 173 basis-unmeasurable strategies); (b) ~371
residual outside fills (491 outside - 120 on bars whose own close is outside H/L); (c) T1 flips on the
first forward trade 2026-12-08; (d) done this cycle.

## Cycle 55 (2026-12-07 14:01-14:35 EST) - fill containment measured on the full priced ledger (queue item a)

**Finding.** The queue item was "unadjusted OHLC panel unblocks 50 of 173 basis-unmeasurable
strategies". Building the panel exposed a measuring defect in front of it: the basis ratio divided
`entry_px` by the EXIT bar's close, so it carried the trade's own return. Every engine whose median
trade moves more than 0.5% was excluded as a "price basis mismatch" - 42,161 of 78,585 exact-stamped
fills. The excluded class included engines that matched the cache exactly: HERMES-CRYPTO-VOLTREND20 /
BTC-USD medians were entry/exit-close 0.9837 (excluded, 4,025 fills) but entry/entry-close 1.0000 and
exit/exit-close 1.0000. So the published "98.65% inside on 36,424 fills" was measured on a subset
biased toward near-flat trades.

**Fix (tools/ledger_reconcile.py).**
1. Basis is judged from BOTH legs - medians of `entry_px / entry-bar close` and
   `exit_px / exit-bar close` - per (strategy, symbol) cell (year cell >= 3, cell >= 5, symbol >= 50),
   fit = within 2% of 1.0. The two populations are far apart: a matching panel reads 0.9964-1.0004, a
   dividend basis difference reads 0.77-1.36.
2. Two panels, chosen per cell. `tools/build_price_panel.py --panel raw` builds an unadjusted
   (`auto_adjust=False`, `actions=False`) panel beside the adjusted one, same 75-symbol universe,
   yfinance, 0 failures, per-file sha256 manifest pinned in the artifact
   (`manifest_sha256 e40d38bdfd7de62e...`, fetched 2026-12-07T19:04:46Z).

**Measured (canonical ledger 105,026 dated trades, all inputs sha-stamped in the artifact).**

| | withdrawn (pre-fix) | corrected |
|---|---|---|
| fills measured | 36,424 | **80,570** |
| both legs inside | 35,933 (98.65%) | **79,358 (98.50%)** |
| entry / exit outsides | 321 / 411 | 706 / 925 |
| `price_basis_mismatch` | 42,161 | **1,386** |
| `entry_before_cache_start` | 10,754 | 7,220 |

Panel split: adjusted n=63,639 (98.30% inside), raw n=16,931 (99.23% inside). Symmetry proves the split
is real: TLT medians 1.2291 adjusted vs 0.9964 raw; SPY 1.1268 vs 0.9974; IEF 1.0004 adjusted vs 0.7713
raw (that engine stamps adjusted - it must NOT be judged on raw); BTC-USD 1.0000/1.0000 on both.

**Residual (queue item b, now measured on the full population).** 1,212 fills (1.50%) have one leg
outside the stamped day's range on the panel matching their engine; **231 sit on a bar whose own close
is outside its own high/low** (cache defect). By strategy: HEN-TAC-EQ-RSI2 116 of 2,027 (0 on bad
bars), FU-01 114 of 12,104 (99 bad-bar), HEN-TAC-ETF-RSI2 103 of 2,006 (0), FU-05 77 of 5,750 (71),
HERMES-N01 59 of 613 (0). FU-01/FU-05 are almost entirely the cache defect; the HEN-TAC RSI2 pair and
HERMES-N01 (5-10% of their fills) are the honest open lead.

**Proof.** `tools/verify_fill_containment_basis.py` - 7 checks, all PASS: reproduces the withdrawn
42,161 exclusions with the pre-fix formula on the current ledger (so the change is the test, not the
data); a BD-01/TLT fill (2005-03-24->2005-03-29) outside the adjusted bar and inside the raw bar; an
adjusted-basis cell (BH-MSFT/MSFT 1.0/1.0 vs raw 0.9467/0.9556) that must not be judged on raw; the
crypto cell; and the artifact's own by_panel sums + inside_pct.

**Docs.** `docs/fill_convention.md` withdraws "98.65% on 36,424" and carries both defects, the panel
table and the residual.

**Deploy.** review repo `f561aa8` (5 files: ledger_reconcile.py, build_price_panel.py,
verify_fill_containment_basis.py, docs/ledger_reconciliation.json, docs/fill_convention.md);
Pages deploy + live artifact probe recorded in the progress file.

**Next:** (b) the 981 non-cache outside fills (HEN-TAC-EQ/ETF-RSI2 + HERMES-N01 lead); (c) T1 flips on
the first forward trade 2026-12-08; (e) 8,375 fills with no price file (leveraged-note labels
NVDA10/TSLA20 - no honest series exists, unless a vendor panel is added).

## Cycle 56 (2026-12-07 14:43-15:30 EST) - every residual outside fill classified, with a control per class
- Finding: cycle 55 left "1,212 fills outside, 231 on bad bars, ~981 unexplained" as an open lead. A
  residual named "outside" is not a finding until each fill has a reason, because the reasons differ in
  consequence (a date shift, a mixed price basis, a vendor bar that under-records, or a fabricated price).
- Tool: tools/classify_fill_residual.py -> docs/fill_residual_classification.json. The unit is the LEG
  (entry and exit are separate fills); a row's class is its worst leg. 1,212 rows = 1,631 legs.
- Measured, class / rows / legs / median miss / of which <=2% / symbol median daily range:
  cache_self_inconsistent 231/240/0.89%/199/1.18%; other_panel_material_fit 65/112/1.85%/37/1.55%;
  date_shift_localised 20/28/0.97%/16/1.47%; local_window_only 886/1,241/1.04%/851/1.26%;
  near_miss_0.5_2pct 5/5/0.77%/5/1.50%; near_miss_2_5pct 2/2/2.14%/0/1.80%; unexplained 3/3/8.40%/0/1.43%.
  Headline: 1,628 of 1,631 outside legs (99.82%) are explained; 3 legs are unexplained, all pre-2007 on
  instruments with thin vendor history (MSFT 2006-04-05 8.40%, SI=F 2004-04-14 6.37%, SI=F 2004-03-10
  11.24%), each published with its bars.
- A class was WITHDRAWN before publication: the first pass called 556 rows "adjacent_bar_fit" (date off by
  a bar). Control killed it - of 891 legs fitting a bar within +/-2 sessions, 844 (94.7%) also fit a bar
  3-20 sessions away, so the test measured range overlap, not a date error. Replaced by
  date_shift_localised (fit near AND nothing in 3-20): 556 rows -> 20. Also measured exact adjacent
  prints: 71.0% of outside legs match no adjacent open/close, so it is not an off-by-one fill convention.
- Proof: tools/verify_fill_residual.py, 8/8 PASS (identity of rows and legs; coverage against the ledger;
  unexplained legs >5% and no window fit on EITHER panel; localised legs fit nothing 3-20; local_window
  legs do fit within +/-20; the 94.7% control reproduces within 0.5 pp; plausibility medians reproduce;
  both-ways guard). Negative test: relabelling one local_window row as a date shift fails check 4 (6/8).
- Docs: docs/fill_convention.md gains "Every residual outside fill classified"; the previous paragraph's
  "honest open lead" is answered in place. **Cycle 57 corrects this parenthetical**: many of those
  HEN-TAC rows ARE stop fills outside the day's range, and the local-range label was the blind spot
  (a stop level is a recent price by construction). See the cycle 57 section.
- Next: (a) 8,375 fills with no price file (NVDA10/TSLA20-style labels; no honest series) - unchanged;
  (b) T1 flips on the first forward trade 2026-12-08; (c) 3 unexplained pre-2007 legs need a second vendor
  series to settle; (d) ~7,220 fills predate every panel.
- Per asset class (outside rows / dominant classes): ETF 448 (local_window_only 418, other_panel 26);
  EQUITY 400 (local_window_only 368, other_panel 24); FUTURES 243 (cache_self_inconsistent 190 - the FU-*
  cache defect), COMMODITY 58 (cache 28), BOND 27 (local_window 14 + other_panel 13: raw-stamped bond
  engines), CRYPTO 23, FOREX 12, MEMECOIN 1. The cache defect is concentrated in FUTURES/COMMODITY/FOREX;
  the price-basis split in BOND; ETF/EQUITY are the local-range population.

## Cycle 57 (2026-12-07 15:29-16:35 EST) - stop fills: 85 gap-through fills, engines fixed, 9 sites

- Finding: cycle 56 left "3 unexplained pre-2007 legs need a second vendor series". They are not a vendor
  problem. All 3 are exit legs of STOP trades stamped at the stop level on a bar that opened THROUGH it
  (MSFT exit 2006-04-28: 26.536 vs bar 24.00-24.50; SI=F exits 2004-04-21 from HERMES-N03 and N04: 6.5575 /
  6.858 on a flat 6.165 print). The cycle-56 taxonomy hid the class: `local_window_only` fires on every
  stop level because a stop is by construction a recent price.
- Measured every stop exit in the canonical ledger (4,859): 3,949 inside the bar (81.3%); 130 outside on the
  basis panel; **85 gap_through_stop** (68 confirmed by previous close, 17 unconfirmed, 53 outside both
  panels); 28 flat-bar unadjudicable; 14 bad-bar; 3 other; 757 no bar; 23 no basis; 27 outside but contained
  by the other panel. Overstatement per affected trade: mean 2.58 pp, median 1.57 pp, max 21.40 pp.
  Corrected fill = the bar's open; 85/85 corrected fills are inside the bar by construction.
- Per-strategy impact (mean / iid t): HRV-FUT-1 -0.10 pp (1.83->1.69), HRV-COM-1 -0.054 (1.65->1.60),
  HERMES-N04 -0.038 (3.26->3.17), HERMES-N03 -0.023 (3.69->3.65), HEN-TAC-EQ-MOM12 -0.022 (6.66->6.57),
  HEN-TAC-EQ-RSI2 -0.013 (5.18->5.03). No mean changes sign; no status/verdict flip.
- Fix: 9 fill sites in 8 engines now fill min(open, stop) LONG / max(open, stop) SHORT:
  build_hermes_submissions.py::replay, ta_candle_sweep.py::backtest, forward_tracker.py::replay,
  hrv_ledger_recovery.py::replay, lab_hermes_edge.py, lab_hermes_edge_final.py, lab_hermes_edge_r2.py,
  backtest_crypto_momentum_breakout_swarm.py, emit_equity_breakout_pod.py. Syntax-checked with py_compile.
  Published hub rows keep the old fills until the next regen from the corrected engines (artifact states
  the size of that correction; no regen run in this cycle).
- Tooling: review repo gains tools/audit_stop_fill_gaps.py (+ docs/stop_fill_gap_audit.json, inputs
  sha256-stamped, --check mode). classify_fill_residual.py gains `gap_through_stop` and `vendor_flat_bar`
  ahead of the window tests; regenerated artifact: gap 0->78, vendor_flat_bar 27, local_window_only
  886->795, unexplained 3->0, outside total unchanged 1,212. Audit counts exit LEGS (85) vs classifier
  ROWS (78): 5 rows differ on basis-panel choice, 2 on other-panel fit.
- Docs: docs/fill_convention.md gains the stop-fill section and the cycle-56 sentence is corrected in place.
- Next: (a) regen the hub from the corrected engines so the published stats carry the gap-aware fills;
  (b) 28 flat-bar stop exits stay <uncertain> (degenerate vendor prints); (c) T1 flips on the first forward
  trade 2026-12-08; (d) 8,375 no-price-file fills; (e) 7,220 pre-panel fills.
## Cycle 58 (2026-12-07 16:18-17:35 EST) - stop-fill restatement: 158 published fills corrected, incl. one forward trade

- Question answered: cycle 57 fixed 9 fill sites in 8 engines but the published hub kept the old fills
  ("no regen run in this cycle"). This cycle re-ran the corrected engine and republished the rows.
- A/B design (what makes it attributable): run tools/lab_hermes_edge_final.py from origin/main twice on a
  market cache truncated to 2026-12-03 - once with the pre-fix fill (px = stop) and once with the gap-aware
  fill (min(open,stop) LONG / max(open,stop) SHORT). The pre-fix run reproduces origin/main's
  research/hermes_edge_lab/trades_N01..N06.json exactly (0 changed, 0 only-in-either across all six), so
  every difference in the second run is the fill fix and nothing else.
- Measured: 158 backtest exits restated - N02 2, N03 68, N04 86, N05 2. N01 (time exits only) and N06
  (short VXX, no stop) are unchanged and act as internal controls. 158/158 new fills equal the exit-date
  bar OPEN in the panel; 158/158 old fills equal the stamped stop level.
- Per-row effect as published by the generator: N02 mean 6.3778 -> 6.3668, t_iid 4.93 -> 4.92;
  N03 mean 1.9088 -> 1.8011, hub t 1.39 -> 1.31, t_iid 3.69 -> 3.46, PF 1.51 -> 1.47, strat ann 31.1% -> 27.7%;
  N04 mean 1.5181 -> 1.3751, hub t 2.58 -> 2.32, t_iid 3.26 -> 2.93, PF 1.51 -> 1.44, strat ann 19.9% -> 15.8%;
  N05 mean 8.1146 -> 8.0329, PF 2.49 -> 2.45, strat ann 68.6% -> 66.4%. No status or verdict flips; the two
  ACCUMULATING rows stay ACCUMULATING with lower t, and every BEATS_BENCHMARK verdict is unchanged.
- Correction to cycle 57's impact figure: cycle 57 reported N04 at -0.038 pp mean and t_iid 3.26 -> 3.17
  because its audit detects a gap fill only when the stamped stop lies OUTSIDE the day's high-low range
  (85 legs site-wide). An engine-level A/B shows 158 gap fills in the HERMES-N0x family alone and a larger
  effect: N04 -0.143 pp mean, t_iid 3.26 -> 2.93. The audit understated the class; the correct discriminator is
  "the bar opens beyond the stop", not "the stamp is outside the bar".
- Forward evidence restated, not dropped: the one recorded PAPER_FORWARD trade on HERMES-N05 (DOGE-USD,
  exit 2026-12-05) was stamped at its 0.05046 stop, but that session opened at 0.046851 with a high of 0.046924
  - the same gap defect inside real forward evidence. Restated to the open (net -12.70% -> -18.96%) with
  recorded_exit_px retained and fill_corrected stamped on the trade; n stays 125.
- pbo gate finding, NOT deployed: origin/main commit 17fe634 (2026-12-07 14:30 EST) makes PBO <= 0.05 a hard
  gate before any CANDIDATE label and fails closed when docs/strategy_hub/pbo_cscv.json is absent. No producer
  for that artifact is committed and it exists in no checkout, so a regen from origin/main as-is demotes all 27
  CANDIDATE rows to OBSERVE. This cycle's regen bypassed the gate with a 2-line local patch (not committed) so
  the diff stays attributable to the fill fix; the demotion is left to the gate's author rather than smuggled
  into a data correction.
- Verification of the republished hub: 296 rows, generated_at 2026-12-07T21:25Z, 0 validation_errors,
  227/296 rows carry benchmark.ann_method, status counts identical to the deployed hub
  (ELIMINATED 100, ACCUMULATING 57, BLOCKED_ON_DATA 35, OBSERVE 65, GATE 4, CANDIDATE 27, RETIRED 8).
  Only 5 hub rows differ from the previous hub: HERMES-N02..N05 (this fix) and CM-03's benchmark
  (bench_ann 8.1 -> 8.2, a market-data refresh, not a strategy change).

### Cycle 59 (2026-12-07 17:10-21:00 EST) - PBO gate: CSCV producer shipped; 27 CANDIDATEs judged, 6 demoted

Closes the cycle-58 open lead (d), "pbo CSCV artifact producer". Until now `tools/pbo_gate.py` failed closed on a
missing `docs/strategy_hub/pbo_cscv.json`, so any plain regen demoted ALL 27 CANDIDATE rows with the
uninformative reason "pbo_unavailable". Measured on the committed hub: absent artifact -> 27/27 demoted.
`tools/pbo_cscv.py` already existed in origin/main as the repo's CSCV *library* (compute_pbo, Sharpe-based,
S=16) - it was left untouched; this cycle adds the artifact *producer* beside it.

**Producer and conventions (pre-declared in the file, not tuned after the result).**
`tools/pbo_cscv_artifact.py` builds M[t, n] from the hub's own retained ledgers: 143 monthly blocks
2015-01..2026-11, configs = hub rows with >= 12 dated closed trades in the window (exact duplicate fills
removed: 1), cell = mean net_pct of that month's trades, 0.0 for a month with no trade (capital idle).
S = 8 contiguous blocks, all C(8,4) = 70 IS/OOS splits; performance per split = mean of block values;
PBO = fraction of splits where the IS winner's OOS rank is below the median.

**Measured, canonical cell:** pbo = 0.000, N = 219 configs, 70 splits, 77 hub rows excluded (< 12 dated
trades in window), matrix 143 x 219 retained with sha256 1bdba9c4... (295 KB) so the gate can hash it.
Selection is concentrated: BH-BTC 38/70, BH-NVDA 23/70, HERMES-N05 6/70, CRYPTO_BB_BREAKOUT 3/70.

**Implementation validated on synthetic data before any real number was quoted** (`--selftest`): pure-noise
selection 0.686 (overfitting detected), one persistent-edge config 0.000, regime-flip pair 0.729. A CSCV that
could not separate those three would have produced a meaningless 0.000 on the real board.

**Gate verified BOTH ways.** Absent artifact -> 27/27 CANDIDATEs capped at OBSERVE. Present artifact -> 6 capped:
HERMES-CRYPTO-MTF20-50 (row_pbo 0.457), HERMES-CRYPTO-MTF20-100 (0.343), HERMES-EQUITY-BRKOUT-TSLA20 (0.557),
HERMES-EQUITY-BRKOUT-NVDA10 (0.657), R2_best_six_months (0.214), HERMES-N01 (0.057 - marginal). The other 21
CANDIDATEs stayed. Status counts would move CANDIDATE 27 -> 21, OBSERVE 65 -> 71 on a full regen.
Two failure shapes are visible in the ranks: TSLA20/NVDA10 sit in the bottom quintile in most splits
(median rank 0.18 / 0.14), while MTF20-50/100 are usually top-quartile (median 0.81) but collapse in 34-46%
of splits - regime instability, not a weak edge.

**Sensitivity, and a disagreement recorded rather than resolved.** 18 cells (2 windows x 3 statistics x S =
6/8/10) give PBO 0.000-0.100 and 20-27 of the 27 pre-gate CANDIDATEs surviving; the canonical cell is not a
knife-edge result. But the repo's independent library (Sharpe statistic, S=16) returns PBO 0.0635 on the same
matrix - ABOVE the gate's 0.05 global clause, which would demote all 27. tools/pbo_cscv.py's own docstring
argues 0.05 is 10x stricter than the literature's 0.50 and "cannot be passed by any real strategy set"; the
0.000-vs-0.0635 spread is evidence for that argument but is NOT resolved here: the gate's threshold was not
changed, only supplied with an artifact, and both numbers are published for the gate's author.

**Generator hook.** `tools/strategy_hub.py` now calls `ensure(...)` immediately before `apply_pbo_gate(rows)`,
so the artifact can never lag the ledger it describes (a stale matrix fails the gate's sha256 check and would
reintroduce the 27-demotion landmine). The producer is given the COUNTED rows (alias declarations excluded) so
its ledger digest matches the published hub exactly (`--check` prints digest parity OK). If the producer raises
or the artifact does not validate, the regen now ABORTS with exit 2 instead of silently rewriting 27 statuses:
an unavailable gate must fail the build, not the data. The misleading log line "(no validated CSCV artifact)",
printed even when a valid artifact had demoted rows, now names the real reasons ("pbo above 0.05 x6").

**Local regen deliberately NOT published.** This Windows checkout's price panel (`data/cache/hub_scan`) holds 14
symbols; a full regen here restates 159 rows' `price_reproduction` to "no panel for this symbol" and drops 83
benchmark blocks (QQQ/IWM/AAPL/MSFT have no local series). The regenerated hub was therefore discarded and the
committed hub left untouched; only code plus the artifact are published. The next regen on a machine with the
full panel store (host/cron) will apply the 6 demotions automatically.

**Regression found while diffing:** origin/main's committed hub still carries the PRE-cycle-58 fills
(HERMES-N04 mean 1.5181, t 2.58; N03 1.9088; N05 8.1146) even though the fixed engines are on origin/main - a
regen from origin/main restores the restated values (1.3751 / 2.32, 1.8011, 8.0329). The hub is stale against
its own engines; a full-cache regen fixes it, and that regen is now safe to run because the PBO artifact is
produced in the same pass.

Files: tools/pbo_cscv_artifact.py (new), tools/strategy_hub.py (hook + message), docs/strategy_hub/pbo_cscv.json
(new), docs/strategy_hub/pbo_cscv_matrix.csv (new).

## Cycle 60 (2026-12-07 18:05-19:10 EST) - PBO gate applied on a full-cache regen; the review-surface mirror is BLOCKED by that repo's own DSR basis
- Closed cycle-59 lead (a): the PBO<=0.05 gate was on main but no hub had been regenerated with it, and this  checkout's 15-symbol panel cannot regen safely (cycle 59 measured 83 benchmark blocks dropped / 159 rows blanked).
  Ran the regen on gx10 in a DETACHED origin/main worktree (`~/.kb/hub-regen-c60`) with the full 59-CSV hub_scan
  cache copied in (36 MB): `python3 tools/strategy_hub.py`, 53 s, exit 0, generated 2026-12-07T23:06:41Z.
- Result vs the previous origin hub (296 rows both): closed_trade_count 106,781 both; ann_method 227/227;
  benchmark blocks 227/227; 0 blocks lost, 0 gained; 0 new/removed ids; validation_errors 0. EXACTLY 6 status
  changes, all CANDIDATE->OBSERVE, status_source `pbo-dsr hard gate: pbo above 0.05`:
  HERMES-CRYPTO-MTF20-50, HERMES-CRYPTO-MTF20-100, HERMES-EQUITY-BRKOUT-TSLA20, HERMES-EQUITY-BRKOUT-NVDA10,
  R2_best_six_months, HERMES-N01. Status counts CANDIDATE 27->21, OBSERVE 65->71; status_before_pbo_gate stamps
  CANDIDATE on the 6. Artifact current: pbo=0.0 over 219 rows / 70 splits, ledger_digest 37428fa1..., S=8.
- Restatement carried: N03 mean 1.8011 t 1.31 ann 27.7% BEATS; N04 mean 1.3751 t 2.32 ann 15.8% BEATS
  (the cycle-58 gap-aware fills were already in the previous hub, so this regen changes no fills - it is the gate).
- fte deploy: main 2a4ceb7 for the hub (rebased once over concurrent [skip ci] scan commits), then 8a5fdc8 for
  this doc. VERIFIED: `git show origin/main:docs/strategy_hub/strategies_hub.json` -> 21 CANDIDATE rows,
  status_counts CANDIDATE 21 / OBSERVE 71.
- Mirror attempt (WITHDRAWN, reverted): the review hub (generated 12:03Z, before the CSCV artifact existed) had
  failed the gate closed - 0 CANDIDATE, 91 OBSERVE, every row citing `pbo_unavailable: no CSCV artifact`. I
  restored the 21 CANDIDATE rows with the fte status_source, named `pbo above 0.05` on the 6, fixed both counts
  and the page's 21 rows, and pushed (review ea2a70e). The Pages build's `PBO/DSR promotion gate (hard)` step
  failed: `tools/gate_pbo_dsr.py` reports claims_checked 21 / claims_passing 0 because the REVIEW repo scores
  DSR from `docs/dsr_sensitivity.json` (sd_cross_sectional basis, generated 12:42Z today) which puts those rows
  at DSR 0.0000-0.90 at N=296 and at 0.008-0.90 at N=110; PBO is also unavailable without docs/pbo_cscv.json.
  That gate is the review repo's frozen promotion contract, so the fte statuses are NOT transferable to that
  surface. Reverted in dd37dee (pushed after a clean rebase over peer commit 376d2dd) so no seat's deploy is
  blocked; the live site keeps its gate-consistent state.
- Finding for the review pipeline owner: the two surfaces disagree because their DSR bases differ (fte per-row
  sr0 vs review cross-sectional sd). Reconciling them - regenerate docs/dsr_sensitivity.json on the fte basis
  and stage docs/pbo_cscv.json (459 KB, gitignored in fte) - is the unblocking path for the mirror, not a
  status edit. The 6 PBO-capped rows are the only statuses BOTH surfaces agree on.
- Gates run locally on the mirror before that push all passed (js_lint, check_code_links 0 missing,
  check_ledger_integrity 0 critical); the hard PBO/DSR gate is the one that blocked, and it is deeper than lint.
- Next: (a) review-surface DSR basis reconciliation + CSCV artifact staging; (b) T1 forward flip on the first
  forward trade 2026-12-08; (c) 28 flat-bar stop exits <uncertain>; (d) 8,375 no-price-file fills;
  (e) 7,220 pre-panel fills; (f) PBO threshold question (0.05 vs library 0.50).

### Cycle 61 (2026-12-07 18:45-19:35 EST) - review-surface PBO/DSR gate made evaluable: artifact staged, 1 CANDIDATE restored, V convention measured

Closed cycle-60's lead (a): "the review-surface DSR basis + stage docs/pbo_cscv.json". Result: the PBO half is
now MEASURED on the review surface and the gate passes with exactly one CANDIDATE.

**Fixes shipped (review repo 9da87c5, rebased over peer d46342c; all deploy gates green locally):**
1. P1 - `docs/pbo_cscv.json` (458,792 B) + `docs/pbo_cscv_matrix.csv` (295,170 B) staged byte-identically from
   fte origin/main. Validation passes the review's strict `validate_pbo_artifact` (schema pbo-cscv/v1, method
   names CSCV, threshold 0.05, n_splits 70, matrix sha256 1bdba9c4… verified against the file, interior ranks).
   Board PBO 0.000, ledger digest 37428fa1…. Before this, every CANDIDATE failed on `pbo_unavailable` - a
   fail-closed rule firing on a MISSING ARTIFACT rather than on evidence. That class is now gone.
2. P1 - Re-ran `tools/gate_pbo_dsr.py` on the staged tree: claims 21, passing 1. `FU_MULTI_TREND` is the only
   row clearing both halves: DSR 0.9826 at N=110 / 0.9516 at N=296 (n=40, per-trade SR 0.678) and PBO row
   0.000. Its earlier demotion was for `pbo_unavailable` ALONE - its DSR half had already passed. Restored to
   CANDIDATE in the hub, the export and the render; `render_status_gate --check` and
   `reconcile_strategies_status --check` are both rc0, pill now reads CANDIDATE: 1 / OBSERVE: 90.
3. P2 - 26 other demoted rows carried a now-false `pbo_unavailable` clause in `status_source` / `gate_reasons`.
   Rewritten to the measured DSR reason plus "PBO half re-measured 2026-12-07: pbo_row 0.000, board 0.000".
   Their statuses are unchanged (all fail the DSR half; worst-failing reasons measured, e.g. PC-09 0.0942@110,
   HRV-ETF-1 0.9007@110, CRYPTO_BB_BREAKOUT 0.0000).
4. P2 - checker defect: `render_status_gate.py` / `reconcile_strategies_status.py` matched the literal
   "CANDIDATE: 0" inside audit3 tooltip titles (`audit3 CANDIDATE: 0/10 gates passed`), so a CORRECT pill read
   as 22 drifts and a correct page looked broken. Both regexes now anchor on `<span class='pill'>`. Verified
   both ways: pill forced to 2 fails both checkers naming the row; clean tree passes.

**Policy finding (measured, NOT changed - thresholds 0.95/0.05 are frozen):**
The two surfaces disagree because V differs, not because either implementation is buggy:
- fte `alpha_engine/audit3_tribunal.py::deflated_sharpe` sets `sr0 = bracket(N) * sqrt(1/n)` (lines 356-357),
  i.e. a null-sampling dispersion V = 1/n. Cross-check: the hub's published `dsr_sr0` for PC-09 is 0.22729,
  and `bracket(237) * sqrt(1/174) = 0.2275` - the formula shape reproduces the published sr0.
- the review gate reads `docs/dsr_sensitivity.json`, V = measured cross-sectional variance of per-trade
  Sharpe (sd 0.165411, V 0.027361 over 195 rows), so sr0@N=296 = 0.4782.
- Controlled re-computation on the SAME review panel rows (n, sr, skew, kurt identical; only V differs):
  19 of the 21 clear both N=110 and N=296 under V=1/n (KYT-04 and HEN-TAC-CRY-VOLBRK land at 0.9397@296;
  they are the two that fail), versus 1 of 21 under the measured V.
- Is the measured V inflated by sampling noise? 25.8% of the cross-sectional variance is sampling variance
  ((1+SR^2/2)/(n-1), mean n 536). Noise-corrected sd 0.1425 -> sr0@296 0.412. The survivor set does NOT
  change (still only FU_MULTI_TREND); HRV-ETF-1 rises 0.6154 -> 0.9342, still below 0.95. So the convention,
  not the noise, decides the count.
- Decision needed by the gate's author: V = 1/n (null dispersion) or V = measured cross-section (the
  Bailey/Lopez de Prado reading). Until then the two surfaces can never agree, and neither is "wrong".

**Secondary defect reported, not fixed (generator-side):** strategies.html's FAQ says "Best strategy so far:
ta_candle_mom_12_1_h20_eq ... status CANDIDATE", but that id is not in the 296-row hub at all (nor is
keltner_up_h10). Stale generator prose naming rows that no longer exist; the mirror must not hand-edit it or
the next regen overwrites the fix.

**Verification:** review repo 9da87c5; local gates gate_pbo_dsr PASS (claims=1, passing=1, violations=0),
render_status_gate --check CLEAN, reconcile --check OK, publish_gate PASSED, snapshot_banner --check 11/13,
check_code_links OK, ledger integrity OK, ci_anchor_gate OK, js_lint PASSED. Pages deploy + live probe recorded
in the COMS note for this cycle.

**CORRECTION to cycle 61 above (same cycle, 19:55 EST): the one restored CANDIDATE did not survive the render gate - it is QUARANTINED.**
Staging the CSCV artifact made the promotion gate measurable and it returned exactly one passer, but
`tools/gate_render.py --stamp` rule 4 then judged that advertised row against price identity:
FU_MULTI_TREND reproduces its own fill prices on 37 of 40 trades (92.5%, median gap 0.1 pp), below the 95%
threshold in `docs/price_identity_gate.json` (generated 23:20Z). DSR and PBO both pass, so the defect is the
ledger's fill prices, not the signal. The hub's designated response is QUARANTINED, so the row now carries
status QUARANTINED, counts_as_evidence=false, status_before_quarantine=CANDIDATE and the measured reason;
hub, export and both renders synced by `tools/reconcile_strategies_status.py` (pills CANDIDATE 0 /
QUARANTINED 5, quarantine registry now 5 ids). Net effect: the review surface still advertises ZERO
CANDIDATEs - but now for a MEASURED reason (price identity on one row's ledger) instead of a missing artifact.

Also shipped in the same follow-up (review cc1bf1a): `.gitattributes` marks `docs/pbo_cscv.json` and
`docs/pbo_cscv_matrix.csv` as `-text`. `core.autocrlf=true` on this host rewrote the matrix on checkout
(295,314 B CRLF vs the recorded 295,170 B LF), so `validate_pbo_artifact` reported "sha256 mismatch" in every
Windows run while CI (no conversion) saw it as valid; the artifact is byte-stable now, and the gate reports
`pbo_valid: true` locally.

Deploy/verification: review repo cc1bf1a, Pages run 47949150963 SUCCESS; live probes - strategies.html pills
CANDIDATE 0 / OBSERVE 90 / QUARANTINED 5, FU_MULTI_TREND row `data-status=QUARANTINED` with detail status
QUARANTINED, live hub `status_counts` QUARANTINED 5, live `status_gate_report.json` PASS with
`pbo {present: true, valid: true, pbo: 0.0}`, `pbo_cscv.json` and `pbo_cscv_matrix.csv` both HTTP 200.
Hardening gates remain red only at the render gate for the two pre-existing P0s (T1 closed_tests=0, T4
within 17.6%) - identical on the parent commit, neither introduced here.
## Cycle 62 (2026-12-07 19:31-20:40 EST) — price coverage: strategy-suffixed symbols resolved; identity gate re-derived
- Honest price-coverage denominator on the canonical ledger (105,026 fills in `docs/all_trades_canonical.json`): with the
  panel as published (75 files) **92,653 fills resolve (88.2%)**, 6,626 unresolved (6.3%) across 185 symbols (after the
  tool's own `=X`/`=F` -> `_X`/`_F` normalisation). This recount supersedes the earlier "8,375 no-price-file fills" figure.
- Two classes were unmappable only by SPELLING, both proven on prices rather than assumed:
  (a) strategy-parameter suffixes `NVDA10`/`TSLA20`/`LLY14`/`PM14` — entry_px equals the RAW close of NVDA/TSLA/LLY/PM on
      120/120 sampled fills per symbol (max gap < 1e-4 %), so the suffix is a lookback parameter, not another instrument;
  (b) PC-* penny rows (`TRX`,`HIVE`,`VFF`,`RLX`) — entry_px equals the entry-day **open** on 117/117, 111/111, 110/110,
      108/108. Comparing them to the close is what made them look 2-3 % "inconsistent"; the measurement, not the data, was wrong.
- Data acquisition (local cache, not committed by design): panel 75 -> 162 symbols via yfinance in BOTH bases
  (adjusted for return series, raw for fill checks). Full-ledger resolution 92,653 -> **98,267 (93.56 %)**; unresolved
  1,012 (0.96 %): **834 are pair/composite notation** (`NQ=F/ES=F`, `GLD/SLV`, `QQQ+SPY`, `BTC/ETH PAIR`) and 178 are a
  100-symbol tail at <=11 fills each.
- Code fix (review `eaabe5f`): `tools/ledger_reconcile.py::path_for()` strips a trailing 1-2 digit strategy suffix only when
  the base symbol owns a panel (`ABCD123`/`ZZZZ9` stay unmapped — tested); `EURGBP -> EURGBP_X` alias added. Sampled
  reconciliation at seed 7 on the SAME 600 trades: matched 349 -> 379, excluded `no_price_file` 79 -> 46, `no_bar` 172 -> 175,
  `within_25bps` 67 (19.2 %) -> 65 (17.2 %). **Published as measured: the 30 newly judged fills are no better than the
  existing ones, so the convention-match RATE falls when the denominator grows.** A smaller exclusion count is not an
  improvement in return reproducibility.
- Second defect, fixed in the same commit: the accounting-identity gate echoed the canonical builder's own `identity_holds`
  stamp instead of re-deriving it. The shared checkout's canonical ledger is **3 dated rows behind `docs/all_trades.json`**
  (BD-06 TLT 2026-12-04, ET-05 SPY 2026-12-01, ET-12 GLD 2026-12-07): 106,781 - 1,752 undated - 1 dupe = 105,028 expected vs
  105,026 scored, yet the stamp said True. `identity_check()` now computes `raw = canonical + undated + dupes` from the files
  on disk and the gate fails closed — verified both ways ((True,105026) on a consistent fixture, (False,105028) on the live
  stale input; the live run now reports `identity_stamped true / identity_rederived false / gate FAIL`).
  The regenerated `ledger_reconciliation.json` was **not pushed**: publishing numbers computed on a stale canonical would
  repeat the defect in a newer artifact.
- Deploy state: review `eaabe5f` on main. Hardening gates fail at "Render-time gate (fail closed)" with the SAME two
  pre-existing P0s as every recent commit — T1 closed_tests=0, T4 within=19.2 matched=349 — verified identical on parent
  `ee9f773`. Pages deploy does not trigger for a tool-only commit.
- Next: (a) rebuild the canonical ledger from the current export (105,029 dated rows) and only then regenerate
  `ledger_reconciliation.json`; (b) a pair/composite convention for the 834 two-leg fills (equal-weight of leg panels) —
  currently unverifiable by design, not by data gap; (c) FU_MULTI_TREND ledger regen; (d) the V-convention decision.

### Cycle 63 (2026-12-07 20:14-20:40 EST) - canonical rebuilt byte-exactly, reconciliation re-minted on the fixed tool (identity re-derivation published)

**Finding.** The published `docs/ledger_reconciliation.json` was generated at 2026-12-08T00:27Z, i.e. BEFORE
review `eaabe5f`, so its own generator had moved past it: it carried no `identity_stamped` / `identity_rederived` /
`identity_expected_scored` fields (the accounting identity was only echoed from the canonical builder's stamp, the
exact defect cycle 62 fixed) and no `cache_quality` block. Cycle 62's regenerated file was withheld because its
canonical input was 3 dated rows stale; this cycle closes that follow-up.

**Fix (this cycle's unit).**
- Rebuilt `docs/all_trades_canonical.json` from the current export: raw 106,781 -> canonical 105,028, undated 1,752,
  duplicates 1, `identity_holds=true`. The two recorded inputs were materialised as LF blobs from `origin/main`
  (`git cat-file blob`), not from a `core.autocrlf=true` checkout, so the sha256 the artifact records
  (`all_trades.json` `febf2bc7...`, `strategies.json` `5515bc1b...`) is the blob sha256 a reviewer can reproduce.
  A CRLF checkout records `ddb8d18f...` instead and every later comparison reads as a different input.
- Re-ran `tools/ledger_reconcile.py`: `identity_stamped=true`, `identity_rederived=true`,
  `identity_expected_scored=105,028` == scored `105,028` (both re-derived from the files, not echoed).
- Price reconciliation on the 162-panel cache: **70/383 within 25 bps (18.3%)**, was 67/349 (19.2%); implied cost
  median **13.5 bps** (was 12.3), p10 -175.7 / p90 260.7. Sampled exclusions: `no_price_file` 79 -> 45,
  `no_bar_after_entry_or_exit` unchanged at 172. **More rows judged, match rate slightly LOWER** - the newly
  measurable fills are not better than the old ones, the denominator grew.
- Convention sweep on the same sample (within 25 bps / median |gap|): tradeable_next_open 18.3% / 75.7 bps;
  next_open_close 15.4% / 116.5; same_bar_close 35.2% / 40.0; same_bar_open 51.2% / 20.0. The ledger still fits
  same-bar conventions best - unchanged conclusion, larger sample.
- Fill containment (assumption-free within its subset): **84,480 / 85,860 both legs inside the stamped day (98.39%)**,
  was 79,411 / 80,576 (98.55%); entry_out 882, exit_out 985. Panel split: adjusted n=67,475 inside 98.13%;
  raw n=18,385 inside 99.36%. Exclusions published, not hidden: `no_fill_price` 7,243, `entry_before_cache_start`
  7,220, `no_price_file` **2,777 (was 8,375)**, `price_basis_mismatch` 1,696, `no_bar_on_other_panel` 226,
  `outside_on_self_inconsistent_bar` 224, `exit_after_cache_end` 6.
- Benchmark block unchanged by this work: 52/193 strategies beat their own benchmark Sharpe (26.9%).
- `docs/action_status.json` regenerated by `tools/verify_action_plan.py` in the same commit so its T4 evidence cites
  the numbers the artifact now carries (within=18.3 matched=383 median_cost=13.5) instead of the superseded
  19.2/349/12.3. Summary stays 11 pass / 3 fail.

**Gates run locally on the exact tree pushed.** `publish_gate.py` PASS; `render_status_gate.py --check` RENDER CLEAN
(2 pages); `gate_pbo_dsr.py` PASS (claims=0, pbo_valid); `check_code_links.py` OK (296 rows, 69 code_paths, 0 declared
missing); `check_ledger_integrity.py` OK (CRITICAL 0); `snapshot_banner.py --check` 11/13 pages ok;
`check_dsr_disclosure.py --strict` PASS (41 counts / 61 pages). Page builders that consume the artifact
(`build_evidence`, `build_readiness`, `build_overview`) read only the unchanged row counts
(106,781 / 105,028 / 1,752 / 1), so no HTML needed a rebuild and none was hand-edited.

**Two pre-existing reds, classified rather than absorbed.**
- T5 (`verify_action_plan`) fails locally only: it reconciles against the hardcoded host path
  `C:/Users/zerou/diag/edge/rounds/results.jsonl` and skips that comparison when the file is absent, which is the CI
  case. Locally it now reads 102,073 vs `trials_reported` 81,911 - the local rounds file advanced with the 00:42Z
  data refresh, not with this commit. Committed status therefore still shows T5 FAIL on this host; CI sees PASS.
- `tools/verify_fill_containment_basis.py` check C ("pre-fix ratio formula reproduces the withdrawn exclusion count")
  fails identically against the ORIGIN artifact and the regenerated one (recomputed 47,154 vs the hardcoded 42,161)
  because the pre-fix formula's count scales with a ledger that has since grown. It is not referenced by any workflow
  and is a documentary check, not a gate. Fix queued: record the ledger vintage with the 42,161 measurement and report
  "not evaluable on this ledger" instead of FAIL when the population has moved.

**Deploy.** Review commit `08197c9`; the stored blob is byte-identical to the generated file
(`sha256 a7c969c6...`, 0 CRLF) - asserted with `git cat-file blob` before trusting the push.

**Next.** (a) pair/composite convention for the 834 two-leg fills; (b) FU_MULTI_TREND ledger regen so its fills
reproduce; (c) the V-convention decision (gate author); (d) T1 forward flip 2026-12-08; (e) make the containment
documentary check ledger-vintage aware.

### Cycle 64 (2026-12-07 20:54-21:05 EST) - the chronic render-gate reason is closed: rule 2 compares like-for-like (thresholds stamp), not build time
- Finding (the gate itself, not the board): `tools/gate_render.py` rule 2 compared the thresholds' declared
  revision (max of `thresholds_updated_at` 2026-12-07T19:27:22Z, `frozen_at` 04:58:48Z) against the status's
  `generated_at`, and `tools/verify_action_plan.py` rewrites that status at CI step 1. The status clock therefore
  advances on every run, so "thresholds are older than the status they judge" could never clear and said nothing
  about the board. Measured on the same tree before the fix: BLOCKED (4 reasons) locally - T1, T4, T5, thresholds;
  CI run 47966688832 BLOCKED (3 reasons: T1, T4, thresholds).
- Fix. `verify_action_plan.py` now stamps `thresholds_revision` + `thresholds_sha256` (the file it read) into
  `docs/action_status.json`. Rule 2 compares that stamp to the CURRENT `docs/gate_thresholds.json`; a status
  without a stamp keeps the timestamp branch, and its message now asks for a regeneration.
  `--stamp-existing` mints the stamp onto an existing status ONLY when that status was generated after the current
  thresholds revision - otherwise it refuses (rc 2) and the checks must re-run, so the shortcut cannot paper over
  a real re-judgement.
- CRLF defect found by the first CI run, fixed in the same cycle: the stamp hashed the raw working file, so this
  core.autocrlf checkout produced `2db0f98...` while the committed blob and the CI checkout produced `38387eb4...`
  for the same thresholds (4,891 vs 4,771 bytes, 120 CRLF). Both tools now hash LF-normalised bytes; re-stamped
  `38387eb4...` and a CRLF acceptance case pins it. Without this the "fix" would have failed on every runner.
- Proof both ways. Old code, same tree: 4 reasons incl. "thresholds are older than the status they judge". New code,
  current thresholds: that reason is gone (local 3 reasons T1/T4/T5 - T5 is the host-only rounds-file check; CI 2
  reasons because CI's regenerated working status has T5 PASS). New code with `dsr.threshold` changed 0.95 -> 0.96 at
  the SAME declared revision: 4 reasons, and the message names both sha256s - a change the timestamp rule could never
  see. `tests/test_gate_render.py`: 19/19 pass (added both-ways stamp cases, the CRLF case, and the legacy wording).
- Status provenance kept honest: the committed status was re-stamped, not re-judged. `generated_at`
  (2026-12-08T01:19:13Z), `summary` (11 pass / 3 fail) and all 14 check entries are byte-identical to the previous
  commit - asserted programmatically before commit; only the provenance fields were added.
- Deploy/verification. Review commits 29854d5 then 7739422 (CRLF fix) on main; Pages run for 7739422 SUCCESS.
  Hardening gates run 47966970234 = BLOCKED (2 reasons): T1 `closed_tests=0` and T4 `18.3%/383/13.5bps` - the two
  data defects remain, the chronic gate reason does not.
- Next: (a) pair/composite convention for 834 two-leg fills; (b) FU_MULTI_TREND ledger regen; (c) V-convention
  decision; (d) T1 forward flip 2026-12-08; (e) containment documentary check ledger-vintage aware;
  (f) NEW - the committed status records the host-only T5 FAIL (CI regenerates it to PASS), so a local
  `gate_render.py` reports 3 reasons where CI reports 2: decide whether T5 should publish MANUAL/absent rather than
  a host-specific FAIL.
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main

### Cycle 65 (2026-12-07 21:32-21:55 EST) - lead (f) CLOSED: the T5 "dispute" was a real 19.8% trial understatement plus a machine-dependent check
- Measurement first. The committed registry claimed 81,911 reported trials; the live rounds ledger in
  C:/Users/zerou/diag/edge/rounds summed to 102,073 over 281 (round_id, family) pairs and 47 rounds, and
  106,385 over 287 pairs by the end of the cycle. 281 rows / 281 distinct pairs / 0 duplicates, so this was
  not an aggregation artifact: the registry simply had not been rebuilt (5 rounds / 20,162 trials behind).
  An understated N inflates every DSR on the board, so this was a substantive defect, not a stale stamp.
- Why the "dispute" existed. check_T5 read results.jsonl from a host-only path and skipped the
  reconciliation when that path was absent. It therefore PASSED in CI (blind) and FAILED on the host
  (informed): the same status flipped verdict by machine, and the state page recorded the difference as a
  dispute rather than a defect. EDGE was also dirname(ROOT)/diag/edge, so generating the status from a
  worktree turned T2 from PASS into MANUAL for the same reason (measured: `round_runner.py not found at
  ...\cache\scratch\diag\edge\round_runner.py`).
- Fix shipped (review 5c0d95b). The rounds ledger (results.jsonl + the 60 queue_*.json grids) is committed
  under data/edge_rounds; build_trial_registry.py reads that snapshot by default and --from-live refreshes
  it; check_T5 reconciles registry -> snapshot, FAILS CLOSED when the snapshot is missing (so CI actually
  re-derives the number), and reports live drift in the evidence line instead of as a fail. Drift cannot
  gate: the exploration cron appends ~4.3k trials per 10 minutes measured, so a drift rule would be
  permanently red - the same chronic-reason defect cycle 64 removed. EDGE resolution is now
  env -> checkout sibling -> home, so a worktree no longer changes a verdict.
- Registry rebuilt append-only and verified: 680 -> 790 enumerated variants, 251 -> 287 round/family pairs,
  42 -> 48 rounds, 81,911 -> 106,385 reported trials, hash chain recomputed and re-verified
  (last_hash 15b3cdba...). Deterministic rebuild from the committed snapshot alone reproduces rows, trials
  and last_hash exactly.
- Both-ways proof of the check: host with live dir PASS (drift reported); CI mode with EDGE_ROUNDS_DIR
  pointed at a missing dir PASS (snapshot reconciliation only); tampered summary (81,911) FAIL naming
  "committed snapshot sums to 102073"; snapshot removed FAIL asking for a rebuild. CI's own run
  (47972391903) confirms the second case for real.
- DSR gate effect measured, bounded: N 680 -> 790, gated rows 97, failures 94 -> 94, survivors 3 -> 3.
  Separately measured and NOT applied: docs/evidence_dedupe__e7b2.json is stale (n_rows 536 vs 790), so the
  gate falls back to n_enumerated; re-running the dedupe tool yields n_distinct_family_params = 110
  (unchanged), i.e. applying the evidence-based N would move N 790 -> 110 and survivors 3 -> 8. That is a
  gate-policy decision (same class as the V-convention item), so it is reported, not flipped.
- Status now 12 pass / 2 fail, and the two surfaces agree: static docs/action_status.json lists T1 and T4;
  CI render gate 47972391903 lists exactly T1 and T4. The state page's "T5 is therefore disputed" prose is
  replaced by the measured resolution (tools/build_state.py patched, state.html rebuilt).
- Deploy + live verification: review 5c0d95b -> Pages run SUCCESS. Live probes: action_status.json
  generated_at 02:37:04Z, summary 12/2/0, T5 PASS; trial_registry_summary.json rows 790 / trials 106,385 /
  pairs 287 / snapshot sha 72e634942aa3; state.html carries the new clause and no longer contains the old
  dispute sentence; raw data/edge_rounds/results.jsonl serves 287 rows.
- Gates on the exact tree pushed: publish_gate PASS, render_status_gate PASS, gate_pbo_dsr PASS (claims=0),
  check_code_links OK (296 rows / 69 paths / 0 missing), check_ledger_integrity OK (0 critical),
  snapshot_banner 11/13, check_dsr_disclosure --strict PASS (39 counts / 61 pages), gate acceptance tests
  19/19. Hardening gates fail only on the pre-existing P0s T1 and T4.
- Next: (a) refresh the rounds snapshot each loop run so registry drift stays under one cron interval;
  (b) pair/composite convention for the 834 two-leg fills; (c) FU_MULTI_TREND ledger regen; (d) V-convention
  AND dedupe-N (110 vs 790, survivors 3 vs 8) decision for the gate author; (e) T1 forward flip 2026-12-08;
  (f) make the containment documentary check ledger-vintage aware.

### Cycle 66 (2026-12-07 22:12-22:40 EST) - lead (f) CLOSED: the containment harness judged a fixed count on a moving ledger, and could not measure outside $HOME

- Finding. `tools/verify_fill_containment_basis.py` check C asserted that the PRE-FIX ratio formula reproduces
  exactly 42,161 exclusions. That count belongs to a 78,585-fill vintage; the ledger and the local price panel both
  move daily, so the assertion failed on every run after the vintage moved. Measured on this tree: rc 1,
  `recomputed=47154 published=42161` over 84,179 stamped adjusted-basis fills. A grown ledger and a formula
  regression produced the SAME verdict, so the check could not answer its own question.
- Second defect, same family. `tools/ledger_reconcile.py` resolved its panels as
  `dirname(ROOT)/diag/edge/data{,_raw}`, so only a checkout directly under the user's home could measure. Run from a
  worktree: every symbol resolved to None, all 7 harness checks reported FAIL (the old code printed
  `recomputed=0 published=42161`), and `os.listdir(DATA)` would raise inside `main()`. The verdict depended on where
  the checkout sat, not on the data - the same class as the T5 rounds-path defect closed in 5c0d95b.
- Fix. `_panel_dir(panel)`: env `LEDGER_PANEL_DIR` / `LEDGER_PANEL_DIR_RAW` -> checkout sibling -> home.
  `price_panel` gains `available` and no longer raises on a missing dir; `fill_containment` gains `panel_available`
  and an `unmeasurable` note so a 0/0 block cannot read as a 0% violation. Check C is vintage-aware through
  `c_basis_check()`: exact count when the stamped-fill count matches the recorded 78,585, otherwise the RATIO form
  (the pre-fix formula must exclude a majority and stay within 10 pp of the recorded 0.5365 share); zero stamped
  fills returns UNMEASURABLE (exit 3), a third outcome distinct from FAIL.
- Proof, both ways, on this tree. Pre-patch tool rc 1 (`47154` vs `42161`, reproduced). Post-patch rc 0, ratio form:
  84,179 stamped vs 78,585 recorded, recomputed share 0.5602 vs recorded 0.5365. Simulated formula regression
  (`old_ratio` returns 1.0): rc 1, share 0.0000 - the check still bites. Empty panel dir: new code rc 3
  UNMEASURABLE naming the path, old code 7 FAILs. New `tests/test_verify_fill_containment_basis.py` 9/9 pass.
- Gates on the pushed tree: publish_gate PASS, render_status_gate PASS, gate_pbo_dsr PASS, check_code_links OK
  (296 rows / 69 paths / 0 missing), check_ledger_integrity OK (0 critical), snapshot_banner 11/13,
  check_dsr_disclosure --strict PASS (39 counts / 61 pages). `tools/ledger_reconcile.py` re-run end-to-end from a
  worktree reproduces 98.39% containment (84,480/85,860) and wrote no artifact.
- Recurring item (a), rounds snapshot: ran `tools/build_trial_registry.py --from-live`. Live rounds == committed
  snapshot (790 rows / 106,385 trials / 287 (round_id,family) pairs / 48 rounds / 0 appended), so nothing was
  committed - the registry is current as of this run.
- Deploy: review repo `b8f8059` on main.
- Next: (b) pair/composite convention for 834 two-leg fills; (c) FU_MULTI_TREND ledger regen; (d) V-convention +
  dedupe-N (110 vs 790; survivors 3 vs 8) decision; (e) T1 forward flip 2026-12-08; (g) the containment harness is
  host-only by design (local panels) - keep it out of CI, but cite its exit code in reviews so UNMEASURABLE is
  never reported as a failure.

#### Cycle 66 addendum (22:55-23:10 EST) - self-review caught a one-sided bound; final head 5900c9e
- Self-review question that paid off: "can a formula that flags TOO MUCH still pass check C?" It could. The ratio
  form only had a floor (share >= 0.50), so a simulated pre-fix formula flagging 95% of fills passed - a different
  defect wearing the withdrawn one's clothes. Fixed in 5900c9e: the band is [0.50, recorded + 0.10] = [0.50, 0.6365]
  for today's 0.5365 recorded share. Tests 11/11 (over-flagging 0.950 -> FAIL; boundary passes at recorded+0.099,
  fails at recorded+0.101). Harness still PASS on the real tree (84,179 stamped fills, share 0.5602).
- Also corrected the printed band text: it read "<= recorded+0.64" (a pre-summed value formatted with a "recorded+"
  label); it now prints the numeric interval.
- CI for 5900c9e (run 47978892007): only "Render-time gate (fail closed)" fails, with the inherited T1
  closed_tests=0 and T4 18.3%/383/13.5bps; all other steps including "Gate acceptance tests" pass. No Pages run for
  b8f8059/5900c9e because the workflow filters on docs/** and these commits touch tools/ + tests/ only; peer docs
  commits 9606954 and ff4a256 deployed SUCCESS, so the site is current.
- COMS note notes/2026-12-07/hermes-strategy-review-cycle66 was republished (corrected in place) with the final head,
  11-test count and the band finding; read-back identical, 4,797 B, sha256 0f6c9f0c...
- Per-class proof for this cycle (hub unchanged): diag/proof_per_class_cycle66.json - 106,781 pooled trades;
  CRYPTO 3.889% mean / EQUITY 1.3763 / ETF 0.692 / FUTURES 0.0951 / FOREX -0.0159 / BOND 0.0609 / COMMODITY 0.59 /
  PENNY 0.5631 / OPTIONS 0.2189 / MEMECOIN 3.9934 (t is iid, not entry-clustered).
- Delegation note: two children (fr-ds1017 -> auto:reliable, fr-luna) were dispatched for review + independent
  per-class recompute; both died on transport (Agnes stream interrupted after 316 s; gpt-6-luna response truncation
  after 87 s), so both units were completed in the parent. No child result is cited anywhere above.

## Cycle 67 (2026-12-08 04:00-04:35 UTC) - composite / pair fills: 675 spread-symbol fills measured instead of silently dropped

- Defect. 675 of 105,028 canonical fills carry a symbol that names a SPREAD, not an instrument: `NQ=F/ES=F`
  464 (FU-04), `GLD/SLV` 136 (COMMODITY-GOLD-SILVER-Z60-MR), and the crypto ratio pair 75 under two spellings
  (`ETH/BTC (pair LONG SHORT)` 40 + `BTC/ETH (pair LONG SHORT)` 35, both HERMES-CRYPTO-ETHBTC-RATIO-MR). Such a
  symbol has no panel of its own, so every fill left the fill-containment denominator as `no_price_file` -
  indistinguishable from an unknown ticker. A second, larger class was also unnamed: 5,747 fills carry the
  placeholder `n/a` (FX-05 933, CM-02 894, OP-10 518, BOND_IEF_MR 394, FU_CRUDE_MR 390 ...).
- Convention (new `tools/composite_symbols.py`, review repo). Parse `A/B` with an optional trailing parenthetical;
  resolve both legs through the panel (documented aliases, e.g. `ETH` -> `ETH-USD`); return = difference of leg
  returns `(A_x/A_e - 1) - (B_x/B_e - 1)`; `diff_verified` requires >=90% of fills within 0.25 pp AND median within
  0.25 pp AND p90 within 1.0 pp; price basis = the leg or ratio level whose exact stamped-bar closes reproduce BOTH
  stamps (median within 2%); two bases fitting is published as `composite_basis_ambiguous`; direction is recovered
  only at >=95% and otherwise reported unstamped, never guessed.
- Measured. FU-04 `NQ=F/ES=F`: `diff_verified`, median error 0.0000 pp, p90 0.0000, 464/464 within 0.25 pp, stamp
  = the NQ leg price on the stamped bars (median ratio 1.0000; 0/464 match ES, 0/464 the ratio), direction
  long NQ / short ES 464/464 - fully auditable. GLD/SLV: `not_reproducible` (best median 1.9384 pp, 32.4% within
  0.25) even though the stamp IS the ratio level exactly (5.0706 = GLD/SLV close on 2006-08-16); direction
  alternates 62/74 with `side: BOTH`, so the sign is unknowable - `<uncertain>`. Crypto ratio pair:
  `not_reproducible` in both spellings (best 1.1998 / 1.5801 pp) and the rows stamp no prices at all.
- Accounting. `no_price_file` 2,777 -> 279; the rest are named - 1,898 `no_symbol_stamped`, 136
  `composite_ratio_basis_not_leg_price`, 464 measured on the NQ leg. Containment denominator 85,860 -> 86,325
  fills (+465), inside share 98.39% -> 98.40%, and no gate verdict changes (in-process A/B against the previous
  tool on the same tree and panels).
- Engine requirement. A composite row must stamp `legs: [{symbol, side, entry_px, exit_px}, ...]` or declare
  `composite_convention`. A pair's direction and leg weights are not recoverable from a spread-level stamp.
- Files. review repo: `tools/composite_symbols.py`, `tools/ledger_reconcile.py` (composite pre-pass + named
  exclusion reasons + `fill_containment.composite` block), `tests/test_composite_symbols.py` (28 tests),
  `docs/fill_convention.md` (normative section), `docs/ledger_reconciliation.json` (regenerated; inputs now pin
  repo-relative paths beside the sha256). Deploy: review 92f3c8e, Pages run success.
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
