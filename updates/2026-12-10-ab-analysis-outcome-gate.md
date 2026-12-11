# `A/B Analysis + Zero-PnL Audit`: a DSR gate that printed FAIL into a green run

## What the run actually said

Run `48319803457` (workflow_dispatch, success, every step green). Two steps inside it:

```
step 11  Verify all Tier-2 winners DB vs dashboard PF/WR/n
  # verify_system_pf: targets=1
  #   auditing copy_trader_clones ...
      DB_MISSING                db_pf=None  dash_pf=3.39
  # verdict counts: {'DB_MISSING': 1}

step 12  Run CT=F friction-adjusted ROR MC + DSR gate
  # RAW SR=-0.2328 DSR=0.0
  # ADJ SR=-0.2361 DSR=0.0
  # GATE: FAIL (need DSR>=0.85)
```

The dashboard publishes a profit factor of **3.39** for `copy_trader_clones` that the database cannot
corroborate (`db_pf=None`), and the deflated-Sharpe gate concludes **FAIL with DSR 0.0** on a negative
Sharpe. Both were reported as success.

## Why the mask is not the whole story

`continue-on-error: true` plus `|| echo "... non-fatal"` is layer one. Layer two is in
`tools/cot_step7_friction_adjusted_mc.py` itself: it computes `overall_gate`, prints it, and **returns 0**.
Its only `sys.exit` calls are argument/input guards. A gate whose exit status does not encode its verdict
cannot fail any CI, masked or not.

## Why the steps were not simply un-masked

Dropping `continue-on-error` would make a failed producer skip `Commit results`, so a transient failure
would silently stop the daily data refresh - a worse outcome than a stale-but-known state. The masks stay;
failure semantics are restored **after** the commit.

## What shipped

One aggregator step, last in the job, `if: always()`:

```yaml
- name: "Gate: step outcomes and gate verdicts"
  if: always()
  env:
    O_ZERO_PNL: ${{ steps.zero_pnl.outcome }}
    ...
  run: python3 - <<'PY'  # exits 1 if any outcome != success; surfaces both verdict files
```

- **A crash now reds the run** - the step's pre-mask `outcome` is read, exactly as `multi-asset-scanner.yml`
  already does.
- **A measured negative verdict is surfaced, not hidden**: `::warning title=PF verification: DB row missing`
  and `::warning title=CT=F DSR gate: verdict FAIL (no edge)`, and both JSON payloads are embedded in the job
  summary. Reporting "no edge" as a build break would train everyone to ignore a permanently red workflow; the
  honest distinction is *the gate ran and said no* versus *the gate did not run*.

## Q7 learns the pattern

Q7 flagged the masks because it could not see the reader. It now collects, per job, every
`steps.<id>.outcome|conclusion` reference and treats a masked step whose id is read as **outcome-compensated**
- reported as `q7_outcome_compensated`, never silently subtracted.

Three findings cleared, all verified individually:

| workflow | why it is legitimate |
|---|---|
| `A/B Analysis + Zero-PnL Audit` (2) | the new aggregator reads both ids |
| `Multi-Asset Scanner` (1) | `id: quality` + `continue-on-error`, then "Fail if any scanner step failed" reads `steps.quality.outcome` - the pattern ruled on in wakeup #281 |

| | before | after |
|---|---|---|
| Q7 findings | 18 | **15** |
| outcome-compensated | - | **3** |
| blocking violations | 25 | **22** |
| aggregate score | 97.1 | **97.3** |

`--check` against the pre-change baseline returned `0 NEW blocking violation(s) of 25 total` before the
baseline was regenerated 25 -> 22.

## Validation

The aggregator's script was extracted and executed locally against three scenarios: all-success -> rc 0 with
both verdict warnings; one step `failure` -> rc 1 with `::error ... concluded 'failure' - its output for today
is missing`; and the summary table renders all seven steps. Two self-test pins cover the new Q7 branch: an
outcome-reader fixture is not a silent gate (and is counted), an unread masked step still is.
