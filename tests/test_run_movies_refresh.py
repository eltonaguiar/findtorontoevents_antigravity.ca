import importlib.util
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "tools/run_movies_refresh.py"
spec = importlib.util.spec_from_file_location("run_movies_refresh", SCRIPT)
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


def status(total=100):
    return {"success": True, "total_records": total}


def response(added=2, skipped=1):
    return {
        "success": True,
        "summary": {
            "movies_added": added, "tv_added": 0, "skipped": skipped,
            "errors": 0, "fetched_from_tmdb": added + skipped,
        },
        "log_entry": {
            "timestamp": "2026-10-12 07:00:00", "status": "success",
            "movies_added": added, "tv_added": 0, "skipped": skipped, "errors": 0,
        },
    }


def mock_host(monkeypatch, result=None, after=None, log=None):
    result = result if result is not None else response()
    replies = iter([
        status(), result, after if after is not None else status(102),
        log if log is not None else [result["log_entry"]],
    ])
    calls = []

    def request(url, timeout):
        calls.append(url)
        return next(replies)

    monkeypatch.setattr(refresh, "request_json", request)
    return calls


def test_valid_refresh_checks_counts_and_persisted_log(monkeypatch):
    calls = mock_host(monkeypatch)
    assert refresh.refresh_host("https://example.test", "secret", "both", 3, "trending") == {
        "total_records": 102, "added": 2, "skipped": 1, "fetched": 3,
    }
    assert "type=both" in calls[1] and "pages=3" in calls[1]
    assert "/MOVIESHOWS3/fetch_new_content.php" in calls[1]
    assert "/log/pull_log.json" in calls[3]


def test_duplicates_only_is_a_valid_refresh(monkeypatch):
    mock_host(monkeypatch, response(added=0, skipped=3), status())
    assert refresh.refresh_host("https://example.test", "secret", "both", 3, "trending")["added"] == 0


@pytest.mark.parametrize("result", [
    {"success": False, "error": "Database connection failed"},
    {"success": False, "error": "Unauthorized"},
    {"success": True, "summary": {"errors": 6, "fetched_from_tmdb": 0}},
    {"success": True, "summary": {"errors": 0, "fetched_from_tmdb": 0}},
])
def test_failed_or_empty_refresh_is_not_success(monkeypatch, result):
    monkeypatch.setattr(refresh, "request_json", lambda url, timeout: result if "fetch_new" in url else status())
    with pytest.raises(refresh.RefreshError):
        refresh.refresh_host("https://example.test", "secret", "both", 3, "trending")


def test_row_count_mismatch_fails(monkeypatch):
    mock_host(monkeypatch, after=status(100))
    with pytest.raises(refresh.RefreshError, match="row count"):
        refresh.refresh_host("https://example.test", "secret", "both", 3, "trending")


def test_missing_or_stale_log_fails(monkeypatch):
    mock_host(monkeypatch, log=[{"timestamp": "old", "status": "success"}])
    with pytest.raises(refresh.RefreshError, match="persisted log"):
        refresh.refresh_host("https://example.test", "secret", "both", 3, "trending")


def test_missing_sync_key_is_an_error(monkeypatch, capsys):
    monkeypatch.delenv("MS2_SYNC_KEY", raising=False)
    assert refresh.main([]) == 1
    assert "MS2_SYNC_KEY" in capsys.readouterr().err


@pytest.mark.parametrize("failure", [
    refresh.urllib.error.HTTPError("https://example.test/?key=secret", 403, "secret", {}, None),
    refresh.urllib.error.URLError("https://example.test/?key=secret"),
    ValueError("secret"),
    TimeoutError("secret"),
])
def test_transport_errors_do_not_disclose_authentication_url(monkeypatch, failure):
    def open_url(*args, **kwargs):
        raise failure

    monkeypatch.setattr(refresh.urllib.request, "urlopen", open_url)
    with pytest.raises(refresh.RefreshError) as error:
        refresh.request_json("https://example.test/?key=secret", 10)
    assert "secret" not in str(error.value)


def test_old_status_schema_is_rejected(monkeypatch):
    monkeypatch.setattr(refresh, "request_json", lambda url, timeout: {
        "success": True, "stats": {"total_titles": 100},
    })
    with pytest.raises(refresh.RefreshError, match="total_records"):
        refresh.refresh_host("https://example.test", "secret", "both", 3, "trending")


def test_both_database_hosts_run_even_when_one_fails(monkeypatch, capsys):
    monkeypatch.setenv("MS2_SYNC_KEY", "secret-value")
    calls = []

    def run(base, key, kind, pages, mode):
        calls.append(base)
        if len(calls) == 1:
            raise refresh.RefreshError("Database unavailable")
        return {"added": 0, "skipped": 20, "fetched": 20, "total_records": 100}

    monkeypatch.setattr(refresh, "refresh_host", run)
    monkeypatch.setattr(refresh, "refresh_ratings", lambda base, key: 10)
    assert refresh.main([]) == 1
    assert calls == ["https://findtorontoevents.ca", "https://torontoevent.net"]
    captured = capsys.readouterr()
    assert "secret-value" not in captured.out + captured.err


