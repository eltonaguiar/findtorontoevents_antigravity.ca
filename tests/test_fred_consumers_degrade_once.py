"""Degradation contract of the two scan-time FRED consumers.

Regression cover for the 2026-12-08 finding: ``macro_data_pipeline`` and
``fred_liquidity`` each called api.stlouisfed.org directly, so a rejected key
(the repo secret exists but FRED answers HTTP 400) produced one doomed request
and one ``FRED API error for <series>`` warning *per series*, and their outputs
(callable with nothing) went silently empty.

Contract under test:
  * both modules route through ``bond_data_fred.fetch_fred_recent`` and so
    inherit the keyless fredgraph.csv fallback + run-scoped circuit breaker;
  * a rejected key is probed once per run, not once per series;
  * the keyless csv backend costs at most one cheap probe plus one bounded
    retry per run, never one attempt per series;
  * exactly one warning per module per run, and it names the degraded output
    (``macro risk score`` / ``net liquidity``);
  * no per-series ``FRED API error`` line survives anywhere.

Network-free: every backend is monkeypatched.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

import alpha_engine.bond_data_fred as bdf
import alpha_engine.fred_liquidity as fl
import alpha_engine.macro_data_pipeline as mdp

def _http_error(code: int):
    import urllib.error
    return urllib.error.HTTPError("https://api.stlouisfed.org", code,
                                  "Bad Request", {}, None)


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(bdf, "CACHE_DIR", Path(tmp_path))
    # reset_run_state() owns the full set of circuit keys — never hand-build
    # the dict here or a new key silently KeyErrors the whole suite.
    bdf.reset_run_state()
    monkeypatch.setenv("SKIP_FRED", "0")
    monkeypatch.setenv("FRED_API_KEY", "x" * 32)
    # No optional backends on the test host, and no live fredapi import.
    monkeypatch.setattr(bdf, "_module_available", lambda name: False)
    # No network: the keyless public mirrors are covered by their own suite.
    monkeypatch.setattr(bdf, "_MIRROR_FETCHERS", {})
    monkeypatch.setattr(bdf, "_MIRROR_FALLBACKS", {})

    monkeypatch.setattr(mdp, "_cache", {})
    monkeypatch.setattr(mdp, "SNAPSHOT_PATH", Path(tmp_path) / "macro.json")
    monkeypatch.setattr(mdp, "CB_PATH", Path(tmp_path) / "cb.json")
    mdp.reset_run_state()

    monkeypatch.setattr(fl, "_cache", {})
    fl.reset_run_state()

    yield
    mdp.reset_run_state()
    fl.reset_run_state()


def _dead_key_and_dead_csv(monkeypatch):
    """Rejected key + unreachable keyless csv: the 2026-12-08 outage shape."""
    attempts = {"keyed": 0, "csv": 0}

    def _bad_key(sid, s, e):
        attempts["keyed"] += 1
        raise _http_error(400)

    def _csv_timeout(sid, s, e):
        attempts["csv"] += 1
        raise TimeoutError("FRED backend exceeded 10s timeout")

    monkeypatch.setattr(bdf, "_fetch_via_fred_json", _bad_key)
    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv_timeout)
    return attempts


def test_fetch_fred_recent_returns_newest_first_hits_the_shared_chain(monkeypatch):
    seen = {}

    def _csv(sid, start, end):
        seen["sid"], seen["start"], seen["end"] = sid, start, end
        return [{"date": f"2026-12-0{i}", "value": float(i)} for i in range(1, 8)]

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv)

    rows = bdf.fetch_fred_recent("WALCL", limit=3)

    assert [r["date"] for r in rows] == ["2026-12-07", "2026-12-06", "2026-12-05"]
    assert seen["sid"] == "WALCL"
    assert seen["start"] < seen["end"]


def test_fetch_fred_recent_caps_every_backend_at_the_consumer_budget(monkeypatch):
    """The consumers' 10s per-request cap must survive the move to this module."""
    budgets = {}

    def _fake_series(series_id, start, end, max_age_hours=24, use_cache=True,
                     max_backend_timeout_s=None):
        budgets["cap"] = max_backend_timeout_s
        return [{"date": "2026-12-01", "value": 1.0}]

    monkeypatch.setattr(bdf, "fetch_fred_series", _fake_series)
    bdf.fetch_fred_recent("DFF", limit=120)
    assert budgets["cap"] == pytest.approx(10.0)


