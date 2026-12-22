"""Tests for the 429 retry in BaseScraper.fetch_page."""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "scrapers"))

import base_scraper  # noqa: E402


class _Response:
    def __init__(self, status):
        self.status_code = status
        self.text = "<html><body>page</body></html>"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"{self.status_code} Client Error")


def _fetch(statuses, monkeypatch, error=None):
    """Call fetch_page with the network replaced. Returns (result, requests made, seconds slept)."""
    requests_made, slept = [], []

    def get(url, timeout):
        requests_made.append(url)
        if error is not None:
            raise error
        return _Response(statuses[min(len(requests_made) - 1, len(statuses) - 1)])

    monkeypatch.setattr(base_scraper.time, "sleep", lambda seconds: slept.append(seconds))
    scraper = base_scraper.BaseScraper()
    scraper.SOURCE_NAME = "test"
    scraper.session = types.SimpleNamespace(get=get)
    return scraper.fetch_page("https://example.invalid/a"), requests_made, slept


def test_a_page_is_returned_on_the_first_try(monkeypatch):
    page, made, slept = _fetch([200], monkeypatch)
    assert page is not None and page.body.text == "page"
    assert len(made) == 1
    assert slept == []


def test_a_429_is_retried_until_the_page_arrives(monkeypatch):
    page, made, slept = _fetch([429, 429, 200], monkeypatch)
    assert page is not None
    assert len(made) == 3
    assert slept == [5, 15]


def test_a_429_on_every_try_makes_four_requests_then_gives_up(monkeypatch):
    page, made, slept = _fetch([429, 429, 429, 429], monkeypatch)
    assert page is None
    assert len(made) == 4
    assert slept == [5, 15, 30]


def test_the_log_says_when_every_attempt_was_refused(monkeypatch, capsys):
    _fetch([429, 429, 429, 429], monkeypatch)
    lines = capsys.readouterr().out.splitlines()
    assert "all 4 attempts" in lines[-1]
    assert not any("retry" in line for line in lines[-1:])


def test_an_ordinary_error_prints_the_ordinary_message_once(monkeypatch, capsys):
    _fetch([500], monkeypatch)
    lines = capsys.readouterr().out.splitlines()
    assert lines == ["[test] Error fetching https://example.invalid/a: 500 Client Error"]


@pytest.mark.parametrize("status", [500, 403, 404])
def test_any_other_error_is_not_retried(monkeypatch, status):
    page, made, slept = _fetch([status], monkeypatch)
    assert page is None
    assert len(made) == 1
    assert slept == []


def test_a_network_error_is_not_retried(monkeypatch):
    page, made, slept = _fetch([200], monkeypatch, error=OSError("connection reset"))
    assert page is None
    assert len(made) == 1
    assert slept == []


def test_an_error_after_a_429_stops_the_retries(monkeypatch):
    page, made, slept = _fetch([429, 500], monkeypatch)
    assert page is None
    assert len(made) == 2
    assert slept == [5]
