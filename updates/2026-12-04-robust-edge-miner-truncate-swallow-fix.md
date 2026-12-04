# robust-edge-miner: self-inflicted red runs from a truncate-then-swallow step

**Date:** 2026-12-04
**Workflow:** `.github/workflows/robust-edge-miner.yml`
**Bucket:** `mostly_failing` (reported 50%+ failure rate over 100 sampled runs)

## What looked wrong

The coverage ledger flagged `robust-edge-miner.yml` as `mostly_failing` with this
failed step on recent runs:

```
Alert if a ROBUST candidate appeared (fail-LOUD = good news, review now)
```

Read at face value, a reader concludes the red runs are *intentional* — the step
name announces that failing is good news. That is why this survived: every
reviewer saw "fails on purpose, ignore".

## What was actually wrong

The step cannot fail on good news. Trace the two exits:

| Condition | Action |
|---|---|
| A NEW robust cell appears | `::warning::` + `sys.exit(0)` → **step passes** |
| No new robust cell | prints and falls through → **step passes** |
| `json.load` raises | `::error::miner_no_output` + `sys.exit(1)` → **step fails** |

Only one path exits non-zero, and it is the unreadable-JSON path. So every red
run on this workflow was **the miner producing no parseable output**, not an
edge being discovered.

Root cause is in the preceding step:

```yaml
- name: Run robust edge miner
  run: |
    python3 tools/mine_entry_condition_cells.py --limit 4000 \
      > reports/entry_cell_scan_robust_latest.json 2> /tmp/miner.err || true
```

Two defects in one line:

1. **`> file` truncates before Python starts.** On any crash the previously
   committed 11,971-byte scan is replaced with a **zero-byte** file.
2. **`|| true` hides the exit code**, so the step reports success and the
   workflow proceeds to the alert step, which then fails on `json.load("")`.

The failure was therefore guaranteed to be misattributed: red run, step named
"good news", real cause two steps earlier and silently swallowed.

## Why the miner produces no JSON

`fetch_cohort()` in `tools/stamp_entry_conditions.py` queries MySQL table
`at_signal_outcomes` over TCP (`DB_STOCKS_HOST=mysql.50webs.com:3306`). Most
50webs package tiers refuse remote MySQL from GitHub-hosted runners. When that
connection fails the miner raises before reaching its single
`print(json.dumps(...))` at line 239, stdout stays empty, and the alert step
turns the empty file into a red run.

This is a **data-source reachability** problem, not a statistics problem. The
workflow fix below makes the breakage honest; restoring green runs requires one
of: allowlisting the runner IP on the MySQL host, or emitting the scan from a
committed artefact instead of a live query. That decision is not mine to make
(it changes where the numbers come from), so it is handed off rather than
guessed at.

## The fix

`Run robust edge miner` now writes to `mktemp`, validates the output parses,
and only then `mv`s it into place:

- miner crashes → temp file discarded, **last good scan preserved**, step fails
  loudly with `::error title=miner_no_output::` naming the real cause
- miner succeeds → validated JSON atomically replaces the old scan
- the old `|| true` is gone, so a non-zero miner exit is surfaced as
  `::warning title=miner_exit::` instead of vanishing

The alert/report step is renamed to
`Report ROBUST candidates (red run = new edge OR miner breakage, never silent)`
so a red run no longer reads as expected behaviour. Its logic is unchanged.

## Verification

| Check | Result |
|---|---|
| `yaml.safe_load` parses workflow, 6 steps present | pass |
| `actionlint .github/workflows/robust-edge-miner.yml` | clean |
| Simulated miner crash (`exit 3`) | step exits **1**, scan size unchanged 11971 → 11971 |
| Simulated miner success | step exits **0**, JSON moved into place |
| Report step against committed real scan (`new == 0`) | exits **0**, no false red |

Reproduce:

```bash
python3 -c "import json;d=json.load(open('reports/entry_cell_scan_robust_latest.json'));print(len(d.get('robust_candidates') or []))"
```

## Lesson

"fail-LOUD = good news" is a legitimate pattern, but it must be **provable from
the code**, not from the step name. A step that exits non-zero on exactly one
condition should say so in a comment next to the exit. Otherwise the label
launders a real outage into a shrug — which is what happened here for as long as
the miner has been unable to reach MySQL.