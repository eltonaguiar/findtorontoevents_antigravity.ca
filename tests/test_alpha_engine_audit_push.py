"""2026-12-30: alpha_engine's audit push must key the dedup timestamp on the pick's real time.

alpha_engine writes picks from several integrations. Some (crypto_funding_carry_winner)
stamp only `emitted_at`; others (prediction_market_consensus) stamp only
`entry_time` / `created_at`. `alpha_engine/audit_push.py::normalize` read only
`timestamp` / `signal_time`, so those picks reached `compute_dedup_hash` with an
empty stamp, which parses to epoch 0 - one shared symbol|direction|entry_price|0
hash per symbol that collides on at_raw_picks' UNIQUE dedup_hash under
INSERT IGNORE (the row is silently dropped and the pick is counted as not pushed).
"""
from __future__ import annotations

import json
from datetime import datetime

from alpha_engine import audit_push


FUNDING_ROW = {
    "symbol": "ARKMUSDT",
    "direction": "LONG",
    "entry_price": 0.42,
    "take_profit": 0.46,
    "stop_loss": 0.39,
    "confidence": 0.62,
    "strategy": "crypto_funding_carry_winner",
    "emitted_at": "2026-12-30T13:21:53.434812+00:00",
    "status": "ACTIVE",
}

PREDICTION_ROW = {
    "symbol": "SOLUSDT",
    "direction": "LONG",
    "entry_price": 132.5,
    "take_profit": 140.0,
    "stop_loss": 127.0,
    "confidence": 0.55,
    "strategy": "prediction_market_consensus",
    "entry_time": "2026-12-30T20:20:15.907249+00:00",
    "created_at": "2026-12-30T20:20:15.907249+00:00",
    "status": "ACTIVE",
}


def test_normalize_reads_emitted_at_when_timestamp_is_missing():
    pick = audit_push.normalize(dict(FUNDING_ROW))
    assert pick["timestamp"] == "2026-12-30T13:21:53.434812+00:00"


def test_normalize_reads_entry_time_for_prediction_picks():
    pick = audit_push.normalize(dict(PREDICTION_ROW))
    assert pick["timestamp"] == "2026-12-30T20:20:15.907249+00:00"


def test_normalize_keeps_timestamp_first():
    row = dict(FUNDING_ROW, timestamp="2026-12-30T21:00:00Z",
               signal_time="2026-12-30T20:00:00Z")
    assert audit_push.normalize(row)["timestamp"] == "2026-12-30T21:00:00Z"
    assert audit_push.normalize({"symbol": "X", "signal_time": "2026-12-30T20:00:00Z"})["timestamp"] == "2026-12-30T20:00:00Z"


def test_normalized_rows_pass_validation_and_do_not_hash_to_epoch():
    from audit_trail.recorder import _validate_pick, compute_dedup_hash

    for row in (FUNDING_ROW, PREDICTION_ROW):
        pick = audit_push.normalize(dict(row))
        assert _validate_pick(pick, audit_push.SOURCE) is None
        assert datetime.fromisoformat(pick["timestamp"]).year == 2026
        h = compute_dedup_hash(pick["symbol"], pick["direction"],
                               pick["entry_price"], pick["timestamp"])
        h0 = compute_dedup_hash(pick["symbol"], pick["direction"],
                                pick["entry_price"], "")
        assert h != h0


def test_main_pushes_rows_that_only_carry_emitted_at(monkeypatch, tmp_path):
    import audit_trail

    captured = []
    monkeypatch.setattr(audit_trail, "start_run", lambda **kw: "run-fix")
    monkeypatch.setattr(audit_trail, "finish_run", lambda *a, **k: None)
    monkeypatch.setattr(audit_trail, "record_event", lambda *a, **k: None)
    monkeypatch.setattr(
        audit_trail, "record_raw_pick",
        lambda source, pick, run_id: captured.append(pick) or "pick-id",
    )
    monkeypatch.setattr(audit_push, "DATA", str(tmp_path / "active_picks.json"))
    open(audit_push.DATA, "w").write(json.dumps([FUNDING_ROW]))
    audit_push.main()
    assert len(captured) == 1
    assert captured[0]["timestamp"] == "2026-12-30T13:21:53.434812+00:00"
