"""The HTTP reader must hand downstream code the types pymysql did.

Once the 50webs endpoint became reachable, the ingest died with
"str.replace() takes no keyword arguments": build_rows calls
`pick["opened_at"].replace(tzinfo=utc)`, which pymysql satisfied with a naive
datetime but the JSON path satisfied with a str.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.db_http_reader import _dt  # noqa: E402


def test_parses_iso_with_offset():
    v = _dt("2026-12-01T09:00:00+00:00")
    assert isinstance(v, datetime) and v.tzinfo is not None
    assert v == datetime(2026, 12, 1, 9, tzinfo=timezone.utc)


def test_naive_string_is_utc_like_pymysql():
    aware = _dt("2026-12-01T09:00:00+00:00")
    naive = _dt("2026-12-01 09:00:00")
    assert int(aware.timestamp()) == int(naive.timestamp())


def test_z_suffix_and_epoch_agree():
    v = _dt("2026-12-01T09:00:00Z")
    assert int(v.timestamp() * 1000) == 1796115600000


def test_missing_values_are_none():
    assert _dt(None) is None
    assert _dt("") is None
    assert _dt("not-a-date") is None


def test_datetime_passthrough_keeps_tz():
    d = datetime(2026, 12, 1, 9)
    out = _dt(d)
    assert out.tzinfo == timezone.utc
