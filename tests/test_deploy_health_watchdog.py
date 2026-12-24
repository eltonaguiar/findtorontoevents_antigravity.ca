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


def _patch_urlopen_statuses(monkeypatch, steps):
    """Serve (status, body) tuples in order; a 5xx comes back as urllib HTTPError.

    Exactly how the host answers: Apache hands back a 500 with an HTML body in the
    same shape as a 200, so the probe sees it through `except HTTPError`.
    """
    import io
    seq = list(steps)
    calls = []

    def fake(req, timeout=None):
        calls.append(req.full_url)
        status, body = seq.pop(0)
        if status >= 400:
            raise watchdog.urllib.error.HTTPError(
                req.full_url, status, "Server Error", {}, io.BytesIO(body.encode()))
        return _FakeResp(status, body)

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", fake)
    monkeypatch.setattr(watchdog.time, "sleep", lambda _s: None)
    return calls


def test_transient_500_is_retried_and_a_later_json_200_passes(monkeypatch):
    # 2026-12-24: four watchdog reds (51579197749, 51586028347, 51592568914,
    # 51598545234) each reported two bare "HTTP 500"s while 25/25 probes from
    # outside, seconds either side, got ok:true JSON. The host flaps.
    calls = _patch_urlopen_statuses(monkeypatch, [
        (500, "<html>Internal Server Error</html>"),
        (200, '{"ok": true}'),
    ])
    status, body, err = watchdog.probe("https://example.test/x")
    assert (status, err) == (200, None)
    assert watchdog.classify(status, body, err)[0] == "ok"
    assert len(calls) == 2
    # the flap is still reported: a first-attempt 5xx must not look like a clean pass
    assert watchdog.LAST_PROBE_FIRST_STATUS == 500


def test_500_on_every_attempt_still_fails(monkeypatch):
    # Retrying must not turn a persistently broken host into a green run.
    calls = _patch_urlopen_statuses(monkeypatch, [
        (500, "a"), (502, "b"), (503, "c"),
    ])
    status, body, err = watchdog.probe("https://example.test/x", attempts=3)
    assert len(calls) == 3
    verdict, reason = watchdog.classify(status, body, err)
    assert verdict == "fail" and "503" in reason


def test_503_with_1045_is_never_retried(monkeypatch):
    # The database rejecting a rotated credential is deterministic: retrying it
    # would only delay the page, and the 2026-12-10 incident is why it exists.
    body = '{"ok":false,"error":"Database connection failed","error_code":1045}'
    calls = _patch_urlopen_statuses(monkeypatch, [(503, body)])
    status, got, err = watchdog.probe("https://example.test/x", attempts=3)
    assert len(calls) == 1
    verdict, reason = watchdog.classify(status, got, err)
    assert verdict == "fail" and "1045" in reason and "credential" in reason


def test_500_failure_keeps_the_body_it_got():
    # "HTTP 500" with no body is what made today's four reds unreadable; the
    # host's own page names the cause (mod_fcgid: error reading data from FastCGI).
    verdict, reason = watchdog.classify(
        500, "<html>mod_fcgid: error reading data from FastCGI server</html>", None)
    assert verdict == "fail"
    assert "HTTP 500" in reason
    assert "mod_fcgid" in reason
    assert "\n" not in reason


def test_500_with_an_empty_body_is_still_plain(monkeypatch):
    verdict, reason = watchdog.classify(500, "", None)
    assert (verdict, reason) == ("fail", "HTTP 500")


def test_a_recovered_5xx_is_warned_about_not_hidden(monkeypatch, capsys):
    monkeypatch.setattr(watchdog, "ENDPOINTS", [
        ("ca_pair_fingerprint", "https://example.test/x", True)])
    _patch_urlopen_statuses(monkeypatch, [(500, "boom"), (200, '{"ok": true}')])
    monkeypatch.delenv("GH_PAT", raising=False)
    assert watchdog.main([]) == 0
    out = capsys.readouterr().out
    assert "PASS ca_pair_fingerprint" in out
    assert "::warning title=ca_pair_fingerprint::" in out
    assert "recovered" in out


