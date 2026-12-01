"""Tests for the picks read path in audit_trail/fetch_stock_prices.py.

Regression target: `picks` in dashboard_payload.json is a DICT
(picks.active / picks.active_raw / picks.recent_closed). The reader used to
walk `active_picks` / `closed_picks` / `picks` as if each were a list, so every
section was skipped by `if not isinstance(items, list): continue` and ZERO pick
symbols were ever collected — only the 61 hardcoded tickers got priced.
"""
from __future__ import annotations

import json

from audit_trail import fetch_stock_prices


def _dict_payload(active=None, active_raw=None, recent_closed=None):
    """Build a payload shaped like the live one: picks is a DICT."""
    return {
        "generated_at": "2026-12-01T00:00:00Z",
        "picks": {
            "active": active if active is not None else [],
            "active_raw": active_raw if active_raw is not None else [],
            "recent_closed": recent_closed if recent_closed is not None else [],
            "ueps_kpi": {},
            "smart_picks": [],
        },
    }


def test_dict_shaped_payload_collects_active_pick() -> None:
    """A dict-shaped payload with one active equity pick yields that symbol."""
    payload = _dict_payload(
        active=[{"symbol": "PYPL", "asset_class": "equity", "strategy": "mean_rev"}]
    )

    symbols, report = fetch_stock_prices.collect_pick_symbols(payload, warn=lambda _m: None)

    assert "PYPL" in symbols, (
        "active equity pick was not collected — the picks-dict read path regressed"
    )
    assert report["active"] == {"rows": 1, "added": 1}


def test_all_three_picks_sections_are_read() -> None:
    """active, active_raw and recent_closed each contribute symbols."""
    payload = _dict_payload(
        active=[{"symbol": "META", "asset_class": "equity"}],
        active_raw=[{"symbol": "ADBE", "asset_class": "equity"}],
        recent_closed=[{"symbol": "SPY", "asset_class": "etf"}],
    )

    symbols, report = fetch_stock_prices.collect_pick_symbols(payload, warn=lambda _m: None)

    assert {"META", "ADBE", "SPY"} <= symbols
    assert report["active"]["added"] == 1
    assert report["active_raw"]["added"] == 1
    assert report["recent_closed"]["added"] == 1


def test_symbols_are_deduped_across_sections() -> None:
    """The same symbol in two sections counts once, and `added` reflects that."""
    payload = _dict_payload(
        active=[{"symbol": "NFLX", "asset_class": "equity"}],
        active_raw=[{"symbol": "NFLX", "asset_class": "equity"}],
    )

    symbols, report = fetch_stock_prices.collect_pick_symbols(payload, warn=lambda _m: None)

    assert symbols == {"NFLX"}
    assert report["active"]["added"] == 1
    assert report["active_raw"] == {"rows": 1, "added": 0}


def test_list_shaped_picks_is_rejected_loudly() -> None:
    """If the schema flips back to a list, we must not silently collect zero."""
    warnings = []

    symbols, report = fetch_stock_prices.collect_pick_symbols(
        {"picks": [{"symbol": "AAPL", "asset_class": "equity"}]}, warn=warnings.append
    )

    assert symbols == set()
    assert report == {}
    assert any("expected dict" in w for w in warnings), warnings


def test_missing_section_warns_but_other_sections_still_read() -> None:
    """One malformed section must not abort the whole read."""
    warnings = []
    payload = {"picks": {"active": [{"symbol": "GOOGL", "asset_class": "equity"}]}}

    symbols, report = fetch_stock_prices.collect_pick_symbols(payload, warn=warnings.append)

    assert symbols == {"GOOGL"}
    assert report["active"] == {"rows": 1, "added": 1}
    assert report["active_raw"] == {"rows": 0, "added": 0}
    assert any("picks.recent_closed" in w for w in warnings), warnings


def test_crypto_symbol_is_not_routed_to_stock_fetcher() -> None:
    """The membership rule is intentionally unchanged by this fix.

    A crypto row must still be excluded so this PR does not alter routing.
    """
    payload = _dict_payload(
        active_raw=[
            {"symbol": "SOLUSDT", "asset_class": "crypto"},
            {"symbol": "BTC-USD", "asset_class": "crypto"},
        ]
    )

    symbols, _report = fetch_stock_prices.collect_pick_symbols(payload, warn=lambda _m: None)

    assert symbols == set(), "crypto rows leaked into the stock price fetcher"


def test_main_warns_loudly_when_zero_symbols_collected(tmp_path, monkeypatch, capsys) -> None:
    """main() must shout when the picks reader collects nothing."""
    payload_path = tmp_path / "dashboard_payload.json"
    payload_path.write_text(
        json.dumps(_dict_payload()), encoding="utf-8"
    )
    monkeypatch.setattr(fetch_stock_prices, "fetch_prices", lambda _symbols: {})

    fetch_stock_prices.main(
        payload_path=str(payload_path),
        output_path=str(tmp_path / "stock_prices.json"),
    )

    err = capsys.readouterr().err
    assert "ZERO stock symbols collected" in err, (
        "main() did not warn loudly when the picks reader collected zero symbols"
    )


def test_main_reports_per_section_counts(tmp_path, monkeypatch, capsys) -> None:
    """main() prints a per-section breakdown so a regression is visible in CI logs."""
    payload_path = tmp_path / "dashboard_payload.json"
    payload_path.write_text(
        json.dumps(_dict_payload(active=[{"symbol": "PYPL", "asset_class": "equity"}])),
        encoding="utf-8",
    )
    monkeypatch.setattr(fetch_stock_prices, "fetch_prices", lambda _symbols: {"PYPL": 72.5})

    fetch_stock_prices.main(
        payload_path=str(payload_path),
        output_path=str(tmp_path / "stock_prices.json"),
    )

    out = capsys.readouterr().out
    assert "picks.active: 1 rows -> 1 new stock symbols" in out, out
    assert "Collected 1 unique stock symbols from 1 pick rows" in out, out
