"""Tests for tools/deploy_health_watchdog.py — the decision table, no network."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("watchdog", ROOT / "tools" / "deploy_health_watchdog.py")
watchdog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watchdog)


def test_ok_json_passes():
    assert watchdog.classify(200, '{"ok": true, "fingerprints": 47}', None)[0] == "ok"


def test_1045_is_a_failure_and_names_the_cause():
    verdict, reason = watchdog.classify(
        503, '{"ok":false,"error":"Database connection failed","error_code":1045}', None)
    assert verdict == "fail"
    assert "1045" in reason and "credential" in reason


def test_plain_500_fails():
    assert watchdog.classify(500, "", None)[0] == "fail"


def test_non_json_200_fails():
    assert watchdog.classify(200, "<b>Parse error</b>", None)[0] == "fail"


def test_ok_false_without_status_fails():
    verdict, reason = watchdog.classify(200, '{"ok":false,"error":"missing param"}', None)
    assert verdict == "fail" and "missing param" in reason


def test_transport_error_is_only_a_warning():
    # a network blip must not page anyone; three of these become exit 2 (blind check)
    assert watchdog.classify(None, "", "timed out")[0] == "warn"


def test_200_without_ok_field_is_a_warning():
    assert watchdog.classify(200, '{"fingerprints": 3}', None)[0] == "warn"


def test_drift_detects_a_moved_timestamp():
    current = {"TORONTOEVENT_DB_PASS": "2026-12-10T17:58:56Z"}
    baseline = {"TORONTOEVENT_DB_PASS": "2026-12-10T17:02:33Z"}
    drift = watchdog.compute_drift(current, baseline)
    assert drift["TORONTOEVENT_DB_PASS"][1] == "2026-12-10T17:58:56Z"


def test_unchanged_secret_is_not_drift():
    ts = "2026-12-10T17:58:56Z"
    assert watchdog.compute_drift({"A": ts}, {"A": ts}) == {}


def test_unavailable_lookup_is_not_drift():
    # no token / no permission must never look like a rotation
    assert watchdog.compute_drift({"A": "unavailable: 403"}, {"A": "2026-12-01T00:00:00Z"}) == {}