# --- the shared host's exhausted PHP pool, told apart from this endpoint's own answer --------
#
# 2026-12-24: five reds (51579197749, 51586028347, 51592568914, 51598545234, 51615397327) were
# the same two lines — ca_pair_fingerprint + ca_spike_scanner `HTTP 500` with the net_* pair
# passing in the same run — and 35 probes from outside at 15:40Z got 200 ok:true on both .ca
# URLs in 0.06-0.12s. The body was Apache's own page (`<title>Server error!</title>`), which
# db-sync-to-mirror's export produces on the same host (41 times in run 51610971877), and the
# db-sync export step was running during four of the five. So the run must say *which* host
# crashed, and stay red.

APACHE_CRASH = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" '
                '"http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">\n'
                '<html xmlns="http://www.w3.org/1999/xhtml"><head>'
                '<title>Server error!</title></head><body>'
                '<h1>Server error!</h1></body></html>')


def test_apache_crash_page_is_recognised():
    assert watchdog.is_host_pool_crash(APACHE_CRASH)
    assert watchdog.is_host_pool_crash("mod_fcgid: error reading data from FastCGI server")


def test_endpoint_json_500_is_not_a_host_crash():
    # A 500 carrying this endpoint's own JSON is a verdict about the endpoint; a retry and a
    # host-pool note would both be wrong.
    assert not watchdog.is_host_pool_crash('{"ok":false,"error":"query failed"}')
    assert not watchdog.is_host_pool_crash("")
    assert not watchdog.is_host_pool_crash("<title>One moment, please...</title>")


def test_the_real_apache_crash_page_names_the_crash_not_just_the_xml():
    # The 120-char excerpt cuts both markers off because the page opens with an XML
    # declaration, so today's reds printed only "HTTP 500 ('<?xml version=" and the
    # one line naming the cause was thrown away.
    verdict, reason = watchdog.classify(500, APACHE_CRASH, None)
    assert verdict == "fail"
    assert "HTTP 500" in reason
    assert "FastCGI" in reason
    assert "\n" not in reason


def test_an_endpoints_own_json_500_is_not_called_a_host_crash():
    verdict, reason = watchdog.classify(500, '{"ok":false,"error":"query failed"}', None)
    assert verdict == "fail"
    assert "FastCGI" not in reason


def _interstitial_row(check, url):
    return {"check": check, "url": url, "verdict": "warn", "status": 200,
            "host_crash": False, "reason": "200 but body is the host's bot/rate interstitial"}


def test_a_holding_page_on_the_other_host_still_names_the_pool():
    # 2026-12-24 18:55Z: every red had net_* = warn (200 + holding page) beside
    # ca_* = crash, so requiring a clean "ok" on the other host suppressed the note
    # in exactly the run that needed it.
    results = [
        _interstitial_row("net_pair_fingerprint", "https://torontoevent.net/a"),
        _interstitial_row("net_goldmine_maintenance", "https://torontoevent.net/b"),
        _row("ca_pair_fingerprint", "https://findtorontoevents.ca/a", "fail", 500, True),
        _row("ca_spike_scanner", "https://findtorontoevents.ca/b", "fail", 500, True),
    ]
    note = watchdog.host_pool_note(results)
    assert "findtorontoevents.ca" in note and "torontoevent.net" in note


def test_a_transport_warn_on_the_other_host_does_not_count_as_served():
    # "warn" with no status means nothing reached the network there; that is not
    # evidence the other host served anybody.
    results = [
        {"check": "net_pair_fingerprint", "url": "https://torontoevent.net/a",
         "verdict": "warn", "status": None, "host_crash": False, "reason": "transport error"},
        _row("ca_pair_fingerprint", "https://findtorontoevents.ca/a", "fail", 500, True),
    ]
    assert watchdog.host_pool_note(results) == ""


