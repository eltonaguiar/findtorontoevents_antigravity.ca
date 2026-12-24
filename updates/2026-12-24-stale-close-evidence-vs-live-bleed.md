# Auto-shutdown monitor: stale close evidence must not hard-stop a live source

**Date:** 2026-12-24
**Run that exposed it:** `51611760049` (job `159549865272`, dispatch on `main` @ `5c6c9365b`)
**Files:** `tools/auto_shutdown_monitor.py`, `.github/workflows/auto-shutdown-monitor.yml`,
`tests/test_auto_shutdown_monitor_drawdown.py`

## What was broken

`RETIRE_AFTER_DAYS` (30) retires a source by **emit** age — `DATEDIFF(NOW(), MAX(created_at))`.
A `HARD_STOP` is computed from the last 100 **closes**. The two axes are independent, and the
run contains both directions of the mismatch:

| source | newest close | emit age | verdict before | why the verdict was wrong |
|---|---|---|---|---|
| `alpha_engine_fast` | 2026-05-25 (**213 d**) | 18 d | HARD_STOP | judged on a period that ended in May; never RETIRED because it keeps emitting |
| `ml_bg_system_f` | 2026-06-12 (**195 d**) | 0 d | DEMOTE_TO_PAPER | all 100 closes on a single day |
| `combined_confidence_strategy` | 2026-12-08 (16 d) | 2 d | HARD_STOP | the reason is a **−71.2 % close from 2026-07-11**, 166 days old; its worst close in the last 30 was −3 % |
| `alpha_engine` | 2026-12-24 (0 d) | 0 d | HARD_STOP | live; the verdict is correct and must keep failing the gate |

The workflow gate is `grep -q "HARD_STOP" /tmp/monitor_report.txt` → `exit 1`, so those first
two pinned the job red every night on evidence that could not change by waiting. No threshold
tweak fixes it: the sample has to be replaced by new closes, not more patience.

## What changed

1. **`STALE_EVIDENCE_DAYS = 21`** and a new verdict `STALE_EVIDENCE`, same contract as
   `RETIRED` applied to close age: every metric stays on the page as evidence, the row leaves
   the gate, and `Problems:` does not count it.
2. **The window scales with the sample's own cadence** — `max(21, 3 × mean spacing between
   closes)`. A 28-day-hold book can be trading today with a 28-day-old newest close; a flat
   21-day window would call that stale and hide a live bleed.
3. **Undated closes keep the verdict.** Staleness is a claim that needs a date behind it;
   letting a missing `closed_at` excuse a bleed would turn a data gap into a gate bypass.
4. **The single-trade catastrophe clause is now date-aware.** `worst trade ≤ −50 %` only
   hard-stops when **some** such loss is inside the staleness window, because a July −71 % cannot
   be stopped today. Deliberately "any catastrophe", not "the worst one": with two equal
   losses, picking by order would let an old −71 % mask a −71 % from yesterday (the first
   version of the fix had exactly that bug and the test caught it).
5. **The demotion reason says why** a catastrophe did not hard-stop
   (`worst trade -71% is 166 days old`), so the row does not read as if the gate missed it.
6. `days_since_close` is exported in the JSON on both branches; `STALE_EVIDENCE` sorts below
   `ALERT` and above `OK`; the workflow comment records the rationale next to the grep gate.

## Verification

```
python -m pytest tests/test_auto_shutdown_monitor_drawdown.py -q
51 passed
```

New tests pin the five decisions: a frozen cluster is `STALE_EVIDENCE` and not `HARD_STOP`;
the boundary is exactly `STALE_EVIDENCE_DAYS`; a slow book is judged on its own cadence and goes
stale only after missing three cycles; an aged catastrophe demotes instead of hard-stopping while
a current one still hard-stops with its date in the reason; undated closes keep the verdict; and a
stale row beside a live bleed yields exactly one `HARD_STOP` in stdout, so the grep gate still
fires on the source that is actually bleeding.

## Effect on the run that exposed it

Projecting the run's own reported numbers through the new rules (`/tmp/project.py`, not a
recomputation of the metrics):

| source | run said | new gate | why |
|---|---|---|---|
| `alpha_engine_fast` | HARD_STOP | **STALE_EVIDENCE** | newest close 213 d old |
| `combined_confidence_strategy` | HARD_STOP | **DEMOTE_TO_PAPER** | only catastrophe is 166 d old; Sharpe −1.98 |
| `ml_bg_system_f` | DEMOTE_TO_PAPER | **STALE_EVIDENCE** | all 100 closes on 2026-06-12 |
| `alpha_engine`, `QuanEngine`, `bond_scanner`, `etf_all_strategies`, `genome_mutation_lab` | HARD_STOP | HARD_STOP | live, current evidence |
| `luxalgo_filters`, `etf_scanner`, `fx_cot_extremes` | DEMOTE_TO_PAPER | DEMOTE_TO_PAPER | — |

`HARD_STOP` count: **7 → 5**.

## Not done here

The five remaining `HARD_STOP`s are **live, current** verdicts. Act on them at Stage 1
(caps/size/pause) or investigate at Stage 2 per `docs/STRATEGY_INVESTIGATION_BEFORE_KILL.md`;
`docs/GETTING_STARTED.md:171` forbids adding a source to `BLOCKED_SOURCE_SYSTEMS` before that
document's evidence bar. `etf_all_strategies` holds **142 open picks** at WR 3 %, so its exposure
is the urgent part: a block stops new entries, not the book already on. This change only stops the
gate from failing on evidence that predates the period it claims to describe.

Consequence to be explicit about: `auto-shutdown-monitor.yml` still exits 1 while those five live
`HARD_STOP`s exist, so the job stays red. That is the gate doing its job. Suppressing it would hide
the only surface that reports live risk; the fix for a red gate full of chronic names is to act on
the names, not to silence them.
