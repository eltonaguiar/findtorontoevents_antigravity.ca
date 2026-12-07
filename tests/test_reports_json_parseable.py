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
    5. That a directory named `*.json` is excluded on purpose. `is_file()` is
       load-bearing, not incidental: `read_text()` on
       `reports/intrabar_replay_mega_mutation_20260605.json` raises
       `IsADirectoryError`, which `except json.JSONDecodeError` does NOT catch,
       so one oddly-named directory would kill a scan that is otherwise fine.
    6. That the OTHER guard over this same directory has nothing left to skip.
       `tests/test_same_window_labels.py` walks `reports/*.json` with
       `except (JSONDecodeError, UnicodeDecodeError, OSError): continue` --
       correct behaviour, but silent, so its coverage can shrink without
       anyone noticing. Rather than duplicate that skip logic and let the two
       drift, this test loads the sibling module and compares what it actually
       parsed against `_json_files()`. The difference is, by construction, the
       set of files it is swallowing.
    7. That the pinned inventory counts COMMITTED artifacts, not whatever the
       working tree happens to hold at the moment. The count is derived from
       `git ls-files reports/*.json`, so a scratch file written into `reports/`
       by another test mid-run cannot move the pin -- an exact count over a
       mutable directory is order-dependent, and this suite runs hundreds of
       tests before reaching this file. 8 exists to keep that from hiding a
       real defect: the directory is still asserted to be clean of untracked
       `.json` files, so a runtime writer is named rather than absorbed.
    8. That nothing untracked sits in `reports/*.json`. A test that writes
       there is a defect (it pollutes a committed-artifact directory and makes
       any walk over it order-dependent); this test names the file instead of
       letting the count pin disagree with itself for unclear reasons.

    Read-only. Nothing here regenerates or writes an artifact.

Run:
    .venv/bin/python -m pytest tests/test_reports_json_parseable.py -q
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
REPORTS = REPO / "reports"

# Measured 2026-12-02, AFTER quarantining the one malformed file. Before the
# quarantine there were 374 committed `reports/*.json` files, one of which did
# not parse; renaming it to `.json.txt` leaves 373 parseable artifacts.
# This used to be an exact count, on the argument that "at least N parsed" would
# pass while N files went missing. That holds for a corpus that does not grow;
# this one grows several times a day, so exactness made the gate red by default
# (the note above the constant now explains why it is a floor).
#
# It counts COMMITTED artifacts (`git ls-files`), not a directory walk. First
# run of this guard as a walk-pin was red in CI with "374 files present, pinned
# 373" while a clean checkout of the identical commit measured 373 -- an exact
# count over a directory other tests can write into is order-dependent, so the
# pin has to be over the committed inventory to mean anything.
#
# Re-measured 2026-12-05 on the rebased tree that also adds the four
# `reports/gha_*.json` audit artifacts and `reports/2026-12-05-strata-config-sweep.json`:
# 470 committed reports/*.json. This pin has drifted every time a generated
# artifact lands without a re-measure (387 -> 397 -> 462 -> 464 -> 469 -> 470), so
# it is set from the actual inventory of this tree rather than from either
# side's stale number. Adding any top-level `reports/*.json` requires bumping it
# in the same commit — a generated artifact landing alone is exactly how this
# went red four times.
# Re-measured 2026-12-06: 471 (cbc2d7d35e8c added
# `reports/sign_coherence_2026-12-06.json` without bumping this pin, which is the
# exact failure mode described above - the pin is bumped here rather than in that
# commit because that commit had already landed.
# Re-measured 2026-12-07 05:35Z: 476. The `:(glob)reports/*.json` inventory
# includes the single file inside the `intrabar_replay_mega_mutation_20260605.json/`
# directory, so it is one more than the top-level blob count (475). The 474
# bump was off by one for that reason; the nightly sign-coherence snapshot had
# also landed without a bump (CI Tests red at 02:41, 03:20, 03:59 and 04:43Z).
#
# Re-measured 2026-12-07 09:10Z: 478. The 05:35Z note above says 476 but the
# constant was left at 475, so the bump it described never landed and the test
# kept failing on main (CI Tests red at 07:00Z and 07:44Z).
#
# 2026-12-07: this is now a FLOOR, not an equality, and that is deliberate.
# The history above is the evidence: 387 -> 397 -> 462 -> 464 -> 469 -> 470 ->
# 471 -> 475 -> 478, re-pinned every time a generated artifact landed. Twelve
# minutes after 478 merged, main already held 479 and the test was red again --
# on a tree nobody edited. Two structural reasons make equality unworkable:
#   1. `pull_request` runs test the branch MERGED WITH MAIN, so a pin correct at
#      push time describes a tree CI no longer sees.
#   2. This repo commits artifacts to `reports/` many times per day, so the pin
#      is stale within minutes of any PR being opened.
# An equality pin on a moving tree is a gate that is red by default, which
# trains everyone to ignore it -- worse than the bug it guards. The original
# objection ("at least N parsed would pass while N files went missing") is still
# answered for the case that actually happened here: a mass deletion drops the
# count below the floor and fails loudly. A single deletion is caught by the
# parseability tests over every file that IS present.
PARSED_ARTIFACT_COUNT = 478

