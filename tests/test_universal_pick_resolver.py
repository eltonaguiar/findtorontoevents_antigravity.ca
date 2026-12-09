from __future__ import annotations

import logging

from audit_trail import universal_pick_resolver


def test_snapshot_prediction_market_entry_populates_long_levels() -> None:
    pick = {
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "entry_price": 0.0,
        "take_profit": 0.0,
        "stop_loss": 0.0,
        "strategy": "pm_momentum_detector",
        "source_system": "pm_momentum_signals",
    }

    snapped = universal_pick_resolver._snapshot_prediction_market_entry(pick, 68000.0)

    assert snapped is True
    assert pick["entry_price"] == 68000.0
    assert pick["take_profit"] == 69700.0
    assert pick["stop_loss"] == 66980.0


def test_is_prediction_market_pick_detects_kalshi_rows() -> None:
    pick = {
        "strategy": "kalshi_mtf_consensus",
        "source_system": "pm_kalshi_signals",
    }

    assert universal_pick_resolver._is_prediction_market_pick("pm_kalshi_signals", pick) is True


def test_extract_pick_fields_populates_asset_class() -> None:
    """Every resolved pick must carry asset_class so direct readers of
    universal_resolved_picks.json (forensic tools, copytrader_verification,
    edge analysis scripts) don't see a missing-field 'unknown' state."""
    crypto_raw = {
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "entry_price": 60000.0,
        "take_profit": 61800.0,
        "stop_loss": 59100.0,
        "timestamp": "2026-04-28T00:00:00Z",
        "strategy": "ml_crypto",
    }
    pick = universal_pick_resolver._extract_pick_fields(crypto_raw, "ml_crypto_pred")
    assert pick["asset_class"] == "crypto"

    equity_raw = {
        "symbol": "AAPL",
        "direction": "LONG",
        "entry_price": 200.0,
        "take_profit": 206.0,
        "stop_loss": 197.0,
        "timestamp": "2026-04-28T00:00:00Z",
        "strategy": "stocks_consensus",
    }
    pick = universal_pick_resolver._extract_pick_fields(equity_raw, "goldmine_stocks")
    assert pick["asset_class"] == "equity"

    forex_raw = {
        "symbol": "EURUSD=X",
        "direction": "SHORT",
        "entry_price": 1.08,
        "take_profit": 1.07,
        "stop_loss": 1.085,
        "timestamp": "2026-04-28T00:00:00Z",
        "strategy": "fx_consensus",
    }
    pick = universal_pick_resolver._extract_pick_fields(forex_raw, "stocks_forex_comp")
    assert pick["asset_class"] == "forex"


def test_max_hold_hours_per_asset_class() -> None:
    """CLAUDE_DEBUGGING_GUIDE.MD Step 7: forex/bond need longer windows."""
    assert universal_pick_resolver._max_hold_hours_for({"asset_class": "CRYPTO"}) == 48
    assert universal_pick_resolver._max_hold_hours_for({"asset_class": "FOREX"}) == 72  # EAGLE2 2026-06-02: unified 120 -> 72
    assert universal_pick_resolver._max_hold_hours_for({"asset_class": "BOND"}) == 120
    assert universal_pick_resolver._max_hold_hours_for({"asset_class": "COMMODITY"}) == 96
    assert universal_pick_resolver._max_hold_hours_for({"asset_class": "ETF"}) == 96
    # 2026-05-04 (post-fix at f696316aced): unknown asset_class now routes
    # through normalize_asset_class which defaults to "equity" → 96h. The
    # prior 48h legacy fallback only fired because normalize was being
    # called with the wrong arg type and silently failing. Behaviour
    # improvement, not regression. CI on main was failing prior to this
    # update because the fix landed in main without updating this assertion.
    assert universal_pick_resolver._max_hold_hours_for({"asset_class": "WEIRD"}) == 96
    # Empty pick: normalize_asset_class still defaults to "equity" (96h).
    assert universal_pick_resolver._max_hold_hours_for({}) == 96


