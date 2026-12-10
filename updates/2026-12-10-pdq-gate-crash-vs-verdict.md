# `Pick Data Quality Gate`: a crash and a verdict were the same thing

## The state

The gate is deliberately **non-blocking**: measured `missing_provenance_pct 90.6` against a `30.0` cap, so enforcing it
would red the scheduled run every day. `PICK_QUALITY_ENFORCE=1` exists to flip that once the baseline is fixed, and the
report step annotates the verdict honestly.

But the step carried `continue-on-error: true`, which meant one thing was indistinguishable from another:

- the gate **ran** and reported FAIL, or
- the gate **crashed** and reported nothing.

Both produced a green run with `rc=1` in `$GITHUB_OUTPUT`. A crash is not a verdict.

## Fix

`continue-on-error` removed, and the step itself decides:

```bash
python tools/pick_data_quality_gate.py > /tmp/pdq.log 2>&1
rc=$?
cat /tmp/pdq.log
echo "rc=$rc" >> "$GITHUB_OUTPUT"
if ! grep -q '"checks"' /tmp/pdq.log; then
  echo "::error title=pick-data-quality-gate::the gate produced no verdict (rc=$rc) - it crashed instead of reporting"
  exit 1
fi
```

A verdict run always prints the JSON report, which carries a `"checks"` array. Its presence means the gate did its job,
whatever it concluded - so the verdict stays non-blocking and the report step still annotates it. Its absence means the
gate never got that far, and that fails the run.

## Verified (stub gate, three shapes)

| stub behaviour | step exit | `rc` output |
|---|---|---|
| prints JSON with `checks`, exits 1 (verdict FAIL) | **0** | `rc=1` |
| prints JSON with `checks`, exits 0 (verdict PASS) | 0 | `rc=0` |
| raises, prints a traceback, no JSON | **1** + `::error ... the gate produced no verdict` | `rc=1` |

## Why this matters beyond one workflow

This is the fourth variant of the same principle found in this audit: **a gate must be able to distinguish "I checked and
the answer is no" from "I could not check"**. The others were `cot_step7_friction_adjusted_mc`, whose module had no
`sys.exit` at all; `autopoietic_monitor`, the same; and the four deploy verifiers that printed status codes and exited 0.

## Corpus effect

| | before | after |
|---|---|---|
| Q7 findings | 6 | **5** |
| blocking violations | 13 | **12** |
| aggregate score | 97.7 | 97.7 |
