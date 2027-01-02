"""Tests for the audit-trail MySQL persistence verification (issue #1564 item E).

Decision: data/audit_trail.db is gitignored (`**/*.db`), so the audit trail
persists to MySQL via audit_trail.recorder's dual-write. These tests pin the
verification that proves a run actually landed there, without touching a real
database.
"""

import json
import sys

import pytest

from quan_engine import audit_push


class _FakeCursor:
    def __init__(self, results):
        self._results = list(results)
        self.queries = []

    def execute(self, sql, params=()):
        self.queries.append((sql, params))

    def fetchone(self):
        if not self._results:
            return None
        return self._results.pop(0)


class _FakeConn:
    def __init__(self, results):
        self.cur = _FakeCursor(results)
        self.closed = False

    def cursor(self):
        return self.cur

    def close(self):
        self.closed = True


CREDS = {"host": "h", "user": "u", "password": "p", "database": "d", "port": 3306}


def test_ok_when_rows_match_and_run_completed():
    conn = _FakeConn([(6,), ("COMPLETED", 6)])
    result = audit_push.verify_mysql_persistence(
        "run-1", expected=6, connect=lambda creds: conn, creds=CREDS
    )
    assert result["status"] == "ok"
    assert result["rows"] == 6
    assert result["expected"] == 6
    assert result["run_status"] == "COMPLETED"
    assert conn.closed is True
    # the count query must be scoped to this run, not to the whole table
    sql, params = conn.cur.queries[0]
    assert "aggregation_run_id=%s" in sql
    assert params == ("run-1",)


def test_missing_when_no_rows():
    conn = _FakeConn([(0,), ("COMPLETED", 0)])
    result = audit_push.verify_mysql_persistence(
        "run-2", expected=6, connect=lambda creds: conn, creds=CREDS
    )
    assert result["status"] == "missing"
    assert result["rows"] == 0


def test_partial_when_row_count_short():
    conn = _FakeConn([(4,), ("COMPLETED", 4)])
    result = audit_push.verify_mysql_persistence(
        "run-3", expected=6, connect=lambda creds: conn, creds=CREDS
    )
    assert result["status"] == "partial"
    assert any("expected 6 rows, found 4" in p for p in result["reasons"])


def test_partial_when_run_row_absent():
    conn = _FakeConn([(6,), None])
    result = audit_push.verify_mysql_persistence(
        "run-4", expected=6, connect=lambda creds: conn, creds=CREDS
    )
    assert result["status"] == "partial"
    assert any("no at_aggregation_runs row" in p for p in result["reasons"])


def test_skipped_without_credentials(monkeypatch):
    monkeypatch.setattr(audit_push, "_resolve_mysql_creds", lambda: None)
    result = audit_push.verify_mysql_persistence("run-5", expected=6)
    assert result["status"] == "skipped"
    assert "no MySQL credentials" in result["reason"]


def test_error_when_connection_fails():
    def boom(creds):
        raise RuntimeError("1045 access denied")

    result = audit_push.verify_mysql_persistence(
        "run-6", expected=6, connect=boom, creds=CREDS
    )
    assert result["status"] == "error"
    assert "1045" in result["reason"]


def test_error_without_run_id():
    assert audit_push.verify_mysql_persistence("", expected=1)["status"] == "error"


def test_load_run_reference_reads_json_file(tmp_path):
    path = tmp_path / "last_audit_run.json"
    path.write_text(json.dumps({"run_id": "abc", "recorded": 6}), encoding="utf-8")
    assert audit_push.load_run_reference(str(path)) == ("abc", 6)


def test_load_run_reference_passes_through_raw_id(tmp_path):
    assert audit_push.load_run_reference("raw-run-id") == ("raw-run-id", None)


def test_write_last_run_round_trips(tmp_path, monkeypatch):
    target = tmp_path / "last_audit_run.json"
    monkeypatch.setattr(audit_push, "LAST_RUN_PATH", str(target))
    audit_push._write_last_run("run-7", 6, 0, 6)
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["run_id"] == "run-7"
    assert payload["recorded"] == 6
    assert payload["source_system"] == "QuanEngine"
    assert payload["pushed_at"].endswith("Z")


def test_main_verify_run_exits_zero_on_ok(tmp_path, monkeypatch):
    path = tmp_path / "last_audit_run.json"
    path.write_text(json.dumps({"run_id": "abc", "recorded": 6}), encoding="utf-8")
    monkeypatch.setattr(
        audit_push,
        "verify_mysql_persistence",
        lambda run_id, expected=None: {"status": "ok", "run_id": run_id, "rows": expected},
    )
    assert audit_push.main(["--verify-run", str(path), "--require-mysql"]) == 0


