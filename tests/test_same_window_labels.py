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
    5. Parser coverage: the map of artifacts whose observed window can be
       derived at all. The first version of this file understood only
       `monthly[].d1` and `data.spot_range`, so it derived a window for 1 of 375
       artifacts while SEVEN artifacts declared an explicit
       `window: {start, end}` object -- including the H-236 artifact the rule
       was supposed to police. The rule passed while blind to them. This test
       is the guard on the guard.
    6. H-236's `mega10_same_window_mean_bps`, which -- unlike fx_carry -- is a
       TRUE same-window claim, reconciled offline against the PIT-universe
       artifact it copies its window from.
    7. The checkability of every label, bucketed by WHY it cannot be verified.
       Test 2 can only police a label when both the artifact's observed series
       and the block's declared window are present. On 2026-12-01 that was 1 of
       76 (77 after the 2026-12-04 registry union). The rest were skipped,
       correctly but silently, so
       nobody could tell a tolerated gap from an unnoticed one. This test names
       the split and distinguishes the labels a generator edit can close from
       the ones no artifact can ever close.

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
# Recounted 2026-12-04: 77 keys. The 77th is H-201's result.MEGA_10_same_window,
# which arrived with the registry union merge of PR #1341 -- a bare float copied
# from the h236 artifact, carrying no window of its own. It lands in the
# no_artifact_window bucket for the same reason the other 75 do.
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
    # our own H-230 defect descriptor string, not a measurement label, plus
    # H-201's result.MEGA_10_same_window added by the 2026-12-04 registry union
    "hypothesis_registry.json": 2,
    # baselines_same_window_same_geometry, a dict of {n, wr_pct, pf, avg_net_pct}
    "strategy_bt_memecoin_2026-06-11.json": 1,
}

# --- Parser coverage floor, counted 2026-12-01. -------------------------------
# Every artifact in reports/*.json from which a window can be derived at all.
# Before the `window: {start, end}` shape was handled, 7 of these 8 returned
# None -- they were invisible to the rule in test 2, which then passed while
# checking a single artifact. Set membership only (not the dates): artifacts get
# regenerated with new windows routinely, but an artifact FALLING OUT of this set
# means the derivation logic regressed.
WINDOW_DECLARING_ARTIFACTS = {
    "fx_carry_20261122.json",  # via monthly[].d1
    "h236_h201_pit_universe_2026-11-23.json",  # via window{start,end}
    "per_class_edge_2026-11-22.json",
    "per_class_edge_seriesrun_2026-11-22.json",
    "pit_equity_universe_20261122.json",
    "strategy_bt_crypto_2026-06-11.json",  # timestamped window
    "strategy_bt_crypto_handoff_v2_2026-06-11.json",
    "turn_of_month_2026-11-22.json",
}

# --- Checkability split, measured 2026-12-01. --------------------------------
# Test 2 checks a label only when BOTH sides exist: the artifact's own observed
# series (`_observed_window`) and the block's declared `window`
# (`_declared_window`). Everything else is skipped. This is the count of what
# test 2 actually reaches, by reason, so the gap is stated instead of tolerated.
#
#   checkable                            both sides present -> test 2 polices it
#   artifact_window_but_label_silent     artifact knows its window; the LABEL does
#                                        not record one. A generator edit can close
#                                        this -- the artifact already holds the
#                                        evidence. Highest-value bucket.
#   label_window_but_no_artifact_series  the label names a window, but the artifact
#                                        carries no series to compare it against.
#                                        Cannot be closed by a code edit alone.
#   no_artifact_window                   neither side present. No test can ever
#                                        check these; only a generator can.
CHECKABLE = "checkable"
ARTIFACT_WINDOW_BUT_LABEL_SILENT = "artifact_window_but_label_silent"
LABEL_WINDOW_BUT_NO_ARTIFACT_SERIES = "label_window_but_no_artifact_series"
NO_ARTIFACT_WINDOW = "no_artifact_window"

