#!/usr/bin/env python3
"""Guard: a `*_same_window` label must be backed by a window you can check.

WHY THIS FILE EXISTS
    `reports/fx_carry_20261122.json` carries a field named `spy_same_window`.
    The name asserts that SPY is compared over the same window as the strategy.
    It is not:

        monthly[].d1                  2019-01-31 .. 2026-11-20   7.80 y
        data.spot_range               2018-12-31 .. 2026-11-20
        spy_same_window.window        2021-11-22 .. 2026-11-19   4.99 y

    A 2.81-year difference. The reported `item19_excess_cagr.mean` of
    -0.030415 is literally `0.033817 - 0.064231` -- a subtraction of two CAGRs
    measured over windows that differ by 2.81 years. (The H-230 KILL verdict
    survives this, because `sharpe_vs_rf = -0.126243` is self-contained on the
    strategy's own window. The defect is in the *comparison* field, not the
    *verdict* field. See reports/h230_fx_carry_verdict_2026-12-01.md.)

    The artifact's generator was never committed: `git log --all -S
    "fx_carry_quintile" -- '*.py'` returns 0 file hits across every ref, so
    there is no code site to fix and no regression test that can run the
    generator. What CAN be pinned is the output contract -- and that is what
    these tests do.

WHAT THE TESTS PIN
    1. The inventory of `same_window` labels in `reports/*.json`. A new one
       appearing forces a conscious decision instead of an unnoticed assertion
       (same baseline-gate pattern as GHACTIONS_LIVE/gha_quality_baseline.json).
    2. The general rule: any `*_same_window` block that declares a `window`
       must match the artifact's own observed series.
    3. The one known violation, pinned with its measured numbers so it cannot
       quietly go stale -- if the artifact is regenerated correctly, test 3
       fails loudly and tells you to delete the pin.
    4. `tools/capacity_model.py` as the CORRECT reference implementation: it
       derives its SPY fetch from the resolved-picks `first`/`last` dates. That
       is the shape the fx_carry generator should have had.

    Read-only. These tests assert on committed artifacts; they regenerate
    nothing and write nothing.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
REPORTS = REPO / "reports"

# --- The measured universe of `*_same_window` labels, as of 2026-12-01. -------
# Regenerate by walking every reports/*.json for keys containing "same_window".
# Counted 2026-12-01: 375 artifacts scanned, 76 keys across 5 artifacts.
# (An earlier hand survey reported 6 keys / 4 artifacts -- it sampled only the
# first three list elements and missed the 72-entry ledger array. Use this
# count, which is produced by the same walk the test runs.)
SAME_WINDOW_INVENTORY = {
    # 72 x bench_cum_return_same_windows, all floats -- no window recorded
    "benchmark_ledger_proof_2026-10-19.json": 72,
    # spy_same_window, a dict that DOES declare a window (the only such key)
    "fx_carry_20261122.json": 1,
    # mega10_same_window_mean_bps, a float
    "h236_h201_pit_universe_2026-11-23.json": 1,
    # our own H-230 defect descriptor string, not a measurement label
    "hypothesis_registry.json": 1,
    # baselines_same_window_same_geometry, a dict of {n, wr_pct, pf, avg_net_pct}
    "strategy_bt_memecoin_2026-06-11.json": 1,
}

# Known violations: artifact -> recorded reason. Removing the pin requires
# regenerating the artifact correctly, which test 3 will detect.
PINNED_VIOLATIONS = {
    "fx_carry_20261122.json": (
        "SPY fetched over a ~5y lookback (2021-11-22..2026-11-19, 4.99 y) while the "
        "strategy series spans 2019-01-31..2026-11-20 (7.80 y). Generator was never "
        "committed (0 .py hits for fx_carry_quintile across all refs), so the fix is a "
        "regeneration, not a code edit. H-230 KILL survives: sharpe_vs_rf is "
        "self-contained. Recorded in reports/h230_fx_carry_verdict_2026-12-01.md."
    ),
}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _iter_json(directory: Path):
    for path in sorted(directory.glob("*.json")):
        try:
            yield path, json.loads(path.read_text())
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            continue  # not every .json in reports/ is a well-formed artifact


def _find_same_window_keys(node, prefix=""):
    """Yield every dict path whose final key contains 'same_window'."""
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{prefix}/{key}"
            if "same_window" in key:
                yield here, value
            yield from _find_same_window_keys(value, here)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _find_same_window_keys(value, f"{prefix}[{index}]")


def _observed_window(doc):
    """The artifact's own observed series as (start, end), or None.

    Preference order:
      1. `monthly[].d1` -- the actual per-period observations.
      2. `data.spot_range` -- the declared input range (may start later than the
         first observation, e.g. when a rate lag consumes the first month).

    Several files under reports/ are top-level JSON arrays rather than objects;
    they have no observed-window notion, so they return None.
    """
    if not isinstance(doc, dict):
        return None
    monthly = doc.get("monthly")
    if isinstance(monthly, list) and monthly:
        dates = [
            row["d1"]
            for row in monthly
            if isinstance(row, dict) and isinstance(row.get("d1"), str)
        ]
        if dates:
            return min(dates), max(dates)

    data = doc.get("data")
    if isinstance(data, dict):
        spot_range = data.get("spot_range")
        if isinstance(spot_range, list) and len(spot_range) == 2:
            return spot_range[0], spot_range[1]
    return None


def _declared_window(block):
    """The comparison block's own window as (start, end), or None if it has none.

    Accepts either a list pair or a "A..B" string, since both shapes have been
    used in this repo.
    """
    if not isinstance(block, dict):
        return None
    window = block.get("window")
    if isinstance(window, list) and len(window) == 2:
        return window[0], window[1]
    if isinstance(window, str) and ".." in window:
        start, end = window.split("..", 1)
        return start, end
    return None


def _years(start: str, end: str) -> float:
    return round(
        (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days / 365.25, 2
    )


def _load(name: str):
    path = REPORTS / name
    if not path.exists():
        pytest.skip(f"{name} not present in this checkout")
    return json.loads(path.read_text())


# --------------------------------------------------------------------------- #
# 1. inventory gate
# --------------------------------------------------------------------------- #
def test_same_window_label_inventory_is_pinned():
    """A new `*_same_window` label must be a deliberate act, not a side effect.

    The key name is an assertion about measurement geometry. 75 of the 76 keys
    below are bare numbers, a defect-descriptor string, or a dict with no window
    recorded at all -- so the assertion is unverifiable: nobody can confirm or
    refute it. That is how the fx_carry defect survived. The label made the
    comparison look checked when nothing had checked it.

    Adding a 77th should require someone to state what window it refers to.
    """
    observed = {}
    for path, doc in _iter_json(REPORTS):
        keys = [here for here, _ in _find_same_window_keys(doc)]
        if keys:
            observed[path.name] = len(keys)

    assert observed == SAME_WINDOW_INVENTORY, (
        "The set of `*_same_window` labels in reports/*.json changed.\n"
        f"  recorded: {SAME_WINDOW_INVENTORY}\n"
        f"  observed: {observed}\n"
        "If a label was added: record the window it refers to in the artifact "
        "(a `window` field) so it can be checked, then update this inventory. "
        "If an artifact was regenerated correctly, delete its PINNED_VIOLATIONS "
        "entry before updating the count."
    )


# --------------------------------------------------------------------------- #
# 2. the general rule
# --------------------------------------------------------------------------- #
def test_same_window_blocks_that_declare_a_window_match_the_observed_series():
    """If a block names a window, that window must be the artifact's window."""
    checked = 0
    violations = []

    for path, doc in _iter_json(REPORTS):
        observed = _observed_window(doc)
        if observed is None:
            continue
        for where, block in _find_same_window_keys(doc):
            declared = _declared_window(block)
            if declared is None:
                continue  # unverifiable-by-construction; covered by test 1
            checked += 1
            if declared != observed:
                violations.append(
                    f"{path.name}{where}: declared {declared[0]}..{declared[1]} "
                    f"({_years(*declared)} y) != observed {observed[0]}..{observed[1]} "
                    f"({_years(*observed)} y)"
                )

    unexpected = [
        v for v in violations
        if not any(v.startswith(name) for name in PINNED_VIOLATIONS)
    ]
    assert not unexpected, (
        "Undeclared `*_same_window` mismatch:\n  " + "\n  ".join(unexpected) + "\n"
        "Either fix the generator so the comparison runs over the artifact's own "
        "window, or rename the field to describe what it actually measures "
        "(e.g. `spy_partial_window`). Do not add it to PINNED_VIOLATIONS unless "
        "you can name why the mismatch is unavoidable."
    )

    # Guard against the rule passing vacuously: at least one block must have been
    # checkable, otherwise this test asserts nothing and would hide a regression
    # in the window-derivation logic itself.
    assert checked >= 1, (
        "No `*_same_window` block declared a window, so this rule checked nothing. "
        "The derivation in _observed_window()/_declared_window() may be broken."
    )


