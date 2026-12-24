"""Every pick written to active_picks.json must carry a generation timestamp.

Why this exists
---------------
`backfill_direction_and_timestamp()` stamps `pick["timestamp"] = created_at or now`.
It is called ONCE, at production_scanner.py line 4163. Every strategy block that
appends to `active` AFTER that line skips it entirely, so its picks reach
active_picks.json with no `timestamp` key at all.

That is not cosmetic. `forward_trade_executor_v2` reads a pick's own timestamp as
`signal_ts` and refuses to resolve a signal without one:

    if signal.signal_ts is None:
        logger.warning("... has no known signal timestamp - not resolvable ...")
        return signal.status

so a pick with no timestamp can never hit TP or SL. It sits OPEN until the 72h
expiry keyed on `created_at` closes it as EXPIRED - never a win, never a loss.
Measured 2026-12-24: the three `atr_percentile_gate_scanner` picks (UNIUSDT,
SEIUSDT, PENDLEUSDT) were the only rows in alpha_engine/data/active_picks.json
with no timestamp, because the ATR gate appends at line 4326, after the backfill.

The tests below are the two halves of that: one proves the shipped function stamps
a late pick, the other guards the ordering so a future strategy appended after the
backfill cannot silently reopen the hole.

Both run against the file's own text, so they cannot be skipped by a missing
third-party import in a narrow CI shard - a guard that skips is not a guard.
"""

from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCANNER_PATH = REPO_ROOT / "alpha_engine" / "production_scanner.py"


def _scanner_tree() -> ast.Module:
    return ast.parse(SCANNER_PATH.read_text(encoding="utf-8"))


def _function(name: str, helpers: tuple[str, ...] = ("_now_iso",)):
    """Compile one function out of the shipped source and return the live callable.

    The real module pulls in pandas/numpy/requests at import time, so a narrow
    shard could otherwise skip every behavioural assertion here. Extracting the
    function's own source (plus the module-level helpers it calls) means the test
    exercises exactly the code that ships, with no import side effects and no way
    to skip out of asserting.
    """
    source = SCANNER_PATH.read_text(encoding="utf-8")
    body = {n.name: n for n in _scanner_tree().body if isinstance(n, ast.FunctionDef)}

    if name not in body:
        raise AssertionError(f"{name} is no longer defined at module level in {SCANNER_PATH.name}")

    namespace: dict = {"datetime": datetime, "timezone": timezone}
    for helper in helpers:
        node = body.get(helper)
        if node is None:
            raise AssertionError(
                f"{name} depends on {helper}(), which is no longer defined at module level"
            )
        segment = ast.get_source_segment(source, node)
        exec(compile(segment, str(SCANNER_PATH), "exec"), namespace)  # noqa: S102

    segment = ast.get_source_segment(source, body[name])
    exec(compile(segment, str(SCANNER_PATH), "exec"), namespace)  # noqa: S102
    return namespace[name]


def _atr_shaped_pick() -> dict:
    """A pick exactly as proven_edge_strategies.atr_percentile_gate_scanner builds it.

    That dict (proven_edge_strategies.py:1019) carries symbol/direction/confidence/
    entry_price/take_profit/stop_loss/strategy/source_system/rationale and NO
    created_at or timestamp - it relies on production_scanner to stamp it.
    """
    return {
        "symbol": "UNIUSDT",
        "direction": "BUY",
        "confidence": 0.72,
        "entry_price": 10.0,
        "take_profit": 12.0,
        "stop_loss": 9.0,
        "strategy": "atr_percentile_gate_scanner",
        "source_system": "proven_edge",
        "rationale": "ATR percentile=55 (goldilocks 40-95), EMA9/21 LONG, RSI=44, vol=1.3x avg",
    }


def test_backfill_stamps_a_pick_that_carries_no_timestamp():
    """The emit-path function must add a parseable UTC timestamp to a bare pick."""
    backfill = _function("backfill_direction_and_timestamp")

    pick = _atr_shaped_pick()
    assert "timestamp" not in pick, "fixture must start unstamped, or this test proves nothing"

    stamped = backfill([pick])

    assert len(stamped) == 1
    value = stamped[0].get("timestamp")
    assert value, "backfill produced no timestamp for a pick with no created_at"

    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    assert parsed.tzinfo is not None, (
        f"timestamp {value!r} carries no timezone; forward_trade_executor compares it "
        f"against a UTC clock, so a naive value is ambiguous"
    )
    assert parsed.utcoffset() == timezone.utc.utcoffset(parsed), (
        f"timestamp {value!r} is not UTC"
    )


def test_backfill_prefers_the_picks_own_created_at_over_now():
    """A real producer timestamp must not be replaced by the scanner's clock."""
    backfill = _function("backfill_direction_and_timestamp")

    pick = _atr_shaped_pick()
    pick["created_at"] = "2026-12-24T12:35:23+00:00"
    stamped = backfill([pick])

    assert stamped[0]["timestamp"] == "2026-12-24T12:35:23+00:00", (
        "created_at must win over the current time; otherwise the resolve floor "
        "compares a pick against a clock later than the pick itself"
    )


def test_backfill_is_idempotent():
    """Calling it twice must not move an existing timestamp."""
    backfill = _function("backfill_direction_and_timestamp")

    pick = _atr_shaped_pick()
    pick["timestamp"] = "2026-12-24T09:00:00+00:00"
    once = backfill([pick])[0]["timestamp"]
    twice = backfill([dict(pick)])[0]["timestamp"]

    assert once == twice == "2026-12-24T09:00:00+00:00"


def _call_nodes(name: str) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(_scanner_tree())
        if isinstance(node, ast.Call) and _call_name(node) == name
    ]


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _receiver_is_active(node: ast.Call) -> bool:
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "active"
    )


def test_backfill_runs_after_the_last_strategy_append_and_before_the_write():
    """Ordering guard: a strategy appended after the backfill never gets stamped.

    This is the actual defect (2026-12-24): `backfill_direction_and_timestamp(active)`
    at line 4163, the 3b-ATR-GATE block appending `active.extend(_atr_new)` at 4326,
    and `save_active_picks(active)` at 6733. The ATR picks therefore reached disk
    with no timestamp and could never resolve.

    Line numbers are not asserted - the invariant is. A new strategy appended
    after the last backfill, or a backfill that no longer precedes the write,
    fails this test.
    """
    backfill_lines = [n.lineno for n in _call_nodes("backfill_direction_and_timestamp")]
    write_lines = [n.lineno for n in _call_nodes("save_active_picks")]

    assert backfill_lines, "backfill_direction_and_timestamp is no longer called at all"
    assert write_lines, "save_active_picks is no longer called at all"

    last_backfill = max(backfill_lines)
    first_write = min(write_lines)
    assert last_backfill < first_write, (
        f"the last backfill (line {last_backfill}) does not precede the write "
        f"(line {first_write}); picks appended in between reach disk unstamped"
    )

    append_lines = [
        node.lineno
        for node in ast.walk(_scanner_tree())
        if isinstance(node, ast.Call)
        and _call_name(node) in {"extend", "append"}
        and _receiver_is_active(node)
    ]
    late_appends = sorted(line for line in append_lines if line > last_backfill)
    assert not late_appends, (
        f"active.append/extend at lines {late_appends} run after the last backfill "
        f"(line {last_backfill}); those picks never get a timestamp and can never "
        f"resolve on TP or SL"
    )
