"""loop_preflight.check_h1: the NULL-pnl cap counts only MEASURABLE missing rows.

The honesty fix (universal_pick_resolver) NULLs fabricated "flat" closes whose
exit_price equals entry_price. Those rows are unmeasurable by design and must
not trip the 200-row cap; a DB holding only such rows passes, one holding 201
genuinely measurable NULL-pnl rows is blocked. No database is needed.
"""
import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(monkeypatch, null_counts):
    """Load loop_preflight with pymysql.connect returning a scripted cursor.

    ``null_counts`` is the (measurable, no-exit-price, flat) triple the
    NULL-pnl aggregate returns.
    """
    answers = [
        (0,),          # sign-coherence flips
        null_counts,   # NULL-pnl aggregate
        (0, 0),        # 7d dup-rate
    ]

    class _Cursor:
        def __init__(self):
            self._i = 0

        def execute(self, sql):
            self.row = answers[self._i]
            self._i += 1

        def fetchone(self):
            return self.row

    conn = types.SimpleNamespace(cursor=lambda: _Cursor(),
                                close=lambda: None)
    fake_pymysql = types.SimpleNamespace(connect=lambda **kw: conn)
    fake_db_env = types.SimpleNamespace(get_stocks_creds=lambda: {
        "host": "h", "user": "u", "password": "p", "database": "d",
        "port": 3306, "connect_timeout": 5})
    monkeypatch.setitem(sys.modules, "pymysql", fake_pymysql)
    monkeypatch.setitem(sys.modules, "tools.db_env", fake_db_env)

    name = "loop_preflight_h1_under_test"
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / "loop_preflight.py")
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, mod)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("null_counts", [
    (0, 0, 2160),      # every NULL is an unmeasurable exit==entry row
    (0, 131, 1944),     # plus rows with no exit price
])
def test_h1_passes_when_null_pnl_rows_are_all_unmeasurable(monkeypatch, null_counts):
    problems = _load(monkeypatch, null_counts).check_h1()
    assert not any(p.startswith("H1: terminal NULL-pnl") for p in problems), problems


def test_h1_blocks_at_201_measurable_null_pnl_rows(monkeypatch):
    problems = _load(monkeypatch, (201, 131, 1944)).check_h1()
    assert len(problems) == 1
    assert problems[0].startswith("H1: terminal NULL-pnl regrew to 201 (>200)")
    # the message reports what the count excluded
    assert "excluded 1944 unmeasurable exit==entry" in problems[0]
    assert "131 no-exit-price" in problems[0]


def test_h1_counts_measurable_rows_even_among_many_flat_ones(monkeypatch):
    # 200 measurable is exactly at the cap (not >200): passes
    assert _load(monkeypatch, (200, 0, 5000)).check_h1() == []