def test_main_names_the_pool_when_the_other_host_only_serves_a_holding_page(monkeypatch, capsys):
    monkeypatch.setattr(watchdog, "ENDPOINTS", [
        ("net_pair_fingerprint", "https://torontoevent.net/a", True),
        ("ca_pair_fingerprint", "https://findtorontoevents.ca/a", True),
    ])
    # A holding page is a non-JSON 200, so probe() spends all three attempts on it.
    _patch_urlopen_statuses(monkeypatch, [
        (200, "<title>One moment, please...</title>")] * 3 +
        [(500, APACHE_CRASH)] * 3)
    monkeypatch.delenv("GH_PAT", raising=False)
    assert watchdog.main([]) == 1
    out = capsys.readouterr().out
    assert "::warning title=shared host pool::" in out
    assert "FastCGI crash page" in out


def _row(check, url, verdict, status=500, crash=False):
    return {"check": check, "url": url, "verdict": verdict, "status": status,
            "host_crash": crash, "reason": "HTTP 500"}


def test_one_host_crashed_while_the_other_served_names_the_pool():
    results = [
        _row("net_pair_fingerprint", "https://torontoevent.net/a", "ok", 200),
        _row("net_goldmine_maintenance", "https://torontoevent.net/b", "ok", 200),
        _row("ca_pair_fingerprint", "https://findtorontoevents.ca/a", "fail", 500, True),
        _row("ca_spike_scanner", "https://findtorontoevents.ca/b", "fail", 500, True),
    ]
    note = watchdog.host_pool_note(results)
    assert "findtorontoevents.ca" in note
    assert "torontoevent.net" in note
    assert "Server error!" in note


def test_a_host_crash_does_not_hide_a_passing_check_on_the_same_host():
    results = [
        _row("net_pair_fingerprint", "https://torontoevent.net/a", "ok", 200),
        _row("ca_pair_fingerprint", "https://findtorontoevents.ca/a", "fail", 500, True),
        _row("ca_other", "https://findtorontoevents.ca/b", "ok", 200),
    ]
    assert watchdog.host_pool_note(results) == ""


def test_a_second_host_failing_keeps_the_note_silent():
    results = [
        _row("net_pair_fingerprint", "https://torontoevent.net/a", "fail", 500, False),
        _row("ca_pair_fingerprint", "https://findtorontoevents.ca/a", "fail", 500, True),
    ]
    assert watchdog.host_pool_note(results) == ""


def test_a_500_that_is_not_the_crash_page_keeps_the_note_silent():
    results = [
        _row("net_pair_fingerprint", "https://torontoevent.net/a", "ok", 200),
        _row("ca_pair_fingerprint", "https://findtorontoevents.ca/a", "fail", 500, False),
    ]
    assert watchdog.host_pool_note(results) == ""


def test_main_names_the_crashed_pool_and_still_fails(monkeypatch, capsys):
    monkeypatch.setattr(watchdog, "ENDPOINTS", [
        ("net_pair_fingerprint", "https://torontoevent.net/a", True),
        ("ca_pair_fingerprint", "https://findtorontoevents.ca/a", True),
    ])
    _patch_urlopen_statuses(monkeypatch, [
        (200, '{"ok": true}'),
        (500, APACHE_CRASH), (500, APACHE_CRASH), (500, APACHE_CRASH),
    ])
    monkeypatch.delenv("GH_PAT", raising=False)
    assert watchdog.main([]) == 1
    out = capsys.readouterr().out
    assert "::warning title=shared host pool::" in out
    assert "::error title=ca_pair_fingerprint::" in out


# --- 2026-12-24: the host's mod_security rate block (HTTP 412) is a refusal, not a verdict.
#
# Measured on findtorontoevents.ca at 20:44Z: 12 concurrent GETs -> 12/12
# `HTTP 412` body exactly "denied by modsecurity" (21 bytes, ~0.05 s) on `/audit/`,
# `/live-monitor/` and both API paths; one probe 60 s later got
# `200 {"ok":true,...}` in 0.09 s, then 20 GETs at 1/s were all 200. Before this,
# `probe()` retried only 5xx and `classify()` printed a bare "HTTP 412", so a run that
# overlapped a burst reported the endpoint broken when it had never been asked.

