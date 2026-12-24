#!/usr/bin/env python3
"""Live cache-header guard: keep the 50webs cache split from silently regressing.

The 2026-12-24 50webs performance review graded findtorontoevents.ca F and
tdotevent.ca D for "images, CSS and JS are not cached" and supplied a
`mod_expires` block to paste into each vhost's `.htaccess`. The finding was
real: at 19:23:49Z on 2026-12-24 `/next/_next/static/chunks/cd9d6741b3ff3a25.css`
returned 200 text/css with no `Cache-Control` and no `Expires`. The block was
then applied over FTP by another agent that day (root `.htaccess` 2,866 ->
4,093 B on both vhosts) and the live values are now:

    *.css  *.js            Cache-Control: max-age=2592000 + Expires (+30d)
    *.woff2  *.png  *.svg  Cache-Control: max-age=31536000

with HTML and PHP carrying no `Cache-Control` at all -- `text/html` is
deliberately excluded from the block, because this site's HTML is replaced over
FTP on every deploy and a cached page would show a returning visitor a stale
build.

That emitter is the danger this guard covers. Neither root `.htaccess` is
tracked in git, and no workflow deploys it (`deploy-fte-index.yml` pushes
`next/.htaccess`, `audit-dashboard.yml` pushes `audit/.htaccess`,
`deploy-fc-api-hotfix.yml` pushes the `api/` ones, `ops-htaccess-audit.yml` is
read-only), so the live cache policy exists only as a 4 KB file on a shared
host, reachable only by FTP. Nothing in review can see it, nothing in git can
diff it, and any re-application of the same block by hand -- or a fresh upload
of the old 2,866 B file -- changes every visitor's bandwidth with no commit.

So the durable thing to add is not another emitter, it is the invariant:

  1. every static asset the report named still arrives with a >= 1 day
     `Cache-Control` (or an equivalent future `Expires`);
  2. exactly one `Cache-Control` header -- a duplicate is how "two emitters"
     shows up, and it is what a second pasting of the report's block causes;
  3. no HTML and no PHP endpoint gains a long-lived cache (the card's other
     acceptance criterion), while the three routes that deliberately set 300 s
     stay at or under 300 s.

An untracked config on shared hosting cannot be reviewed, so "it was right when
I looked in December" is not an invariant. This runs on a schedule and fails
when the property changes.

Fail-closed: any probe that cannot be measured (DNS, TLS, timeout, non-2xx on a
route that must exist) is a `could not check`, exit 2, never a silent pass.

Usage:
    python3 tools/live_cache_header_guard.py
    python3 tools/live_cache_header_guard.py --json reports/live_cache_header_guard.json
    python3 tools/live_cache_header_guard.py --base https://findtorontoevents.ca

Exit: 0 property holds, 1 findings, 2 could not evaluate.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_BASES = ("https://findtorontoevents.ca", "https://tdotevent.ca")

# (path, required content-type prefix, floor for max-age in seconds)
# These are the exact asset families the report named, at the URLs it cited as
# evidence. 1 day is the floor, not the expectation: the live values are 30 and
# 365 days, so the guard survives a 50webs policy change from 1 month to 1 week
# but not a change back to "no caching".
STATIC_PROBES: tuple[tuple[str, str, int], ...] = (
    ("/next/_next/static/chunks/cd9d6741b3ff3a25.css", "text/css", 86400),
    ("/next/_next/static/chunks/806bdb8e4a6a9b95.js", "javascript", 86400),
    ("/fc/assets/main-C7753Yxi.css", "text/css", 86400),
    ("/friendtracker/styles.css", "text/css", 86400),
    ("/fc/vite.svg", "image/svg+xml", 86400),
    ("/WINDOWSFIXER/miracle_boot_logo.png", "image/png", 86400),
    (
        "/MOVIESHOWS/_next/static/media/797e433ab948586e-s.p.29207c2f.woff2",
        "font/woff2",
        86400,
    ),
)

# Paths that must NOT be long-cached, with the longest max-age tolerated.
#
# 0 means "no cacheable lifetime at all": a page or feed may be served with
# `no-cache` or `max-age=0` (both parse as a 0 s lifetime) but must not be
# reusable, because the next deploy has to be visible immediately.
#
# DYNAMIC_CAP is only for routes whose freshness is a deliberate number set by
# PHP, not by server config: `/audit/` (committed `audit_dashboard/.htaccess`
# sets `public, must-revalidate, max-age=300`) and the two API endpoints that
# emit `public, max-age=300` from `header()`. Those are the intended values, so
# the guard allows them and flags anything longer.
DYNAMIC_CAP = 300
DYNAMIC_PROBES: tuple[tuple[str, int], ...] = (
    ("/", 0),
    ("/index.html", 0),
    ("/fc/", 0),
    ("/next/events.json", 0),
    ("/fc/api/db_test.php", 0),
    ("/fc/api/cineplex_showtimes.php", 0),
    ("/fc/api/creator_news_creators.php", 0),
    ("/fc/api/events_get_sources.php", DYNAMIC_CAP),
    ("/fc/api/crypto_picks_api.php", DYNAMIC_CAP),
    ("/audit/", DYNAMIC_CAP),
)

MAX_AGE_RE = re.compile(r"max-age\s*=\s*\"?(\d+)", re.IGNORECASE)


@dataclass
class Probe:
    url: str
    path: str
    kind: str            # "static" | "dynamic"
    status: int = 0
    content_type: str = ""
    cache_control: list[str] = field(default_factory=list)
    expires: list[str] = field(default_factory=list)
    error: str = ""
    require_content_type: str = ""
    min_max_age: int = 0
    cap: int = 0

    def report(self) -> dict:
        return {
            "url": self.url,
            "kind": self.kind,
            "status": self.status,
            "content_type": self.content_type,
            "cache_control": self.cache_control,
            "expires": self.expires,
            "error": self.error or None,
        }


def _max_age(values: Iterable[str]) -> int | None:
    """Largest max-age across the Cache-Control values, or None."""
    best: int | None = None
    for value in values:
        for match in MAX_AGE_RE.finditer(value):
            age = int(match.group(1))
            best = age if best is None else max(best, age)
    return best


def _expires_ahead(values: Iterable[str], now: datetime) -> int | None:
    """Seconds until the furthest future Expires, or None if absent/unparsable."""
    best: int | None = None
    for value in values:
        try:
            when = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            continue
        if when is None:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        seconds = int((when - now).total_seconds())
        best = seconds if best is None else max(best, seconds)
    return best


def evaluate(probe: Probe, now: datetime) -> list[str]:
    """Findings for one probe. Empty list = the invariant holds for it."""
    if probe.error:
        # Caller turns this into exit 2; reported here so a single code path
        # decides what a broken probe looks like.
        return [f"{probe.url}: unmeasurable ({probe.error})"]

    findings: list[str] = []

    if len(probe.cache_control) > 1:
        findings.append(
            f"{probe.url}: {len(probe.cache_control)} Cache-Control headers "
            f"{probe.cache_control} (two emitters -- e.g. mod_expires plus Header set)"
        )

    age = _max_age(probe.cache_control)
    expires_in = _expires_ahead(probe.expires, now)
    # A cacheable lifetime is whatever the response actually grants: mod_expires
    # emits both a max-age and a matching Expires, mod_headers emits max-age
    # alone, and a hand-written `Expires` emits neither max-age. Take the larger
    # so any of those three shapes is judged on its real lifetime.
    lifetime = max(
        [v for v in (age, expires_in) if v is not None], default=None
    )

    if probe.kind == "static":
        if probe.require_content_type and probe.require_content_type not in probe.content_type:
            findings.append(
                f"{probe.url}: content-type {probe.content_type!r} does not look like "
                f"{probe.require_content_type!r} (asset moved or shadowed)"
            )
        if lifetime is None:
            findings.append(
                f"{probe.url}: no Cache-Control and no Expires -- every visit re-downloads it"
            )
        elif lifetime < probe.min_max_age:
            findings.append(
                f"{probe.url}: lifetime {lifetime}s is under the {probe.min_max_age}s floor "
                f"(Cache-Control={probe.cache_control} Expires={probe.expires})"
            )
    elif lifetime is not None and lifetime > probe.cap:
        if probe.cap == 0:
            findings.append(
                f"{probe.url}: must not be cacheable, but grants {lifetime}s "
                f"(Cache-Control={probe.cache_control} Expires={probe.expires})"
            )
        else:
            findings.append(
                f"{probe.url}: cached for {lifetime}s, cap is {probe.cap}s "
                f"(Cache-Control={probe.cache_control} Expires={probe.expires})"
            )

    return findings


def check_probe(probe: Probe) -> Probe:
    """Normalise an unexpected HTTP status into `probe.error`.

    Findings are not recorded here: `evaluate` owns the judgement, this only
    decides which responses were not measurable at all.
    """
    if probe.error:
        return probe
    if probe.kind == "dynamic" and probe.path == "/":
        # The apex legitimately 301s to index.html; any 2xx/3xx is measurable.
        if not (200 <= probe.status < 400):
            probe.error = f"HTTP {probe.status}"
    elif probe.status != 200:
        probe.error = f"HTTP {probe.status}"
    return probe


def build_probes(bases: Iterable[str]) -> list[Probe]:
    probes: list[Probe] = []
    for base in bases:
        base = base.rstrip("/")
        for path, ctype, floor in STATIC_PROBES:
            probes.append(
                Probe(
                    url=base + path,
                    path=path,
                    kind="static",
                    require_content_type=ctype,
                    min_max_age=floor,
                )
            )
        for path, cap in DYNAMIC_PROBES:
            probes.append(
                Probe(url=base + path, path=path, kind="dynamic", cap=cap)
            )
    return probes


def fetch_probe(probe: Probe, timeout: float = 20.0) -> Probe:
    """GET the URL and record its headers. Body is never read (bandwidth).

    GET rather than HEAD on purpose: measured 2026-12-24, `curl -sI -o /dev/null
    -D -` intermittently returned a HEAD reply with no Cache-Control while every
    GET had it, so a HEAD-only guard reports a phantom outage.
    """
    request = Request(probe.url, method="GET", headers={"User-Agent": "cache-header-guard/1"})
    try:
        with urlopen(request, timeout=timeout) as response:
            probe.status = response.status
            probe.content_type = response.headers.get("Content-Type", "") or ""
            probe.cache_control = list(response.headers.get_all("Cache-Control") or [])
            probe.expires = list(response.headers.get_all("Expires") or [])
            # Do not read the body: headers are the whole measurement.
    except HTTPError as exc:
        # An error response still has headers; record it, let check_probe judge.
        probe.status = exc.code
        probe.content_type = exc.headers.get("Content-Type", "") or "" if exc.headers else ""
        probe.cache_control = list(exc.headers.get_all("Cache-Control") or []) if exc.headers else []
        probe.expires = list(exc.headers.get_all("Expires") or []) if exc.headers else []
    except (URLError, OSError, ValueError) as exc:
        probe.error = f"{type(exc).__name__}: {exc}"
    return probe


def run(
    bases: Iterable[str] = DEFAULT_BASES,
    fetch: Callable[[Probe], Probe] = fetch_probe,
    now: datetime | None = None,
) -> tuple[int, dict]:
    """Probe every URL, return (exit_code, report)."""
    now = now or datetime.now(timezone.utc)
    probes = build_probes(bases)
    findings: list[str] = []
    unmeasurable: list[str] = []

    for probe in probes:
        fetched = check_probe(fetch(probe))
        if fetched.error:
            unmeasurable.append(f"{fetched.url}: {fetched.error}")
            continue
        findings.extend(evaluate(fetched, now))

    report = {
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "bases": list(bases),
        "probes": [p.report() for p in probes],
        "findings": findings,
        "unmeasurable": unmeasurable,
        "static_probe_count": sum(1 for p in probes if p.kind == "static"),
        "dynamic_probe_count": sum(1 for p in probes if p.kind == "dynamic"),
    }

    if unmeasurable:
        report["verdict"] = "could-not-evaluate"
        return 2, report
    if findings:
        report["verdict"] = "property-violated"
        return 1, report
    report["verdict"] = "property-holds"
    return 0, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--base",
        action="append",
        default=None,
        help=f"vhost to probe, repeatable (default: {' '.join(DEFAULT_BASES)})",
    )
    parser.add_argument("--json", default="", help="write the full report here")
    args = parser.parse_args(argv)

    code, report = run(args.base or DEFAULT_BASES)

    for probe in report["probes"]:
        age = _max_age(probe["cache_control"])
        shown = "none" if age is None else f"{age}s"
        print(f"{probe['status']:>3} {shown:>9}  {probe['url']}")
    for line in report["findings"]:
        print(f"FINDING: {line}")
    for line in report["unmeasurable"]:
        print(f"UNMEASURABLE: {line}")
    print(f"verdict: {report['verdict']} "
          f"({report['static_probe_count']} static, {report['dynamic_probe_count']} dynamic)")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")

    return code


if __name__ == "__main__":
    sys.exit(main())