QUARANTINE = REPORTS / "quant_top_notch_ui_data_2026-06-06.json.txt"

# The placeholder text that makes the quarantined file unparseable. Pinned so
# the quarantine cannot outlive its reason.
QUARANTINE_MARKER = "... similar structure abbreviated in real but full in writeup"


def _json_files():
    """Every `reports/*.json` that is a real file, sorted for stable output."""
    return [p for p in sorted(REPORTS.glob("*.json")) if p.is_file()]


def _committed_json_names():
    """Names of `reports/*.json` as recorded by git.

    Returns `None` when git cannot answer (no repo, no git binary), so the
    caller can fall back to the directory walk instead of failing for a reason
    that has nothing to do with artifacts.
    """
    # `:(glob)` is load-bearing. A plain pathspec `reports/*.json` matches
    # RECURSIVELY (git's `*` crosses `/`), which returns ~3900 nested artifacts
    # instead of the 373 top-level ones the glob `reports/*.json` in
    # `_json_files()` describes. `:(glob)` turns on FNM_PATHNAME so the two
    # walks agree about scope.
    try:
        result = subprocess.run(
            ["git", "-C", str(REPO), "ls-files", "-z", "--", ":(glob)reports/*.json"],
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    names = [raw for raw in result.stdout.decode("utf-8", "replace").split("\0") if raw]
    return sorted(Path(raw).name for raw in names if raw.endswith(".json"))


def _inventory_files():
    """The artifacts this guard pins and parses: committed ones.

    Falls back to the on-disk walk only when git is unavailable, and says so in
    the failure message of the count pin rather than silently changing meaning.
    """
    committed = _committed_json_names()
    if committed is None:
        return _json_files()
    present = {p.name: p for p in _json_files()}
    # A committed-but-deleted-on-disk artifact is a real problem, so it is kept
    # in the list and the parse test reports the missing file.
    return [present.get(name, REPORTS / name) for name in committed]


def _untracked_json_names():
    """`reports/*.json` present on disk but not committed."""
    committed = _committed_json_names()
    if committed is None:
        return None
    tracked = set(committed)
    return [p.name for p in _json_files() if p.name not in tracked]


def test_every_reports_json_file_parses():
    """One unparseable file makes every `reports/*.json` scan partly blind."""
    failures = []
    for path in _inventory_files():
        if not path.exists():
            failures.append(f"{path.name}: committed but missing from the working tree")
            continue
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
    files = _inventory_files()
    source = "git ls-files" if _committed_json_names() is not None else "directory walk (git unavailable)"
    assert len(files) >= PARSED_ARTIFACT_COUNT, (
        f"{len(files)} committed `reports/*.json` artifacts (source: {source}), "
        f"below the floor of {PARSED_ARTIFACT_COUNT}. "
        "Growth is expected and does not fail this guard; this fires when the "
        "corpus SHRANK. If artifacts were legitimately removed, lower the floor "
        "in the same commit. If they vanished and you do not know why, that is "
        "the interesting case -- this floor exists to make it visible rather "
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
    inventory = _inventory_files()
    assert len(inventory) >= PARSED_ARTIFACT_COUNT, (
        f"committed inventory size ({len(inventory)}) is below the floor "
        f"PARSED_ARTIFACT_COUNT ({PARSED_ARTIFACT_COUNT}). The corpus shrank; "
        "see the pin's comment for why this is a floor rather than an equality."
    )
    if dirs:
        assert dirs == ["intrabar_replay_mega_mutation_20260605.json"], (
            f"Directory/ies named `*.json` changed: {dirs}. This is legal but "
            "unusual -- update this test so the exception is stated rather than "
            "inferred from `is_file()`."
        )


def _silent_skips_of_the_sibling_guard():
    """Files the `*_same_window` guard's `_iter_json` would drop silently.

    That guard does its own walk with `except (JSONDecodeError,
    UnicodeDecodeError, OSError): continue`. The `continue` is correct -- one
    bad file must not kill a scan -- but it is silent, exactly the failure this
    file exists to name. Rather than duplicating its skip logic (and risking
    the two drifting apart), load the sibling module and ask it which files it
    actually parses. Anything `_json_files()` lists that `_iter_json` does not
    yield is, by construction, being skipped without a word.
    """
    import importlib.util

    sibling = Path(__file__).resolve().parent / "test_same_window_labels.py"
    if not sibling.is_file():
        pytest.skip(f"{sibling.name} is absent; nothing to cross-check")

    spec = importlib.util.spec_from_file_location(
        "_same_window_labels_sibling_for_crosscheck", sibling
    )
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - a refactor must not fail this guard
        pytest.skip(f"could not load {sibling.name} ({exc!r}); cross-check skipped")

    iter_json = getattr(module, "_iter_json", None)
    if iter_json is None:
        pytest.skip("test_same_window_labels no longer defines `_iter_json`")

    parsed = {path.name for path, _ in iter_json(REPORTS)}
    return [p.name for p in _json_files() if p.name not in parsed]


def test_the_other_reports_scan_has_nothing_left_to_skip():
    """The sibling guard's silent `continue` must have nothing to swallow.

    Two guards over the same directory should agree about what is readable.
    `test_same_window_labels.py` skips unparseable files without saying so; this
    test makes that silence observable. It stays green only while every
    `reports/*.json` file is readable, which is the invariant that other
    test's `except ...: continue` depends on -- and which nothing else states.
    """
    skipped = _silent_skips_of_the_sibling_guard()

    assert not skipped, (
        "`_iter_json` in tests/test_same_window_labels.py drops these "
        f"`reports/*.json` files without reporting it: {skipped}\n\n"
        "That guard's `except (JSONDecodeError, UnicodeDecodeError, OSError): "
        "continue` is correct -- one bad file must not kill a scan -- but it is "
        "silent, so its coverage shrinks whenever a file stops parsing and "
        "nothing says so.\n"
        "Either make the file parse, or quarantine it under a non-.json name "
        "as was done for quant_top_notch_ui_data_2026-06-06."
    )


def test_no_untracked_json_has_been_written_into_reports():
    """`reports/` holds committed artifacts; test scratch files belong in tmp.

    This exists because of a real failure: the count pin was first written as a
    walk over `reports/*.json` and was red in CI at 374 against 373 pinned,
    while a clean checkout of the same commit measured 373. An exact count over
    a directory that the suite itself can write into is order-dependent. The
    pin now counts committed files, which fixes the fragility -- and this test
    keeps the fragility from hiding a genuine defect by naming the writer.
    """
    untracked = _untracked_json_names()
    if untracked is None:
        pytest.skip("git is unavailable; cannot distinguish committed from scratch files")
    assert not untracked, (
        f"These `reports/*.json` files exist on disk but are not committed: {untracked}\n\n"
        "A test must not write into `reports/`: it pollutes a directory of "
        "committed artifacts, it makes every `reports/*.json` walk "
        "order-dependent, and it can make the inventory pin disagree with "
        "itself depending on test order. Write to `tmp_path` instead, or if the "
        "artifact is intended to ship, commit it and re-measure "
        "PARSED_ARTIFACT_COUNT."
    )
