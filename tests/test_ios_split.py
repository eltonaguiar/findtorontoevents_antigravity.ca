"""Tests for tools/ios_split.py (R1 one-config split)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.ios_split import DEFAULT_CONFIG, split_rows  # noqa: E402

ROWS = [
    {"asset_class": "CRYPTO", "closed_at": "2026-01-02", "hold_days": 2},
    {"asset_class": "CRYPTO", "closed_at": "2026-01-05", "hold_days": 3},
    {"asset_class": "CRYPTO", "closed_at": "2026-01-10", "hold_days": 1},
    {"asset_class": "CRYPTO", "closed_at": "2026-01-20", "hold_days": 4},
    {"asset_class": "CRYPTO", "closed_at": "2026-02-01", "hold_days": 2},
    {"asset_class": "EQUITY", "closed_at": "2026-01-03", "hold_days": 1},
    {"asset_class": "EQUITY", "closed_at": "2026-01-09", "hold_days": 1},
]


def test_split_ratio_and_order():
    res = split_rows(ROWS)
    crypto = res["classes"]["CRYPTO"]
    assert crypto["n"] == 5
    assert len(crypto["train_ids"]) + len(crypto["test_ids"]) + crypto["purged"] == 5
    # chronological: every train id precedes every test id
    assert max(crypto["train_ids"]) < min(crypto["test_ids"])


def test_purge_uses_hold_capped():
    res = split_rows(ROWS, {"purge_cap_days": 1})
    assert res["classes"]["CRYPTO"]["purge_days"] <= 1


def test_run_stamp_first_and_deterministic():
    a, b = split_rows(ROWS), split_rows(ROWS)
    assert a["run_stamp"].startswith("RUN-STAMP v1 ")
    assert "seed=42" in a["run_stamp"] and "split=0.6/0.4" in a["run_stamp"]
    assert a["run_stamp"].split("ts=")[1].split(" ")[0] == b["run_stamp"].split("ts=")[1].split(" ")[0]


def test_rows_without_closed_at_are_skipped():
    res = split_rows([{"asset_class": "BOND"}] + ROWS)
    assert "BOND" not in res["classes"]


def test_defaults_match_board_decision():
    assert DEFAULT_CONFIG["split"] == 0.6
    assert DEFAULT_CONFIG["purge_cap_days"] == 30
    assert DEFAULT_CONFIG["seed"] == 42