def test_macro_pipeline_warns_once_and_names_the_degraded_score(monkeypatch, caplog):
    attempts = _dead_key_and_dead_csv(monkeypatch)
    # Both FRED and the Yahoo fallback are down.
    monkeypatch.setattr(mdp, "_fetch_yahoo", lambda symbol: None)

    with caplog.at_level(logging.DEBUG, logger="alpha_engine"):
        snap = mdp.run_macro_pipeline()

    assert snap["source"] in ("CIRCUIT_BREAKER_DEFAULT", "YAHOO_FALLBACK")
    assert attempts["keyed"] == 1, "a rejected key must be probed once per run"
    assert attempts["csv"] == 2, (
        "csv: one cheap probe + the single bounded retry, then cached dead")

    msgs = [r.getMessage() for r in caplog.records]
    assert not [m for m in msgs if "FRED API error" in m], msgs
    macro_warnings = [m for m in msgs if "[macro_data_pipeline]" in m
                      and "macro risk score is degraded" in m]
    assert len(macro_warnings) == 1, msgs
    # The single warning must name the degraded output, not just FRED.
    assert "macro risk score" in macro_warnings[0]


def test_macro_pipeline_second_run_does_not_repeat_the_warning(monkeypatch, caplog):
    _dead_key_and_dead_csv(monkeypatch)
    monkeypatch.setattr(mdp, "_fetch_yahoo", lambda symbol: None)

    with caplog.at_level(logging.DEBUG, logger="alpha_engine"):
        mdp.run_macro_pipeline()
        mdp.run_macro_pipeline()

    msgs = [r.getMessage() for r in caplog.records]
    assert sum("macro risk score is degraded" in m for m in msgs) == 1, msgs


def test_macro_pipeline_still_uses_keyless_csv_when_the_key_is_rejected(monkeypatch):
    """The whole point: a bad key must not zero out the macro inputs."""
    monkeypatch.setattr(bdf, "_fetch_via_fred_json",
                        lambda sid, s, e: (_ for _ in ()).throw(_http_error(400)))

    values = {"T10Y2Y": 0.42, "T10Y3M": 0.31, "DFF": 4.25}

    def _csv(sid, start, end):
        return [{"date": "2026-12-05", "value": values[sid]},
                {"date": "2026-12-04", "value": values[sid] - 0.01}]

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv)

    snap = mdp.run_macro_pipeline()

    assert snap["source"] == "FRED"
    assert snap["series"]["yield_curve_10y2y"] == pytest.approx(0.42)
    assert snap["series"]["fed_funds_rate"] == pytest.approx(4.25)


def test_fred_liquidity_warns_once_and_names_net_liquidity(monkeypatch, caplog):
    attempts = _dead_key_and_dead_csv(monkeypatch)

    with caplog.at_level(logging.DEBUG, logger="alpha_engine"):
        liq = fl.get_net_liquidity()
        macro = fl.get_macro_signal()

    assert liq["available"] is False
    assert macro["macro_signal"] == "NEUTRAL"
    # 3 net-liquidity series + T10Y2Y: one keyed probe, one csv probe.
    assert attempts["keyed"] == 1, "a rejected key must be probed once per run"
    assert attempts["csv"] == 2, (
        "csv: one cheap probe + the single bounded retry, then cached dead")

    msgs = [r.getMessage() for r in caplog.records]
    assert not [m for m in msgs if "FRED API error" in m], msgs
    fl_warnings = [m for m in msgs if m.startswith("[fred_liquidity] FRED unavailable")]
    assert len(fl_warnings) == 1, msgs
    assert "net liquidity" in fl_warnings[0]


def test_fred_liquidity_uses_keyless_csv_when_the_key_is_rejected(monkeypatch):
    monkeypatch.setattr(bdf, "_fetch_via_fred_json",
                        lambda sid, s, e: (_ for _ in ()).throw(_http_error(400)))

    values = {"WALCL": 7_000_000.0, "RRPONTSYD": 400.0, "WTREGEN": 800_000.0,
              "T10Y2Y": 0.35}

    def _csv(sid, start, end):
        return [{"date": "2026-12-05", "value": values[sid]},
                {"date": "2026-12-01", "value": values[sid]}]

    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _csv)

    liq = fl.get_net_liquidity()

    assert liq["available"] is True
    assert liq["fed_bs_b"] == pytest.approx(7000.0)
    assert liq["net_liquidity_b"] == pytest.approx(7000.0 - 400.0 - 800.0)
