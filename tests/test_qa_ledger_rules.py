"""The QA ledger must reconcile its own counters, honour a quarantine, and check
that a published PnL is implied by the row's own prices.

2026-11-21: run 44849286981 printed "18 flags (12 critical)" while the per-class
lines summed to 11 -- PNL_OUT_OF_BOUNDS was flagged but never counted, so the
summary could not explain its own red. And two classes were invisible: a
quarantined row still publishing a PnL, and a PnL no pair of published prices
implies.
"""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(monkeypatch, tmp_path, picks, external=(None, None), age_min=0.0):
    spec = importlib.util.spec_from_file_location("qa_ledger", ROOT / "tools" / "qa_ledger.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    live = tmp_path / "live.json"
    out = tmp_path / "qa.json"
    generated = datetime.now(timezone.utc) - timedelta(minutes=age_min)
    live.write_text(json.dumps({"picks": picks, "generated_at": generated.isoformat()}), encoding="utf-8")
    monkeypatch.setattr(mod, "LIVE_JSON", live)
    monkeypatch.setattr(mod, "OUT_JSON", out)
    monkeypatch.setattr(mod, "fetch_external", lambda sym, aclass: external)
    rc = mod.run()
    return rc, json.loads(out.read_text())


def _row(**kw):
    base = {"symbol": "AAA", "asset_class": "EQUITY", "direction": "LONG",
            "entry_price": 100.0, "current_price": 101.0, "pnl_pct": 1.0,
            "tp_pct": 5.0, "sl_pct": -3.0}
    base.update(kw)
    return base


def test_clean_row_passes(monkeypatch, tmp_path):
    rc, rep = _run(monkeypatch, tmp_path, [_row()])
    assert rc == 0
    assert rep["flag_counts"] == {"total": 0, "critical": 0}
    assert rep["by_class"]["EQUITY"]["self_inconsistent"] == 0


def test_out_of_bounds_is_counted_so_the_summary_reconciles(monkeypatch, tmp_path):
    rc, rep = _run(monkeypatch, tmp_path, [
        _row(symbol="MBS", asset_class="BOND", entry_price=8.295,
             current_price=58.215, pnl_pct=601.81)])
    assert rc == 1
    bond = rep["by_class"]["BOND"]
    assert bond["out_of_bounds"] == 1
    # the printed counters must explain the critical count
    assert rep["flag_counts"]["critical"] == 1
    assert sum(v for k, v in bond.items() if k != "n") == 1
    assert any(f["verdict"] == "PNL_OUT_OF_BOUNDS" for f in rep["flags"])


def test_real_winner_above_100pct_is_reported_not_critical(monkeypatch, tmp_path):
    """2026-12-30: PANW hit a real +102.5% and the old >100% bound failed the gate.

    A >100% gain is plausible for a real winner: it must still be counted (so the
    summary reconciles) but must not be critical. >300% stays critical.
    """
    rc, rep = _run(monkeypatch, tmp_path, [
        _row(symbol="PANW", entry_price=263.22, current_price=533.05, pnl_pct=102.51)])
    assert rc == 0
    eq = rep["by_class"]["EQUITY"]
    assert eq["out_of_bounds"] == 1
    assert rep["flag_counts"]["critical"] == 0
    assert any(f["verdict"] == "PNL_ABOVE_100_WARN" for f in rep["flags"])


def test_minutes_old_drift_is_not_a_critical_mismatch(monkeypatch, tmp_path):
    """2026-12-30: a 6-min-old snapshot flagged PANW/SNOW as MISMATCH criticals.

    At 6 min of age a 1pp equity diff is intraday drift, not a defect: past the
    fresh window it must land in stale_price, not fail the gate. Inside the
    window the same row is still a real MISMATCH.
    """
    row = _row(entry_price=100.0, current_price=101.0, pnl_pct=1.0)
    rc, rep = _run(monkeypatch, tmp_path, [row], external=(102.0, "ext"), age_min=6)
    assert rc == 0
    assert rep["by_class"]["EQUITY"]["stale_price"] == 1
    assert rep["by_class"]["EQUITY"]["mismatch"] == 0
    assert rep["flag_counts"]["critical"] == 0
    # contemporaneous snapshot: the same diff is a real defect
    rc, rep = _run(monkeypatch, tmp_path, [row], external=(102.0, "ext"), age_min=3)
    assert rc == 1
    assert rep["by_class"]["EQUITY"]["mismatch"] == 1


def test_stale_snapshot_with_wildly_wrong_pnl_stays_critical(monkeypatch, tmp_path):
    """2026-12-30: past the fresh window the price is checked, so a PnL that
    contradicts the live quote while the published price matches it passed as
    stale_price. A diff past the scale threshold is drift the market cannot
    explain and stays critical as PNL_DIVERGENCE."""
    row = _row(entry_price=100.0, current_price=150.0, pnl_pct=50.0)
    rc, rep = _run(monkeypatch, tmp_path, [row], external=(143.75, "ext"), age_min=6)
    assert rc == 1
    assert rep["by_class"]["EQUITY"]["pnl_divergence"] == 1
    assert any(f["verdict"] == "PNL_DIVERGENCE" for f in rep["flags"])
    # bounded: ordinary stale drift is still not critical
    row = _row(entry_price=100.0, current_price=101.0, pnl_pct=1.0)
    rc, rep = _run(monkeypatch, tmp_path, [row], external=(102.0, "ext"), age_min=6)
    assert rc == 0
    assert rep["by_class"]["EQUITY"]["pnl_divergence"] == 0
    assert rep["by_class"]["EQUITY"]["stale_price"] == 1


def test_quarantined_row_is_not_unpriced_and_passes(monkeypatch, tmp_path):
    rc, rep = _run(monkeypatch, tmp_path, [
        _row(symbol="MBS", asset_class="BOND", current_price=None, pnl_pct=None,
             quarantined=True, price_source="quarantined:implausible_move")])
    assert rc == 0
    assert rep["by_class"]["BOND"]["quarantined"] == 1
    assert rep["flag_counts"]["total"] == 0


def test_quarantine_that_still_publishes_a_pnl_is_critical(monkeypatch, tmp_path):
    rc, rep = _run(monkeypatch, tmp_path, [
        _row(quarantined=True, price_source="quarantined:implausible_move")])
    assert rc == 1
    assert rep["by_class"]["EQUITY"]["quarantine_leak"] == 1
    assert any(f["verdict"] == "QUARANTINE_LEAK" for f in rep["flags"])


def test_pnl_not_implied_by_its_own_prices_is_flagged(monkeypatch, tmp_path):
    rc, rep = _run(monkeypatch, tmp_path, [
        _row(entry_price=100.0, current_price=110.0, pnl_pct=5.0)])
    assert rc == 1
    assert rep["by_class"]["EQUITY"]["self_inconsistent"] == 1
    assert any(f["verdict"] == "SELF_INCONSISTENT" for f in rep["flags"])


def test_blank_tp_sl_is_a_flag_but_not_critical(monkeypatch, tmp_path):
    rc, rep = _run(monkeypatch, tmp_path, [_row(tp_pct=None, sl_pct=None)])
    assert rc == 0
    assert rep["flag_counts"] == {"total": 1, "critical": 0}


def test_null_entry_price_with_a_live_quote_does_not_kill_the_run(monkeypatch, tmp_path):
    """float(None) raised before OUT_JSON was written, so CI kept a stale artifact."""
    rc, rep = _run(monkeypatch, tmp_path, [_row(entry_price=None, current_price=101.0)],
                   external=(101.5, "ext"))
    assert rep["n_picks"] == 1
    assert rep["by_class"]["EQUITY"]["mismatch"] == 0


def test_forex_priced_by_the_validation_feed_is_counted_not_flagged(monkeypatch, tmp_path):
    """Same feed on both sides means diff 0 by construction: count, never claim verified."""
    rc, rep = _run(monkeypatch, tmp_path, [
        _row(symbol="EURUSD", asset_class="FOREX", entry_price=1.10,
             current_price=1.101, pnl_pct=0.09, price_source="forex_failover")],
        external=(1.20, "forex_failover"))
    assert rc == 0
    assert rep["by_class"]["FOREX"]["unverified_source"] == 1
    assert rep["by_class"]["FOREX"]["mismatch"] == 0
    assert rep["flag_counts"]["total"] == 0


def test_continuous_futures_get_a_wider_mismatch_tolerance():
    """2026-11-28: ZM=F (1.32pp) and LE=F (1.53pp) were flagged CRITICAL mismatch.

    Yahoo's front-month continuous contract is not the contract the pick holds --
    it rolls, can sit a delivery month away, and settles separately. At the 1pp
    futures tolerance that produced two false criticals and a red gate on correct
    data. Continuous symbols get a wider tolerance but stay checked.
    """
    spec = importlib.util.spec_from_file_location("qa_ledger", ROOT / "tools" / "qa_ledger.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.tolerance_for("ZM=F", "COMMODITY") >= 1.32
    assert mod.tolerance_for("LE=F", "COMMODITY") >= 1.53
    # ordinary futures keep the tight tolerance - only the continuous quote is noisy
    assert mod.tolerance_for("CLZ26", "FUTURES") == mod.TOL_PP["FUTURES"]
    # equity and crypto-major tolerances must not move
    assert mod.tolerance_for("AAPL", "EQUITY") == 0.5
    assert mod.tolerance_for("BTCUSDT", "CRYPTO") == 0.5
    # and the widening must be bounded: a 10pp error still trips
    assert 10.0 > mod.tolerance_for("ZM=F", "COMMODITY")

def test_critical_flag_is_named_in_the_log(monkeypatch, tmp_path, capsys):
    """2026-12-30: run 52810023079 printed only "EQUITY ... bounds=1" then failed.

    The critical line must name the symbol and the verdict, and the JSON must
    still carry the flag.
    """
    rc, rep = _run(monkeypatch, tmp_path, [
        _row(symbol="MBS", asset_class="BOND", entry_price=8.295,
             current_price=58.215, pnl_pct=601.81)])
    out = capsys.readouterr().out
    assert rc == 1
    assert "CRITICAL" in out and "MBS" in out and "PNL_OUT_OF_BOUNDS" in out
    assert any(f["symbol"] == "MBS" for f in rep["flags"])
