"""Circuit-breaker + keyless behaviour of alpha_engine.bond_data_fred.

Network-free: every backend is monkeypatched. Regression cover for the
2026-12-08 finding — empty FRED_API_KEY produced two import/400 errors per
series and a dead keyless backend cost 6 x 30s per run.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

import alpha_engine.bond_data_fred as bdf

SERIES = ["DGS2", "DGS10", "DGS2", "T10Y2Y", "FEDFUNDS", "VIXCLS"]


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(bdf, "CACHE_DIR", Path(tmp_path))
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setenv("SKIP_FRED", "0")
    monkeypatch.setattr(bdf, "_RUN_STATE", {
        "key_warning_logged": False,
        "keyed_dead": False,
        "keyed_dead_reason": "",
        "csv_dead": False,
        "csv_dead_reason": "",
        "csv_ok": False,
        "fetch_failure_logged": False,
    })
    yield


def _rows(sid):
    return [{"date": "2026-12-01", "value": 4.0}]


def test_missing_key_skips_keyed_backends_once(monkeypatch, caplog):
    calls = {"fred_json": 0, "fredapi": 0, "pdr": 0}

    def _boom(name):
        def _f(*a, **k):
            calls[name] += 1
            raise RuntimeError("should not be called")
        return _f

    monkeypatch.setattr(bdf, "_fetch_via_fred_json", _boom("fred_json"))
    monkeypatch.setattr(bdf, "_fetch_via_fredapi", _boom("fredapi"))
    monkeypatch.setattr(bdf, "_fetch_via_pdr", _boom("pdr"))
    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv",
                        lambda sid, s, e: _rows(sid))

    with caplog.at_level(logging.INFO, logger=bdf.logger.name):
        out = bdf.fetch_bond_bundle(365, series=SERIES)

    assert calls == {"fred_json": 0, "fredapi": 0, "pdr": 0}
    assert all(out[sid] for sid in SERIES)
    key_warnings = [r for r in caplog.records
                    if "FRED_API_KEY not set" in r.getMessage()]
    assert len(key_warnings) == 1, [r.getMessage() for r in key_warnings]


def test_csv_failure_is_cached_for_the_run(monkeypatch, caplog):
    attempts = {"n": 0}

    def _timeout(sid, s, e):
        attempts["n"] += 1
        raise TimeoutError("FRED backend exceeded 10s timeout")

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _timeout)
    monkeypatch.setattr(bdf, "_fetch_via_fred_json", _timeout)  # unused: no key

    with caplog.at_level(logging.INFO, logger=bdf.logger.name):
        out = bdf.fetch_bond_bundle(365, series=SERIES)

    assert attempts["n"] == 1, "csv backend must be probed once per run"
    assert out == {sid: [] for sid in SERIES}
    msgs = [r.getMessage() for r in caplog.records]
    assert any("macro inputs disabled" in m for m in msgs)
    # The per-series "all FRED backends failed" line is emitted once, not 6x.
    assert sum("all FRED backends failed" in m for m in msgs) == 1


def test_keyed_backend_still_runs_when_key_present(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "a" * 32)
    seen = {"fred_json": 0, "csv": 0}

    def _json(sid, s, e):
        seen["fred_json"] += 1
        return _rows(sid)

    def _csv(sid, s, e):
        seen["csv"] += 1
        return _rows(sid)

    monkeypatch.setattr(bdf, "_fetch_via_fred_json", _json)
    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv)

    out = bdf.fetch_bond_bundle(365, series=["DGS10", "DGS2"])

    assert seen["fred_json"] == 2
    assert seen["csv"] == 0  # keyed backend succeeded, csv never needed
    assert out["DGS10"] and out["DGS2"]


def test_skip_fred_still_short_circuits(monkeypatch):
    monkeypatch.setenv("SKIP_FRED", "1")
    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv",
                        lambda *a, **k: pytest.fail("must not fetch"))
    out = bdf.fetch_bond_bundle(365, series=["DGS10"])
    assert out == {"DGS10": []}


def _http_error(code):
    import urllib.error
    return urllib.error.HTTPError("https://api.stlouisfed.org", code,
                                  "Bad Request", {}, None)


def test_rejected_key_kills_the_keyed_chain_once(monkeypatch, caplog):
    """FRED answers 400 for a malformed/expired key: stop paying it per series."""
    monkeypatch.setenv("FRED_API_KEY", "x" * 32)
    attempts = {"json": 0, "csv": 0}

    def _bad_key(sid, s, e):
        attempts["json"] += 1
        raise _http_error(400)

    def _csv_timeout(sid, s, e):
        attempts["csv"] += 1
        raise TimeoutError("FRED backend exceeded 8s timeout")

    monkeypatch.setattr(bdf, "_fetch_via_fred_json", _bad_key)
    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv_timeout)
    monkeypatch.setattr(bdf, "_module_available", lambda name: False)

    with caplog.at_level(logging.INFO, logger=bdf.logger.name):
        out = bdf.fetch_bond_bundle(365, series=SERIES)

    assert attempts["json"] == 1, "a rejected key must be probed once per run"
    assert attempts["csv"] == 1
    assert out == {sid: [] for sid in SERIES}
    msgs = [r.getMessage() for r in caplog.records]
    assert sum("FRED_API_KEY rejected" in m for m in msgs) == 1
    # the two optional backends must not be attempted at all
    assert not any("No module named" in m for m in msgs)


def test_optional_backends_skipped_when_not_installed(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "x" * 32)
    called = {"fredapi": 0, "pdr": 0}

    monkeypatch.setattr(bdf, "_module_available", lambda name: False)
    monkeypatch.setattr(bdf, "_fetch_via_fred_json", lambda sid, s, e: _rows(sid))
    monkeypatch.setattr(bdf, "_fetch_via_fredapi",
                        lambda sid, s, e: called.__setitem__("fredapi", called["fredapi"] + 1) or _rows(sid))
    monkeypatch.setattr(bdf, "_fetch_via_pdr",
                        lambda sid, s, e: called.__setitem__("pdr", called["pdr"] + 1) or _rows(sid))

    out = bdf.fetch_bond_bundle(365, series=["DGS10"])
    assert out["DGS10"]
    assert called == {"fredapi": 0, "pdr": 0}
