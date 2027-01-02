"""2026-12-30: signal_aggregator's audit push must not record 9-month-old picks as live.

`signal_aggregator/data/master_picks_tracker.json` on main has
`last_updated: 2026-03-03T15:56:56` and its 5 active picks are dated 2026-03-02/03.
`signal_aggregator/audit_push.py` has no caller in the repo, so a manual run would
push those stale picks into the audit trail as if they were current. The push now
skips picks older than MAX_PICK_AGE_DAYS (default 7, env override, 0 disables).
"""
from __future__ import annotations

import json

from signal_aggregator import audit_push


FRESH = {
    "symbol": "BTCUSDT", "direction": "LONG", "entry_price": 64000.0,
    "tp_price": 66000.0, "sl_price": 63000.0, "confidence": 0.6,
    "strategy": "consensus", "timestamp": "2026-12-30T22:00:00",
}
STALE = dict(FRESH, symbol="ETHUSDT", timestamp="2026-03-03T15:56:56.053458")


def test_stale_pick_is_skipped_and_fresh_one_pushed(monkeypatch, tmp_path):
    import audit_trail

    captured = []
    monkeypatch.setattr(audit_trail, "start_run", lambda **kw: "run-fix")
    monkeypatch.setattr(audit_trail, "finish_run", lambda *a, **k: None)
    monkeypatch.setattr(audit_trail, "record_event", lambda *a, **k: None)
    monkeypatch.setattr(
        audit_trail, "record_raw_pick",
        lambda source, pick, run_id: captured.append(pick) or "pick-id",
    )
    res = audit_push.push_to_audit([dict(FRESH), dict(STALE)])
    assert res["recorded"] == 1
    assert res["skipped"] == 1
    assert [p["symbol"] for p in captured] == ["BTCUSDT"]


def test_guard_can_be_disabled(monkeypatch):
    monkeypatch.setattr(audit_push, "MAX_PICK_AGE_DAYS", 0)
    assert audit_push._is_stale(dict(STALE)) is False


def test_unparseable_timestamp_is_not_treated_as_stale(monkeypatch):
    monkeypatch.setattr(audit_push, "MAX_PICK_AGE_DAYS", 7)
    assert audit_push._is_stale(dict(FRESH, timestamp="2026-12-30 22:00:00 UTC")) is False


def test_missing_timestamp_is_not_treated_as_stale(monkeypatch):
    monkeypatch.setattr(audit_push, "MAX_PICK_AGE_DAYS", 7)
    pick = dict(FRESH)
    pick.pop("timestamp")
    assert audit_push._is_stale(pick) is False