LABEL_CHECKABILITY = {
    # 72 x bench_cum_return_same_windows. The label IS honest -- it compounds the
    # benchmark leg from each trade's own entry/exit dates -- but the artifact
    # contains no independent series to check a declared window against, so
    # recording one would be self-attestation dressed as verification.
    "benchmark_ledger_proof_2026-10-19.json": {NO_ARTIFACT_WINDOW: 72},
    # the known violation: both sides present, and they disagree
    "fx_carry_20261122.json": {CHECKABLE: 1},
    # artifact declares window{start,end}; the LABEL is a bare float. The next
    # regeneration of tools/h236_h201_pit_universe.py closes this bucket.
    "h236_h201_pit_universe_2026-11-23.json": {ARTIFACT_WINDOW_BUT_LABEL_SILENT: 1},
    # an H-230 defect descriptor string, not a measurement label, plus H-201's
    # result.MEGA_10_same_window -- a bare float with no series behind it in this
    # artifact, so it is unverifiable here exactly like the ledger's 72
    "hypothesis_registry.json": {NO_ARTIFACT_WINDOW: 2},
    # baselines_same_window_same_geometry, a dict of {n, wr_pct, pf, avg_net_pct}
    "strategy_bt_memecoin_2026-06-11.json": {NO_ARTIFACT_WINDOW: 1},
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


def _as_date(value):
    """Normalise a date-ish string to YYYY-MM-DD, or None if it is not one.

    Some artifacts record a timestamp (`2025-12-12 06:00:00+00:00`) where others
    record a plain date (`2021-11-22`), so comparisons are only meaningful after
    normalisation.
    """
    if not isinstance(value, str):
        return None
    head = value.strip().replace("T", " ").split(" ")[0]
    try:
        return dt.date.fromisoformat(head).isoformat()
    except ValueError:
        return None


def _observed_window(doc):
    """The artifact's own observed series as (start, end), or None.

    Preference order:
      1. `monthly[].d1` -- the actual per-period observations.
      2. `data.spot_range` -- the declared input range (may start later than the
         first observation, e.g. when a rate lag consumes the first month).
      3. top-level `window: {start, end}` -- the measurement window the artifact
         states it used. Seven artifacts in reports/ use this shape and it was
         not handled before 2026-12-01, so the rule in test 2 could not see any
         of them.

    Several files under reports/ are top-level JSON arrays rather than objects;
    they have no observed-window notion, so they return None.
    """
    if not isinstance(doc, dict):
        return None
    monthly = doc.get("monthly")
    if isinstance(monthly, list) and monthly:
        dates = [_as_date(row.get("d1")) for row in monthly if isinstance(row, dict)]
        dates = [day for day in dates if day]
        if dates:
            return min(dates), max(dates)

    data = doc.get("data")
    if isinstance(data, dict):
        spot_range = data.get("spot_range")
        if isinstance(spot_range, list) and len(spot_range) == 2:
            start, end = _as_date(spot_range[0]), _as_date(spot_range[1])
            if start and end:
                return start, end

    window = doc.get("window")
    if isinstance(window, dict):
        start, end = _as_date(window.get("start")), _as_date(window.get("end"))
        if start and end:
            return start, end
    return None


def _declared_window(block):
    """The comparison block's own window as (start, end), or None if it has none.

    Accepts three shapes, all of which appear in this repo:
      * a list pair           `"window": ["2021-11-22", "2026-11-19"]`
      * an "A..B" string      `"window": "2021-11-22..2026-11-19"`
      * a `{start, end}` map  `"window": {"start": ..., "end": ...}`
    Only the first two were handled before 2026-12-01.
    """
    if not isinstance(block, dict):
        return None
    window = block.get("window")
    if isinstance(window, list) and len(window) == 2:
        start, end = _as_date(window[0]), _as_date(window[1])
        return (start, end) if start and end else None
    if isinstance(window, str) and ".." in window:
        start, end = window.split("..", 1)
        start, end = _as_date(start), _as_date(end)
        return (start, end) if start and end else None
    if isinstance(window, dict):
        start, end = _as_date(window.get("start")), _as_date(window.get("end"))
        if start and end:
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


def _label_checkability(doc, block):
    """Which of the four cases a `*_same_window` label falls into.

    Test 2 can only reject a label when both the artifact's observed window and
    the block's declared window are present. Returning the case name (rather
    than a bool) lets test 7 distinguish a gap a generator can close from one no
    artifact can close, and makes an unexpected fifth case impossible to hide.
    """
    observed = _observed_window(doc)
    declared = _declared_window(block)
    if observed is not None and declared is not None:
        return CHECKABLE
    if observed is not None:
        return ARTIFACT_WINDOW_BUT_LABEL_SILENT
    if declared is not None:
        return LABEL_WINDOW_BUT_NO_ARTIFACT_SERIES
    return NO_ARTIFACT_WINDOW


# --------------------------------------------------------------------------- #
# 1. inventory gate
# --------------------------------------------------------------------------- #
def test_same_window_label_inventory_is_pinned():
    """A new `*_same_window` label must be a deliberate act, not a side effect.

    The key name is an assertion about measurement geometry. 76 of the 77 keys
    below are bare numbers, a defect-descriptor string, or a dict with no window
    recorded at all -- so the assertion is unverifiable: nobody can confirm or
    refute it. That is how the fx_carry defect survived. The label made the
    comparison look checked when nothing had checked it.

    Adding a 78th should require someone to state what window it refers to.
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


# --------------------------------------------------------------------------- #
# 5. the guard on the guard: what the rule can actually see
# --------------------------------------------------------------------------- #
def test_window_derivation_covers_every_artifact_that_declares_a_window():
    """Test 2 is only as good as the shapes `_observed_window` understands.

    This is the test that would have caught the gap in the first version of this
    file. On 2026-12-01 `_observed_window` handled `monthly[].d1` and
    `data.spot_range` only, so it derived a window for 1 of 375 artifacts -- while
    SEVEN artifacts declared an explicit `window: {start, end}` object, including
    the H-236 artifact. Test 2 was passing without ever looking at them.

    Pinning the covered set means a shape regression fails HERE, loudly, instead
    of silently shrinking what test 2 checks.
    """
    covered = set()
    for path, doc in _iter_json(REPORTS):
        if _observed_window(doc) is not None:
            covered.add(path.name)

    assert covered == WINDOW_DECLARING_ARTIFACTS, (
        "The set of artifacts with a derivable window changed.\n"
        f"  missing (was covered, now None): "
        f"{sorted(WINDOW_DECLARING_ARTIFACTS - covered)}\n"
        f"  new (covered, not pinned): {sorted(covered - WINDOW_DECLARING_ARTIFACTS)}\n"
        "A missing artifact means a window shape stopped being parsed -- fix "
        "_observed_window, do not delete it from the set. A new artifact means a "
        "window shape was added: add it here so test 2 polices it."
    )


# --------------------------------------------------------------------------- #
# 6. H-236: a TRUE same-window claim, made checkable offline
# --------------------------------------------------------------------------- #
def test_h236_same_window_claim_reconciles_against_its_source_artifact():
    """`mega10_same_window_mean_bps` asserts the MEGA_10 book is measured over the
    SAME window as the PIT_44 book. Unlike fx_carry's claim, this one holds.

    h236 does not fetch a window of its own: it copies `window` out of
    `reports/pit_equity_universe_20261122.json` and masks BOTH books with it. So
    the claim is verifiable entirely offline, against the source artifact:

      * h236's `window` must still equal the PIT artifact's `window`. A stale copy
        is the real failure mode here -- regenerate the PIT universe, forget to
        re-run h236, and the label silently refers to a window nobody used.
      * both books must report the same `n`. Different windows would produce
        different session counts; that is exactly how the fx_carry defect would
        have shown up, had anything recorded a count.
    """
    src = _load("pit_equity_universe_20261122.json")
    doc = _load("h236_h201_pit_universe_2026-11-23.json")

    assert doc["window"] == src["window"], (
        f"h236 copied window {doc['window']} but the PIT artifact now says "
        f"{src['window']}. h236 is stale -- re-run tools/h236_h201_pit_universe.py "
        "before citing mega10_same_window_mean_bps."
    )
    assert _observed_window(doc) == _observed_window(src) == ("2021-11-22", "2026-11-19")
    assert _years(*_observed_window(doc)) == 4.99

    pit_n = doc["books"]["PIT_44"]["n"]
    mega_n = doc["books"]["MEGA_10"]["n"]
    assert pit_n == mega_n == 1254, (
        f"Session counts differ or moved: PIT_44 n={pit_n}, MEGA_10 n={mega_n}. "
        "Equal counts are the artifact's only internal evidence that both books "
        "were masked to the same sessions. If the window was regenerated, "
        "re-measure and update this pin."
    )
    # The whole point: sample count is invariant to book size (44 vs 10 names),
    # because both are truncated to the same sessions.
    assert doc["books"]["PIT_44"]["symbols_loaded"] == 44
    assert doc["books"]["MEGA_10"]["symbols_loaded"] == 10

    # Forward-compatible: once the generator records a per-book window, it must
    # agree with the artifact-level one.
    for label in ("PIT_44", "MEGA_10"):
        declared = _declared_window(doc["books"][label])
        assert declared is None or declared == _observed_window(doc), (
            f"{label} records window {declared} but the artifact's window is "
            f"{_observed_window(doc)}."
        )


def test_h236_generator_masks_both_books_with_one_shared_window():
    """Pin the shape that MAKES the claim true, and require self-recording.

    `s0,e0` come from the PIT artifact's window and a single mask `m` is applied
    to each book's own `net.index`. No book fetches its own period, so no book
    can silently drift to a different span. The second assertion requires the
    generator to write down the span the mask actually landed on, so the next
    regeneration produces an artifact that verifies itself instead of leaving a
    bare float (the fx_carry failure mode).
    """
    source = (REPO / "tools" / "h236_h201_pit_universe.py").read_text()

    assert "s0,e0=pd.Timestamp(w['start']),pd.Timestamp(w['end'])" in source, (
        "h236 no longer derives its window from the PIT artifact."
    )
    assert "m=(net.index>=s0)&(net.index<=e0)" in source, (
        "h236 no longer masks both books with the same window. If a per-book "
        "window was introduced, the `same_window` label is no longer justified."
    )
    assert 'st["window"]' in source, (
        "h236 must record each book's observed span (st['window']) so "
        "mega10_same_window_mean_bps is checkable from the artifact alone."
    )
    for hardcoded in ('period="5y"', "period='5y'"):
        assert hardcoded not in source, (
            f"h236 now hardcodes {hardcoded}; the books would no longer share the "
            "PIT artifact's window."
        )


# --------------------------------------------------------------------------- #
# 7. what test 2 cannot reach, stated instead of tolerated
# --------------------------------------------------------------------------- #
TESTS_THAT_POLICE_A_LABEL = ("test_same_window_blocks_that_declare_a_window_match"
                            "_the_observed_series")


def test_every_same_window_label_is_classified_and_the_unseen_ones_are_named():
    """A label test 2 skips must show up here, not disappear.

    Test 2 uses `if declared is None: continue` and `if observed is None:
    continue`. Both are correct -- you cannot compare against a window that was
    never written down -- but a `continue` produces no output, so a corpus that
    is 99 percent uncheckable looks identical to one that is fully checked. That
    is how 75 of 76 labels sat outside test 2 while the rule reported success.

    "Outside test 2" is not the same as "unverified", and this test keeps the
    three cases apart:

      * 1 label IS verified by direct window comparison -- fx_carry, and it
        fails (test 3).
      * 1 label is verified by RECONCILIATION rather than comparison -- h236's
        `mega10_same_window_mean_bps`, against the PIT artifact it copies its
        window from (test 6). Its artifact records `window`; the label itself is
        a bare float, which is why test 2 skips it. Nothing is unknown here, the
        comparison just lives in a different test.
      * 75 labels have no window recorded AND no series to reconcile against.
        These are the genuinely unverifiable ones. The label stays honest -- the
        ledger compounds the benchmark leg from each trade's own dates -- but no
        test can confirm it from the artifact alone. H-201's
        result.MEGA_10_same_window is one of these.

    Nothing here verifies the 75. What this test does is make the number visible
    and require it to change deliberately: a label leaving an uncheckable bucket
    must be a generator writing its window down, and a label JOINING one must be
    someone asserting a same-window comparison with no geometry recorded. Pinned
    by reason, so "artifact holds the evidence, label omits it" (closeable) never
    gets confused with "no series exists" (not closeable by any code edit).
    """
    observed = {}
    totals = {CHECKABLE: 0, ARTIFACT_WINDOW_BUT_LABEL_SILENT: 0,
              LABEL_WINDOW_BUT_NO_ARTIFACT_SERIES: 0, NO_ARTIFACT_WINDOW: 0}
    for path, doc in _iter_json(REPORTS):
        for _where, block in _find_same_window_keys(doc):
            case = _label_checkability(doc, block)
            totals[case] += 1
            observed.setdefault(path.name, {}).setdefault(case, 0)
            observed[path.name][case] += 1

    assert observed == LABEL_CHECKABILITY, (
        "The checkability of `*_same_window` labels changed.\n"
        f"  recorded: {LABEL_CHECKABILITY}\n"
        f"  observed: {observed}\n"
        "A label moving OUT of an uncheckable bucket is progress -- record it. "
        "A label moving IN means something asserted a same-window comparison "
        "without recording the window: write the `window` field into the "
        "artifact instead of pinning it here."
    )

    # No label may fall through the classifier. If these four do not partition
    # the inventory, a fifth case exists and test 2 is skipping something nobody
    # has counted.
    assert sum(totals.values()) == sum(SAME_WINDOW_INVENTORY.values()) == 77, (
        f"Classification does not partition the inventory: {totals} vs "
        f"{sum(SAME_WINDOW_INVENTORY.values())} pinned labels. A label is falling "
        "outside every bucket -- extend _label_checkability before trusting test 2."
    )

    # Test 2's reach, asserted as a number so it cannot shrink unnoticed.
    assert totals[CHECKABLE] == 1, (
        f"{TESTS_THAT_POLICE_A_LABEL} now reaches {totals[CHECKABLE]} label(s), "
        "not 1. If a generator started recording its window, good -- but update "
        "LABEL_CHECKABILITY and WINDOW_DECLARING_ARTIFACTS together, because the "
        "observability changed and the graph check in test 2 is what uses it."
    )

    # The honest headline: how much of the corpus test 2 actually reaches. Stated
    # as "outside test 2" rather than "unverified", because h236 is covered by
    # reconciliation in test 6 and only the 74 no-window labels are unknowns.
    outside_test_2 = 77 - totals[CHECKABLE]
    assert outside_test_2 == 76, (
        f"{outside_test_2} labels are outside test 2, not 76. Re-derive the "
        "breakdown in the module docstring before citing a coverage figure."
    )

    # The closeable bucket is the actionable one, and it must stay named even
    # while it is small -- it is the only one a code change can empty.
    assert totals[ARTIFACT_WINDOW_BUT_LABEL_SILENT] == 1, (
        f"Closeable-by-generator count changed to "
        f"{totals[ARTIFACT_WINDOW_BUT_LABEL_SILENT]}. These are labels whose "
        "artifact already holds the evidence, so the fix is a generator writing "
        "`window` into the label -- do that instead of adjusting this count. "
        "Note h236 currently sits here and is verified by reconciliation "
        "(test 6), not by comparison: moving it to checkable means emitting "
        "verdict.mega10_same_window_mean_bps as a dict carrying its window, "
        "NOT adding a window to books.MEGA_10, which does not affect this "
        "classifier."
    )
