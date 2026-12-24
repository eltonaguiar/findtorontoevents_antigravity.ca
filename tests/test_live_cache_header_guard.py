"""Tests for tools/live_cache_header_guard.py.

The guard exists because the live Cache-Control on findtorontoevents.ca and
tdotevent.ca comes from 50webs' server config, not from anything in this repo,
so nothing in CI could notice it disappearing. These tests pin the three
decisions the guard makes, offline:

  1. which response shapes count as "cached" (max-age, Expires-only, or both);
  2. that two Cache-Control headers is a failure (the regression that pasting
     the 50webs report's mod_expires block would cause);
  3. that HTML / JSON / PHP routes must not be long-cached, and that a probe
     which cannot be measured yields "could not evaluate", never a pass.
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.live_cache_header_guard import (  # noqa: E402
    DYNAMIC_CAP,
    DYNAMIC_PROBES,
    STATIC_PROBES,
    Probe,
    build_probes,
    evaluate,
    run,
)

NOW = datetime(2026, 12, 24, 19, 40, tzinfo=timezone.utc)


def http_date(seconds_ahead: int) -> str:
    when = NOW + timedelta(seconds=seconds_ahead)
    return when.strftime("%a, %d %b %Y %H:%M:%S GMT")


def static_probe(**kwargs) -> Probe:
    base = dict(
        url="https://example.test/app.css",
        path="/app.css",
        kind="static",
        status=200,
        content_type="text/css",
        require_content_type="text/css",
        min_max_age=86400,
    )
    base.update(kwargs)
    return Probe(**base)


def dynamic_probe(**kwargs) -> Probe:
    """An HTML page by default: cap 0, i.e. no cacheable lifetime at all."""
    base = dict(
        url="https://example.test/index.html",
        path="/index.html",
        kind="dynamic",
        status=200,
        content_type="text/html",
        cap=0,
    )
    base.update(kwargs)
    return Probe(**base)


# --------------------------------------------------------------------------
# static assets: the report's own asset families
# --------------------------------------------------------------------------


def test_mod_expires_shape_holds():
    """The live shape: bare max-age plus a matching Expires. No finding."""
    probe = static_probe(
        cache_control=["max-age=2592000"], expires=[http_date(2592000)]
    )
    assert evaluate(probe, NOW) == []


def test_missing_both_headers_is_a_finding():
    findings = evaluate(static_probe(), NOW)
    assert len(findings) == 1
    assert "no Cache-Control and no Expires" in findings[0]


def test_expires_only_is_enough():
    """mod_headers with `Expires` but no max-age still caches for a year."""
    probe = static_probe(content_type="image/png", require_content_type="image/png",
                         expires=[http_date(365 * 86400)])
    assert evaluate(probe, NOW) == []


def test_stale_expires_in_the_past_is_a_finding():
    """A past Expires with no max-age grants nothing; must not read as cached."""
    probe = static_probe(expires=[http_date(-86400)])
    findings = evaluate(probe, NOW)
    assert len(findings) == 1
    assert "under the 86400s floor" in findings[0]


def test_lifetime_below_the_floor_is_a_finding():
    probe = static_probe(cache_control=["max-age=600"], expires=[http_date(600)])
    findings = evaluate(probe, NOW)
    assert len(findings) == 1
    assert "600s is under the 86400s floor" in findings[0]


def test_duplicate_cache_control_is_a_finding_even_when_long():
    """Two emitters. Even with a healthy lifetime, the pair is the bug."""
    probe = static_probe(
        cache_control=["max-age=31536000", "max-age=31536000"],
        expires=[http_date(31536000)],
    )
    findings = evaluate(probe, NOW)
    assert len(findings) == 1
    assert "2 Cache-Control headers" in findings[0]
    assert "two emitters" in findings[0]


def test_wrong_content_type_is_a_finding():
    """A 404 page or SPA shell served at an asset URL can carry the asset's
    caching headers and still be wrong; content-type catches the swap."""
    probe = static_probe(
        content_type="text/html",
        cache_control=["max-age=2592000"],
        expires=[http_date(2592000)],
    )
    findings = evaluate(probe, NOW)
    assert len(findings) == 1
    assert "does not look like 'text/css'" in findings[0]


# --------------------------------------------------------------------------
# dynamic routes: HTML, JSON, PHP
# --------------------------------------------------------------------------


def test_html_with_no_cache_headers_is_clean():
    assert evaluate(dynamic_probe(), NOW) == []


def test_html_with_no_cache_directive_is_clean():
    """`Cache-Control: no-cache` parses as no max-age, i.e. lifetime 0."""
    assert evaluate(dynamic_probe(cache_control=["no-cache"]), NOW) == []


def test_html_max_age_zero_is_clean():
    probe = dynamic_probe(cache_control=["public, must-revalidate, max-age=0"],
                          expires=[http_date(0)])
    assert evaluate(probe, NOW) == []


def test_html_cached_for_a_day_is_a_finding():
    probe = dynamic_probe(cache_control=["max-age=86400"], expires=[http_date(86400)])
    findings = evaluate(probe, NOW)
    assert len(findings) == 1
    assert "must not be cacheable, but grants 86400s" in findings[0]


def test_php_endpoint_with_app_max_age_300_is_within_cap():
    """events_get_sources.php and crypto_picks_api.php set 300 s from PHP."""
    probe = dynamic_probe(
        url="https://example.test/fc/api/events_get_sources.php",
        path="/fc/api/events_get_sources.php",
        content_type="application/json",
        cache_control=["public, max-age=300"],
        cap=DYNAMIC_CAP,
    )
    assert evaluate(probe, NOW) == []


def test_php_endpoint_cached_longer_than_the_cap_is_a_finding():
    probe = dynamic_probe(
        url="https://example.test/fc/api/events_get_sources.php",
        path="/fc/api/events_get_sources.php",
        content_type="application/json",
        cache_control=["public, max-age=86400"],
        expires=[http_date(86400)],
        cap=DYNAMIC_CAP,
    )
    findings = evaluate(probe, NOW)
    assert len(findings) == 1
    assert f"cap is {DYNAMIC_CAP}s" in findings[0]


def test_debug_php_endpoint_must_not_be_cacheable_at_all():
    probe = dynamic_probe(
        url="https://example.test/fc/api/db_test.php",
        path="/fc/api/db_test.php",
        content_type="application/json",
        cache_control=["max-age=60"],
        cap=0,
    )
    findings = evaluate(probe, NOW)
    assert len(findings) == 1
    assert "must not be cacheable" in findings[0]


# --------------------------------------------------------------------------
# run(): exit codes and fail-closed behaviour
# --------------------------------------------------------------------------


def test_build_probes_covers_every_report_url_on_every_base():
    probes = build_probes(["https://a.test", "https://b.test"])
    assert len(probes) == 2 * (len(STATIC_PROBES) + len(DYNAMIC_PROBES))
    urls = {p.url for p in probes}
    assert "https://a.test/next/_next/static/chunks/cd9d6741b3ff3a25.css" in urls
    assert "https://b.test/WINDOWSFIXER/miracle_boot_logo.png" in urls
    # Trailing slash on a base must not produce a double slash.
    stripped = build_probes(["https://a.test/"])
    assert stripped[0].url == "https://a.test/next/_next/static/chunks/cd9d6741b3ff3a25.css"
    assert all("//" not in p.url.split("://", 1)[1] for p in stripped)


def healthy_fetch(probe: Probe) -> Probe:
    if probe.kind == "static":
        probe.status = 200
        probe.content_type = probe.require_content_type
        probe.cache_control = ["max-age=31536000"]
        probe.expires = [http_date(31536000)]
    else:
        probe.status = 200
        probe.content_type = "text/html"
    return probe


def test_run_is_green_when_every_probe_is_healthy():
    code, report = run(bases=["https://a.test"], fetch=healthy_fetch, now=NOW)
    assert code == 0
    assert report["verdict"] == "property-holds"
    assert report["findings"] == []
    assert report["unmeasurable"] == []


def test_run_fails_when_one_static_probe_loses_its_header():
    def fetch(probe: Probe) -> Probe:
        healthy_fetch(probe)
        if probe.path.endswith(".css"):
            probe.cache_control = []
            probe.expires = []
        return probe

    code, report = run(bases=["https://a.test"], fetch=fetch, now=NOW)
    assert code == 1
    assert report["verdict"] == "property-violated"
    # Every .css probe on this base, not one arbitrary one.
    css_probes = [p for p in report["probes"] if p["url"].endswith(".css")]
    assert len(report["findings"]) == len(css_probes) == 3
    assert all(line.endswith("every visit re-downloads it") for line in report["findings"])


def test_run_could_not_evaluate_when_a_probe_errors():
    """A DNS/TLS/timeout failure must never read as 'property holds'."""
    def fetch(probe: Probe) -> Probe:
        healthy_fetch(probe)
        if ".woff2" in probe.path:
            probe.error = "URLError: [Errno 11001] getaddrinfo failed"
        return probe

    code, report = run(bases=["https://a.test"], fetch=fetch, now=NOW)
    assert code == 2
    assert report["verdict"] == "could-not-evaluate"
    assert len(report["unmeasurable"]) == 1


def test_run_treats_a_non_200_asset_as_unmeasurable():
    def fetch(probe: Probe) -> Probe:
        healthy_fetch(probe)
        probe.status = 404
        return probe

    code, report = run(bases=["https://a.test"], fetch=fetch, now=NOW)
    assert code == 2
    assert all("HTTP 404" in line for line in report["unmeasurable"])


def test_apex_redirect_is_measurable():
    """https://site/ 301s to index.html; a 301 is not a probe failure."""
    def fetch(probe: Probe) -> Probe:
        healthy_fetch(probe)
        if probe.path == "/":
            probe.status = 301
        return probe

    code, _ = run(bases=["https://a.test"], fetch=fetch, now=NOW)
    assert code == 0


def test_report_is_json_serialisable_with_every_probe():
    code, report = run(bases=["https://a.test"], fetch=healthy_fetch, now=NOW)
    import json

    dumped = json.dumps(report)
    assert "probes" in json.loads(dumped)
    assert len(report["probes"]) == len(STATIC_PROBES) + len(DYNAMIC_PROBES)
    assert report["probes"][0]["cache_control"] == ["max-age=31536000"]
