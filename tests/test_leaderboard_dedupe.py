"""Regression tests for duplicate strategy-leaderboard rows (2026-12-27).

The live /audit payload carried 277 duplicate strategy groups (297 extra rows):
each single-system strategy appeared twice - once as the legacy by-name
aggregate row (source_system="") and once as the collision-safe
(source_system, strategy) row with identical numbers.

Fix: ``_dedupe_leaderboard_system_copies`` drops a per-system row only when
every metric equals the legacy by-name row. Genuine collisions (two feeder
systems sharing one strategy tag, where the aggregate differs from each
per-system row) keep all rows.

Also pins the strong_signals.json staleness guard in template.html/index.html:
the page ignores a payload older than 48h (the deployed copy was 8 months old).
"""

from __future__ import annotations

from pathlib import Path

from audit_trail import dashboard_generator

REPO = Path(__file__).resolve().parents[1]


def _mk_pick(symbol: str, strategy: str, source_system: str, pnl_pct: float) -> dict:
    return {
        "id": f"{source_system}::{symbol}::{strategy}",
        "symbol": symbol,
        "strategy": strategy,
        "source_system": source_system,
        "direction": "LONG",
        "entry_price": 100.0,
        "exit_price": 100.0 * (1.0 + pnl_pct / 100.0),
        "pnl_pct": pnl_pct,
        "status": "CLOSED",
        "outcome": "WON" if pnl_pct > 0 else "LOST",
        "timestamp": "2026-04-13T00:00:00Z",
        "closed_at": "2026-04-13T01:00:00Z",
        "asset_class": "CRYPTO",
        "confidence": 0.65,
    }


def test_single_system_strategy_has_no_duplicate_row() -> None:
    lb = dashboard_generator.collect_strategy_leaderboard(
        [], [_mk_pick("AAAUSDT", "SOLO_TAG", "SYS_ONLY", +1.0)]
    )
    rows = [r for r in lb if r.get("strategy") == "SOLO_TAG"]
    assert len(rows) == 1, f"expected 1 row for a single-system strategy, got {len(rows)}: {rows}"
    assert not (rows[0].get("source_system") or ""), "the surviving row should be the legacy by-name row"
    assert rows[0]["fwd_trades"] == 1


def test_genuine_collision_keeps_per_system_rows() -> None:
    lb = dashboard_generator.collect_strategy_leaderboard(
        [],
        [
            _mk_pick("AAAUSDT", "SHARED_TAG", "SYS_A", +1.0),
            _mk_pick("BBBUSDT", "SHARED_TAG", "SYS_B", -1.0),
        ],
    )
    rows = [r for r in lb if r.get("strategy") == "SHARED_TAG"]
    by_sys = {r.get("source_system") or "": r for r in rows}
    assert "SYS_A" in by_sys and "SYS_B" in by_sys, f"collision rows missing: {rows}"
    assert by_sys["SYS_A"]["fwd_trades"] == 1 and by_sys["SYS_A"]["fwd_wr"] == 100.0
    assert by_sys["SYS_B"]["fwd_trades"] == 1 and by_sys["SYS_B"]["fwd_wr"] == 0.0
    # The legacy aggregate row still differs from both per-system rows.
    assert by_sys[""]["fwd_trades"] == 2


def test_dedupe_helper_drops_only_identical_copies() -> None:
    base = {
        "strategy": "T", "source_system": "", "fwd_trades": 3, "fwd_wins": 2,
        "fwd_losses": 1, "fwd_wr": 66.7, "fwd_total_pnl": 1.5, "health": "healthy",
    }
    copy = dict(base, source_system="SYS_A")
    different = dict(base, source_system="SYS_B", fwd_trades=7)
    out = dashboard_generator._dedupe_leaderboard_system_copies([base, copy, different])
    srcs = [r.get("source_system") or "" for r in out]
    assert srcs == ["", "SYS_B"], srcs


def test_strong_signals_loader_has_staleness_guard() -> None:
    for rel in ("audit_dashboard/template.html", "audit_dashboard/index.html"):
        text = (REPO / rel).read_text(encoding="utf-8", errors="replace")
        assert "function ingestStrong(d)" in text, f"{rel}: strong signals loader missing"
        assert "STRONG_SIGNALS_MAX_AGE_MS" in text, f"{rel}: no max-age guard in strong signals loader"
        assert "if (!ingestStrong(d)) next();" in text, f"{rel}: stale payload does not fall through to next URL"
