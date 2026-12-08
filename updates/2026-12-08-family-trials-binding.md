# One denominator, two derivations, now bound together

**Date:** 2026-12-08
**Card:** t_8ead240a (evidence: `docs/review_2026-12-08/correction_fte_renderer_adds_retired_back.json`, card t_0e9d498d comment 255, issue #1551 comment 7515557574)

## What was broken

`docs/strategy_hub/kyt_preregistrations.json` publishes each family's Bonferroni
denominator in `multiple_testing.family_trials` (z_fade 5, kyt_breakout 4). People and
gates read that field. No Python read it: `grep family_trials` over every `.py` returned
zero hits. `tools/hub_prereg_forward.py` derived its own count instead — live test rows
per family plus `multiple_testing.retired_trials_counted` — and the two agreed only
because nobody had edited either.

The two derivations were equal (both 5 for z_fade, both 4 for kyt_breakout), so the gap
was invisible. It stops being invisible the moment they disagree: drop, rename or stale
`retired_trials_counted` while `family_trials` stays 5, and the renderer derives 4,
`bonferroni_t` moves 2.58 -> 2.50, and every z_fade bar loosens by 0.08 **with nothing
failing**, because no code compared the two numbers.

## What changed

`tools/hub_prereg_forward.py`

* `family_trials_table()` builds one record per family: `declared_trials`
  (`multiple_testing.family_trials`), `computed_trials` (active rows +
  `retired_trials_counted`), `active_tests`, `retired_trials`/`retired_count`,
  `bonferroni`, `filed_max`, `bar`, `status`, `reason`.
* `assert_family_trials()` asserts `declared == computed` per family and raises
  `SystemExit` naming the family, both counts and the three inputs (`active test rows`,
  `retired_trials_counted` entries, `family_trials` value). It runs inside `load_defs()`,
  so it fires on `--check` **and** on the measurement run, before any artifact is
  written — a disagreeing registry cannot publish a bar.
* UNKNOWN state (ported from the review-side renderer): a missing `multiple_testing`
  block, or a family missing from `family_trials`, is not a disagreement — there is
  nothing to compare against. That family's `status` is `UNKNOWN`, `bonferroni` and
  `bar` stay `None`, every affected row's `gate.t_min` is `null` with
  `bar_status: UNKNOWN`, the row verdict reads `UNKNOWN_DENOMINATOR: ...`, the artifact
  carries `multiple_testing.unknown[{family,reason}]`, and the run exits non-zero.
  The denominator is never silently taken from the computed count, a default, or the
  last published number.
* Report: the run (and `--check`) prints a per-family table —
  `family | declared | computed | bonferroni | filed max | bar | status` — and the JSON
  artifact carries the same block under `multiple_testing.families`, so both derivations
  are visible without opening the registry. The Bonferroni caveat now states each
  family's declared count, its computed breakdown and the strongest floor.
* The `retired_trials_counted` computation is untouched: it is the documented design
  (`enforced_by` in the registry) and it is correct. Nothing reads `family_trials` as a
  replacement for it; the declaration is what the bar is derived from, and the
  computation is what it is checked against.

`tools/hub_forward_progress.py`

* `hurdle()` reads `gate.t_min`, and `null`/absent renders as `need UNKNOWN`, not
  `need 0.00`. Before this, an UNKNOWN family would have published the loosest possible
  bar (0.00) on the realized-vs-expected page, and `gate_state()` would have counted
  `t >= 0` as a passed gate.

`tests/test_prereg_family_trials_binding.py` (9 tests), plus
`.github/workflows/prereg-denominator-guard.yml` — a path-filtered push/PR job that runs
`--check` and the tests whenever the registry, the runner or the test changes. The hourly
measurement job asserts the same equality, but it fires after a registry edit has landed;
this fires on the edit.

## How it was verified

Real commands, real output (Python 3.14, pandas 3.1.2, pytest 9.1.1):

```
$ python tools/hub_prereg_forward.py --check
Bonferroni denominators: declared = multiple_testing.family_trials, computed = active test rows + retired_trials_counted
family          declared  computed  bonferroni filed max    bar  status
kyt_breakout           4         4        2.50      3.02   3.02  OK
z_fade                 5         5        2.58      2.87   2.87  OK
prereg OK: 8 test(s) - PR-2026-12-03-01, PR-2026-12-03-02, KYT-01, KYT-02, KYT-03, KYT-04, KYT-05, KYT-06
```

Scratch registry, `retired_trials_counted` removed, `family_trials` left at 5
(acceptance 1) — exit 1, no artifact written:

```
prereg denominators DISAGREE in .../dropped_retired.json:
  family z_fade: multiple_testing.family_trials.z_fade declares 5 trial(s) but the registry computes 4
  = 4 active test row(s) + 0 retired_trials_counted entr(ies)
```

Scratch registry, `family_trials.z_fade = 4` while the computation yields 5
(acceptance 2) — exit 1, no artifact written:

```
  family z_fade: multiple_testing.family_trials.z_fade declares 4 trial(s) but the registry computes 5
  = 4 active test row(s) + 1 retired_trials_counted entr(ies) [KYT-05R]
```

Scratch registry with `multiple_testing` removed (acceptance 3) — exit 2, UNKNOWN
published:

```
family          declared  computed  bonferroni filed max    bar  status
kyt_breakout           -         4           -      3.02      -  UNKNOWN - multiple_testing block absent from registry
z_fade                 -         4           -      2.87      -  UNKNOWN - multiple_testing block absent from registry
UNKNOWN: kyt_breakout bar not published - multiple_testing block absent from registry
UNKNOWN: z_fade bar not published - multiple_testing block absent from registry
```

```
$ python -m pytest tests/test_prereg_family_trials_binding.py tests/test_prereg_forward_closes.py tests/test_cost_readers_fail_loud.py -q
34 passed
```

`python tools/gha_quality_framework.py --dry-run` scores the new workflow 100,
`python tools/hub_forward_progress.py --check` still exits 0 on the live artifact.

## CI

`prereg-denominator-guard` ran on the branch (run 48052939600) against Python 3.11 and
went green: the `--check` step printed the z_fade 5 / kyt_breakout 4 table above and the
pytest step reported `9 passed`. The path-filtered guard is what makes a registry edit
that drops the retired map fail on the edit, not hours later on the hourly measurement
run.

## Not done, on purpose

`docs/strategy_hub/prereg_forward.json` is regenerated hourly by
`strategy-hub-db-publish.yml`; it does not carry the new `multiple_testing` block until
that job's next run, and nothing was hand-edited into it. The report block appears from
the first run after this lands.
