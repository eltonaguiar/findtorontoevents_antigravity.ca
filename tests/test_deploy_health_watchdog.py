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


class _FakeResp:
    def __init__(self, status, body):
        self.status = status
        self._body = body

    def read(self):
        return self._body.encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _patch_urlopen(monkeypatch, bodies):
    """Serve `bodies` in order from urllib.request.urlopen; return the call log."""
    seq = list(bodies)
    calls = []

    def fake(req, timeout=None):
        calls.append(req.full_url)
        return _FakeResp(200, seq.pop(0))

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", fake)
    monkeypatch.setattr(watchdog.time, "sleep", lambda _s: None)
    return calls


def test_non_json_200_is_retried_and_a_later_json_body_passes(monkeypatch):
    # 2026-12-11: torontoevent.net intermittently answered the hosted runner with
    # an HTML body while 12/12 probes from outside returned JSON seconds later.
    calls = _patch_urlopen(monkeypatch, ["<html>502</html>", '{"ok": true}'])
    status, body, err = watchdog.probe("https://example.test/x")
    assert (status, err) == (200, None)
    assert watchdog.classify(status, body, err)[0] == "ok"
    assert len(calls) == 2


def test_non_json_on_every_attempt_still_fails(monkeypatch):
    # Retrying must not turn a persistently broken host into a green run.
    calls = _patch_urlopen(monkeypatch, ["<html>a</html>", "<html>b</html>", "<html>c</html>"])
    status, body, err = watchdog.probe("https://example.test/x", attempts=3)
    assert len(calls) == 3
    verdict, reason = watchdog.classify(status, body, err)
    assert verdict == "fail" and "not JSON" in reason


def test_non_json_failure_names_the_body_it_got():
    # 2026-12-11: five reds said only "200 but body is not JSON"; the body itself was
    # the missing evidence, so the reason now carries a one-line excerpt of it.
    verdict, reason = watchdog.classify(200, "<html>\n  <b>502 Bad Gateway</b>\n</html>", None)
    assert verdict == "fail"
    assert "not JSON" in reason
    assert "502 Bad Gateway" in reason
    assert "\n" not in reason


def test_host_holding_page_is_a_warning_not_a_failure():
    # run 48842561816 (2026-12-11 18:00Z) got this page while the endpoint served JSON
    # to every other client: the host's bot/rate interstitial says nothing about the
    # endpoint, so after all retries it must be a warning (inconclusive), not a red run.
    # A real outage — 5xx, error_code 1045, or non-JSON that is NOT the challenge page —
    # still fails (see test_non_json_on_every_attempt_still_fails).
    verdict, reason = watchdog.classify(
        200, "<html><head><title>One moment, please...</title></head></html>", None)
    assert verdict == "warn"
    assert "interstitial" in reason
    assert watchdog.challenge_note('{"ok": true}') == ""

    # Non-challenge HTML on every attempt still fails.
    verdict2, _ = watchdog.classify(200, "<html><b>502 Bad Gateway</b></html>", None)
    assert verdict2 == "fail"


def test_body_excerpt_is_bounded_and_names_an_empty_body():
    assert watchdog.body_excerpt("   \n\t ") == "empty body"
    long = watchdog.body_excerpt("x" * 500)
    assert long.startswith("'x") and long.endswith("\u2026'")
    assert len(long) <= 130


def test_body_excerpt_drops_control_characters():
    assert watchdog.body_excerpt("a\x00b") == "'ab'"


def test_hint_requires_a_1045_or_503_failure():
    # The 2026-12-11 red printed "drift + 1045" while neither string was in the log.
    drift = {"TORONTOEVENT_DB_PASS": ("a", "b")}
    transient = [{"check": "net_pair_fingerprint", "verdict": "fail",
                  "reason": "200 but body is not JSON"}]
    assert watchdog.failure_hint(drift, transient) == ""
    real = [{"check": "net_pair_fingerprint", "verdict": "fail",
             "reason": "503 + error_code 1045 - database credentials rejected"}]
    assert "Restore the value that last worked" in watchdog.failure_hint(drift, real)


def test_hint_needs_both_drift_and_a_credential_failure():
    assert watchdog.failure_hint({}, [{"check": "x", "verdict": "fail", "reason": "HTTP 503"}]) == ""
    assert watchdog.failure_hint({"A": ("a", "b")}, []) == ""
