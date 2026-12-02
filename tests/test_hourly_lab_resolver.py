"""Resolver honesty: intrabar touches, level fills, pessimistic ties (offline)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import hourly_multi_edge_lab as lab  # noqa: E402

START = "1970-01-01T00:00:00+00:00"


def pick(side="SHORT", tp=99.0, sl=101.0, klass="CRYPTO", hold=30.0):
    return {"pick_id": "p", "family": "pattern", "asset_class": klass,
            "symbol": "X", "side": side, "entry": 100.0, "tp": tp, "sl": sl,
            "opened_at": START, "cost_bp": 20.0, "max_hold_h": hold}


def bar(minute, high, low, close=100.0):
    return {"t": minute * 60_000, "o": 100.0, "h": high, "l": low, "c": close, "v": 1.0}


def test_short_tp_books_the_level_not_the_overshoot():
    # price traded 0.50 through the limit; a resting order still fills at 99.0
    reason, px, ms = lab.exit_from_bars(pick(), [bar(5, 100.5, 98.5)])
    assert (reason, px) == ("TP", 99.0)
    assert ms == 5 * 60_000


def test_long_tp_books_the_level_not_the_overshoot():
    p = pick(side="LONG", tp=101.0, sl=99.0)
    reason, px, _ = lab.exit_from_bars(p, [bar(5, 102.5, 99.5)])
    assert (reason, px) == ("TP", 101.0)


def test_same_minute_tp_and_sl_is_scored_as_the_loss():
    p = pick()
    reason, px, _ = lab.exit_from_bars(p, [bar(5, 102.0, 98.0)])
    assert (reason, px) == ("SL", 101.0)


def test_whichever_level_is_touched_first_wins():
    p = pick()
    tp_first = [bar(5, 100.4, 98.9), bar(6, 102.0, 99.5)]
    sl_first = [bar(5, 102.0, 99.5), bar(6, 100.4, 98.9)]
    assert lab.exit_from_bars(p, tp_first)[0] == "TP"
    assert lab.exit_from_bars(p, sl_first)[0] == "SL"


def test_bars_before_the_entry_are_ignored():
    # this bar would have stopped out a SHORT, but it opened before the entry
    p = pick()
    assert lab.exit_from_bars(p, [bar(-3, 103.0, 99.0), bar(1, 100.2, 99.5)]) is None


def test_time_exit_uses_the_first_bar_at_or_after_the_deadline():
    p = pick(hold=2.0)
    bars = [bar(10, 100.2, 99.8), bar(120, 100.2, 99.8, close=99.95),
            bar(130, 100.2, 99.8, close=99.90)]
    reason, px, ms = lab.exit_from_bars(p, bars)
    assert (reason, px) == ("TIME", 99.95)
    assert ms == 120 * 60_000


def test_live_pick_returns_none():
    assert lab.exit_from_bars(pick(hold=30.0), [bar(5, 100.2, 99.8)]) is None


def test_resolve_one_falls_back_to_a_sample_and_still_caps_a_tp(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "intrabar_bars", lambda *a, **k: [])
    monkeypatch.setattr(lab, "live_price", lambda *a, **k: 98.0)  # far through a 99 TP
    res = lab._resolve_one(pick(), lab.datetime.now(lab.timezone.utc), {}, {})
    assert res["exit_reason"] == "TP"
    assert res["exit"] == 99.0          # level, never the overshoot
    assert res["exit_basis"] == "sampled"
    assert res["net_pct"] > 0


def test_resolve_one_intrabar_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "intrabar_bars", lambda *a, **k: [bar(5, 100.4, 98.4)])
    res = lab._resolve_one(pick(), lab.datetime.now(lab.timezone.utc), {}, {})
    assert res["exit_reason"] == "TP" and res["exit_basis"] == "intrabar"
    assert res["hit_tp"] is True and res["hit_sl"] is False
    assert res["hours"] == round(5 / 60, 2)


def test_rebuild_rewrites_the_ledger_from_bars(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(lab, "PICKS", tmp_path / "picks.jsonl")
    monkeypatch.setattr(lab, "RESOLVED", tmp_path / "resolved.jsonl")
    monkeypatch.setattr(lab, "intrabar_bars", lambda *a, **k: [bar(5, 100.4, 98.4)])
    lab.PICKS.write_text(json.dumps(pick()) + "\n")
    # a stale, over-credited row from the sampling resolver
    lab.RESOLVED.write_text(json.dumps({**pick(), "closed": True, "exit": 98.0,
                                        "exit_reason": "TP", "net_pct": 2.0}) + "\n")

    assert lab.rebuild_resolved(lab.datetime.now(lab.timezone.utc)) == 1
    rows = [json.loads(x) for x in lab.RESOLVED.read_text().splitlines() if x.strip()]
    assert len(rows) == 1
    assert rows[0]["exit"] == 99.0 and rows[0]["exit_basis"] == "intrabar"
    assert rows[0]["net_pct"] < 2.0
