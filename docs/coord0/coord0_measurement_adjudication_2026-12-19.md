# COORD-0 Measurement-Integrity Adjudication

As of: 2026-12-19 23:59:59 EST
Author: Hermes (SubQ Savant session), for the COORD-0 measurement program
Status: advisory. Nothing here promotes a strategy or changes a gate.

## Scope

Review of the COORD-0 spec and its follow-up addendum, plus adjudication of a
COORD-0 v2 execution report produced in another session. Claims were checked
against this machine's artifacts where possible. Anything not checkable is
labelled UNVERIFIED rather than repeated as fact.

## Verified locally

1. Terminal rows with NULL pnl block the admission gate.
   `tools/loop_preflight.py` reports 12,071 terminal rows with NULL pnl
   (cap 200) and a 73 percent 7-day duplicate rate (cap 45 percent).
   11,852 of them are TIME_EXIT rows that carry both entry and exit prices
   but no computed pnl. The data exists; the write is missing.

2. Three PBO bars coexist in the estate.
   - TESTING_PROTOCOL.MD (repo root, declared single source of truth): PBO <= 0.05
   - audit_dashboard/data/validation_gate_by_class.json: max_pbo 0.2
   - lane gate in code: 0.55
   An incidents feed entry records "All strategies fail PBO threshold
   (PBO > 0.20) across ALL asset classes".

3. The money-ready board rejects overall.
   validation_gate_by_class.json (2026-12-19) overall verdict: reject.
   Closest class CRYPTO H-119: n=444, PF 1.2881, DSR 0.5206, maxDD 0.5226,
   annual Sharpe -0.1066, ruin probability 0.5415 - fails the DSR 0.95 bar.

4. Forward observations are contaminated.
   reports/forward_observations.jsonl: 482 of 482 rows have created_at
   AFTER closed_at, with fees = 0 and funding = 0; max absolute
   gross_mismatch_pp is 45.6. These rows are backfilled history, not forward
   marks. Clean active forward marks: 0.

5. Cash hurdle documentation drift.
   Five local fred_dgs3mo.csv copies all end 2026-12-09 4.38 / 2026-12-10 4.36,
   while docs cite 3.5 to 3.58 percent.

6. H-324 has no representation on disk.
   No references in the FTE checkout's docs, state, reports or alpha_engine,
   and no forward_slots.json or forward_registry.json exists. Unless it lives
   only in the workbook it is VOID / UNREGISTERED.

7. Uncommitted work in C:/Users/zerou/repo is not mine to revert.
   - alpha_engine/basis_carry.py: a 261-line diff that REMOVES the DeFiLlama
     yield double count (yield becomes an opportunity-cost hurdle, never added
     to returns) and restricts the universe to BTC/ETH maker-only.
   - tools/hc_gates_python.py: confidenceMax changed 0.90 -> 0.80 with no
     owner approval recorded.

8. Existing P0 plumbing exists as branches; do not rebuild it.
   pi/h229-forward-ledger-provenance (f951cad067), pi/p01-pessimistic-fill,
   pi/data-quality-digest, plus wt_pr1646_*.patch files (intrabar SHORT pnl
   sign, TIME_EXIT, backfill quarantine).

## UNVERIFIED (not used in any verdict)

- Workbook figures: LIVE PICKS vs FORWARD row counts (86 vs 85), 26
  retroactive closes, 47.7 percent class misclassification, #REF spills.
- audit3 ledger row drop (-1,625) and 36,059 ghost rows. The local
  db_health.json has no ghost-row field, so it cannot be checked here.
- audit4 headline counts (0/10 money-ready, 8,305/16,525 scored, class DSRs
  with N=6). audit4 is a web surface not reachable from this session.
- The COORD-0 v2 toolkit itself. The report says it lives in /home/user on a
  Linux sandbox; /home/user exists here but has no deliverables directory, so
  the files are out of reach and their claims are self-reports.

## Proposed governance decisions (owner sign-off required)

1. Quarantine backfilled forward rows (backfilled = 1) so they can never
   promote anything.
2. Revert Slot 5 to its frozen baseline, or supersede it with a dated
   addendum. An in-place mutation of a frozen preregistration is not allowed.
3. Declare one PBO bar per decision: <= 0.20 for eligibility, <= 0.05 for
   promotion; retire the 0.55 lane gate.
4. Lock the DSR trial count N at the max-charged values (658 for five classes,
   490 commodity) until an estate-union N is verified.
5. Adopt N_eff and t_cluster as mandatory scorecard columns.

## Next actions

- Re-run loop_preflight after the resolver P0 branch lands and compare the
  NULL-pnl count.
- Build the W1-W5 reconciliation toolkit locally (SQLite, stdlib only) from
  the local ledger, since the /home/user copy is unreachable.
- Assemble the State Reconciliation Memo with per-class canonical n from
  trading_picks, dashboard_data.json and validation_gate_by_class.json.

## Method note

Subagent and peer-session reports are self-reports. Each load-bearing claim
was checked against a local artifact before being repeated; claims that could
not be checked are listed as UNVERIFIED with the reason.