def test_412_is_retried_and_a_later_json_200_passes(monkeypatch):
    watchdog._RATE_BLOCK_SPENT_S = 0.0
    calls = _patch_urlopen_statuses(monkeypatch, [
        (412, "denied by modsecurity"),
        (200, '{"ok": true}'),
    ])
    status, body, err = watchdog.probe("https://example.test/x")
    assert (status, err) == (200, None)
    assert watchdog.classify(status, body, err)[0] == "ok"
    assert len(calls) == 2
    # the block is still reported, so a run that only just got through is not "clean"
    assert watchdog.LAST_PROBE_FIRST_STATUS == 412


def test_429_is_retried_too(monkeypatch):
    watchdog._RATE_BLOCK_SPENT_S = 0.0
    calls = _patch_urlopen_statuses(monkeypatch, [
        (429, "Too Many Requests"),
        (200, '{"ok": true}'),
    ])
    status, body, err = watchdog.probe("https://example.test/x")
    assert status == 200 and len(calls) == 2


def test_a_rate_block_waits_about_a_minute_between_attempts(monkeypatch):
    # The window clears in ~45-60 s of quiet: the 5xx flap's 2-4 s is too short to help
    # and 3 quick attempts just re-trip the rule.
    sleeps = []
    seq = [(412, "denied by modsecurity"), (412, "denied by modsecurity"), (200, '{"ok": true}')]
    import io
    calls = []

    def fake(req, timeout=None):
        calls.append(req.full_url)
        status, body = seq.pop(0)
        if status >= 400:
            raise watchdog.urllib.error.HTTPError(
                req.full_url, status, "Denied", {}, io.BytesIO(body.encode()))
        return _FakeResp(status, body)

    monkeypatch.setattr(watchdog.urllib.request, "urlopen", fake)
    monkeypatch.setattr(watchdog.time, "sleep", sleeps.append)
    watchdog._RATE_BLOCK_SPENT_S = 0.0
    status, _body, err = watchdog.probe("https://example.test/x", attempts=3)
    assert (status, err) == (200, None)
    assert sleeps and min(sleeps) >= 20, sleeps


def test_a_412_on_every_attempt_fails_and_names_the_host_rule(monkeypatch):
    watchdog._RATE_BLOCK_SPENT_S = 0.0
    calls = _patch_urlopen_statuses(monkeypatch, [(412, "denied by modsecurity")] * 3)
    status, body, err = watchdog.probe("https://example.test/x", attempts=3)
    assert len(calls) == 3
    verdict, reason = watchdog.classify(status, body, err)
    assert verdict == "fail"
    assert "412" in reason and "mod_security" in reason
    assert "endpoint was never asked" in reason
    # the reason must not read like a bare status: that is what sent readers hunting
    # a code bug while the host was refusing the runner's IP.
    assert reason != "HTTP 412"


def test_the_rate_block_sleep_budget_is_shared_across_endpoints(monkeypatch):
    # The rule keys on the client IP, so the first endpoint that waits it out unblocks
    # the rest. Four endpoints must not each sleep 60 s inside an 8-minute job.
    sleeps = []

    def fake_probe_loop():
        watchdog._RATE_BLOCK_SPENT_S = 0.0
        for _ in range(10):
            watchdog._sleep_before_retry(412, 1, 3)

    monkeypatch.setattr(watchdog.time, "sleep", sleeps.append)
    fake_probe_loop()
    assert sum(sleeps) <= watchdog.RATE_BLOCK_SLEEP_BUDGET_S
    assert sleeps[-1] == 0 or sum(sleeps) == watchdog.RATE_BLOCK_SLEEP_BUDGET_S


def test_a_5xx_still_keeps_its_short_wait(monkeypatch):
    sleeps = []
    monkeypatch.setattr(watchdog.time, "sleep", sleeps.append)
    watchdog._RATE_BLOCK_SPENT_S = 0.0
    watchdog._sleep_before_retry(500, 2, 3)
    assert sleeps == [4]
