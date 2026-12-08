"""Guards for the two ways the lb21 sweep could report phantom evidence.

1. `resid` (return minus beta times the market) is arithmetically identical to
   `ret` when no market series is available. The first run had no SPY at all -
   the constituent manifest holds index members only - so every `resid` cell was
   a duplicate of a `ret` cell while the report claimed 64 independent candidates,
   and the passing count included those duplicates. A signal that cannot be
   computed must be skipped, not aliased.
2. A pre-registered row is scored only on trades that OPEN after its lock date.
   Without that filter a "forward" report would silently include the very trades
   that selected the row.
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools.lb21_rule_sweep import sweep  # noqa: E402


def _business_days(n, start=dt.date(2020, 1, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def _series(n=200, slope=0.002):
    dates = _business_days(n)
    out = {}
    for i, sym in enumerate(("AAA", "BBB", "CCC", "DDD")):
        closes, c = [], 10.0 + i
        for k in range(n):
            c *= 1.0 + slope * (i + 1) + (0.01 if k % 2 else -0.008)
            closes.append(c)
        out[sym] = {"dates": dates, "open": list(closes), "close": closes}
    return out, [(dates[0], frozenset(out))]


def _market(n=200):
    dates = _business_days(n)
    closes, c = [], 100.0
    for k in range(n):
        c *= 1.0 + (0.003 if k % 3 else -0.002)
        closes.append(c)
    return {"dates": dates, "open": list(closes), "close": closes}


def test_resid_is_skipped_when_no_market_series_exists():
    series, snaps = _series()
    results = sweep(series, snaps, market=None)
    assert results, "sweep produced no cells at all"
    assert not [r for r in results if r["signal"] == "resid"], (
        "resid was scored without a market series - it is then identical to ret "
        "and double-counts the same trades as independent evidence")


def test_resid_is_scored_when_a_market_series_is_supplied():
    series, snaps = _series()
    results = sweep(series, snaps, market=_market())
    assert [r for r in results if r["signal"] == "resid"], (
        "a market series was supplied but the residual signal was still dropped")


def test_forward_since_excludes_every_earlier_entry():
    series, snaps = _series()
    full = sweep(series, snaps, market=_market())
    later = sweep(series, snaps, market=_market(), forward_since="2099-01-01")
    assert any(r["n"] for r in full), "fixture produced no trades to filter"
    assert all(r["n"] == 0 for r in later), (
        "trades opening before the lock date leaked into the forward run")
