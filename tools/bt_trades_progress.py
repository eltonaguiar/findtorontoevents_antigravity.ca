"""Monotonic progress marker for ``bt_backtest_trades`` without assuming its schema.

The import workflow used to read ``SELECT MAX(id)`` before and after the import. That
hard-codes a column name, and on 2026-12-02 the run died in its first data step with
``pymysql.err.OperationalError: (1054, "Unknown column 'id' in 'field list'")`` — the
database the workflow actually opens (``ejaguiar1_backtests``) does not have ``id`` even
though ``ejaguiar1_stocks.bt_backtest_trades`` does. The import step was therefore never
reached, so the writer that keeps the table fresh could not run at all.

This module resolves an ordering column at runtime:

1. ``id`` when it exists (matches the historical query exactly when the schema is the
   one the workflow assumed);
2. otherwise the ``auto_increment`` column;
3. otherwise a single-column primary key;
4. otherwise fall back to ``COUNT(*)``, which is still monotonic for an append-only
   import even though it cannot identify the rows.

``read_progress`` returns the kind so callers can compare like with like: a ``max``
delta is rows added; a ``count`` delta is the same thing, and a negative value would mean
rows were deleted, which is worth surfacing rather than hiding.
"""
from __future__ import annotations

from typing import Any, Iterable, Sequence

TABLE = "bt_backtest_trades"


def resolve_marker(columns: Iterable[Sequence[Any]]) -> tuple[str | None, str]:
    """Pick an ordering marker from ``information_schema``-shaped rows.

    ``columns`` is a sequence of ``(name, column_key, extra)`` in ordinal order.
    Returns ``(column_or_None, kind)`` where kind is ``"max"`` or ``"count"``.
    """
    rows = list(columns)
    if not rows:
        raise ValueError(f"{TABLE} has no columns to inspect")

    names = [str(r[0]) for r in rows]
    if "id" in names:
        return "id", "max"

    for name, _key, extra in rows:
        if "auto_increment" in str(extra or "").lower():
            return str(name), "max"

    primary = [str(r[0]) for r in rows if str(r[1] or "").upper() == "PRI"]
    if len(primary) == 1:
        return primary[0], "max"

    return None, "count"


def marker_value(cur: Any, column: str | None, kind: str) -> int:
    """Read the marker. ``COUNT(*)`` when no ordering column could be resolved."""
    if kind == "max" and column:
        cur.execute(f"SELECT MAX(`{column}`) FROM {TABLE}")
        value = cur.fetchone()[0]
        return 0 if value is None else int(value)
    cur.execute(f"SELECT COUNT(*) FROM {TABLE}")
    return int(cur.fetchone()[0])


def read_progress(conn: Any) -> dict[str, Any]:
    """Return ``{"column", "kind", "value"}`` for the table behind ``conn``."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COLUMN_NAME, COLUMN_KEY, EXTRA FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
            "ORDER BY ORDINAL_POSITION",
            (TABLE,),
        )
        column, kind = resolve_marker(cur.fetchall())
        value = marker_value(cur, column, kind)
    return {"column": column, "kind": kind, "value": value}


def format_progress(label: str, progress: dict[str, Any]) -> str:
    where = f"max({progress['column']})" if progress["kind"] == "max" else "count(*)"
    return f"{label}: {where}={progress['value']}"