def test_max_hold_hours_normalizes_aliases() -> None:
    """2026-05-04 regression: PR #745 passed a string to normalize_asset_class,
    which expects a dict; AttributeError was silently swallowed. PR f696316aced
    fixed the resolver but didn't add aliased-input tests. This pins the fix.
    """
    # Lowercase canonical name should resolve via normalize_asset_class.
    assert universal_pick_resolver._max_hold_hours_for({"asset_class": "forex"}) == 72  # EAGLE2 unified
    assert universal_pick_resolver._max_hold_hours_for({"asset_class": "bond"}) == 120
    # Symbol-driven detection: =X suffix → forex, =F → futures (96h).
    assert universal_pick_resolver._max_hold_hours_for({"symbol": "EURUSD=X"}) == 72  # EAGLE2 unified
    assert universal_pick_resolver._max_hold_hours_for({"symbol": "CL=F"}) == 96
    # 6-char forex pair detected without explicit asset_class.
    assert universal_pick_resolver._max_hold_hours_for({"symbol": "EURUSD"}) == 72  # EAGLE2 unified
    # Stablecoin → crypto (48h).
    assert universal_pick_resolver._max_hold_hours_for({"symbol": "BTCUSDT"}) == 48


def test_failed_symbol_is_named_in_log_at_warning(caplog) -> None:
    """A symbol that fails price lookup must be NAMED in the log at WARNING.

    Regression guard for the observability defect measured 2026-12-01: the
    resolver emitted "Intrabar OHLC cached for 12/57 symbols" at INFO while
    every per-symbol failure diagnostic sat at DEBUG, so CI could report that
    45 symbols failed and never say which ones or why. The question the log has
    to answer is "is a crypto being looked up against a stock database, or is
    the symbol name slightly wrong?" — which needs symbol, provider, asset
    class and reason, not a count.
    """
    universal_pick_resolver._SYMBOL_FAILURES.clear()
    try:
        with caplog.at_level(logging.WARNING, logger="universal_resolver"):
            record = universal_pick_resolver._log_symbol_failure(
                "EURUSDT",
                "binance:api.binance.com",
                "HTTP 400 Bad Request: invalid symbol",
                asset_class="crypto",
            )
            universal_pick_resolver._symbol_failure_summary()

        # The returned record carries the four fields a human needs.
        assert record["symbol"] == "EURUSDT"
        assert record["provider"] == "binance:api.binance.com"
        assert record["asset_class"] == "crypto"
        assert "invalid symbol" in record["reason"]

        # Both the per-symbol line and the summary line must be WARNING, so
        # they survive the default INFO configuration used in CI.
        warning_records = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert warning_records, "expected at least one WARNING record"
        text = "\n".join(r.getMessage() for r in caplog.records)
        assert "symbol=EURUSDT" in text
        assert "provider=binance:api.binance.com" in text
        assert "asset_class=crypto" in text
        assert "invalid symbol" in text
        # The summary must name the symbol too, not just count it.
        assert any(
            "failed symbol=EURUSDT" in r.getMessage() for r in warning_records
        ), "summary emitted a count without naming the failed symbol"
    finally:
        universal_pick_resolver._SYMBOL_FAILURES.clear()
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main

def test_intrabar_resolution_does_not_need_a_close_approx_price() -> None:
    """An intrabar hit must publish a resolvable row without pp_price.

    pp_price was assigned only in the close-approx branch, so every intrabar
    resolution raised UnboundLocalError in "Resolve active picks" and took the
    whole Unified Audit Dashboard job down (runs 48091576125, 48063905477,
    48064266803). The row now falls back to the touched exit level.
    """
    from datetime import datetime, timezone

    now = datetime(2026, 12, 8, 21, 0, 0, tzinfo=timezone.utc)
    pick = {"symbol": "BTCUSDT", "direction": "LONG", "entry_price": 100.0,
            "asset_class": "crypto"}

    row = universal_pick_resolver._build_resolved_row(
        pick, "TP_HIT", 103.0, 3.0, "intrabar", None, now)

    assert row["status"] == "CLOSED"
    assert row["resolution_method"] == "intrabar"
    assert row["current_price_at_resolve"] == 103.0


def test_close_approx_resolution_keeps_the_per_pick_price() -> None:
    from datetime import datetime, timezone

    now = datetime(2026, 12, 8, 21, 0, 0, tzinfo=timezone.utc)
    pick = {"symbol": "BTCUSDT", "direction": "LONG", "entry_price": 100.0,
            "asset_class": "crypto"}

    row = universal_pick_resolver._build_resolved_row(
        pick, "SL_HIT", 98.5, -1.5, "close_approx", 99.1, now)

    assert row["resolution_method"] == "close_approx"
    assert row["current_price_at_resolve"] == 99.1
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
