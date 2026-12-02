#!/usr/bin/env python3
"""Guard: every file at `reports/*.json` must actually parse as JSON.

WHY THIS FILE EXISTS
    On 2026-12-02, `reports/quant_top_notch_ui_data_2026-06-06.json` turned out
    not to be JSON at all. Line 32 read:

        "EQUITY": { ... similar structure abbreviated in real but full in
                    writeup },

    That is prose, not a value. Parse stops there. Three of the ten asset
    classes the artifact's own `summary.classes_covered` claims -- EQUITY,
    FOREX, COMMODITY -- were never written down at all; each is a literal
    `{ ... }`. The file also carried `"n": "~100 lab"` and `"WR": "lab~"`,
    strings in numeric fields, which would have broken any arithmetic a
    consumer attempted.

    It got there honestly. The companion research report
    (`reports/deep_dive_all_asset_classes_quant_top_notch_2026-06-06.md`)
    says of its own data source:

        See /tmp/quant_top_notch_data.json (full structured) and excerpt in
        final response.
        (End report. Full per-class expanded in /tmp/quant_top_notch_data.json
        template; copy/edit for updates/ if needed.)

    The real artifact was written to `/tmp`, which does not persist. What was
    committed under `reports/` was a summarised rewrite of a temp file. The
    EQUITY/FOREX/COMMODITY sections were never anywhere durable, so no amount
    of later diligence could recover them from this path.

    The reason this needs a test rather than a cleanup: 231 files in this repo
    resolve paths under `reports/`, and the common idiom is

        for path in REPORTS.glob("*.json"):
            try:
                doc = json.loads(path.read_text())
            except json.JSONDecodeError:
                continue          # <-- silent

    A `continue` is right (one bad file should not kill a scan) but it is
    silent, so a directory with one fake artifact and a directory that is
    entirely real produce identical output. That is the same failure mode the
    `*_same_window` guard had, one layer down: the scan looked healthy because
    nothing counted what it skipped.

WHAT THE TESTS PIN
    1. Every `reports/*.json` that is a FILE parses. Directories named
       `*.json` are `reports/intrabar_replay_mega_mutation_20260605.json`
       (a real directory) and are excluded by `is_file()`, not by name, so
       renaming the directory does not require touching this file.
    2. The inventory of parseable artifacts, as an exact count (373). A file
       silently disappearing -- or a new unparseable one being added and then
       skipped -- changes the count and fails here.
    3. The quarantine: `quant_top_notch_ui_data_2026-06-06.json` is not matched
       by the `.json` glob, and its content is still on disk under `.json.txt`.
       Removing the quarantined file entirely is a decision someone can make
       deliberately; losing it must not happen by accident.
    4. The parse failure is characterised, not merely excluded. The quarantined
       content is asserted to still contain the placeholder that made it
       unparseable, so if someone "fixes" it into valid JSON this test tells
       them to un-quarantine it rather than leaving a dead exception in place.

    Read-only. Nothing here regenerates or writes an artifact.

Run:
    .venv/bin/python -m pytest tests/test_reports_json_parseable.py -q
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
REPORTS = REPO / "reports"

# Measured 2026-12-02, AFTER quarantining the one malformed file. Before the
# quarantine there were 374 `reports/*.json` files, one of which did not parse;
# renaming it to `.json.txt` leaves 373 parseable files. This is deliberately an
# exact count and not a floor: "at least N parsed" would pass while N files went
# missing, which is the failure this test exists to catch.
PARSED_ARTIFACT_COUNT = 373

QUARANTINE = REPORTS / "quant_top_notch_ui_data_2026-06-06.json.txt"

# The placeholder text that makes the quarantined file unparseable. Pinned so
# the quarantine cannot outlive its reason.
QUARANTINE_MARKER = "... similar structure abbreviated in real but full in writeup"


def _json_files():
    """Every `reports/*.json` that is a real file, sorted for stable output."""
    return [p for p in sorted(REPORTS.glob("*.json")) if p.is_file()]


def test_every_reports_json_file_parses():
    """One unparseable file makes every `reports/*.json` scan partly blind."""
    failures = []
    for path in _json_files():
        try:
            json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            failures.append(f"{path.name}: {exc.msg} at line {exc.lineno} col {exc.colno}")
        except UnicodeDecodeError as exc:
            failures.append(f"{path.name}: not UTF-8 ({exc.reason})")

    assert not failures, (
        "reports/*.json contains file(s) that are not JSON:\n  "
        + "\n  ".join(failures)
        + "\n\nEvery `reports/*.json` scan in this repo handles this by "
        "skipping the file (231 files resolve paths under reports/). That "
        "skip is silent, so a directory containing a fake artifact looks "
        "exactly like one that is entirely real.\n"
        "Fix one of two ways:\n"
        "  - the data is real but the file was truncated -> regenerate it;\n"
        "  - the content is not machine-readable (prose, a template, a draft)\n"
        "    -> quarantine it under a non-.json name, as was done for\n"
        "    reports/quant_top_notch_ui_data_2026-06-06.json.txt.\n"
        "Do not add it to a skip list here. The point of this test is that the "
        "set of readable artifacts is known, not that unreadable ones are "
        "tolerated."
    )


def test_parseable_artifact_inventory_is_pinned():
    """Pin the count so a shrinking corpus cannot masquerade as a healthy one."""
    files = _json_files()
    assert len(files) == PARSED_ARTIFACT_COUNT, (
        f"{len(files)} `reports/*.json` files present, pinned {PARSED_ARTIFACT_COUNT}. "
        "If artifacts were legitimately added or removed, re-measure and update "
        "PARSED_ARTIFACT_COUNT. If one was REMOVED and you do not know why, that "
        "is the interesting case -- this pin is here to make it visible rather "
        "than letting the guard quietly cover less than it did yesterday."
    )


def test_quarantined_artifact_no_longer_matches_the_json_glob():
    """A .json suffix is a promise the file can be parsed. This one cannot."""
    globbed = {p.name for p in REPORTS.glob("*.json")}
    assert "quant_top_notch_ui_data_2026-06-06.json" not in globbed, (
        "The malformed artifact is back under a `.json` name. It contains "
        "literal prose where a JSON value belongs, so nothing can parse it. "
        "Either regenerate it with real per-class data or leave it quarantined."
    )
    assert QUARANTINE.exists(), (
        f"{QUARANTINE.name} is gone. It holds the only record of the CRYPTO / "
        "ETF / FUTURES / BOND figures from the 2026-06-06 quant review. If it "
        "is being deleted deliberately, delete this test with it in the same "
        "commit -- do not let it vanish between sessions."
    )
    assert QUARANTINE.is_file()
    # The rename must not have touched content; a quarantine that silently
    # empty-files the source is a delete wearing a rename's clothes.
    assert QUARANTINE.stat().st_size > 1000, (
        f"{QUARANTINE.name} is only {QUARANTINE.stat().st_size} bytes. The "
        "quarantined content was ~8 KB; this looks truncated or emptied."
    )


def test_quarantine_still_holds_the_placeholder_that_justified_it():
    """Keep the reason attached to the exception.

    If someone ever makes this file valid JSON, the quarantine should be undone
    -- the data would be usable again. Asserting the placeholder is still there
    means that case fails loudly here instead of leaving a stale exclusion
    nobody dares remove.
    """
    body = QUARANTINE.read_text()
    assert QUARANTINE_MARKER in body, (
        f"{QUARANTINE.name} no longer contains the placeholder prose that made "
        "it unparseable. Either it was repaired -- in which case rename it back "
        "to `.json`, confirm `test_every_reports_json_file_parses` still passes, "
        "and delete the quarantine tests -- or it was replaced by something "
        "else, which needs its own review. Do not leave a quarantine in place "
        "for a file that is fine now."
    )
    # The specific claim that was never backed by data.
    assert '"EQUITY": { ...' in body, (
        "The EQUITY section is no longer a bare placeholder. Re-check whether "
        "the file was completed; if so, it can be un-quarantined."
    )
    assert "classes_covered" in body, (
        "The quarantined file no longer lists `classes_covered`. Its original "
        "defect was claiming 10 classes while writing data for 7, so that field "
        "is the evidence the quarantine is based on -- losing it invalidates "
        "the reasoning recorded in this file's docstring."
    )


def test_a_directory_named_like_json_is_not_mistaken_for_an_artifact():
    """`reports/intrabar_replay_mega_mutation_20260605.json` is a directory.

    A naive `glob` + `read_text()` raises `IsADirectoryError`, and a naive
    `except JSONDecodeError` does not catch it, so the scan dies on one
    directory named like a file. `is_file()` is what keeps that from
    happening, and this test documents that it is deliberate.
    """
    entries = list(REPORTS.glob("*.json"))
    dirs = [p.name for p in entries if p.is_dir()]
    files = [p.name for p in entries if p.is_file()]

    assert len(files) + len(dirs) == len(entries), (
        "A `reports/*.json` entry is neither a file nor a directory "
        "(broken symlink?). `_json_files()` would drop it silently."
    )
    assert PARSED_ARTIFACT_COUNT == len(files), (
        f"PARSED_ARTIFACT_COUNT ({PARSED_ARTIFACT_COUNT}) does not equal the "
        f"measured file count ({len(files)}). The pin and the walk disagree."
    )
    if dirs:
        assert dirs == ["intrabar_replay_mega_mutation_20260605.json"], (
            f"Directory/ies named `*.json` changed: {dirs}. This is legal but "
            "unusual -- update this test so the exception is stated rather than "
            "inferred from `is_file()`."
        )
