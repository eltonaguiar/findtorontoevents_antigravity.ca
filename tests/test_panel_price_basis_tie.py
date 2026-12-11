"""A dividend-adjusted twin must not be read as an ambiguous price convention.

CI's yfinance panel carries an Adj Close column, so `open_to_close` and
`adj_open_to_adj_close` reproduce the same gross return on every fill. The old
tie check compared PRICES, saw a constant dividend factor, and aborted with
`ambiguous_tie:open_to_close~adj_open` - so CH-A2 derived 1,602/1,602 locally
(raw panel) and 0 in CI. A constant multiple is the same trade on another price
basis; the board is price-only, so the raw convention is published and the tie
is disclosed. A NON-constant multiple is still an ambiguity and must abort.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import strategy_hub as sh

SYM = "ZZTEST"
DIV_FACTOR = 0.8   # Adj Close = close * 0.8 (one constant dividend factor)


def _write_panel(tmp_path, factor_fn):
    rows, trades = [], []
    px = 100.0
    for i in range(30):
        d = "2020-01-%02d" % (i + 1)
        op, cl = px, px * 1.01
        rows.append({"Date": d, "open": op, "high": cl, "low": op, "close": cl,
                     "Adj Close": "%.6f" % (cl * factor_fn(i)), "volume": 1000})
        trades.append({"symbol": SYM, "side": "LONG", "entry_ts": d, "exit_ts": d,
                       "gross_pct": (cl / op - 1.0) * 100.0,
                       "net_pct": (cl / op - 1.0) * 100.0,
                       "entry_px": None, "exit_px": None})
        px = cl
    path = tmp_path / ("%s_1d.csv" % SYM)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    sh._PANEL_OHLC_CACHE.clear()
    return trades


def _prepare(monkeypatch, tmp_path, factor_fn):
    monkeypatch.setattr(sh, "_PANEL_DIR", str(tmp_path))
    trades = _write_panel(tmp_path, factor_fn)
    diag = []
    out = sh._derive_panel_prices(trades, diag)
    return trades, out, diag


def test_adjusted_twin_is_a_basis_tie_not_an_ambiguity(monkeypatch, tmp_path):
    trades, out, diag = _prepare(monkeypatch, tmp_path, lambda i: DIV_FACTOR)
    assert out is not None, diag
    assert out["convention"] == "open_to_close"
    assert out["n_derived"] == len(trades)
    assert out["basis_tied"] and out["basis_tied"][0]["convention"] == "adj_open_to_adj_close"
    assert abs(out["basis_tied"][0]["price_multiple"] - DIV_FACTOR) < 1e-6
    assert abs(trades[0]["entry_px"] - 100.0) < 1e-9        # raw level published
    assert trades[0]["px_source"].startswith("entry_px/exit_px derived")


def test_a_non_constant_multiple_stays_ambiguous(monkeypatch, tmp_path):
    trades, out, diag = _prepare(monkeypatch, tmp_path, lambda i: 0.8 + 0.002 * i)
    assert out is None
    assert any("ambiguous_tie" in d for d in diag), diag
