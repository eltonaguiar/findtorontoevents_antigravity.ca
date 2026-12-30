"""2026-12-30: ML Battleground's audit push must publish System F picks.

System F rows (ml_battleground/system_f_clawsofdoom/data/active_picks.json)
carry tp_price / sl_price / timestamp_est and never take_profit / stop_loss /
timestamp. ml_battleground/audit_push.py::normalize read only the latter names,
so every System F pick was pushed with tp=0, sl=0 and timestamp "" (dedup hash
at epoch 0). Every sampled run logs "Battleground_F: 0/10 picks pushed" and
the audit trail has 0 'Battleground%' rows.
"""
from __future__ import annotations

import json

from ml_battleground import audit_push


SYSF_ROW = {
    "symbol": "SOL",
    "direction": "LONG",
    "entry_price": 58.9,
    "take_profit": None,
    "tp_price": 62.434,
    "stop_loss": None,
    "sl_price": 55.955,
    "confidence": 0.7,
    "strategy": "system_f",
    "status": "ACTIVE",
    "timestamp_est": "2026-12-18T20:12:50 EST",
}


def test_normalize_reads_tp_price_sl_price_and_timestamp_est():
    pick = audit_push.normalize(dict(SYSF_ROW))
    assert pick["take_profit"] == 62.434
    assert pick["stop_loss"] == 55.955
    assert pick["timestamp"] == "2026-12-18T20:12:50-05:00"


def test_normalize_keeps_canonical_fields_first():
    row = dict(SYSF_ROW, take_profit=63.0, stop_loss=56.0, timestamp="2026-12-30T21:00:00+00:00")
    pick = audit_push.normalize(row)
    assert pick["take_profit"] == 63.0
    assert pick["stop_loss"] == 56.0
    assert pick["timestamp"] == "2026-12-30T21:00:00+00:00"


def test_normalized_sysf_row_passes_validation_and_hashes_on_trade_time():
    from audit_trail.recorder import _validate_pick, compute_dedup_hash

    pick = audit_push.normalize(dict(SYSF_ROW))
    assert _validate_pick(pick, "Battleground_F") is None
    h_fixed = compute_dedup_hash("SOL", "LONG", 58.9, pick["timestamp"])
    h_epoch = compute_dedup_hash("SOL", "LONG", 58.9, "")
    assert h_fixed != h_epoch


def test_main_pushes_system_f_rows_with_targets(monkeypatch, tmp_path):
    import audit_trail

    f_file = tmp_path / "system_f.json"
    f_file.write_text(json.dumps([SYSF_ROW]), encoding="utf-8")
    main_file = tmp_path / "battleground_main.json"
    main_file.write_text(json.dumps([{
        "symbol": "BTCUSDT", "direction": "BUY", "entry_price": 48398.7,
        "take_profit": 49240.18, "stop_loss": 47767.59,
        "timestamp": "2026-12-30T07:00:33.989586+00:00", "status": "ACTIVE",
    }]), encoding="utf-8")

    monkeypatch.setattr(audit_push, "SYSTEMS", [
        {"id": "Battleground_A", "name": "System A", "data": str(tmp_path / "missing.json")},
        {"id": "Battleground_F", "name": "System F", "data": str(f_file)},
    ])
    monkeypatch.setattr(audit_push, "BG_MAIN", str(main_file))

    captured = []
    monkeypatch.setattr(audit_trail, "start_run", lambda **kw: "run-fix")
    monkeypatch.setattr(audit_trail, "finish_run", lambda *a, **k: None)
    monkeypatch.setattr(audit_trail, "record_event", lambda *a, **k: None)
    monkeypatch.setattr(
        audit_trail, "record_raw_pick",
        lambda source, pick, run_id: captured.append((source, pick)) or "pick-id",
    )

    audit_push.main()
    assert [s for s, _ in captured] == ["Battleground_F", "Battleground_Main"]
    f_pick = captured[0][1]
    assert f_pick["take_profit"] == 62.434
    assert f_pick["stop_loss"] == 55.955
    assert f_pick["timestamp"] == "2026-12-18T20:12:50-05:00"
    assert captured[1][1]["symbol"] == "BTCUSDT"
