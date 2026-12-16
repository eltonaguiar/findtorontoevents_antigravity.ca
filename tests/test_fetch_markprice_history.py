"""Offline tests for tools/fetch_markprice_history.py.

The mark-price archive is what makes the funding-rate archive measurable at the
funding timestamp (mark-to-market). These tests pin the three behaviours that
matter and that need no network:

  * the funding archive reader tolerates blank/garbage lines;
  * write_rows merges by funding_time_ms, dedupes and stays time-sorted;
  * enrich never re-fetches an already-archived timestamp and never writes a
    row whose mark price could not be fetched (a null mark would poison MTM).

Run: python -m pytest tests/test_fetch_markprice_history.py -q
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import tools.fetch_markprice_history as mph


@pytest.fixture()
def dirs(tmp_path, monkeypatch):
    src = tmp_path / "funding_rate_archive"
    out = tmp_path / "funding_rate_archive_markprice"
    src.mkdir()
    monkeypatch.setattr(mph, "SRC_DIR", src)
    monkeypatch.setattr(mph, "OUT_DIR", out)
    return src, out


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_ms_of_is_utc_epoch_millis():
    assert mph.ms_of("1970-01-01T00:00:00") == 0
    assert mph.ms_of("2026-01-01T00:00:00") == 1767225600000


def test_load_funding_skips_blank_and_garbage(dirs):
    src, _ = dirs
    (src / "BTCUSDT.jsonl").write_text(
        '{"funding_time_ms": 1000, "funding_rate": 0.0001}\n'
        "\n"
        "not json\n"
        '{"funding_rate": 0.0002}\n'
        '{"funding_time_ms": 2000, "funding_rate": 0.0003}\n',
        encoding="utf-8",
    )
    rows = mph.load_funding("BTCUSDT")
    assert [r["funding_time_ms"] for r in rows] == [1000, 2000]


def test_load_funding_missing_file_is_empty(dirs):
    assert mph.load_funding("NOPEUSDT") == []


def test_write_rows_dedupes_and_sorts(dirs):
    _, out = dirs
    mph.write_rows("BTCUSDT", [
        {"funding_time_ms": 3000, "funding_rate": 0.3, "mark_price": 30.0},
        {"funding_time_ms": 1000, "funding_rate": 0.1, "mark_price": 10.0},
    ])
    mph.write_rows("BTCUSDT", [
        {"funding_time_ms": 2000, "funding_rate": 0.2, "mark_price": 20.0},
        {"funding_time_ms": 1000, "funding_rate": 0.1, "mark_price": 99.0},  # update wins
    ])
    rows = _read_jsonl(out / "BTCUSDT.jsonl")
    assert [r["funding_time_ms"] for r in rows] == [1000, 2000, 3000]
    assert rows[0]["mark_price"] == 99.0  # later write replaces the same timestamp
    assert rows[0]["funding_rate"] == 0.1
    assert not (out / "BTCUSDT.jsonl.tmp").exists()


def test_load_existing_reads_timestamps(dirs):
    _, out = dirs
    out.mkdir()
    _write_jsonl(out / "ETHUSDT.jsonl", [
        {"funding_time_ms": 5, "mark_price": 1.0},
        {"funding_time_ms": 7, "mark_price": 2.0},
    ])
    assert mph.load_existing("ETHUSDT") == {5, 7}
    assert mph.load_existing("MISSING") == set()


def test_enrich_skips_existing_and_failed_fetches(dirs, monkeypatch):
    src, out = dirs
    _write_jsonl(src / "SOLUSDT.jsonl", [
        {"funding_time_ms": 1000, "funding_rate": 0.001, "source": "okx"},
        {"funding_time_ms": 2000, "funding_rate": 0.002, "source": "okx"},
        {"funding_time_ms": 3000, "funding_rate": 0.003, "source": "okx"},
    ])
    out.mkdir()
    _write_jsonl(out / "SOLUSDT.jsonl", [
        {"funding_time_ms": 1000, "funding_rate": 0.001, "mark_price": 55.0, "source": "okx"},
    ])

    calls = []

    def fake_fetch(symbol, ts_ms, timeout=30):
        calls.append((symbol, ts_ms))
        return None if ts_ms == 2000 else 60.0  # 2000 must be dropped, not nulled

    monkeypatch.setattr(mph, "fetch_mark", fake_fetch)

    n = mph.enrich("SOLUSDT", None)
    assert n == 1
    assert calls == [("SOLUSDT", 2000), ("SOLUSDT", 3000)]  # 1000 already archived

    rows = _read_jsonl(out / "SOLUSDT.jsonl")
    assert [r["funding_time_ms"] for r in rows] == [1000, 3000]
    assert all(r["mark_price"] is not None for r in rows)
    assert rows[1]["mark_price"] == 60.0
    assert rows[1]["funding_rate"] == 0.003
    assert rows[1]["source"] == "okx"


def test_enrich_since_filters_older_rows(dirs, monkeypatch):
    src, _ = dirs
    _write_jsonl(src / "XRPUSDT.jsonl", [
        {"funding_time_ms": 1000, "funding_rate": 0.001},
        {"funding_time_ms": 5000, "funding_rate": 0.002},
    ])
    monkeypatch.setattr(mph, "fetch_mark", lambda symbol, ts_ms, timeout=30: 1.5)

    assert mph.enrich("XRPUSDT", since_ms=4000) == 1
    rows = _read_jsonl(mph.OUT_DIR / "XRPUSDT.jsonl")
    assert [r["funding_time_ms"] for r in rows] == [5000]


def test_enrich_empty_archive_is_noop(dirs, monkeypatch):
    monkeypatch.setattr(mph, "fetch_mark", lambda *a, **k: pytest.fail("should not fetch"))
    assert mph.enrich("GHOSTUSDT", None) == 0


def test_fetch_mark_parses_close_column(monkeypatch):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps([[0, "1", "2", "3", "12345.6", "0", 0]]).encode()

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=30: _Resp())
    assert mph.fetch_mark("BTCUSDT", 1000) == 12345.6


def test_fetch_mark_returns_none_on_http_error(monkeypatch):
    import urllib.error

    def boom(req, timeout=30):
        raise urllib.error.URLError("blocked")

    monkeypatch.setattr("urllib.request.urlopen", boom)
    assert mph.fetch_mark("BTCUSDT", 1000) is None


def test_fetch_mark_returns_none_on_empty_payload(monkeypatch):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"[]"

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=30: _Resp())
    assert mph.fetch_mark("BTCUSDT", 1000) is None
