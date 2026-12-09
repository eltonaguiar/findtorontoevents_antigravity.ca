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
<<<<<<< HEAD
    monkeypatch.setattr(bdf, "_RUN_STATE", {
        "key_warning_logged": False,
        "csv_dead": False,
        "csv_dead_reason": "",
        "csv_ok": False,
        "fetch_failure_logged": False,
    })
=======
    for var in ("FRED_CSV_TIMEOUT_S", "FRED_CSV_PROBE_TIMEOUT_S",
                "FRED_CSV_PROBE_RETRY_TIMEOUT_S", "FRED_FETCH_TIMEOUT_S"):
        monkeypatch.delenv(var, raising=False)
    # reset_run_state() owns the full set of circuit keys — never hand-build
    # the dict here or a new key silently KeyErrors the whole suite.
    bdf.reset_run_state()
    # No network: the keyless public mirrors have their own suite.
    monkeypatch.setattr(bdf, "_MIRROR_FETCHERS", {})
    monkeypatch.setattr(bdf, "_MIRROR_FALLBACKS", {})
>>>>>>> origin/main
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

<<<<<<< HEAD
    assert attempts["n"] == 1, "csv backend must be probed once per run"
=======
    # Probe + the one bounded retry, then the endpoint is cached dead.
    assert attempts["n"] == 2, "csv backend: 1 probe + 1 retry, then cached"
>>>>>>> origin/main
    assert out == {sid: [] for sid in SERIES}
    msgs = [r.getMessage() for r in caplog.records]
    assert any("macro inputs disabled" in m for m in msgs)
    # The per-series "all FRED backends failed" line is emitted once, not 6x.
    assert sum("all FRED backends failed" in m for m in msgs) == 1


<<<<<<< HEAD
=======
def _capture_budgets(monkeypatch):
    """Record the wall-clock budget passed to every backend call."""
    budgets: list[float] = []
    real = bdf._call_with_timeout

    def _spy(fn, args, timeout_s):
        budgets.append(float(timeout_s))
        return real(fn, args, timeout_s)

    monkeypatch.setattr(bdf, "_call_with_timeout", _spy)
    return budgets


def test_probe_timeout_retries_once_then_recovers(monkeypatch, caplog):
    """2026-12-09 CI finding: an 8s probe timeout must not kill the whole run.

    Scheduled run 48203008737 lost fredgraph_csv for the run because the first
    probe timed out at 8s while the endpoint was alive (slow CI egress). The
    first timeout now earns one longer retry; once that succeeds the rest of
    the series reuse the budget that worked.
    """
    budgets = _capture_budgets(monkeypatch)
    calls = {"n": 0}

    def _csv(sid, s, e):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("FRED backend exceeded 8s timeout")
        return _rows(sid)

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv)

    with caplog.at_level(logging.INFO, logger=bdf.logger.name):
        out = bdf.fetch_bond_bundle(365, series=SERIES)

    unique = len(set(SERIES))  # DGS2 repeats and is served from the cache
    assert all(out[sid] for sid in SERIES), out
    assert calls["n"] == unique + 1, "one probe timeout + one retry"
    assert budgets[0] == pytest.approx(8.0), "first call keeps the cheap probe"
    assert budgets[1] == pytest.approx(30.0), "retry gets the bounded budget"
    # Once the retry works, later series use the (full, uncapped) budget.
    assert budgets[2:] == [pytest.approx(90.0)] * (unique - 1), budgets
    msgs = [r.getMessage() for r in caplog.records]
    # No "disabled for the rest of this run" warning on a recoverable timeout.
    assert not any("disabled for the rest of this run" in m for m in msgs)
    assert sum("probe timed out" in m for m in msgs) == 1
    assert sum("fetched " in m for m in msgs) == unique


def test_probe_retry_budget_is_tunable(monkeypatch):
    monkeypatch.setenv("FRED_CSV_PROBE_RETRY_TIMEOUT_S", "12")
    budgets = _capture_budgets(monkeypatch)
    calls = {"n": 0}

    def _csv(sid, s, e):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("FRED backend exceeded 8s timeout")
        return _rows(sid)

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv)
    bdf.fetch_bond_bundle(365, series=["DGS2", "DGS10"])

    # probe, bounded retry, then the full budget for the second series
    assert budgets == [pytest.approx(8.0), pytest.approx(12.0),
                       pytest.approx(90.0)]


def test_consumer_ceiling_does_not_cap_the_csv_retry(monkeypatch, caplog):
    """macro_data_pipeline/fred_liquidity pass timeout_s=10; the retry is the
    escape hatch and must still get the full FRED_CSV_PROBE_RETRY_TIMEOUT_S."""
    budgets = _capture_budgets(monkeypatch)
    calls = {"n": 0}

    def _csv(sid, s, e):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("FRED backend exceeded 8s timeout")
        return [{"date": f"2026-12-0{i + 1}", "value": 100.0 + i}
                for i in range(3)]

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv)

    with caplog.at_level(logging.INFO, logger=bdf.logger.name):
        walcl = bdf.fetch_fred_recent("WALCL", limit=2, timeout_s=10)
        rrpon = bdf.fetch_fred_recent("RRPONTSYD", limit=2, timeout_s=10)

    assert walcl and rrpon
    assert budgets[0] == pytest.approx(8.0)
    assert budgets[1] == pytest.approx(30.0)
    # After the success every later consumer call keeps the working budget.
    assert budgets[2:] == [pytest.approx(30.0)] * (len(budgets) - 2), budgets
    msgs = [r.getMessage() for r in caplog.records]
    assert sum("probe timed out" in m for m in msgs) == 1


def test_retry_that_also_times_out_is_definitive_and_logged_once(monkeypatch,
                                                                 caplog):
    attempts = {"n": 0}

    def _timeout(sid, s, e):
        attempts["n"] += 1
        raise TimeoutError("FRED backend exceeded 30s timeout")

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _timeout)

    with caplog.at_level(logging.INFO, logger=bdf.logger.name):
        out = bdf.fetch_bond_bundle(365, series=SERIES)

    assert out == {sid: [] for sid in SERIES}
    assert attempts["n"] == 2, "one probe + one retry, never one per series"
    msgs = [r.getMessage() for r in caplog.records]
    warnings = [r for r in caplog.records
                if r.levelno >= logging.WARNING
                and "macro inputs disabled" in r.getMessage()]
    assert len(warnings) == 1, msgs
    assert sum("all FRED backends failed" in m for m in msgs) == 1


def test_non_timeout_probe_failure_is_definitive(monkeypatch, caplog):
    """A 403/404 means the endpoint is there and refuses: no second budget."""
    attempts = {"n": 0}

    def _forbidden(sid, s, e):
        attempts["n"] += 1
        raise _http_error(403)

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _forbidden)

    with caplog.at_level(logging.INFO, logger=bdf.logger.name):
        out = bdf.fetch_bond_bundle(365, series=SERIES)

    assert out == {sid: [] for sid in SERIES}
    assert attempts["n"] == 1, "an HTTP error must not earn the long retry"
    assert not any("probe timed out" in r.getMessage() for r in caplog.records)


>>>>>>> origin/main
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
<<<<<<< HEAD
=======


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
    assert attempts["csv"] == 2, "csv: one cheap probe + one bounded retry"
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
>>>>>>> origin/main
