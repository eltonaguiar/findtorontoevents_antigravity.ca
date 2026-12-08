# `battleground/export_top_picks.py`: feed hygiene silently bypassed on every run

**Date:** 2026-12-08
**Issues:** #1564 (third defect in the `baby-strat-forward-paper.yml` family)
**Files:** `battleground/export_top_picks.py`

## How it surfaced

Re-auditing `baby-strat-forward-paper.yml` after #1611, because the first pass had
cleared that workflow's four flagged lines. Sweeping *every* script the workflow
invokes for repo-root imports without a `sys.path` bootstrap turned up one
remaining file:

```
battleground/export_top_picks.py   sys.path_lines=0   repo_root_imports=1
```

```python
# line 391
try:
    from alpha_engine.feed_hygiene import sanitize_active_picks
except ImportError:
    sanitize_active_picks = lambda picks, label="": picks
```

In script mode `sys.path[0]` is `battleground/`, so the import always raised
`ModuleNotFoundError`, the `except` substituted a **pass-through lambda**, and the
export published active picks with **no hygiene at all** — closed picks, duplicates,
dead symbols, and audit3-denylisted cells included. The step is invoked as
`python battleground/export_top_picks.py || echo "Baby picks export skipped (non-fatal)"`,
so it never said anything either.

Reproduced exactly:

```
$ python3 -c "import sys; sys.path[0]='<repo>/battleground'; from alpha_engine.feed_hygiene import sanitize_active_picks"
ModuleNotFoundError: No module named 'alpha_engine'
```

## What the fix had to get past first

Adding the import alone changed the output from 1 active pick to **0**, so the
rejection had to be identified rather than accepted. It is not `is_blocked_pick`,
not the FX kill switch, not the commodity switch, not the Polymarket volume filter:
a line tracer on `is_valid_active_pick` showed the exit at `feed_hygiene.py:207`,
the audit3 denylist branch. The reason:

```
audit3 KILL: CRYPTO (class aggregate) - n=7580 net=-0.3206%/trade (harm q=None)
  — class gate: this cell is not CANDIDATE/PROVEN_T2, so it may not emit inside a
  killed class (paper picks are exempt)
```

The trap: `denied_reason()` returns `""` unless `asset_class` is present, and
`validate_pick_schema()` is what adds `asset_class: CRYPTO`. The same pick is valid
before that step and invalid after, which is why the first probe looked clean.

The class gate exempts picks marked `paper_only`/`paper_trade`
(`audit3_denylist.py:238`, `AUDIT3_CLASS_GATE_ALLOW_PAPER` defaults on "so that
measurement continues"). These exports **are** paper — `baby_strats_dashboard.json`
rows with `status == "paper_trading"`, measured forward — but the exporter never
said so, so audit3 treated them as live emission candidates and blocked the class.

## Changes

1. `sys.path` bootstrap at the top of `battleground/export_top_picks.py`, using the
   `REPO_ROOT` the file already computed (repo convention: same pattern as
   `update_forward_matches.py`, `seed_paper_fasttrack.py`).
2. `paper_trade: True` on exported active picks, with a comment explaining the class
   gate. Deliberately **not** `paper_only`: that field also trips
   `feed_hygiene.is_research`, which exempts `entry_price <= 0`, and these picks must
   keep failing that check.

## Verification

```
$ python3 battleground/export_top_picks.py
[baby_battleground] Strategies passing gates (WR>=55.0%, trades>=20): 1
[baby_battleground] Wrote 1 active picks -> .../active_picks.json
```

Hygiene now actually runs. Controls on the real pick with `paper_trade: True`:

| case | result |
|---|---|
| paper pick inside killed CRYPTO class | survives (1) — class exemption, as designed |
| `entry_price = 0` | rejected (0) — rule still enforced, unlike `paper_only` |
| `status = CLOSED` | rejected (0) |
| duplicated pick | rejected (1) |

Before the fix the same export wrote its picks through the pass-through lambda, so
none of those four could ever have been filtered. Output count is unchanged today
(1 pick, which is genuinely valid); what changed is that the gates now apply.

Generated artefacts touched by the local runs (`battleground/data/closed_picks.json`,
`alpha_engine/data/audit3_denylist_hits.jsonl`) were restored; `active_picks.json` is
gitignored. Only the one source file is in this change.

## Regression tests

`tests/test_script_mode_imports.py` (3 tests). Each one executes the script module
in a subprocess with `sys.path[0]` forced to the script's own directory — the same
condition `python <script>` creates — and asserts the property the fix adds:

- `export_top_picks.py` leaves the repo root on `sys.path`, and the real
  `alpha_engine.feed_hygiene.sanitize_active_picks` resolves in that process (not a
  local shim — a lambda has the same call signature, so a callable check is not
  enough).
- `generate_baby_strats_dashboard.py` does the same, and `EARLY_HATCH` resolves to
  an `EarlyHatchCriteria` instance.

**Both tests were proven to fail without the fix** rather than assumed to:
removing each `sys.path` bootstrap in turn fails the corresponding test
(`2 failed, 1 passed`, then `1 failed, 2 passed` after the second is removed), and
restoring the bootstrap returns `3 passed`. The first attempt at these tests was
wrong — it imported the *target package* directly, which cannot prove anything
about a script's own path setup — which is why they were rewritten to execute the
script.

## Caveats for review

- `paper_trade: True` is now present in `battleground/data/active_picks.json`, which
  FC-PRO and the dashboard read. Any consumer that filters on paper status will start
  treating these as paper — which is what they are, but it is a visible change.
- The audit3 class gate is still blocking CRYPTO as a class (−0.32%/trade over 7,580
  trades). This change exempts *paper measurement* from that gate; it does not argue
  the class is healthy.
- Nothing notifies anyone when the next `baby-strat-forward-paper` run finishes
  (cron `25 * * * *`). Confirm via the run log for the step
  "Export qualifying baby picks for FC-PRO".