def test_rating_refresh_checks_persisted_score_and_confidence(monkeypatch):
    replies = iter([
        {"success": True, "errors": 0, "refreshed": 1, "ratings": [{
            "id": 7833, "rating": 8.6, "vote_count": 14, "provisional": True, "checked_at": "now",
        }]},
        {"success": True, "movies": [{
            "id": "7833", "imdb_rating": "8.6", "rating_vote_count": 14,
            "rating_provisional": True, "rating_checked_at": "now",
        }]},
    ])
    monkeypatch.setattr(refresh, "request_json", lambda url, timeout: next(replies))
    assert refresh.refresh_ratings("https://example.test", "secret") == 1


def test_rating_refresh_rejects_stale_feed(monkeypatch):
    replies = iter([
        {"success": True, "errors": 0, "refreshed": 1, "ratings": [{
            "id": 7833, "rating": 8.6, "vote_count": 14, "provisional": True, "checked_at": "now",
        }]},
        {"success": True, "movies": [{"id": "7833", "imdb_rating": "10.0"}]},
    ])
    monkeypatch.setattr(refresh, "request_json", lambda url, timeout: next(replies))
    with pytest.raises(refresh.RefreshError, match="metadata"):
        refresh.refresh_ratings("https://example.test", "secret")


def test_only_one_daily_movie_database_schedule_remains():
    root = SCRIPT.parents[1]
    import yaml
    scheduled = []
    # kimi-fetch-movies.yml was deleted from main by #1673 (it had no scheduler
    # left); check whatever of the three still exists so the test does not turn
    # "the file was retired on purpose" into a FileNotFoundError.
    names = [n for n in ("fetch-movies-v3.yml", "fetch-movies.yml",
                         "kimi-fetch-movies.yml")
             if (root / ".github/workflows" / n).exists()]
    assert "fetch-movies-v3.yml" in names
    for name in names:
        document = yaml.safe_load((root / ".github/workflows" / name).read_text())
        triggers = document.get("on", document.get(True, {}))
        if triggers.get("schedule"):
            scheduled.append(name)
        text = (root / ".github/workflows" / name).read_text()
        assert "tools/run_movies_refresh.py" in text
        assert "deploy_movieshows" not in text
    assert scheduled == ["fetch-movies-v3.yml"]


# ---------------------------------------------------------------------------
# 5xx diagnosis (2026-12-01): six consecutive daily failures logged only
# "HTTP 500" because the response body was discarded, while the body itself
# named the cause: SQLSTATE[28000] [1045] Access denied for the movies DB user.
# ---------------------------------------------------------------------------

import io
import json
import urllib.error


def http_error(code, body):
    return urllib.error.HTTPError(
        "https://example.test/endpoint?key=super-secret-key",
        code, "Server Error", {},
        io.BytesIO(body.encode("utf-8")),
    )


