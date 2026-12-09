#!/usr/bin/env python3
"""Guard: every TIER1_STRATEGIES entry must point at a file that exists.

WHY THIS FILE EXISTS
    `incubator/backtest_team/forward_signal_scanner.py` keeps its scan universe
    in `TIER1_STRATEGIES`, each entry carrying a `"file"` path. On 2026-12-09,
    15 of 181 entries pointed at files that were never committed to the repo
    (11 `crypto_*_v1.py` claude_code_01 ships plus 4 `vt_*` baby strategies).
    `load_strategy_class()` printed

        [SKIP] strategy file not in repo (stale registry entry): ...

    and `scan_for_signals()` carried on, exiting 0 — so 8.3% of the scan
    universe was dead on every single run and the conclusion stayed green.

    The scanner now enforces the registry itself (`enforce_registry_files()` ->
    SystemExit(1)); this test is the pure-static second net so the next file
    deletion breaks CI instead of shrinking the scan silently.

    No imports of the scanner module: it needs pandas/numpy/requests and would
    reach the network. Everything here is ast parsing plus path checks.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCANNER_PATH = (
    REPO_ROOT / "incubator" / "backtest_team" / "forward_signal_scanner.py"
)


def _registry_entries() -> list[tuple[str, str]]:
    """Return [(strategy_class, registry_file_path)] parsed from the source."""
    tree = ast.parse(SCANNER_PATH.read_text(encoding="utf-8"))

    registry = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "TIER1_STRATEGIES"
            for target in node.targets
        ):
            registry = node.value
            break
    assert registry is not None, "TIER1_STRATEGIES dict not found in scanner"

    entries: list[tuple[str, str]] = []
    for key_node, value_node in zip(registry.keys, registry.values):
        assert isinstance(key_node, ast.Constant) and isinstance(
            key_node.value, str
        ), "registry keys must be plain string literals"
        file_value = None
        for sub_key, sub_value in zip(value_node.keys, value_node.values):
            if (
                isinstance(sub_key, ast.Constant)
                and sub_key.value == "file"
                and isinstance(sub_value, ast.Constant)
                and isinstance(sub_value.value, str)
            ):
                file_value = sub_value.value
                break
        assert file_value, f"{key_node.value} has no literal 'file' path"
        entries.append((key_node.value, file_value))
    return entries


REGISTRY_ENTRIES = _registry_entries()


def test_registry_is_not_empty():
    assert REGISTRY_ENTRIES, "TIER1_STRATEGIES parsed to zero entries"


@pytest.mark.parametrize(
    "class_name,rel_path",
    REGISTRY_ENTRIES,
    ids=[name for name, _ in REGISTRY_ENTRIES],
)
def test_registered_strategy_file_exists(class_name, rel_path):
    target = REPO_ROOT / rel_path
    assert target.is_file(), (
        f"{class_name} registers {rel_path}, which is not in the repo. "
        "Remove the dead registry entry (do not restore a guessed file) or "
        "commit the strategy."
    )


def test_scanner_fails_on_missing_registry_file():
    """The runtime guard must stay wired in, not just the static test."""
    source = SCANNER_PATH.read_text(encoding="utf-8")
    assert "def enforce_registry_files(" in source
    assert "enforce_registry_files()" in source
    # The old silent skip is exactly what this guard replaces.
    assert (
        "[SKIP] strategy file not in repo (stale registry entry): {file_path}"
        not in source
    )
