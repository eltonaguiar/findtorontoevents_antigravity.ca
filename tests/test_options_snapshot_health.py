import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "options_snapshot_health.py"
NOW = datetime(2026, 12, 4, 16, tzinfo=timezone.utc)


@pytest.fixture
def checker():
    assert SCRIPT.is_file(), "options snapshot checker has not been implemented"
    spec = importlib.util.spec_from_file_location("options_snapshot_health", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot(**changes):
    data = {
        "symbol": "MSFT",
        "expiry": "2026-12-05",
        "generated_at": "2026-12-04T15:59:00+00:00",
        "source_as_of": "2026-12-04T15:00:00+00:00",
        "calls": [{"bid": 1.0, "ask": 1.2, "openInterest": 5}],
        "puts": [],
    }
    data.update(changes)
    return data


def inventory(monkeypatch, checker, files):
    directory = Path("/virtual/option-chain")
    monkeypatch.setattr(Path, "is_dir", lambda p: p == directory)
    monkeypatch.setattr(Path, "iterdir", lambda p: iter(directory / name for name in files))

    def read(path, *args, **kwargs):
        value = files[path.name]
        if isinstance(value, Exception):
            raise value
        return value if isinstance(value, str) else json.dumps(value)

    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(Path, "write_text", lambda *a, **k: pytest.fail("snapshot modified"))
    return checker.check_directory(directory, NOW, 24)


def test_current_real_rows_are_usable_and_unchanged(checker, monkeypatch):
    data = snapshot()
    before = json.dumps(data, sort_keys=True)
    report = inventory(monkeypatch, checker, {"MSFT.json": data})
    assert report["state"] == "CURRENT_NONEMPTY"
    assert report["counts"]["real_usable_rows"] == 1
    assert report["counts"]["real_files"] == 1
    assert json.dumps(data, sort_keys=True) == before


def test_synthetic_never_satisfies_real_feed(checker, monkeypatch):
    data = snapshot(note="synthetic chain from spot price - for strategy testing only")
    report = inventory(monkeypatch, checker, {"BTCUSDT.json": data})
    assert report["state"] == "UNKNOWN"
    assert report["counts"]["synthetic_rows"] == 1
    assert report["counts"]["real_usable_rows"] == 0


def test_stale_and_expired_rows(checker, monkeypatch):
    stale = snapshot(source_as_of="2026-12-02T15:00:00Z")
    expired = snapshot(expiry="2026-12-03")
    report = inventory(monkeypatch, checker, {"MSFT.json": stale, "QQQ.json": expired})
    assert report["state"] == "STALE"
    assert report["counts"]["expired_rows"] == 1
    assert report["files"][1]["state"] == "CURRENT_EMPTY"


@pytest.mark.parametrize("timestamp", [None, "2026-12-04T15:00:00", "not-a-date", "2026-12-05T00:00:00Z"])
def test_source_timestamp_must_be_aware_and_not_future(checker, monkeypatch, timestamp):
    data = snapshot()
    if timestamp is None:
        del data["source_as_of"]
    else:
        data["source_as_of"] = timestamp
    report = inventory(monkeypatch, checker, {"MSFT.json": data})
    assert report["state"] == "UNKNOWN"
    assert report["files"][0]["source_timezone"] is None


@pytest.mark.parametrize("bid,ask,oi", [(2, 1, 1), (float("nan"), 2, 1), (1, float("inf"), 1), (0, 1, 1), (1, 2, 0), (1, 2, float("inf")), (True, 2, 1)])
def test_invalid_quote_or_oi_is_not_usable(checker, monkeypatch, bid, ask, oi):
    row = {"bid": bid, "ask": ask, "openInterest": oi}
    report = inventory(monkeypatch, checker, {"MSFT.json": snapshot(calls=[row])})
    assert report["state"] == "CURRENT_EMPTY"
    assert report["counts"]["valid_quote_oi_rows"] == 0


@pytest.mark.parametrize("value", ["not json", "[]", json.dumps(snapshot(calls={})), PermissionError("denied")])
def test_malformed_or_unreadable_files_are_explicit_failures(checker, monkeypatch, value):
    report = inventory(monkeypatch, checker, {"bad.json": value})
    assert report["state"] == "FAILED"
    assert report["files"][0]["error"]


def test_empty_and_missing_directory_are_not_healthy(checker, monkeypatch):
    assert inventory(monkeypatch, checker, {})["state"] == "UNKNOWN"
    monkeypatch.setattr(Path, "is_dir", lambda p: False)
    report = checker.check_directory(Path("/missing"), NOW, 24)
    assert report["state"] == "FAILED"
    assert report["error"]


def test_generator_schema_generated_at_is_not_source_time(checker, monkeypatch):
    data = snapshot()
    del data["source_as_of"]
    data["calls"][0]["openInterest"] = 5
    report = inventory(monkeypatch, checker, {"MSFT.json": data})
    assert report["state"] == "UNKNOWN"
    assert report["counts"]["real_usable_rows"] == 1
    assert report["files"][0]["source_timestamp_raw"] is None


def test_non_json_files_are_ignored_and_bad_row_shape_fails(checker, monkeypatch):
    report = inventory(monkeypatch, checker, {
        "ignore.txt": "not json",
        "bad.json": snapshot(calls=[None]),
    })
    assert report["state"] == "FAILED"
    assert len(report["files"]) == 1


def test_missing_expected_file_fails_even_with_current_real_snapshot(checker, monkeypatch):
    directory = Path("/virtual/option-chain")
    inventory(monkeypatch, checker, {"MSFT.json": snapshot()})
    report = checker.check_directory(directory, NOW, 24, expected=["MSFT.json", "QQQ.json"])
    assert report["state"] == "FAILED"
    assert report["files"][-1]["file"] == "QQQ.json"
    assert "missing" in report["files"][-1]["error"]


def test_untrusted_nonfinite_source_time_does_not_break_json_output(checker, monkeypatch, capsys):
    directory = Path("/virtual/option-chain")
    inventory(monkeypatch, checker, {"MSFT.json": snapshot(source_as_of=float("nan"))})
    assert checker.main(["--directory", str(directory), "--as-of", "2026-12-04T16:00:00Z"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "UNKNOWN"


def test_cli_pinned_time_and_invalid_parameters(checker, monkeypatch, capsys):
    directory = Path("/virtual/option-chain")
    inventory(monkeypatch, checker, {"MSFT.json": snapshot()})
    assert checker.main(["--directory", str(directory), "--as-of", "2026-12-04T16:00:00Z"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["checked_at_utc"] == "2026-12-04T16:00:00+00:00"
    assert checker.main(["--as-of", "2026-12-04T16:00:00"]) == 1
    assert json.loads(capsys.readouterr().out)["state"] == "FAILED"


def test_synthetic_rows_do_not_poison_or_inflate_real_feed(checker, monkeypatch):
    synthetic = snapshot(note="synthetic chain from spot price", source_as_of=None)
    real = snapshot(expiry="2026-12-04", source_as_of="2026-12-04T10:00:00-05:00")
    report = inventory(monkeypatch, checker, {"MSFT.json": real, "BTCUSDT.json": synthetic})
    assert report["state"] == "CURRENT_NONEMPTY"
    assert report["counts"]["usable_rows"] == 2
    assert report["counts"]["real_usable_rows"] == 1


def test_listing_error_is_reported(checker, monkeypatch):
    directory = Path("/virtual/option-chain")
    monkeypatch.setattr(Path, "is_dir", lambda p: True)

    def denied(path):
        raise PermissionError("access denied")

    monkeypatch.setattr(Path, "iterdir", denied)
    report = checker.check_directory(directory, NOW, 24)
    assert report["state"] == "FAILED"
    assert "access denied" in report["error"]
