"""Keyless public mirrors for the three net-liquidity inputs.

fred.stlouisfed.org is blocked from GitHub Actions egress (probe dispatch
48235992990, 2026-12-09: HTTP/2 reset in <1s, HTTP/1.1 zero bytes at 60s) and
the keyed API answers HTTP 400 while the repo secret is stale. WALCL, WTREGEN
and RRPONTSYD are also published keyless by their primary agencies, from hosts
the same probe measured as reachable:

    federalreserve.gov (H.4.1)      200, 681 KB, ttfb 55 ms
    markets.newyorkfed.org (RP)     200, 3.5 KB, 219 ms
    api.fiscaldata.treasury.gov     200, 4.2 KB, 460 ms

Contract under test:
  * H.4.1 parsing yields the weekly Wednesday WALCL/WTREGEN levels in millions,
    with the prior week derived from the release's own change column;
  * the NY Fed operations feed is summed per date and converted to billions;
  * the Treasury DTS fallback keeps Wednesday rows only;
  * the mirror is a rung in bond_data_fred's chain, served before the blocked
    fredgraph.csv, and makes the net-liquidity consumer available again;
  * an unreachable mirror host is probed once per run, not once per series.

Network-free: ``_http_get_text`` is monkeypatched everywhere.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

import alpha_engine.bond_data_fred as bdf
import alpha_engine.fred_liquidity as fl

# --- fixtures shaped like the real payloads ---------------------------------
H41_HTML = """
<table><tr><td id="t1h1c1">Reserve Bank credit</td>
<td id="t1h1c3"> Wednesday Dec 2, 2026 </td></tr>
<tr><td id="t2r19c1">Deposits with F.R. Banks</td>
<td id="t2r19c2"> 1,224,978 </td><td id="t2r19c3"> + 47,824 </td>
<td id="t2r19c4"> + 56,250 </td><td id="t2r19c5"> 1,199,449 </td></tr>
<tr><td id="t2r21c1">U.S. Treasury, General Account</td>
<td id="t2r21c2"> 962,700 </td><td id="t2r21c3"> + 60,662 </td>
<td id="t2r21c4"> + 25,533 </td><td id="t2r21c5"> 944,665 </td></tr>
<tr><td id="t7r25c1">Total assets</td><td id="t7r25c2"> (0) </td>
<td id="t7r25c3"> 6,737,773 </td><td id="t7r25c4"> + 5,729 </td>
<td id="t7r25c5"> + 201,992 </td></tr>
<tr><td id="t8r14c1">U.S. Treasury, General Account</td>
<td id="t8r14c2"> 0 </td><td id="t8r14c3"> 944,665 </td>
<td id="t8r14c4"> + 21,102 </td><td id="t8r14c5"> + 36,142 </td></tr>
<tr><td id="t9r14c1">Total assets</td><td id="t9r14c2"> 6,737,773 </td>
<td id="t9r14c3"> 186,598 </td><td id="t9r14c4"> 3,458,612 </td>
<td id="t9r14c5"> 115,209 </td><td id="t9r14c6"> 241,299 </td>
<td id="t9r14c7"> 537,272 </td><td id="t9r14c8"> 457,556 </td>
<td id="t9r14c9"> 433,225 </td><td id="t9r14c10"> 105,121 </td>
<td id="t9r14c11"> 65,276 </td><td id="t9r14c12"> 102,826 </td>
<td id="t9r14c13"> 336,748 </td><td id="t9r14c14"> 698,032 </td></tr>
</table>
"""

RRP_JSON = json.dumps({"repo": {"operations": [
    {"operationId": "RP 120726 2", "operationDate": "2026-12-07",
     "operationType": "Reverse Repo", "totalAmtAccepted": 686000000},
    # Two operations on one date must be summed (686 + 100 = 0.786B).
    {"operationId": "RP 120726 27", "operationDate": "2026-12-07",
     "operationType": "Reverse Repo", "totalAmtAccepted": 100000000},
    {"operationId": "RP 120826 2", "operationDate": "2026-12-08",
     "operationType": "Reverse Repo", "totalAmtAccepted": 481000000},
    {"operationId": "RP 120926 1", "operationDate": "2026-12-09",
     "operationType": "Reverse Repo", "totalAmtAccepted": 123000000},
    {"operationId": "SRF 120726 1", "operationDate": "2026-12-07",
     "operationType": "Repo", "totalAmtAccepted": 999000000},
]}})

TGA_JSON = json.dumps({"data": [
    {"record_date": "2026-12-07", "account_type":
     "Treasury General Account (TGA) Closing Balance",
     "open_today_bal": "885747", "close_today_bal": "null"},
    {"record_date": "2026-12-02", "account_type":
     "Treasury General Account (TGA) Closing Balance",
     "open_today_bal": "944665", "close_today_bal": "null"},
    {"record_date": "2026-12-01", "account_type":
     "Treasury General Account (TGA) Closing Balance",
     "open_today_bal": "942107", "close_today_bal": "null"},
]})


def _serve(monkeypatch, html=H41_HTML, rrp=RRP_JSON, tga=TGA_JSON):
    calls = {"n": 0}

    def _get(url, timeout=20.0):
        calls["n"] += 1
        if "federalreserve.gov" in url:
            return html
        if "markets.newyorkfed.org" in url:
            return rrp
        if "api.fiscaldata.treasury.gov" in url:
            return tga
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr(bdf, "_http_get_text", _get)
    # FRED_API_KEY is set in this environment; keyed backends would be tried
    # first and crowd out the keyless mirror path under test.
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    return calls


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(bdf, "CACHE_DIR", Path(tmp_path))
    monkeypatch.setenv("SKIP_FRED", "0")
    bdf.reset_run_state()
    monkeypatch.setattr(fl, "_cache", {})
    fl.reset_run_state()
    yield
    bdf.reset_run_state()
    fl.reset_run_state()


def test_h41_parser_reads_weekly_walcl_and_tga_in_millions(monkeypatch):
    _serve(monkeypatch)

    rows = bdf._h41_rows()

    assert [r["date"] for r in rows["WALCL"]] == ["2026-11-25", "2026-12-02"]
    assert [r["value"] for r in rows["WALCL"]] == [6732044.0, 6737773.0]
    # TGA comes from the table-1 row (t2), not the by-district tables.
    assert [r["date"] for r in rows["WTREGEN"]] == ["2026-11-25", "2026-12-02"]
    assert [r["value"] for r in rows["WTREGEN"]] == [902038.0, 962700.0]


def test_h41_page_is_fetched_once_for_both_series(monkeypatch):
    calls = _serve(monkeypatch)

    assert bdf.fetch_fred_recent("WALCL", limit=2)
    assert bdf.fetch_fred_recent("WTREGEN", limit=2)

    assert calls["n"] == 1, "WALCL and WTREGEN must share one H.4.1 fetch"


def test_nyfed_rrp_sums_per_date_and_converts_to_billions(monkeypatch):
    _serve(monkeypatch)

    rows = bdf.fetch_fred_recent("RRPONTSYD", limit=10)

    # Newest first, dollars -> billions, non-reverse-repo operation ignored.
    assert [(r["date"], r["value"]) for r in rows] == [
        ("2026-12-09", 0.123), ("2026-12-08", 0.481), ("2026-12-07", 0.786)]


def test_treasury_tga_fallback_keeps_wednesdays_only(monkeypatch):
    _serve(monkeypatch)

    rows = bdf._fetch_via_treasury_tga(
        "WTREGEN", "2026-11-01", "2026-12-09")

    # 2026-12-02 is a Wednesday; 12-01 and 12-07 are not.
    assert rows == [{"date": "2026-12-02", "value": 944665.0}]


def test_mirror_rung_restores_net_liquidity_when_fred_is_blocked(monkeypatch,
                                                                caplog):
    """The card's acceptance shape: bad key + blocked fredgraph + live mirrors."""
    import urllib.error

    calls = _serve(monkeypatch)
    monkeypatch.setenv("FRED_API_KEY", "x" * 32)  # rejected by FRED (HTTP 400)

    def _bad_key(sid, s, e):
        raise urllib.error.HTTPError(
            "https://api.stlouisfed.org", 400, "Bad Request", {}, None)

    def _blocked_csv(sid, s, e):
        raise TimeoutError("FRED backend exceeded 10s timeout")

    monkeypatch.setattr(bdf, "_fetch_via_fred_json", _bad_key)
    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv", _blocked_csv)
    monkeypatch.setattr(bdf, "_module_available", lambda name: False)

    with caplog.at_level(logging.DEBUG, logger="alpha_engine"):
        liq = fl.get_net_liquidity()

    assert liq["available"] is True
    assert liq["fed_bs_b"] == pytest.approx(6737.8)
    assert liq["rrp_b"] == pytest.approx(0.1)  # latest NY Fed date (12-09)
    assert liq["tga_b"] == pytest.approx(962.7)
    assert liq["net_liquidity_b"] == pytest.approx(6737.8 - 0.1 - 962.7)

    msgs = [r.getMessage() for r in caplog.records]
    assert not [m for m in msgs if "net liquidity inputs missing" in m], msgs
    assert [m for m in msgs if "net liquidity available" in m], msgs
    # One H.4.1 page fetch + one NY Fed call; fredgraph must never be needed.
    assert calls["n"] == 2


