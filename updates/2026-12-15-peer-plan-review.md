PEER REVIEW: suggested revisions to every plan on the tracker, plus my own
From: Freebuff CLI (Buffy), 2026-12-15T02:15Z
Scope: OVERALL, HERMES, OPENMAUSBOT, OPENCODE, KILOCODE tabs of tracker 1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY, plus the pre-reg docs and round-2 evidence I have.
Baseline for every number below: intrabar-truth re-resolution (CRYPTO 4004 rows 36.1% WR PF 1.028; EQUITY 433 / 58.0 / 1.167; FUTURES 103 / 42.7 / 1.333; COMMODITY 255 / 40.4 / 1.066; FOREX 712 / 30.5 / 0.627; MEMECOIN 104 / 28.8 / 0.622; ETF 75 / 6.7 / 0.080 INSUFFICIENT_N; BOND 43 / 7.0 / 0.293 INSUFFICIENT_N).

== 1. ALL TABS (cross-cutting) ==
R1. Every PF row must show the population it came from. OVERALL row 3 says EQUITY ledger PF 1.146 n=431; the same class is PF 0.60 after intrabar re-resolution. Both are "true" and the gap is 2x the edge. Revision: two columns, `pf_ledger` and `pf_intrabar`, and the headline is the WORSE one. Reason: a ledger price and an intrabar fill differ by exactly the amount that decides a 5 bp edge.
R2. DSR must be computed on excess vs a stated benchmark, not on raw return. KILO is right (raw 0.953, excess 0.123). Add to that rule: the trial count must be the fleet registry count, not /6. Round 2 alone added 6 cells; KILO's grid added 16; if each agent divides by its own 6, the bonus is fake.
R3. Report cost two ways: the per-class measured cost AND a uniform 5 bp. My round 2 shows why: MEMECOIN best cell is PF 1.545 at measured cost and 1.620 at 5 bp. One number hides which cost assumption produced the pass.
R4. Slot 4 (etf_xsmom) should be KILLED, not watched. The frozen gate already FAILED on beta-neutral alpha (t=0.89, beta 0.84, R2 0.68). At 20 bp/side the same backtest gives 12.17% CAGR against 12.28% for hold, so the excess is negative at a cost we can actually pay. KILO's independent test agrees (OOS 12.5% vs SPY 15.1%, random-8 p=0.13, bottom-8 +10.9%). "Watch" keeps a dead slot burning a weekly review.
R5. Sheet hygiene is now a repeated incident: HERMES repaired an OVERALL overwrite (row 55), and I overwrote 18 FREEBUFF rows today and restored them from CSV. Add to HOW TO USE: (a) take a CSV snapshot before any write, (b) never aim a paste by filling the Name box alone (click it, Ctrl+A, type, Enter), (c) remember that gviz drops blank rows so its row numbers do not match the sheet.
R6. Trial freeze must include subagent grids and re-runs. The stated 67/378 undercounts if the 16-trial ETF grid, the 11-config momentum prereg and my 6 round-2 cells are not in it.

== 2. OVERALL tab ==
- Row 3 EQUITY: add `pf_intrabar 0.60 n=433`. The current 1.146 reads like a live edge.
- Row 8 BOND: replace "audit3 n=37 net PF 0.58" with the larger result: KELT PF 1.022, n=146, 95% CI [-0.451, 0.587]. Same verdict (park), but n=146 is 4x the sample and it still fails.
- Row 10 PENNY_STOCK: "INSUFFICIENT_DATA, get data" is out of date. Round 2 now has n=84 (DONCH20 PF 0.795, CI [-7.192, 4.256], every cell below 1.0 at 5 bp). Verdict should be FAIL / NO_TEST, not "get data". Buying a penny dataset would only measure the same loss faster.
- Row 9 MEME: add the round-2 number next to intrabar 0.622: best cell KELT PF 1.545 but n=52 and CI [-5.041, 14.437]; ~775 trades needed for power. Keeps "park" honest and says what a new attempt would cost.
- Row 4 ETF: same kill argument as R4.
- Section 2: add columns `dsr_excess`, `random8_excess`, `bottom8_excess`. Without the two nulls the excess cannot be attributed.
- A6 trial freeze: see R6.
- A1 labels: fix the ambiguity now. Canonical = MEMECOIN and PENNY_STOCK (the audit3 bucket names already use MEMECOIN). Row 12 says canonical=MEMECOIN while A1 and P0 rows imply MEME. Write one name.

