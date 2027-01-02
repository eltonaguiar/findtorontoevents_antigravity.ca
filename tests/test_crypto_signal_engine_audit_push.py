"""2026-12-30: crypto_signal_engine's audit push must publish the engine's picks.

crypto_signal_engine/risk_engine.py::evaluate_pick writes `entry`, `tp`, `sl`
and engine.py stamps `opened_at` / `opened_utc` - it never writes `entry_price`,
`take_profit`, `stop_loss` or `timestamp`. The audit_push normalizer read only
the latter names, so every pick failed `_validate_pick` with
"entry_price must be > 0, got 0.0" and the step recorded 0/2 on every run
(run 52841042499: "SignalEngine: 0/2 picks pushed to audit trail", swallowed by
the workflow's `|| echo ... non-fatal`), leaving zero SignalEngine rows in the
audit trail.
"""
from __future__ import annotations

import json
from datetime import datetime

from crypto_signal_engine import audit_push


ENGINE_ROW = {
    "symbol": "BNBUSDT",
    "direction": "LONG",
    "entry": 431.77,
    "tp": 490.744286,
    "sl": 409.654643,
    "confidence": 0.5102,
    "opened_at": "2026-12-04 19:35:54 EST",
    "opened_utc": "2026-12-05 00:35:54 UTC",
    "status": "ACTIVE",
}


def test_normalize_reads_the_engines_own_field_names():
    pick = audit_push.normalize(dict(ENGINE_ROW))
    assert pick["entry_price"] == 431.77
    assert pick["take_profit"] == 490.744286
    assert pick["stop_loss"] == 409.654643
    assert pick["timestamp"] == "2026-12-05T00:35:54+00:00"


def test_normalize_keeps_the_canonical_names_first():
    row = dict(ENGINE_ROW, entry_price=100.0, take_profit=110.0, stop_loss=95.0,
               timestamp="2026-12-30T21:00:00Z")
    pick = audit_push.normalize(row)
    assert pick["entry_price"] == 100.0
    assert pick["take_profit"] == 110.0
    assert pick["stop_loss"] == 95.0
    assert pick["timestamp"] == "2026-12-30T21:00:00Z"


def test_normalized_engine_row_passes_validation_and_hashes_on_trade_time():
    from audit_trail.recorder import _validate_pick, compute_dedup_hash

    pick = audit_push.normalize(dict(ENGINE_ROW))
    assert _validate_pick(pick, audit_push.SOURCE) is None
    # The ISO stamp parses directly (the MySQL writer and compute_dedup_hash both do this)
    assert datetime.fromisoformat(pick["timestamp"]).strftime("%Y-%m-%d %H:%M:%S") == "2026-12-05 00:35:54"
    # Distinct trade times must not collide on at_raw_picks' UNIQUE dedup_hash
    h1 = compute_dedup_hash("BNBUSDT", "LONG", 431.77, pick["timestamp"])
    h2 = compute_dedup_hash("BNBUSDT", "LONG", 431.77, "2026-12-28T07:41:56+00:00")
    h0 = compute_dedup_hash("BNBUSDT", "LONG", 431.77, "")
    assert len({h1, h2, h0}) == 3


def test_main_pushes_the_engine_rows(monkeypatch, tmp_path):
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
    open(audit_push.DATA, "w").write(json.dumps([ENGINE_ROW]))
    audit_push.main()
    assert len(captured) == 1
    assert captured[0]["entry_price"] == 431.77
    assert captured[0]["timestamp"] == "2026-12-05T00:35:54+00:00"
