"""DB-unreachable behaviour of the closing-line capture.

A closing line is irrecoverable, so these tests pin the contract:
  1. a transient DB error is retried, a credential error is not,
  2. captured legs are preserved to disk when the DB never comes back,
  3. the run does not report success in that case (exit 4 + the marker).
"""

import json
import os
import socket
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
_LM = os.path.join(_REPO, "live-monitor")
if _LM not in sys.path:
    sys.path.insert(0, _LM)

import pinnacle_closing_capture as cap  # noqa: E402


class _OperationalError(Exception):
    """Stand-in for pymysql.err.OperationalError: the code lives in args[0]."""


def _gaierror():
    return socket.gaierror(-3, "Temporary failure in name resolution")


def _mysql_2003():
    return _OperationalError(
        2003, "Can't connect to MySQL server on 'mysql.50webs.com' "
              "([Errno -3] Temporary failure in name resolution)")


def _mysql_1045():
    return _OperationalError(
        1045, "Access denied for user 'x'@'y' (using password: YES)")


# ------------------------------------------------------------------ retry

def test_transient_connect_failures_are_retried():
    attempts = {"n": 0}
    sleeps = []

    class Writer:
        def connect(self):
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise _mysql_2003()
            return "CONN"

    assert cap.connect_with_retry(Writer(), attempts=3, delay_seconds=30,
                                 sleep=sleeps.append) == "CONN"
    assert attempts["n"] == 3
    assert sleeps == [30, 30]


def test_gaierror_is_transient():
    attempts = {"n": 0}

    class Writer:
        def connect(self):
            attempts["n"] += 1
            if attempts["n"] < 2:
                raise _gaierror()
            return "CONN"

    assert cap.connect_with_retry(Writer(), attempts=3, delay_seconds=0,
                                 sleep=lambda s: None) == "CONN"
    assert attempts["n"] == 2


def test_credential_error_is_not_retried():
    attempts = {"n": 0}
    sleeps = []

    class Writer:
        def connect(self):
            attempts["n"] += 1
            raise _mysql_1045()

    with pytest.raises(Exception) as ei:
        cap.connect_with_retry(Writer(), attempts=3, delay_seconds=30,
                              sleep=sleeps.append)
    assert attempts["n"] == 1
    assert sleeps == []
    assert "1045" in str(ei.value)


def test_missing_credential_exits_immediately():
    class Writer:
        def connect(self):
            raise SystemExit("SPORTS_DB_PASS is not set")

    with pytest.raises(SystemExit):
        cap.connect_with_retry(Writer(), attempts=3, delay_seconds=0)


def test_exhausted_retries_raise_the_last_error():
    attempts = {"n": 0}

    class Writer:
        def connect(self):
            attempts["n"] += 1
            raise _gaierror()

    with pytest.raises(socket.gaierror):
        cap.connect_with_retry(Writer(), attempts=3, delay_seconds=0,
                              sleep=lambda s: None)
    assert attempts["n"] == 3


# -------------------------------------------------------------- preserve

def test_preserve_unwritten_keeps_every_leg(tmp_path):
    rows = [{"event_id": "e1", "outcome_name": "Home", "closing_price": 1.91},
            {"event_id": "e1", "outcome_name": "Away", "closing_price": 1.95}]
    path = str(tmp_path / "preserved.json")
    cap.preserve_unwritten(rows, _mysql_2003(), path,
                           captured_at="2026-12-26 15:47:00")
    doc = json.load(open(path))
    assert doc["captured_at_utc"] == "2026-12-26 15:47:00"
    assert doc["rows_captured"] == 2
    assert doc["clv_rows"] == rows
    assert "2003" in doc["error"]


def test_write_mode_preserves_and_exits_nonzero_when_db_unreachable(
        monkeypatch, tmp_path):
    """The workflow must not read a lost capture as a green run."""
    printed = []

    class Writer:
        def connect(self):
            raise _mysql_2003()

    rows = [{"event_id": "e1", "outcome_name": "Home", "closing_price": 1.91},
            {"event_id": "e1", "outcome_name": "Away", "closing_price": 1.95}]

    def fake_capture(*args, **kwargs):
        return {"captured_at_utc": "2026-12-26 15:47:00",
                "sports": [{"sport": "basketball_nba", "credits": 1}],
                "totals": {"odds_api_credits": 1},
                "clv_rows": rows}

    out = str(tmp_path / "capture.json")
    kept = str(tmp_path / "preserved.json")
    monkeypatch.setenv("THE_ODDS_API_KEY", "k")
    monkeypatch.setenv("SPORTS_DB_PASS", "p")
    monkeypatch.setattr(cap, "_load_writer", lambda: Writer())
    monkeypatch.setattr(cap, "capture", fake_capture)
    monkeypatch.setattr(cap, "DB_RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr("builtins.print", lambda *a, **k: printed.append(" ".join(map(str, a))))

    code = cap.main(["--write", "--sport", "basketball_nba", "--out", out,
                     "--preserve-path", kept])

    assert code == 4
    assert os.path.exists(kept)
    assert json.load(open(kept))["clv_rows"] == rows
    report = json.load(open(out))
    assert report["rows_written"] == 0
    assert report["preserve"]["rows_captured"] == 2
    assert any("CAPTURE_LOST_DB_UNREACHABLE" in line for line in printed)


def test_write_mode_still_writes_when_db_recovers(monkeypatch, tmp_path):
    """A transient first failure must not cost the rows when attempt 2 works."""
    state = {"n": 0, "written": 0}

    class Conn:
        def close(self):
            pass

    class Writer:
        def connect(self):
            state["n"] += 1
            if state["n"] == 1:
                raise _gaierror()
            return Conn()

        def migrate(self, conn):
            pass

        def month_credits_used(self, conn):
            return 0

        def write_clv_rows(self, conn, rows):
            state["written"] = len(rows)
            return len(rows)

        def record_credit_use(self, conn, sport, n):
            pass

    rows = [{"event_id": "e1"}, {"event_id": "e1"}]

    def fake_capture(*args, **kwargs):
        return {"captured_at_utc": "2026-12-26 15:47:00", "sports": [],
                "totals": {"odds_api_credits": 1}, "clv_rows": rows}

    monkeypatch.setenv("THE_ODDS_API_KEY", "k")
    monkeypatch.setenv("SPORTS_DB_PASS", "p")
    monkeypatch.setattr(cap, "_load_writer", lambda: Writer())
    monkeypatch.setattr(cap, "capture", fake_capture)
    monkeypatch.setattr(cap, "DB_RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr("builtins.print", lambda *a, **k: None)

    code = cap.main(["--write", "--sport", "basketball_nba",
                     "--out", str(tmp_path / "c.json"),
                     "--preserve-path", str(tmp_path / "p.json")])
    assert code == 0
    assert state["n"] == 2
    assert state["written"] == 2
    assert not os.path.exists(str(tmp_path / "p.json"))