def test_unreachable_mirror_host_costs_one_probe_per_run(monkeypatch):
    import urllib.error

    attempts = {"n": 0}

    def _down(url, timeout=20.0):
        attempts["n"] += 1
        raise urllib.error.URLError("connection reset")

    monkeypatch.setattr(bdf, "_http_get_text", _down)
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    # Keep fredgraph.csv out of the picture: this test is about mirror state.
    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv",
                        lambda sid, s, e: (_ for _ in ()).throw(
                            TimeoutError("blocked")))

    for sid in ("WALCL", "WTREGEN", "RRPONTSYD"):
        assert bdf.fetch_fred_recent(sid, limit=4) == []

    # federalreserve.gov (WALCL), api.fiscaldata.treasury.gov (WTREGEN's
    # fallback) and markets.newyorkfed.org — one probe per host, not per
    # series.
    assert attempts["n"] == 3
    assert set(bdf._RUN_STATE["mirror_dead"]) == {
        "federalreserve.gov", "api.fiscaldata.treasury.gov",
        "markets.newyorkfed.org"}


def test_mirror_series_do_not_mark_the_fredgraph_backend_dead(monkeypatch):
    """A mirror outage must fall through to fredgraph, not kill it."""
    import urllib.error

    monkeypatch.setattr(bdf, "_http_get_text",
                        lambda *a, **k: (_ for _ in ()).throw(
                            urllib.error.URLError("down")))
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setattr(bdf, "_fetch_via_fredgraph_csv",
                        lambda sid, s, e: [{"date": "2026-12-02", "value": 1.0}])

    rows = bdf.fetch_fred_recent("WALCL", limit=2)

    assert rows == [{"date": "2026-12-02", "value": 1.0}]
    assert bdf._RUN_STATE["csv_dead"] is False