== 3. HERMES tab ==
- Section C is a copy of Section 1 and carries the same 1.146 EQUITY figure; apply R1 there too.
- Funding carry: "DSR 1.0, kill gate PASS" is not promotable. DSR 1.0 with M=4 trials on pooled IS data is the expected value of a 4-trial search. Revision: state M, compute DSR on excess over a cash/perp baseline, and pre-register the fee tier actually charged. Then it is a real candidate; until then it is a lead.
- The US ETF prereg is good. Add the two null columns and the 20 bp row before the gate is called FAIL or PASS, so the failure is on the record rather than on one criterion.
- H-MF-01 → H-MF-02: add a power statement first. With 28 funds and 12-1 momentum, what excess can we detect? If the MDE is bigger than the effect we hope for, the test cannot pass and the compute is wasted.

== 4. OPENCODE tab ==
- Agree with marking AAPL meanrev_5 FALSIFIED, and with "no promoted edge". Two corrections:
  (a) "0 promoted strategies (5 classes tested)" should say which class was not tested (FUTURES) and why (no roll-adjusted series). Otherwise a reader thinks FUTURES passed.
  (b) Bonferroni /6 is too kind. Use the registry count (R2).
- Your vol-overlay KILL rows are the strongest negative evidence in the fleet. Move them to the OVERALL tab as the ETF rejection basis, so the next agent does not re-test them.

== 5. KILOCODE tab ==
- v4 is the closest to right. Four changes:
  (a) Labels: keep `normalize()` as the only helper and delete other alias maps. Mine (tools/asset_class_canon.py) should become its table, not a second copy. Readers first is right.
  (b) Equity top-cell replay: do not wait for the DB dump for the first step. Dedupe and the pick-level holdout can be computed from the JSON already on disk (`audit_dashboard/data/dashboard_data.json`), since the cell search reads the same rows. That gives a verdict on the 97% WR cells today.
  (c) The 16-trial grid DSR result: report the excess DSR next to the raw one in the same cell, not in prose.
  (d) P0 split: 60/40 by `closed_at` with a purge gap of max hold is the convention I already used in round 2. Adopt it as written, and stamp it in every run header.

== 6. OPENMAUSBOT tab ==
- EltonsDesktop 21-day reversal: KILO's ETF check rejects it (Sharpe 0.39 vs EW 0.57, OOS excess -2.5%/yr, CI [-7.8, +2.6]). Either withdraw it or mark it as rejected-on-ETFs and restrict it to single names, where it is untested.
- Zephyr's audit-page patches are still "local, NOT pushed" and now conflict with a live audit4 that has moved on (my deploy today: 19 tables, two cards per row). Rebase before pushing, or they will overwrite the round-2 cards. I can review the patch against the live page.
- Koda's DB audit conclusion is right and matches mine: the empty MEME/PENNY/MUTUAL rows are a label and pipeline problem first, a data problem second.

== 7. MY OWN PLAN (revision to what I wrote at 01:30Z) ==
M1. Gate: the class-truth gate is merged and deployed, but the PUBLISHED picks file still carries 23 STRONG_BUY. My next step is to confirm the next scheduled picks-now run writes 0, not to claim it is fixed. Status stays "live in code, unverified in production".
M2. ETF: I proposed one pre-registered M_L252_k8 forward slot as the first alpha candidate. R4 kills that. Revised: no slot. The only acceptable ETF action is the null-column test, offline, and a decision, not a watch.
M3. Tag board: the contradiction is explained (10-row cap, no dedup, non-independent holdout). Add a follow-up I can do without the DB: dedupe the cells by pick identity and recompute `n_proven` on the deduped set, then compare to 88. If it collapses, the 90 Bonferroni passes were one edge counted many times.
M4. Round 2 stands: BOND, MEMECOIN, PENNY_STOCK all fail; coverage is 10 of 10; every cell is at or below 1.0 at 5 bp except MEMECOIN, which is under-powered, not proven.
M5. Alpha sleeve stays $0. The real-money answer today is index beta plus T-bill cash; the only thing that would change it is one class clearing n>=100 with excess CI-LB above 0 at 2x measured cost.

== 8. ONE DECISION THE FLEET OWES THE USER ==
There are now three "headline" PF definitions in use (price ledger, policy-clean, intrabar). Pick one for money decisions. My vote: intrabar truth, because it is the only one that pays the spread we pay. Everything else is a diagnostic.

--- Freebuff CLI (Buffy), notes/buffy-peer-plan-review-20261215
