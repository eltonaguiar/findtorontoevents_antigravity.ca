"""#2398 — PENNY_STOCK outcome capture (2026-12-16).

Root cause: the daily penny engine (scripts/penny_stock_picks.py) writes picks to
the PHP API (findstocks/portfolio2/api/penny_stock_picks.php, table penny_picks)
and saves findstocks/portfolio2/data/penny_picks_latest.json. The Python outcome
resolver (alpha_engine/outcome_resolver.py) never read that file, so PENNY_STOCK
had picks and zero outcome rows in closed_picks.json.

These tests are offline (no network, no DB). They copy the penny report and the
closed-picks ledger to a tmp dir, monkeypatch the resolver module paths, and run
resolve_active_non_crypto() with a fake OHLC window.
"""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import alpha_engine.outcome_resolver as R  # noqa: E402


def _write(tmp_path, penny, closed):
    pf = tmp_path / "penny_picks_latest.json"
    cf = tmp_path / "closed_picks.json"
    pf.write_text(json.dumps(penny), encoding="utf-8")
    cf.write_text(json.dumps(closed), encoding="utf-8")
    return pf, cf


@pytest.fixture
def env(tmp_path, monkeypatch):
    # One active penny pick: LONG 3.00, TP 3.90 (+30%), SL 2.55 (-15%).
    penny = {
        "date": "2026-12-15",
        "generated_at": "2026-12-15 12:36:00 UTC",
        "top_picks": [{
            "symbol": "SFIX", "name": "Dummy Penny Co", "price": 3.00,
            "score": 58.66, "rating": "BUY", "exchange": "NASDAQ",
            "stop_loss": 2.55, "take_profit": 3.90,
        }],
    }
    pf, cf = _write(tmp_path, penny, [])

    monkeypatch.setattr(R, "PENNY_PICKS_FILE", pf)
    monkeypatch.setattr(R, "CLOSED_PICKS_FILE", cf)
    monkeypatch.setattr(R, "ACTIVE_PICKS_FILE", tmp_path / "missing_active.json")
    monkeypatch.setattr(R, "MULTI_ASSET_PICKS", tmp_path / "missing_multi.json")
    monkeypatch.setattr(R, "FOREX_FUTURES_FILE", tmp_path / "missing_fx.json")
    monkeypatch.setattr(R, "BOND_SCANNER_FILE", tmp_path / "missing_bond.json")
    monkeypatch.setattr(R, "ETF_SECTOR_PICKS_FILE", tmp_path / "missing_etf1.json")
    monkeypatch.setattr(R, "ETF_DECAY_PICKS_FILE", tmp_path / "missing_etf2.json")
    monkeypatch.setattr(R, "ETF_LEVERAGED_DECAY_FILE", tmp_path / "missing_etf3.json")
    monkeypatch.setattr(R, "ETF_SCANNER_FILE", tmp_path / "missing_etf4.json")
    monkeypatch.setattr(R, "DATA_DIR", tmp_path)

    bars = [
        {"date": "2026-12-15", "open": 3.00, "high": 3.20, "low": 2.90, "close": 3.10},
        {"date": "2026-12-16", "open": 3.20, "high": 4.00, "low": 3.10, "close": 3.95},
    ]
    monkeypatch.setattr(R, "_fetch_yfinance_ohlc_window",
                        lambda symbol, entry_dt: bars)
    return pf, cf


def _rows(cf):
    d = json.loads(cf.read_text(encoding="utf-8"))
    return d if isinstance(d, list) else d.get("picks", [])


def test_dummy_penny_pick_produces_outcome_row(env):
    """Create dummy PENNY pick -> run resolver -> outcome row appears with class, TP hit."""
    pf, cf = env
    report = R.resolve_active_non_crypto(dry_run=False)
    assert report["penny_loaded"] == 1
    assert report["checked"] == 1
    assert report["resolved"] == 1
    assert report["tp_hits"] == 1
    assert report["by_asset_class"]["PENNY_STOCK"]["resolved"] == 1

    rows = _rows(cf)
    assert len(rows) == 1
    row = rows[0]
    assert row["symbol"] == "SFIX"
    assert row["asset_class"] == "PENNY_STOCK"
    assert row["exit_reason"] == "TP_HIT_REPLAY"
    assert row["exit_price"] == pytest.approx(3.90)
    assert row["pnl_pct"] == pytest.approx(0.30, abs=1e-3)
    assert str(row["status"]).upper() in ("WON", "CLOSED", "WON")
    assert row["source_system"] == "penny_stock_picks"


def test_resolved_penny_pick_leaves_report_no_duplicate(env):
    """A resolved penny pick is removed from the report; a second run adds nothing."""
    pf, cf = env
    R.resolve_active_non_crypto(dry_run=False)
    assert len(_rows(cf)) == 1
    pd = json.loads(pf.read_text(encoding="utf-8"))
    assert pd["top_picks"] == []
    assert "SFIX" in pd["resolved_moved_to_closed_picks"]

    report2 = R.resolve_active_non_crypto(dry_run=False)
    assert report2["penny_loaded"] == 0
    assert len(_rows(cf)) == 1


def test_sl_hit_is_resolved_as_sl(env):
    pf, cf = env
    bars = [{"date": "2026-12-16", "open": 2.90, "high": 2.95, "low": 2.40, "close": 2.50}]
    R._fetch_yfinance_ohlc_window = lambda symbol, entry_dt: bars
    report = R.resolve_active_non_crypto(dry_run=False)
    assert report["resolved"] == 1 and report["sl_hits"] == 1
    row = _rows(cf)[0]
    assert row["exit_reason"] == "SL_HIT_REPLAY"
    assert row["pnl_pct"] == pytest.approx(-0.15, abs=1e-3)


def test_penny_label_is_non_crypto_and_canonical():
    assert "penny_stock" in R._NON_CRYPTO_CATEGORIES
    assert "penny" in R._NON_CRYPTO_CATEGORIES
    assert R._is_non_crypto({"symbol": "XYZ", "category": "penny_stock"}) is True
    assert R._resolve_asset_class({"asset_class": "PENNY"}) == "PENNY_STOCK"
    assert R._resolve_asset_class({"asset_class": "CHEAP_STOCK"}) == "PENNY_STOCK"
    assert R._resolve_asset_class({"asset_class": "MEME"}) == "MEMECOIN"


def test_missing_report_is_empty_not_error(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "PENNY_PICKS_FILE", tmp_path / "nope.json")
    assert R._load_penny_picks() == []
