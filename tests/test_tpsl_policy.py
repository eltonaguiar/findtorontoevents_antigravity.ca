import pytest

from alpha_engine import adaptive_tp_sl
from alpha_engine.adaptive_tp_sl import get_optimal_tp_sl
from alpha_engine.tpsl_policy import get_tpsl_policy


def _pin_cache(monkeypatch, per_symbol=None):
    """Pin the adaptive-levels cache instead of reading the shipped data file.

    `alpha_engine/data/adaptive_tp_sl.json` is rewritten by scheduled jobs, so a
    symbol can cross `MIN_TRADES_SYMBOL` between runs and silently change what
    these assertions see. GC=F did exactly that on 2026-12-07 (sample_size 9,
    optimal_tp_pct 0.0265): `test_get_optimal_tp_sl_uses_policy_defaults_for_commodity`
    passed at commit 6ea277ba and failed at fbddc800 with no code change, because
    the per-symbol override correctly outranks the asset-class default.

    Pinning the cache keeps each test about the behaviour it names -- the
    documented fallback order -- rather than about whatever data shipped today.
    """
    monkeypatch.setattr(
        adaptive_tp_sl,
        "_CACHE",
        {"per_strategy": {}, "per_symbol": per_symbol or {}},
    )
    monkeypatch.setattr(adaptive_tp_sl, "_CACHE_LOADED", True)


def test_tpsl_policy_commodity_defaults_are_wider():
    policy = get_tpsl_policy("commodity")
    assert round(policy["tp_pct"], 4) == 0.0625
    assert round(policy["sl_pct"], 4) == 0.0375


def test_tpsl_policy_uses_explicit_atr_pct():
    policy = get_tpsl_policy("futures", atr_pct=3.0)
    assert round(policy["tp_pct"], 4) == 0.075
    assert round(policy["sl_pct"], 4) == 0.045


def test_get_optimal_tp_sl_uses_policy_defaults_for_commodity(monkeypatch):
    """No strategy edge and no symbol history -> the commodity class default."""
    _pin_cache(monkeypatch)

    tp, sl = get_optimal_tp_sl(
        strategy="unit_test_no_history_strategy",
        symbol="GC=F",
        entry_price=100.0,
        category="commodity",
        direction="LONG",
    )
    assert tp == 106.25
    assert sl == 96.25


def test_get_optimal_tp_sl_honours_a_per_symbol_override(monkeypatch):
    """Resolution step 2 must still beat the class default, or the fix above
    would have made the test pass by deleting the behaviour under test."""
    _pin_cache(
        monkeypatch,
        per_symbol={
            "GC=F": {
                "optimal_tp_pct": 0.0265,
                "optimal_sl_pct": 0.020614,
                "sample_size": adaptive_tp_sl.MIN_TRADES_SYMBOL,
            }
        },
    )

    tp, sl = get_optimal_tp_sl(
        strategy="unit_test_no_history_strategy",
        symbol="GC=F",
        entry_price=100.0,
        category="commodity",
        direction="LONG",
    )
    assert tp == pytest.approx(102.65)
    assert sl == pytest.approx(97.9386)


def test_get_optimal_tp_sl_ignores_a_thin_symbol_sample(monkeypatch):
    """Below MIN_TRADES_SYMBOL the symbol row must not override the default."""
    _pin_cache(
        monkeypatch,
        per_symbol={
            "GC=F": {
                "optimal_tp_pct": 0.0265,
                "optimal_sl_pct": 0.020614,
                "sample_size": adaptive_tp_sl.MIN_TRADES_SYMBOL - 1,
            }
        },
    )

    tp, sl = get_optimal_tp_sl(
        strategy="unit_test_no_history_strategy",
        symbol="GC=F",
        entry_price=100.0,
        category="commodity",
        direction="LONG",
    )
    assert tp == 106.25
    assert sl == 96.25