# --------------------------------------------------------------------------- #
# 3. the known violation must be real, and must not go stale
# --------------------------------------------------------------------------- #
def test_pinned_fx_carry_mismatch_is_real_and_not_stale():
    """Pin the measured numbers so the exception cannot silently expire.

    If someone regenerates `reports/fx_carry_20261122.json` with a correct SPY
    window, this test fails and says: the pin is now wrong, delete it. Without
    this, PINNED_VIOLATIONS would outlive its reason and quietly excuse a
    future defect.
    """
    doc = _load("fx_carry_20261122.json")
    observed = _observed_window(doc)
    declared = _declared_window(doc["spy_same_window"])

    assert observed == ("2019-01-31", "2026-11-20"), (
        f"fx_carry observed window changed to {observed}. If the artifact was "
        "regenerated, re-measure and update or remove PINNED_VIOLATIONS."
    )
    assert declared == ("2021-11-22", "2026-11-19"), (
        f"fx_carry spy window changed to {declared}. If SPY now spans the strategy "
        "window, the defect is fixed -- delete the PINNED_VIOLATIONS entry and the "
        "corresponding measurement_defects block in reports/hypothesis_registry.json."
    )
    assert _years(*observed) == 7.80
    assert _years(*declared) == 4.99
    assert round(_years(*observed) - _years(*declared), 2) == 2.81

    # The reported excess is exactly the difference of the two mismatched CAGRs.
    gross_cagr = doc["gross"]["cagr"]
    spy_cagr = doc["spy_same_window"]["cagr"]
    reported = doc["item19_excess_cagr"]["mean"]
    assert round(gross_cagr - spy_cagr, 12) == round(reported, 12), (
        "item19_excess_cagr.mean is no longer gross.cagr - spy_same_window.cagr; "
        "re-derive the defect description before trusting this pin."
    )

    # The verdict field is unaffected -- that is why the KILL stands.
    assert doc["gross"]["sharpe_vs_rf"] < 0, (
        "gross.sharpe_vs_rf is now non-negative. H-230's KILL verdict was justified "
        "by this self-contained field, not by the mismatched comparison. Re-open "
        "the hypothesis before touching the registry."
    )


# --------------------------------------------------------------------------- #
# 4. the correct reference implementation must stay correct
# --------------------------------------------------------------------------- #
def test_capacity_model_derives_spy_from_the_artifacts_own_dates():
    """`tools/capacity_model.py` is the shape the fx_carry generator lacked.

    It builds its SPY fetch from the resolved-picks `first`/`last` dates rather
    than a fixed lookback, so its `spy_same_window` is genuinely same-window.
    Pin that so a future edit cannot quietly introduce a hardcoded period --
    which is the most likely origin of the fx_carry defect (4.99 y ~= a
    `period="5y"` fetch).
    """
    source = (REPO / "tools" / "capacity_model.py").read_text()

    assert 'yf.download("SPY", start=first, end=last' in source, (
        "capacity_model.py no longer derives its SPY fetch from first/last. "
        "That derivation is what makes its spy_same_window honest."
    )
    for hardcoded in ('period="5y"', 'period="10y"', "period='5y'", "period='10y'"):
        assert hardcoded not in source, (
            f"capacity_model.py now hardcodes {hardcoded}; the SPY comparison is no "
            "longer guaranteed to span the artifact's own window."
        )