def test_main_verify_run_exits_two_when_not_persisted(tmp_path, monkeypatch):
    path = tmp_path / "last_audit_run.json"
    path.write_text(json.dumps({"run_id": "abc", "recorded": 6}), encoding="utf-8")
    monkeypatch.setattr(
        audit_push,
        "verify_mysql_persistence",
        lambda run_id, expected=None: {"status": "missing", "run_id": run_id, "rows": 0},
    )
    assert audit_push.main(["--verify-run", str(path), "--require-mysql"]) == 2


def test_main_verify_run_tolerates_skip_without_require(monkeypatch):
    monkeypatch.setattr(
        audit_push,
        "verify_mysql_persistence",
        lambda run_id, expected=None: {"status": "skipped", "run_id": run_id, "reason": "no creds"},
    )
    assert audit_push.main(["--verify-run", "abc"]) == 0


def _write_evidence(tmp_path, monkeypatch, pushed_at, recorded=6):
    path = tmp_path / "last_audit_run.json"
    path.write_text(
        json.dumps({"run_id": "run-fresh", "recorded": recorded, "pushed_at": pushed_at}),
        encoding="utf-8",
    )
    monkeypatch.setattr(audit_push, "LAST_RUN_PATH", str(path))
    return path


def _utc_now():
    from datetime import datetime, timezone

    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_verify_last_run_passes_on_fresh_evidence(tmp_path, monkeypatch):
    _write_evidence(tmp_path, monkeypatch, _utc_now())
    monkeypatch.setattr(
        audit_push,
        "verify_mysql_persistence",
        lambda run_id, expected=None: {"status": "ok", "run_id": run_id, "rows": expected},
    )
    assert audit_push.main(["--verify-last-run", "--require-mysql"]) == 0


def test_verify_last_run_fails_on_stale_evidence(tmp_path, monkeypatch):
    _write_evidence(tmp_path, monkeypatch, "2026-01-01T00:00:00Z")
    called = {"n": 0}

    def _unexpected(run_id, expected=None):
        called["n"] += 1
        return {"status": "ok"}

    monkeypatch.setattr(audit_push, "verify_mysql_persistence", _unexpected)
    assert audit_push.main(["--verify-last-run", "--require-mysql"]) == 2
    # a stale evidence file must fail before we pretend to verify the old run
    assert called["n"] == 0


def test_verify_last_run_fails_without_pushed_at(tmp_path, monkeypatch):
    path = tmp_path / "last_audit_run.json"
    path.write_text(json.dumps({"run_id": "x", "recorded": 1}), encoding="utf-8")
    monkeypatch.setattr(audit_push, "LAST_RUN_PATH", str(path))
    monkeypatch.setattr(audit_push, "verify_mysql_persistence", lambda *a, **k: {"status": "ok"})
    assert audit_push.main(["--verify-last-run", "--require-mysql"]) == 2


def test_verify_last_run_respects_max_age_override(tmp_path, monkeypatch):
    _write_evidence(tmp_path, monkeypatch, "2026-01-01T00:00:00Z")
    monkeypatch.setattr(
        audit_push,
        "verify_mysql_persistence",
        lambda run_id, expected=None: {"status": "ok", "run_id": run_id},
    )
    assert (
        audit_push.main(
            ["--verify-last-run", "--require-mysql", "--max-age-minutes", "100000000"]
        )
        == 0
    )


def test_env_creds_fallback_uses_db_stocks_password(monkeypatch):
    for name in ("DB_PASSWORDS_JSON", "MYSQL_PASSWORD", "DB_STOCKS_PASSWORD",
                 "DB_PASS_STOCKS", "DB_PASSWORD", "AUDIT_DB_PASS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DB_STOCKS_PASSWORD", "secret-pw")
    creds = audit_push._resolve_mysql_creds_from_env()
    assert creds["password"] == "secret-pw"
    assert creds["host"] == "mysql.50webs.com"
    assert creds["user"] == "ejaguiar1_stocks"
    assert creds["database"] == "ejaguiar1_stocks"


def test_env_creds_fallback_prefers_db_passwords_json(monkeypatch):
    for name in ("MYSQL_PASSWORD", "DB_STOCKS_PASSWORD", "DB_PASS_STOCKS",
                 "DB_PASSWORD", "AUDIT_DB_PASS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DB_PASSWORDS_JSON", json.dumps({"stocks": "json-pw"}))
    monkeypatch.setenv("DB_STOCKS_PASSWORD", "legacy-pw")
    assert audit_push._resolve_mysql_creds_from_env()["password"] == "json-pw"


