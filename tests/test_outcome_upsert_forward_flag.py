"""The at_pick_outcomes upsert must persist forward_test_only.

Only forward_test_only resolutions may count toward a money-ready verdict, but
the flag was never written: measured 2026-12-19, 0 of 28,724 resolved rows had
it set, so the gate could never see which rows qualified.
"""
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from alpha_engine.outcome_resolver import _write_outcomes_to_mysql

PICK = {
    "symbol": "BTCUSDT",
    "strategy": "unit_test_strategy",
    "asset_class": "CRYPTO",
    "status": "WON",
    "exit_reason": "TP",
    "pnl_pct": 1.25,
    "entry_price": 100.0,
    "exit_price": 101.25,
    "entry_time": "2026-12-01T00:00:00Z",
    "exit_time": "2026-12-02T00:00:00Z",
    "forward_test_only": True,
}


def _run(pick):
    executed = []

    class _Cur:
        def execute(self, sql, params=None):
            executed.append((sql, params))
        def close(self):
            pass

    fake_conn = SimpleNamespace(cursor=lambda: _Cur(), close=lambda: None)
    fake_pymysql = SimpleNamespace(connect=lambda **kw: fake_conn)
    with patch.dict(sys.modules, {"pymysql": fake_pymysql}), \
         patch.dict("os.environ", {"PICK_OUTCOMES_MYSQL_ENABLED": "1"}):
        upserted = _write_outcomes_to_mysql([dict(pick)])
    return upserted, executed


def test_forward_test_only_is_written_as_1():
    upserted, executed = _run(PICK)
    assert upserted == 1
    sql, params = executed[0]
    assert "forward_test_only" in sql
    assert params[-1] == 1


def test_non_forward_pick_writes_0():
    upserted, executed = _run({**PICK, "forward_test_only": False})
    assert upserted == 1
    assert executed[0][1][-1] == 0


def test_missing_flag_writes_0():
    pick = dict(PICK)
    pick.pop("forward_test_only")
    _, executed = _run(pick)
    assert executed[0][1][-1] == 0
