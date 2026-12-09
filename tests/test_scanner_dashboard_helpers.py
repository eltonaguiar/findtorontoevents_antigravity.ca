"""Coverage for pure helpers in alpha_engine/scanner.py and audit_trail/dashboard_generator.py.

Both modules are heavily exercised as scripts and barely as units: before this file,
`grep -rn "_sanitize_for_json\\|_pick_pnl_pct\\|_summarize_big_movers\\|_concentration_summary_from_active\\|get_strategy_allowed_regimes\\|_compute_rsi_raw"`
found no test referencing any of them. Yet these helpers decide what gets written to the
dashboard payload, so a silent change in them is a silent change in what every consumer
sees:

- `_sanitize_for_json` is the reason `json.dump` never emits bare `NaN` (invalid JSON).
- `_pick_pnl_pct` decides whether a pick counts as a big mover at all.
- `_normalize_symbol` decides whether BTC-USD and BTCUSDT are one row or two.

These are pure functions on purpose: no network, no DB, no pandas fixture required beyond
what is already imported by the modules themselves.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
for p in (REPO_ROOT, REPO_ROOT / "alpha_engine", REPO_ROOT / "audit_trail"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

scanner = pytest.importorskip("alpha_engine.scanner", reason="scanner needs pandas/yfinance")
dash = pytest.importorskip("audit_trail.dashboard_generator", reason="dashboard_generator deps")


# ---------------------------------------------------------------- scanner.py


def test_sanitize_for_json_replaces_nan_and_infinity_with_none():
    out = scanner._sanitize_for_json(
        {"ok": 1.5, "nan": math.nan, "pos_inf": math.inf, "neg_inf": -math.inf}
    )
    assert out == {"ok": 1.5, "nan": None, "pos_inf": None, "neg_inf": None}


def test_sanitize_for_json_walks_lists_and_nested_dicts():
    out = scanner._sanitize_for_json({"rows": [{"v": math.nan}, math.inf, 2]})
    assert out == {"rows": [{"v": None}, None, 2]}


def test_sanitize_for_json_drops_raw_dump_keys():
    """`_raw_*` entries are pandas objects that cannot round-trip through JSON."""
    out = scanner._sanitize_for_json({"_raw_df": object(), "keep": 1})
    assert out == {"keep": 1}


def test_sanitize_for_json_unwraps_numpy_scalars():
    np = pytest.importorskip("numpy")
    assert scanner._sanitize_for_json({"a": np.float32(2.0), "b": np.int64(3)}) == {
        "a": 2.0,
        "b": 3,
    }
    assert scanner._sanitize_for_json(np.float64("nan")) is None


def test_get_strategy_allowed_regimes_returns_the_mapped_list_or_the_universal_default():
    regimes = scanner.get_strategy_allowed_regimes("__definitely_not_a_strategy__")
    assert regimes is scanner._UNIVERSAL_REGIMES
    assert isinstance(regimes, list) and regimes, "a strategy must never be allowed nowhere"


def test_get_strategy_allowed_regimes_returns_the_mapped_entry_when_present():
    name, expected = next(iter(scanner.STRATEGY_REGIME_MAP.items()))
    assert scanner.get_strategy_allowed_regimes(name) is expected


def test_compute_rsi_raw_returns_neutral_50_when_the_series_is_too_short():
    """Too little history must not be read as "overbought" — 50 is the documented neutral."""
    pd = pytest.importorskip("pandas")
    assert scanner._compute_rsi_raw(pd.Series([1.0, 2.0, 3.0]), period=14) == 50.0


def test_compute_rsi_raw_saturates_on_a_one_way_series():
    pd = pytest.importorskip("pandas")
    up = pd.Series([float(i) for i in range(1, 60)])
    down = pd.Series([float(i) for i in range(60, 1, -1)])
    assert scanner._compute_rsi_raw(up) > 95
    assert scanner._compute_rsi_raw(down) < 5


def test_compute_rsi_raw_returns_a_float_for_a_flat_series():
    pd = pytest.importorskip("pandas")
    value = scanner._compute_rsi_raw(pd.Series([100.0] * 40))
    assert isinstance(value, float)
    assert not math.isnan(value), "flat series must not leak NaN into a signal"


# ------------------------------------------------------- dashboard_generator.py


def test_pick_pnl_prefers_the_explicit_percentage_keys():
    assert dash._pick_pnl_pct({"pnl_pct": "2.5"}) == pytest.approx(2.5)
    assert dash._pick_pnl_pct({"unrealized_pnl_pct": -1.25}) == pytest.approx(-1.25)
    # pnl_pct wins over the other keys when both are present
    assert dash._pick_pnl_pct({"pnl_pct": 1.0, "realized_pnl_pct": 9.0}) == pytest.approx(1.0)


def test_pick_pnl_falls_back_to_entry_and_live_price():
    assert dash._pick_pnl_pct({"entry_price": 100.0, "current_price": 110.0}) == pytest.approx(10.0)
    assert dash._pick_pnl_pct({"entry": "50", "last_price": "45"}) == pytest.approx(-10.0)


def test_pick_pnl_returns_none_rather_than_inventing_a_number():
    assert dash._pick_pnl_pct({}) is None
    assert dash._pick_pnl_pct({"pnl_pct": "not-a-number"}) is None
    assert dash._pick_pnl_pct({"entry_price": 0, "current_price": 110.0}) is None, (
        "division by a non-positive entry must not produce inf")
    assert dash._pick_pnl_pct({"entry_price": 100.0}) is None


def test_payload_lag_is_none_when_either_side_is_missing_or_unparseable():
    assert dash._compute_payload_lag_seconds("", "2026-12-08T00:00:00Z") is None
    assert dash._compute_payload_lag_seconds("2026-12-08T00:00:00Z", None) is None
    assert dash._compute_payload_lag_seconds("nonsense", "2026-12-08T00:00:00Z") is None


def test_payload_lag_handles_mixed_naive_and_aware_timestamps():
    """A naive generated_at next to an aware commit time must not raise TypeError."""
    assert dash._compute_payload_lag_seconds(
        "2026-12-08T10:01:00", "2026-12-08T10:00:00+00:00") == pytest.approx(60.0)
    assert dash._compute_payload_lag_seconds(
        "2026-12-08T10:01:00Z", "2026-12-08T10:00:00Z") == pytest.approx(60.0)


def test_concentration_summary_of_no_positions_is_zeroed_not_missing():
    out = dash._concentration_summary_from_active([])
    assert out["total_active"] == 0
    assert out["top_symbol_share_pct"] == 0.0


def test_concentration_summary_names_the_dominant_symbol_and_skips_non_dicts():
    active = [
        {"symbol": "btcusdt", "strategy": "momentum", "source_system": "sysA"},
        {"symbol": "btcusdt", "strategy": "momentum", "source_system": "sysA"},
        {"symbol": "BTCUSDT", "strategy": "other", "source_system": "sysA"},
        {"symbol": "ethusdt", "strategy": "momentum", "source_system": "sysB"},
        "not-a-dict",
    ]
    out = dash._concentration_summary_from_active(active)
    assert out["total_active"] == 5, "every row counts toward the denominator, even junk"
    top = out["top_symbol"]
    assert top["name"] == "BTCUSDT", "symbols are upper-cased"
    assert top["count"] == 3
    assert top["share_pct"] == pytest.approx(60.0)


@pytest.mark.xfail(
    reason=(
        "KNOWN DEFECT, not a test bug: _concentration_summary_from_active() upper-cases raw "
        "symbols but never calls _normalize_symbol(), which exists one screen below it for "
        "exactly this purpose. So BTC-USD, BTC/USD and BTCUSDT land in three different "
        "buckets and the top-symbol share is understated — the concentration figure the "
        "dashboard shows is lower than the real one. Recorded as xfail so the gap is "
        "visible; it turns into an XPASS (and the marker should be deleted) once the "
        "helper normalises before bucketing."
    )
)
def test_concentration_summary_should_merge_the_same_symbol_spelled_three_ways():
    active = [
        {"symbol": "BTC-USD"},
        {"symbol": "BTC/USD"},
        {"symbol": "BTCUSDT"},
        {"symbol": "ETHUSDT"},
    ]
    out = dash._concentration_summary_from_active(active)
    assert out["top_symbol"]["count"] == 3
    assert out["top_symbol"]["share_pct"] == pytest.approx(75.0)


def test_normalize_symbol_unifies_crypto_spellings_without_mangling_equities():
    assert dash._normalize_symbol("BTC-USD") == "BTCUSDT"
    assert dash._normalize_symbol("btc/usd") == "BTCUSDT"
    assert dash._normalize_symbol("BTCUSDT") == "BTCUSDT"
    assert dash._normalize_symbol("SPY") == "SPY", "an equity must keep its bare ticker"
    assert dash._normalize_symbol("eurusd=x") == "EURUSD", "yahoo forex suffix is stripped"
    assert dash._normalize_symbol("") == ""


def test_big_movers_respects_the_threshold_and_tags_each_cohort():
    active = [
        {"symbol": "AAA", "pnl_pct": 5.0, "strategy": "mom", "source_system": "s1"},
        {"symbol": "BBB", "pnl_pct": 1.0, "strategy": "mom", "source_system": "s1"},  # below
    ]
    closed = [
        {"symbol": "CCC", "pnl_pct": -6.0, "strategy": "mr", "source_system": "s2"},
        {"symbol": "DDD", "pnl_pct": None, "strategy": "mr", "source_system": "s2"},
    ]
    out = dash._summarize_big_movers(active, closed, threshold_pct=3.0)
    assert out["total_movers"] == 2, "only rows beyond the threshold are movers"
    assert out["winners"] == 1 and out["losers"] == 1
    assert out["top_winners"][0]["cohort"] == "active"
    assert out["top_losers"][0]["cohort"] == "closed"
    assert out["winners_by_strategy"]["mom"]["count"] == 1
    assert out["losers_by_system"]["s2"]["count"] == 1


def test_big_movers_with_nothing_past_the_threshold_is_empty_but_shaped():
    out = dash._summarize_big_movers([{"symbol": "AAA", "pnl_pct": 0.5}], [], threshold_pct=3.0)
    assert out["total_movers"] == 0
    assert out["top_winners"] == [] and out["top_losers"] == []
    assert out["winners_by_strategy"] == {}, "rollups must be empty dicts, not None"
