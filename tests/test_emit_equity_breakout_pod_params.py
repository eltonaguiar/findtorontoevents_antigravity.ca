"""POD-EQUITY-BREAKOUT re-registration parameters: vol sizing, liquidity gate, PIT.

These cover the three things the pod's registration promises and the emitter did
not previously do: size scaled by inverse realised vol, a liquid-large-cap gate
evaluated only on bars the signal could see, and a point-in-time universe that
must exist before anything is emitted.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools import emit_equity_breakout_pod as EMIT  # noqa: E402


def _frame(closes, volume=5_000_000.0, start="2023-01-02"):
    closes = np.asarray(closes, dtype=float)
    n = len(closes)
    dates = pd.bdate_range(start, periods=n)
    return pd.DataFrame({
        "Date": dates,
        "Open": closes,
        "High": closes * 1.01,
        "Low": closes * 0.99,
        "Close": closes,
        "Volume": np.full(n, volume),
    })


def test_vol_size_scales_inverse_to_realised_vol():
    rng = np.random.default_rng(7)
    # ~10% annualised vol series -> size should be well above 1 and clipped at 2.0
    calm = 100 * np.cumprod(1 + rng.normal(0, 0.0063, 60))
    df_calm = _frame(calm)
    size_calm = EMIT.vol_size(df_calm, len(df_calm) - 1)
    assert EMIT.SIZE_MIN <= size_calm <= EMIT.SIZE_MAX

    # ~60% annualised vol series -> size should be below the calm one
    wild = 100 * np.cumprod(1 + rng.normal(0, 0.038, 60))
    df_wild = _frame(wild)
    size_wild = EMIT.vol_size(df_wild, len(df_wild) - 1)

    assert size_wild < size_calm
    assert EMIT.SIZE_MIN <= size_wild <= EMIT.SIZE_MAX


def test_vol_size_is_clipped_and_never_returns_a_bad_number():
    flat = _frame(np.full(60, 100.0))
    size = EMIT.vol_size(flat, 59)
    assert size == 1.0 and math.isfinite(size)

    spiky = _frame(np.r_[np.full(58, 100.0), 150.0])
    size = EMIT.vol_size(spiky, 59)
    assert EMIT.SIZE_MIN <= size <= EMIT.SIZE_MAX


def test_liquidity_gate_rejects_thin_low_priced_and_short_history():
    good = _frame(np.linspace(50, 80, 300))
    assert EMIT.liquidity_ok(good, len(good) - 1) is True

    # $5M ADV bar: close 10 x 400k shares = $4M -> below the floor
    thin = _frame(np.linspace(10, 12, 300), volume=400_000.0)
    assert EMIT.liquidity_ok(thin, len(thin) - 1) is False

    penny = _frame(np.linspace(2, 3, 300))
    assert EMIT.liquidity_ok(penny, len(penny) - 1) is False

    short = _frame(np.linspace(50, 60, 100))
    assert EMIT.liquidity_ok(short, len(short) - 1) is False


def test_liquidity_gate_ignores_bars_after_the_signal():
    """A name that was liquid at the signal must not be judged on later bars."""
    closes = np.r_[np.linspace(50, 60, 300), np.full(100, np.nan)]
    df = _frame(closes)
    sig_idx = 299
    assert EMIT.liquidity_ok(df, sig_idx) is True


def test_collect_refuses_to_emit_without_a_pit_universe():
    with pytest.raises(SystemExit) as exc:
        EMIT.collect("donchian", pit={"symbols": set()}, pit_required=True)
    assert "PIT universe" in str(exc.value)


def test_collect_restricts_to_the_pit_symbol_set(tmp_path, monkeypatch):
    cache = tmp_path / "asset_class_review"
    cache.mkdir()
    rng = np.random.default_rng(3)
    base = 100 * np.cumprod(1 + rng.normal(0, 0.01, 320))
    for sym in ("AAA", "BBB"):
        _frame(base).to_csv(cache / f"{sym}_5y.csv", index=False)

    monkeypatch.setattr(EMIT, "CACHE_GLOB", str(cache / "*_5y.csv"))

    rows = EMIT.collect("donchian", pit={"symbols": {"AAA"}}, pit_required=True)
    symbols = {r["symbol"] for r in rows}
    assert symbols <= {"AAA"}


def _breakout_frame(volume):
    """Flat 100s, then a bar that clears the prior-20d high on a volume spike."""
    n = 320
    closes = np.full(n, 100.0)
    closes[-30:] = 110.0
    df = _frame(closes, volume=volume)
    # the actual breakout bar: volume 3x its own baseline at the jump
    df.loc[df.index[-30], "Volume"] = volume * 3.0
    df.loc[df.index[-30], "Open"] = 100.0
    df.loc[df.index[-30], "High"] = 111.0
    df.loc[df.index[-30], "Low"] = 99.0
    return df


def test_collect_drops_signal_bearing_but_illiquid_symbols(tmp_path, monkeypatch):
    """A breakout on a name that fails the ADV floor must not reach the pod."""
    cache = tmp_path / "asset_class_review"
    cache.mkdir()
    _breakout_frame(5_000_000.0).to_csv(cache / "LIQ_5y.csv", index=False)
    _breakout_frame(10_000.0).to_csv(cache / "THIN_5y.csv", index=False)

    monkeypatch.setattr(EMIT, "CACHE_GLOB", str(cache / "*_5y.csv"))

    rows = EMIT.collect("donchian", pit={"symbols": {"LIQ", "THIN"}}, pit_required=True)
    symbols = {r["symbol"] for r in rows}
    assert "LIQ" in symbols
    assert "THIN" not in symbols


def test_collect_drops_non_us_equity_and_bond_sleeves(tmp_path, monkeypatch):
    """The pod is registered for US large caps; bonds/commodities/non-US are excluded."""
    cache = tmp_path / "asset_class_review"
    cache.mkdir()
    for sym in ("SPY", "TLT", "GLD", "EFA", "IWM", "AAPL"):
        _breakout_frame(5_000_000.0).to_csv(cache / f"{sym}_5y.csv", index=False)

    monkeypatch.setattr(EMIT, "CACHE_GLOB", str(cache / "*_5y.csv"))
    pit = {"symbols": {"SPY", "TLT", "GLD", "EFA", "IWM", "AAPL"}}
    rows = EMIT.collect("donchian", pit=pit, pit_required=True)

    symbols = {r["symbol"] for r in rows}
    assert "AAPL" in symbols, "a US large cap must still be emitted"
    for excluded in ("TLT", "GLD", "EFA", "IWM"):
        assert excluded not in symbols, f"{excluded} is outside the large-cap claim"




def test_build_row_carries_vol_scaled_pnl():
    rng = np.random.default_rng(11)
    closes = 100 * np.cumprod(1 + rng.normal(0, 0.01, 320))
    df = _frame(closes)
    sig_idx = 300
    row = EMIT.build_row("donchian-stock-breakout", "AAA", df, sig_idx)

    assert row is not None
    size = row["_size"]
    assert EMIT.SIZE_MIN <= size <= EMIT.SIZE_MAX
    expected = row["_gross_pct"] * size - (EMIT.SLIPPAGE_BPS / 100.0) * size
    assert row["pnl_pct"] == pytest.approx(round(expected, 4), abs=1e-4)
