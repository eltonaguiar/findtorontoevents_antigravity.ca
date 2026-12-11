"""Regression tests for tools.db_env.connect_stocks (issue #2123).

The defect: `pymysql.connect(**get_stocks_creds(), connect_timeout=15)` raised
    TypeError: Connection() got multiple values for keyword argument 'connect_timeout'
because get_stocks_creds() already returns that key. Four modules used the idiom and one of
them hid the TypeError behind `|| true`, so a green workflow never connected to the DB.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import pymysql  # noqa: E402
import pytest  # noqa: E402

from tools import db_env  # noqa: E402


def test_creds_contain_connect_timeout():
    """Precondition: the old idiom could never have worked."""
    creds = db_env.get_stocks_creds(raise_on_missing=False)
    assert "connect_timeout" in creds, "if this ever changes, the double-kwarg bug is moot"


def test_old_idiom_really_raises():
    """Pin the failure mode so it cannot come back silently."""
    with pytest.raises(TypeError):
        # the shape that was in backfill_null_pnl / concentration_monitor / pbs / top-picks
        (lambda **kw: kw)(**db_env.get_stocks_creds(raise_on_missing=False), connect_timeout=15)


def test_connect_stocks_overrides_once(monkeypatch):
    captured = {}

    def fake_connect(**kwargs):
        captured.update(kwargs)
        return "CONN"

    monkeypatch.setattr(pymysql, "connect", fake_connect)
    monkeypatch.setattr(
        db_env, "get_stocks_creds",
        lambda **_kw: {"host": "h", "user": "u", "password": "p", "database": "d",
                       "port": 3306, "connect_timeout": 30, "read_timeout": 60},
    )

    assert db_env.connect_stocks(connect_timeout=15, cursorclass=object) == "CONN"
    assert captured["connect_timeout"] == 15, "caller override must win"
    assert captured["host"] == "h" and captured["read_timeout"] == 60, "other keys preserved"
    assert "cursorclass" in captured


def test_connect_stocks_default_keeps_creds_timeout(monkeypatch):
    captured = {}
    monkeypatch.setattr(pymysql, "connect", lambda **kw: captured.update(kw) or "CONN")
    monkeypatch.setattr(
        db_env, "get_stocks_creds",
        lambda **_kw: {"host": "h", "user": "u", "password": "p", "database": "d",
                       "port": 3306, "connect_timeout": 30, "read_timeout": 60},
    )
    db_env.connect_stocks()
    assert captured["connect_timeout"] == 30
