# Strategy review fixes - 2026-12-07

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