def stub_urlopen(monkeypatch, *errors):
    """Raise the supplied errors in order, repeating the last one forever.

    A callable entry is invoked per call so each retry gets a fresh response body,
    which is what the real server does.
    """
    calls = []

    def urlopen(request, timeout=None):
        calls.append(request.full_url)
        index = min(len(calls), len(errors)) - 1
        error = errors[index]
        raise error() if callable(error) else error

    monkeypatch.setattr(refresh.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(refresh.time, "sleep", lambda seconds: None)
    return calls


def test_http_500_body_reaches_the_error_message(monkeypatch):
    body = json.dumps({
        "success": False,
        "error": "SQLSTATE[28000] [1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost' (using password: YES)",
    })
    stub_urlopen(monkeypatch, http_error(500, body))
    with pytest.raises(refresh.RefreshError) as caught:
        refresh.request_json("https://example.test/log/api_status.php?key=k", 5)
    message = str(caught.value)
    assert "HTTP 500" in message
    assert "[1045]" in message
    assert "Access denied" in message


def test_credential_failure_is_not_retried(monkeypatch):
    body = json.dumps({"success": False,
                       "error": "SQLSTATE[28000] [1045] Access denied for user 'x'@'localhost'"})
    calls = stub_urlopen(monkeypatch, http_error(500, body))
    with pytest.raises(refresh.RefreshError):
        refresh.request_json("https://example.test/a.php", 5)
    assert len(calls) == 1, "a credential failure cannot be fixed by retrying"


def test_generic_500_is_still_retried(monkeypatch):
    calls = stub_urlopen(monkeypatch, http_error(502, "<html>bad gateway</html>"))
    with pytest.raises(refresh.RefreshError):
        refresh.request_json("https://example.test/a.php", 5)
    assert len(calls) == refresh.SERVER_ERROR_ATTEMPTS


def test_transport_failure_is_retried_then_recovers(monkeypatch):
    """A transient socket error must not fail the whole refresh on attempt 1.

    2026-12-24: fetch-movies-v3 failed at 09:08Z with "connection failed or timed
    out on /MOVIESHOWS3/fetch_new_content.php" while the same endpoint answered 200
    in 0.2s minutes later, so the run was lost to one dropped connection. Only 5xx
    was retried before this; transport errors failed immediately.
    """
    replies = [TimeoutError("timed out"), {"success": True, "added": 5}]
    calls = []

    def urlopen(request, timeout=None):
        calls.append(request.full_url)
        reply = replies[min(len(calls), len(replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(json.dumps(reply).encode("utf-8"))

    monkeypatch.setattr(refresh.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(refresh.time, "sleep", lambda seconds: None)
    assert refresh.request_json("https://example.test/a.php", 5) == {"success": True, "added": 5}
    assert len(calls) == 2


def test_transport_failure_still_fails_after_all_attempts(monkeypatch):
    calls = stub_urlopen(monkeypatch, refresh.urllib.error.URLError("network unreachable"))
    with pytest.raises(refresh.RefreshError) as caught:
        refresh.request_json("https://example.test/a.php?key=secret", 5)
    assert len(calls) == refresh.SERVER_ERROR_ATTEMPTS
    assert "transport failure" in str(caught.value)
    assert "secret" not in str(caught.value)


def test_error_body_never_leaks_the_sync_key(monkeypatch):
    body = json.dumps({"success": False, "error": "fatal in key=super-secret-key handler"})
    stub_urlopen(monkeypatch, lambda: http_error(500, body))
    with pytest.raises(refresh.RefreshError) as caught:
        refresh.request_json("https://example.test/a.php?key=super-secret-key", 5)
    message = str(caught.value)
    assert "super-secret-key" not in message
    assert "key=[REDACTED]" in message


def test_unreadable_error_body_degrades_to_the_plain_code(monkeypatch):
    def urlopen(request, timeout=None):
        raise urllib.error.HTTPError("https://example.test/a.php", 503, "Unavailable", {}, None)

    monkeypatch.setattr(refresh.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(refresh.time, "sleep", lambda seconds: None)
    with pytest.raises(refresh.RefreshError) as caught:
        refresh.request_json("https://example.test/a.php", 5)
    assert str(caught.value).startswith("HTTP 503")


# ---------------------------------------------------------------------------
# Row-count oracle failures (2026-12-02): the deployed log/api_status.php drifts
# independently of the refresh API and, when stale, answers HTTP 500 with a raw
# MySQL [1045] for a credential the site no longer uses - while api/get-movies.php
# and api/test-db.php keep serving rows. The error has to keep the DB text (never
# hide it) and add the deploy-drift explanation so nobody rotates a good password.
# ---------------------------------------------------------------------------

LIVE_1045 = (
    '{"success":false,"error":"SQLSTATE[28000] [1045] Access denied for user '
    "'ejaguiar1_tvmoviestrailers'@'localhost' (using password: YES)\"}"
)


def test_stale_oracle_1045_names_deploy_drift_and_keeps_the_db_error(monkeypatch):
    def request(url, timeout):
        raise refresh.RefreshError(
            "HTTP 500 from /MOVIESHOWS3/log/api_status.php: " + LIVE_1045
        )

    monkeypatch.setattr(refresh, "request_json", request)
    with pytest.raises(refresh.RefreshError) as caught:
        refresh.refresh_host("https://example.test", "secret", "both", 3, "trending")
    message = str(caught.value)
    assert "[1045]" in message and "Access denied" in message, "the DB error must not be hidden"
    assert "row-count oracle ships in its own deploy step" in message
    assert "OPTIONS with 204" in message
    assert "fetch_new_content.php" not in message, "no TMDB work should start behind a dead oracle"


def test_oracle_without_a_credential_error_gets_no_drift_hint(monkeypatch):
    def request(url, timeout):
        raise refresh.RefreshError("HTTP 404 from /MOVIESHOWS3/log/api_status.php")

    monkeypatch.setattr(refresh, "request_json", request)
    with pytest.raises(refresh.RefreshError) as caught:
        refresh.refresh_host("https://example.test", "secret", "both", 3, "trending")
    assert refresh.ORACLE_DRIFT_HINT not in str(caught.value)


def test_success_false_response_quotes_the_site_error(monkeypatch):
    monkeypatch.setattr(refresh, "request_json", lambda url, timeout: {
        "success": False, "error": "DB connection failed",
    })
    with pytest.raises(refresh.RefreshError) as caught:
        refresh.refresh_host("https://example.test", "secret", "both", 3, "trending")
    message = str(caught.value)
    assert "Pre-refresh row-count oracle reported failure" in message
    assert "DB connection failed" in message