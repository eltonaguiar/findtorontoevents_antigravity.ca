# The forward-test bar comes from the registry, not from the rows — 2026-12-08
> **Superseded:** Anchor values recorded before 2026-12-08 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority (`AUTHORITY_CHANGED` 2026-12-08).


> **Superseded:** Anchor values recorded before 2026-12-08 reflect the SPY-fallback era. `tools/ci_anchor_gate.py` is the only authority (`AUTHORITY_CHANGED` 2026-12-08).


Cycle 70 (01:45–02:10 EST). Card `t_0e9d498d`, follow-up to `t_633f452c` (the review mirror).
Evidence artifact: `docs/review_2026-12-08/prereg_bar_declared_denominator.json`.

## The producer of the hub of record still counted its own rows

`t_633f452c` fixed the **review** renderer: it computes every family's hurdle from
`multiple_testing.family_trials` and prints `UNKNOWN` when that block is missing.
`tools/hub_prereg_forward.py` — the producer of `docs/strategy_hub/prereg_forward.json`, and
through it of the hub page — still derived each family's Bonferroni denominator by counting the
test rows in the payload:

```python
trials_by_family[t["family"]] = trials_by_family.get(t["family"], 0) + 1   # before
```

`z_fade` has **five** filed trials. Four are live rows; the fifth, `KYT-05R`, is a superseded
re-registration that still counts (`counts_in_bonferroni_denominator: true`). A retired-trial
loop patched the common case, but the number was still derived from what the payload happened to
contain, so any dropped row — a filtered payload, a retired entry missing from
`retired_trials_counted`, a hand-edited tests array — moved the bar with nothing red:

| | trials | bonferroni_t | published bar | row gate for a test that filed 2.24 |
|---|---|---|---|---|
| registry (correct) | 5 | 2.58 | 2.87 (KYT-06's filed) | **2.58** |
| rows in the payload | 4 | 2.50 | 2.87 (unchanged) | **2.50** |

The family headline barely moves — KYT-06's filed 2.87 dominates either way — which is exactly
why this is dangerous: the page looks right while every 2.24-filing row's hurdle loosens by 0.08.

## What changed

* **`tools/prereg_bar.py` (new)** — one module for the number, stdlib only:
  `family_trials()` reads `multiple_testing.family_trials` and **nothing else**,
  `family_bars()` / `test_bar()` / `bar_text()` publish the same sentence the review mirror
  prints, `policy_warnings()` reconciles the declared denominator with the registry's own rows
  (declared = live + named retired trials), and `compare_bars()` is the cross-repo comparator.
* **`tools/hub_prereg_forward.py`** — the row counting is gone. Bars come from the registry;
  each row's `gate.t_min` is `max(own filed t_min, bonferroni_t(declared trials))`; every row
  carries `bar_status`; the artifact publishes a machine-readable `family_bars` block. A family
  the registry cannot answer for publishes `UNKNOWN` with the reason, and the run exits **1**
  (`--check` too, without fetching a bar). No row-count fallback exists anywhere.
* **`tools/strategy_hub.py`** — the hub panel printed `need 0.00` whenever the bar was missing
  (`g.get("t_min") or 0.0`), i.e. a free pass. It now renders the row gate from the registry and
  prints `need UNKNOWN` when it cannot be computed.
* **Tests** — `tests/test_prereg_bar.py` (11 cases: formula, registry denominator, the row count
  is *not* the denominator, UNKNOWN with/without `multiple_testing`, KYT-05R still counted,
  denominator arithmetic, an end-to-end render of the real registry with stub prices, the
  non-zero exit, the page panel, and the banned values 2.24 / 0.00 / 2.50) and
  `tests/test_prereg_bar_parity.py` (the cross-repo comparator; it fails a row-counted
  denominator and skips by name, never silently, when no review checkout is reachable).

## Measured

| case | result |
|---|---|
| registry intact | exit **0**; z_fade 5 trials -> bonferroni 2.58, bar **2.87**; kyt_breakout 4 -> 2.50, bar **3.02**; row gates 2.58 (PR-01/02, KYT-05), 2.87 (KYT-06), 3.02 (KYT-01..04) |
| `family_trials.z_fade` removed | exit **1**; z_fade `UNKNOWN - multiple_testing.family_trials.z_fade absent from registry`; every z_fade row `t_min: null`, `bar_status: UNKNOWN`, verdict `UNKNOWN_BAR`; **no** 2.50, no 2.24 |
| review renderer, same registry | `compare_bars` -> **[]** (z_fade 5/2.58/2.87/2.87, kyt_breakout 4/2.50/3.02/3.02) |
| review renderer fed a row-counted denominator | `compare_bars` -> z_fade trials 4 vs 5, bonferroni 2.50 vs 2.58, bar_text differs -> the parity test **fails** |
| KYT-05R | live rows 4 + retired 1 = declared 5; declaring 4 moves the sentence a reader sees to `z_fade 2.87 at 4 filed trials - bonferroni_t(4) 2.50` |

The committed `prereg_forward.json` still carries the 2026-12-07 render (`kyt_breakout 3.02,
z_fade 2.87`); the next runner pass rewrites it with the `family_bars` block, and
`tests/test_prereg_bar_parity.py::test_published_pages_agree_per_family` fails if the published
bar ever stops matching the review page.
