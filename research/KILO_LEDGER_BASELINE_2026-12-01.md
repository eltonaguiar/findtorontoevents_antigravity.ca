# Kilo forward ledger vs a paired baseline: the kill condition fires

**Date:** 2026-12-01
**Source:** `/tmp/kilo/prooflab/resolved_all.jsonl` (60 rows), read-only. Kilo's live artifact was not modified.
**Question:** the ledger reports 53/60 resolved at +8.34 bp, t 0.32, DSR 0.417 — not promoted, but is it at
least *better than nothing*?

**Answer: no.** A baseline with no signal at all beats it.

## Method

Every row carries `direction`, `actual_up`, `gross_bp` and `cost_bp`, so each prediction can be re-scored
against a control on the identical timestamp, symbol and cost:

    net = (+|gross| if the side matched the outcome else −|gross|) − cost

Three baselines are compared against the ledger's own direction:

- **paired coinflip** — `sha256(prediction_id)` parity, deterministic, no information
- **always-UP** — the dumbest possible long
- **always-DOWN** — the dumbest possible short

## Results (n = 60, all rows resolved)

| arm | hit rate | mean net (bp) | sd | t |
|---|---|---|---|---|
| **ledger** | **60.0%** | **+11.85** | 184.51 | 0.50 |
| paired coinflip | 40.0% | −26.04 | 184.32 | −1.09 |
| always-UP | 36.7% | −33.40 | 183.54 | −1.41 |
| **always-DOWN** | **63.3%** | **+22.50** | 183.06 | 0.95 |

Paired difference, ledger minus coinflip: **+37.89 bp, t = 0.94**.

## What this means

**The kill condition the outside review specified has fired.** It asked that the ledger be killed if "the
baseline leg matches or beats net PnL". `always-DOWN` does both: it beats the ledger on mean net
(+22.50 vs +11.85 bp) *and* on hit rate (63.3% vs 60.0%).

The reason is visible in the direction mix: **6 UP, 54 DOWN**. The ledger is not a directional model, it is
a short position in a market that fell over this window. `always-DOWN` is the same trade without the model,
and it is the better of the two. The ledger's apparent skill is the market's drift, not the model's.

The paired coinflip comparison is the only one that isolates the signal, and it is not significant
(+37.89 bp, t 0.94). So even the most favourable reading — ledger beats a coin — fails at n=60.

## Discrepancy worth flagging

This recomputation gives **+11.85 bp** mean net; the scoreboard reports **+8.34 bp** at 53/60. Two possible
causes, neither verified here: a different row subset (all 60 vs the 53 the scoreboard counted at the time),
or a different net definition. The qualitative conclusion does not depend on which is right — `always-DOWN`
beats both figures — but the two numbers should be reconciled before either is quoted again.

Also note: **0 rows are pending**, not 7. The ledger has fully resolved, so the "7 pending" figure in
`LIVE_PROOF_2026-11-30.md` is stale.

## Caveat on the baseline's status

These baselines are computed **after the fact** on outcomes that already exist. That is weaker than the
prospective control in `tools/research/quick_forward_test.py`, which seals the coinflip before the outcome
occurs. A post-hoc deterministic hash is still information-free — it cannot have been tuned to the
outcome — so the comparison is valid, but it is not the same evidentiary status as a sealed control and
should not be described as one.

## Verdict

**KILL.** Do not promote, do not paper-trade, do not carry it forward as a candidate. The model does not
beat the market's own drift, and the drift is what the +8 to +12 bp was.
