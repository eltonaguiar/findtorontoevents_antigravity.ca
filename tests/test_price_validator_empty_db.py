"""Regression tests for issue #2163: the hourly validate job zeroed the committed exports.

`predictions/data/predictions.db` matches the repo's `*.db` gitignore, so a scheduled
`validate-prices` run checks out no database. `validate_all()` used to export four empty
payloads over the committed JSON, which `check_export_stubs.py` then failed on — hourly.
"""
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "predictions" / "validation" / "price_validator.py"


class _Cursor:
    def __init__(self, count):
        self._count = count

    def fetchone(self):
        return (self._count,)


class FakeConn:
    """Minimal sqlite stand-in: only COUNT(*) on predictions is answered."""

    def __init__(self, predictions_in_db):
        self.predictions_in_db = predictions_in_db
        self.closed = False
        self.queries = []

    def execute(self, sql, *_args):
        self.queries.append(sql)
        return _Cursor(self.predictions_in_db)

    def close(self):
        self.closed = True


def _load_module():
    """Load price_validator with its import-time deps stubbed (no network, no sqlite)."""
    sys.path.insert(0, str(ROOT / "predictions"))
    sys.modules.setdefault("requests", types.ModuleType("requests"))

    db = types.ModuleType("db")
    db.get_db = lambda: None
    db.get_active_predictions = lambda conn: []
    db.resolve_prediction = lambda *a, **k: None
    db.export_analyst_json = lambda *a, **k: None
    db.export_leaderboard_json = lambda *a, **k: None
    sys.modules["db"] = db

    api_failover = types.ModuleType("alpha_engine.api_failover")
    api_failover.BINANCE_SPOT_BASES = []
    api_failover.fetch_price = lambda symbol: None
    pkg = sys.modules.setdefault("alpha_engine", types.ModuleType("alpha_engine"))
    pkg.api_failover = api_failover
    sys.modules["alpha_engine.api_failover"] = api_failover

    spec = importlib.util.spec_from_file_location("price_validator_under_test", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _wire(monkeypatch, module, conn, exported):
    monkeypatch.setattr(module, "get_db", lambda: conn)
    monkeypatch.setattr(module, "get_active_predictions", lambda c: [])
    monkeypatch.setattr(module, "recalc_all_win_rates", lambda c: None)
    monkeypatch.setattr(
        module, "_export_prediction_jsons", lambda c, active: exported.append(list(active))
    )


def test_empty_db_skips_export(monkeypatch):
    module = _load_module()
    conn, exported = FakeConn(0), []
    _wire(monkeypatch, module, conn, exported)

    result = module.validate_all()

    assert result == {"validated": 0, "closed": 0, "skipped": "empty_db"}
    assert exported == [], "an empty DB must never overwrite the committed exports"
    assert conn.closed is True


def test_populated_db_without_active_rows_still_exports(monkeypatch):
    module = _load_module()
    conn, exported = FakeConn(42), []
    _wire(monkeypatch, module, conn, exported)

    result = module.validate_all()

    assert result == {"validated": 0, "closed": 0}
    assert exported == [[]], "a real DB with no open picks still refreshes the exports"
    assert conn.closed is True
