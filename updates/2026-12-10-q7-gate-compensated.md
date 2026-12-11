# Q7: a compensated swallow can now be declared, instead of being counted as a defect

## The false positive

After PR #1871 removed every `continue-on-error` and `|| echo` from `deals-refresh.yml`, Q7 still flagged all six of its
verification steps. The reason: each still contains

```bash
RESULT=$(curl -s --max-time 30 "https://…/deals.php?action=birthday") || true
```

Q7's detector is `continue-on-error` **or** `"|| true"` / `"|| :"` inside a gate-shaped step. That `|| true` is
**compensated** - if curl fails, `RESULT` is empty, the following `python3 -c` raises on `json.load("")` and the step exits
1. The step can fail; it just fails one line later than the detector looks.

Removing the `|| true` instead would be worse: with `set -e` a transient curl failure would abort before the error message
that says which endpoint failed.

## What this adds

An inline acknowledgement, checked by the rule and visible in the report:

```yaml
run: |
  # gate-compensated: curl || true is network-only; an empty or non-JSON body fails json.load and exits 1
  RESULT=$(curl -s …) || true
  echo "$RESULT" | python3 -c "import json,sys; json.load(sys.stdin)"
```

- `q7_silent_failure` skips a step whose `run` contains `gate-compensated:` and records it in
  `acknowledged_gate_steps` instead.
- The report gains `q7_acknowledged` - so the acknowledgement is **reported**, not silently subtracted. A rule that let
  authors delete findings with a comment would be the "gate that cannot fail" problem in a new costume.

## Result

| | before | after |
|---|---|---|
| Q7 findings | **27** | **21** |
| acknowledged | - | **6** |
| blocking violations | 34 | **28** |

## Verification

- Self-test pins both directions: an **unacknowledged** swallow in a gate-shaped step still fires; an **acknowledged** one
  is silent *and* counted (`q7_acknowledged == 1` on the fixture).
- `--check` against the **pre-change** baseline returned `0 NEW blocking violation(s) of 28 total`, so tightening
  34 → 28 masks nothing.
- The six acknowledgements are truthful: all six steps now exit non-zero on an empty body, verified by the
  `deals-refresh` dispatch in run `48464153603` after PR #1871.

## The remaining 21

They are not compensated and were not touched. They are the worklist: `A/B Analysis + Zero-PnL Audit` (2),
`Cross-System Signal Aggregator`, `Daily Miracle DayTrades`, `Daily Picks Snapshot` (3), `DB Sync` (1),
`Deploy Battleground to FTP`, `Deploy FindCryptoPairs to FTP`, `Live Trading Monitor`, `Meme Coin Scanner v2`,
`Meta-Strategy Permutation Engine` (2), `Multi-Asset Copytrader Scanner v2`, `Pick Data Quality Gate`, `SEC EDGAR`,
`Sports Betting Odds Refresh` (2), and two `torontoevent.net` deploys. Each needs the same treatment as
`deals-refresh`: read what the step actually asserts, then remove the mask and validate with a run.
