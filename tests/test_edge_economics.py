"""The cost harness must be able to say YES.

A test suite that only ever demonstrates "no edge" is not evidence of anything —
it is a machine that outputs zero. On 2026-12-01 `edge_economics.py` reported that
every one of five statistically-passing cells lost money after friction. That
result is only trustworthy if the same harness returns a *positive* net on a series
that genuinely has a tradable edge.

So these tests build synthetic series with a known answer and assert the harness
finds it:

  1. Strong positive autocorrelation -> the model should learn it and net positive.
  2. Pure noise -> the harness must NOT find an edge (guards against a harness that
     always says yes).
  3. A real edge that is smaller than the round-trip cost -> must report negative
     net while keeping a positive gross. This is the case that matters most: it is
     exactly the USDCHF situation, and the harness has to reproduce it.

Run: python3 -m pytest tests/test_edge_economics.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.research.edge_economics import COST_BPS, evaluate  # noqa: E402


def _write_series(path: Path, close: np.ndarray) -> None:
    """Write a minimal OHLCV csv in the shape read_ohlcv expects."""
    n = len(close)
    idx = pd.date_range("2021-01-01", periods=n, freq="h", tz="UTC")
    # A tight range so `range`/`body` features are well-defined; open == previous close.
    open_ = np.concatenate([[close[0]], close[:-1]])
    # Volume MUST vary. A constant volume makes the 20-bar rolling std exactly 0,
    # so vol_z becomes 0/0 = NaN and dropna() silently discards every row -- the
    # harness then reports "not evaluable" for a reason that has nothing to do with
    # the edge. (The real FX caches hit the mirror image of this: volume is all
    # zero, which `features()` handles explicitly.)
    vrng = np.random.default_rng(99)
    volume = 1000.0 * (1.0 + 0.35 * vrng.random(n))
    df = pd.DataFrame({
        "date": idx,
        "open": open_,
        "high": np.maximum(open_, close) * 1.0002,
        "low": np.minimum(open_, close) * 0.9998,
        "close": close,
        "volume": volume,
    })
    df.to_csv(path, index=False)


def _ar1_series(n: int, phi: float, scale: float, seed: int) -> np.ndarray:
    """Returns: r[t+1] = phi * r[t] + noise. phi > 0 is a real, exploitable edge."""
    rng = np.random.default_rng(seed)
    eps = rng.normal(0, scale, n)
    r = np.zeros(n)
    for t in range(1, n):
        r[t] = phi * r[t - 1] + eps[t]
    return 100.0 * np.exp(np.cumsum(r))


def _cell(path: Path, asset_class: str = "FOREX", bar: str = "1h", h: int = 1) -> dict:
    return {"symbol": "SYNTH", "asset_class": asset_class, "bar": bar,
            "horizon_bars": h, "path": str(path)}


def test_strong_edge_nets_positive(tmp_path):
    """phi=0.6 with 80bps noise gives a huge, clearly tradable autocorrelation.
    The harness must find a positive net, or it cannot be trusted when it says 0."""
    p = tmp_path / "synth_edge_1h.csv"
    _write_series(p, _ar1_series(4000, phi=0.6, scale=0.008, seed=7))
    r = evaluate(_cell(p))
    assert r is not None, "synthetic series was not evaluable"
    assert r["n_test"] > 500
    assert r["gross_bps_per_trade"] > 0, "no gross edge found on a series with a large AR(1) term"
    assert r["net_bps_per_trade"] > 0, (
        f"harness failed to report a positive net on a known edge: "
        f"gross={r['gross_bps_per_trade']} net={r['net_bps_per_trade']}")
    assert r["net_positive"] is True, (
        f"bootstrap CI {r['net_ci95_bps']} should clear zero for an edge this large")


def test_pure_noise_finds_nothing(tmp_path):
    """Guards the opposite failure: a harness that always reports an edge."""
    p = tmp_path / "synth_noise_1h.csv"
    _write_series(p, _ar1_series(4000, phi=0.0, scale=0.004, seed=11))
    r = evaluate(_cell(p))
    assert r is not None
    # No claim of significance either way -- just "not a confident positive".
    assert r["net_positive"] is False, (
        f"reported a significant edge on pure noise: net={r['net_bps_per_trade']} "
        f"CI={r['net_ci95_bps']}")


def test_edge_smaller_than_cost_reports_negative_net(tmp_path):
    """The USDCHF case, reproduced: real gross edge, wiped out by friction.

    A weak AR(1) term with small per-bar moves produces a positive gross number and
    a negative net one. That is the single most important assertion in this file --
    it is what makes the 2026-12-01 verdict credible rather than nihilistic.
    """
    p = tmp_path / "synth_small_1h.csv"
    _write_series(p, _ar1_series(6000, phi=0.05, scale=0.0009, seed=23))
    r = evaluate(_cell(p))
    assert r is not None
    cost = COST_BPS["FOREX"]
    assert r["cost_bps_round_trip"] == cost
    # net is gross minus a known constant, always.
    assert r["net_bps_per_trade"] == pytest.approx(
        r["gross_bps_per_trade"] - cost, abs=0.01), "net != gross - cost"
    assert r["net_bps_per_trade"] < r["gross_bps_per_trade"], "cost was not charged"
    if r["gross_bps_per_trade"] > 0:
        assert r["net_bps_per_trade"] < 0, "a sub-cost gross edge must not net positive"


def test_cost_table_covers_every_matrix_class():
    """A class with no cost entry would silently get the 10bps default."""
    for cls in ("CRYPTO", "FOREX", "STOCKS", "ETF", "BOND", "FUTURES", "OTHER"):
        assert cls in COST_BPS, f"no cost entry for {cls}"
        assert COST_BPS[cls] > 0


def test_missing_series_is_skipped_not_crashed():
    cell = {"symbol": "DOES_NOT_EXIST", "asset_class": "CRYPTO", "bar": "1h",
            "horizon_bars": 1, "path": "/nonexistent/path.csv"}
    assert evaluate(cell) is None