def test_env_creds_fallback_none_when_unconfigured(monkeypatch):
    for name in ("DB_PASSWORDS_JSON", "MYSQL_PASSWORD", "DB_STOCKS_PASSWORD",
                 "DB_PASS_STOCKS", "DB_PASSWORD", "AUDIT_DB_PASS"):
        monkeypatch.delenv(name, raising=False)
    assert audit_push._resolve_mysql_creds_from_env() is None


def test_resolve_creds_falls_back_when_tools_package_absent(monkeypatch):
    # quan-engine-live.yml's sparse checkout has no tools/ package; `from tools.db_env
    # import ...` must degrade to the inline resolver rather than skip verification.
    monkeypatch.setitem(sys.modules, "tools", None)
    monkeypatch.setitem(sys.modules, "tools.db_env", None)
    monkeypatch.setenv("AUDIT_DB_PASS", "env-pw")
    assert audit_push._resolve_mysql_creds()["password"] == "env-pw"


def test_push_to_audit_uses_entry_time_for_dedup_timestamp(monkeypatch, tmp_path):
    """2026-12-30: a QuanEngine signal has entry_time, not timestamp/generated_at.

    Without it the dedup timestamp was "" (epoch 0), so a pick with the same
    symbol/direction/entry_price as any older row collided on at_raw_picks'
    UNIQUE dedup_hash and was silently dropped by INSERT IGNORE. Run 52836805262:
    TAOUSDT 151.91999817 duplicated a 2026-12-16 row and the push recorded 0.
    """
    import audit_trail

    captured = []
    monkeypatch.setattr(audit_trail, "start_run", lambda **kw: "run-fix")
    monkeypatch.setattr(audit_trail, "finish_run", lambda *a, **k: None)
    monkeypatch.setattr(audit_trail, "record_event", lambda *a, **k: None)
    monkeypatch.setattr(
        audit_trail,
        "record_raw_pick",
        lambda source, pick, run_id: captured.append(pick) or "pick-id",
    )
    monkeypatch.setattr(audit_push, "LAST_RUN_PATH", str(tmp_path / "last_audit_run.json"))

    sig = {
        "symbol": "TAOUSDT", "direction": "BUY", "entry_price": 151.91999817,
        "take_profit": 154.0, "stop_loss": 150.0, "confidence": 0.72,
        "mode": "SCALP", "entry_time": "2026-12-30T20:53:33.199478",
    }
    result = audit_push.push_to_audit([sig])
    assert result["recorded"] == 1
    assert captured[0]["timestamp"] == "2026-12-30T20:53:33.199478"

    # The dedup hash must be keyed on the trade time, not the epoch-0 fallback,
    # and two signals at different times must not collide.
    h_fixed = audit_trail.compute_dedup_hash("TAOUSDT", "LONG", 151.91999817, captured[0]["timestamp"])
    h_epoch = audit_trail.compute_dedup_hash("TAOUSDT", "LONG", 151.91999817, "")
    h_other = audit_trail.compute_dedup_hash("TAOUSDT", "LONG", 151.91999817, "2026-12-16T03:48:00.531189")
    assert h_fixed != h_epoch
    assert h_fixed != h_other


def test_push_to_audit_explicit_timestamp_still_wins(monkeypatch, tmp_path):
    import audit_trail

    captured = []
    monkeypatch.setattr(audit_trail, "start_run", lambda **kw: "run-fix")
    monkeypatch.setattr(audit_trail, "finish_run", lambda *a, **k: None)
    monkeypatch.setattr(audit_trail, "record_event", lambda *a, **k: None)
    monkeypatch.setattr(
        audit_trail,
        "record_raw_pick",
        lambda source, pick, run_id: captured.append(pick) or "pick-id",
    )
    monkeypatch.setattr(audit_push, "LAST_RUN_PATH", str(tmp_path / "last_audit_run.json"))

    sig = {
        "symbol": "ETHUSDT", "direction": "BUY", "entry_price": 1557.05,
        "take_profit": 1600.0, "stop_loss": 1500.0,
        "timestamp": "2026-12-30T20:00:00Z",
        "entry_time": "2026-12-30T20:53:30",
    }
    audit_push.push_to_audit([sig])
    assert captured[0]["timestamp"] == "2026-12-30T20:00:00Z"
