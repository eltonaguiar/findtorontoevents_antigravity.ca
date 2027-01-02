#!/usr/bin/env python3
"""Prove the published /audit payload is fresh by reading the payload itself.

Why this exists
---------------
The "Verify URLs" step of `audit-dashboard.yml` decided whether the FTP deploy
had reached the public site by grepping the *rendered* page for the phrase

    Static data updated <date>

That phrase does not exist anywhere in the live HTML: 0 occurrences, any case,
with or without a date, while the current date appears 2,578 times in the same
document. `banner` was therefore always `no-banner`, the check always took the
`else` branch, and every otherwise-green run carried

    ::warning title=audit-deploy-stale::... FTP deploy likely partial or failed

An alarm that fires unconditionally is worse than no alarm. It was the loudest
line in a run that also carried six genuine findings (Polymarket / Kalshi /
PM-consensus fetches failing, an empty forward board, a failed promotion gate)
and it taught every reader to ignore yellow.

What it does now
----------------
One ranged HTTP request for the head of the published payload, read
`generated_at` (first key of the document, written by
`audit_trail.dashboard_generator`), compare its age with a stated threshold.
Rendered prose changes with any copy edit; the generator's own timestamp does
not, and it is the thing the freshness claim is actually about.

    fresh    age <= max_age             exit 0, no annotation
    stale    age >  max_age             exit 1, ::error title=audit-deploy-stale::
    unknown  unreadable / no timestamp  exit 2, ::error title=audit-deploy-unverifiable::

An age threshold alone cannot see a *single* failed deploy on a 3-hourly
workflow: for the first ~3h after any good run, the payload left behind by the
previous run is still "fresh". `--expect-newer-than <local payload>` closes that
gap — pass the payload this run just generated and the live copy must carry a
`generated_at` at least as new (300s tolerance for clock skew between the
generator and the runner). A missing local file is a notice, never a second
failure: the step that builds it has already failed in that case.

`--warn-only` downgrades both failures to `::warning::` and exits 0. It exists
as an escape hatch; the point of this rewrite is that the check must be able to
fail (see the six real findings it used to drown out).

A future timestamp beyond `FUTURE_TOLERANCE_HOURS` is reported as `unknown`
rather than "very fresh": that is clock skew between the generator host and the
runner, and it cannot be judged as healthy.

Usage
-----
    python tools/verify_audit_deploy_freshness.py
    python tools/verify_audit_deploy_freshness.py --max-age-hours 4
    python tools/verify_audit_deploy_freshness.py --url ./fixture.json
    python tools/verify_audit_deploy_freshness.py --now 2026-12-08T12:00:00Z  # test/demo only

    # what the workflow runs: the live payload must be fresh AND must be the one
    # this run built, not the previous run's copy
    python tools/verify_audit_deploy_freshness.py \
        --max-age-hours 3 \
        --expect-newer-than audit_dashboard/data/dashboard_data.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import time
import urllib.error
import urllib.request
from typing import Optional, Tuple

DEFAULT_URL = "https://findtorontoevents.ca/audit/data/dashboard_data.json"
# The /audit payload is published to TWO surfaces. Checking only the first meant a stale
# torontoevent.net copy returned 200 and passed: both serve the same document path, so an
# HTTP 200 says nothing about freshness.
#
# A third URL - eltonaguiar.github.io/findtorontoevents_antigravity.ca/audit/data/... -
# was listed here until 2026-12-09 and returns HTTP 404 on every request: that Pages site
# serves an unrelated app and publishes no /audit payload at any path (verified against
# /audit/, /audit/index.html, /data/, /dashboard_data.json and /audit_data/). Because a 404
# is a hard failure, audit-dashboard's freshness gate could never pass - run 48220442829
# ended on "could not read the payload: HTTP 404 ..." while both real surfaces were fresh.
# If GitHub Pages is ever meant to mirror /audit, that is a missing deploy to fix, not a
# freshness assertion to keep.
DEFAULT_URLS = (
    DEFAULT_URL,
    "https://torontoevent.net/audit/data/dashboard_data.json",
)
DEFAULT_MAX_AGE_HOURS = 3.0
ENV_MAX_AGE = "DEPLOY_FRESHNESS_MAX_AGE_HOURS"

# The top-level `generated_at` is the document's first key (verified against the
# live 28 MB payload: match at byte 2), so one 256 KB ranged read is enough.
# This is a fallback for payloads that grow a large preamble, not a full read.
HEAD_BYTES = 256 * 1024
FETCH_ATTEMPTS = 3
RETRY_SLEEPS = (10, 30)
# Shorter backoff for the stamp retry: a truncated head usually heals on the
# next request, and an honestly stamp-less payload would otherwise cost a full
# 40s of sleeps per surface (the CLI tests noticed first: two of them hit the
# 30s pytest timeout).
STAMP_RETRY_SLEEPS = (3, 7)
FUTURE_TOLERANCE_HOURS = 0.25
TIMEOUT_SECONDS = 60
# A deploy updates the surfaces one at a time, so brief disagreement is normal.
# Past this skew they are serving different documents - the split-brain case a
# freshness check on one host cannot see.
SURFACE_SKEW_TOLERANCE_MINUTES = 15.0

GEN_RE = re.compile(r'"generated_at"\s*:\s*"([^"]+)"')

EXIT_FRESH = 0
EXIT_STALE = 1
EXIT_UNVERIFIABLE = 2


def parse_iso(ts: str) -> dt.datetime:
    """Parse the payload timestamp into an aware UTC datetime.

    Accepts `Z`, explicit offsets and naive timestamps (treated as UTC, which is
    what the generator writes). Raises ValueError when unparseable.
    """
    text = (ts or "").strip()
    if not text:
        raise ValueError("empty timestamp")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def extract_generated_at(document_head: str) -> Optional[str]:
    """Return the first `"generated_at": "<iso>"` value in the document text."""
    if not document_head:
        return None
    match = GEN_RE.search(document_head)
    return match.group(1) if match else None


def evaluate(generated_at: str, now: dt.datetime, max_age_hours: float) -> dict:
    """Pure verdict for a timestamp. No I/O, so it is unit-testable.

    Returns {"status": "fresh"|"stale"|"unknown", "age_hours": float|None,
             "detail": str}.
    """
    try:
        parsed = parse_iso(generated_at)
    except Exception as exc:  # noqa: BLE001 - any parse problem is "cannot judge"
        return {"status": "unknown", "age_hours": None,
                "detail": f"generated_at {generated_at!r} is not ISO-8601: {exc}"}

    age_hours = (now - parsed).total_seconds() / 3600.0
    if age_hours < -FUTURE_TOLERANCE_HOURS:
        return {"status": "unknown", "age_hours": age_hours,
                "detail": (f"generated_at {parsed.isoformat()} is "
                           f"{-age_hours:.1f}h in the future — clock skew between "
                           "generator host and runner; freshness cannot be judged")}
    if age_hours > max_age_hours:
        return {"status": "stale", "age_hours": age_hours,
                "detail": (f"published payload generated_at {parsed.isoformat()} is "
                           f"{age_hours:.1f}h old > {max_age_hours:.1f}h threshold")}
    return {"status": "fresh", "age_hours": age_hours,
            "detail": (f"published payload generated_at {parsed.isoformat()} is "
                       f"{age_hours:.1f}h old <= {max_age_hours:.1f}h threshold")}


def compare_payload_stamps(live_stamp: str, local_stamp: str,
                           tolerance_seconds: float = 300.0) -> dict:
    """Is the published payload at least as new as the one this run built?

    Pure function. Returns {"ok": bool, "detail": str}. A live payload strictly
    older than the local one means the FTP step did not publish this run's
    payload (partial upload, wrong path, skipped step) even though whatever is
    live may still be inside the age threshold.
    """
    try:
        live = parse_iso(live_stamp)
        local = parse_iso(local_stamp)
    except Exception as exc:  # noqa: BLE001
        return {"ok": True, "detail": f"cannot compare payload timestamps ({exc}) — age check only"}
    lag_seconds = (live - local).total_seconds()
    if lag_seconds < -tolerance_seconds:
        return {"ok": False,
                "detail": (f"live payload is {-lag_seconds / 60:.0f} min OLDER than the "
                           f"payload this run generated ({live.isoformat()} < "
                           f"{local.isoformat()}) — the FTP deploy did not publish "
                           "this run's payload")}
    return {"ok": True,
            "detail": (f"live payload is not behind this run's build "
                       f"({lag_seconds / 60:+.0f} min vs local)")}


def read_head(url: str, head_bytes: int = HEAD_BYTES,
              timeout: int = TIMEOUT_SECONDS, attempts: int = FETCH_ATTEMPTS
              ) -> Tuple[Optional[str], Optional[str]]:
    """Read the first `head_bytes` of `url`.

    Returns (text, error). A local path (no scheme) is read from disk. Only
    transport failures are retried — a 404 is a real answer, not a flake.
    """
    if "://" not in url:
        try:
            with open(url, "rb") as handle:
                return handle.read(head_bytes).decode("utf-8", "replace"), None
        except OSError as exc:
            return None, f"cannot read {url}: {exc}"

    last_error = "unknown transport error"
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(
            url, headers={"Range": f"bytes=0-{head_bytes - 1}",
                          "User-Agent": "hermes-audit-deploy-freshness/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                # 206 = the range was honoured. 200 = the server ignored Range,
                # so read only the head of the stream and hang up; the payload
                # is ~28 MB and we only need its first key.
                payload = response.read(head_bytes)
                return payload.decode("utf-8", "replace"), None
        except urllib.error.HTTPError as exc:
            # The server answered: not retryable, and not a freshness fact of
            # its own — report it as unverifiable.
            return None, f"HTTP {exc.code} from {url}"
        except Exception as exc:  # noqa: BLE001 - URLError, timeout, reset, ...
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < attempts:
                time.sleep(RETRY_SLEEPS[min(attempt - 1, len(RETRY_SLEEPS) - 1)])
    return None, f"{attempts} attempts failed for {url} — last: {last_error}"


def read_head_with_stamp(url: str, head_bytes: int = HEAD_BYTES,
                         timeout: int = TIMEOUT_SECONDS,
                         attempts: int = FETCH_ATTEMPTS,
                         sleeps=STAMP_RETRY_SLEEPS) -> Tuple[Optional[str], Optional[str], int]:
    """Read a payload head, retrying while it carries no `generated_at`.

    `read_head` retries transport *exceptions* only, but a front proxy can
    answer 200 with a truncated body: the request succeeds, a few KB arrive and
    `generated_at` - the document's first key - is simply not there. Run
    52334835515 (2026-12-28) failed exactly that way: the torontoevent.net
    surface served a head without the stamp (7200 bytes, twice), the gate
    reported it unverifiable, and the very next attempt published and verified
    fine. A head without the stamp is not an answer about freshness, so it gets
    the same bounded retry as a dropped connection - while a real answer (404)
    is still not retried.

    Returns (head, error, attempts_used). `error` is None whenever the last
    attempt produced a readable head, stamp or not: the caller's
    "missing generated_at" message is more precise than a transport error.
    """
    used = 0
    head, error = None, None
    while used < attempts:
        used += 1
        head, error = read_head(url, head_bytes=head_bytes, timeout=timeout,
                                attempts=1)
        if error is not None:
            return head, error, used
        if extract_generated_at(head or "") is not None:
            return head, None, used
        if used < attempts:
            time.sleep(sleeps[min(used - 1, len(sleeps) - 1)])
    return head, None, used


def _emit(level: str, title: str, message: str) -> None:
    """Emit a GitHub Actions annotation, or plain text when run locally."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}")
    else:
        print(f"[{level}] {title}: {message}")


def check_url(url: str, now: dt.datetime, max_age: float, timeout: int) -> dict:
    """Freshness verdict for one published payload URL.

    Returns the same dict shape as ``evaluate`` plus ``url`` and the parsed
    ``generated_at`` (None when unreadable), so the caller can compare surfaces.
    """
    head, error, _attempts = read_head_with_stamp(url, timeout=timeout)
    if error is not None:
        return {"url": url, "status": "unknown", "age_hours": None,
                "generated_at": None,
                "detail": f"could not read the payload: {error}"}
    stamp = extract_generated_at(head)
    if stamp is None:
        return {"url": url, "status": "unknown", "age_hours": None,
                "generated_at": None,
                "detail": (f"no top-level \"generated_at\" in the first {len(head)} "
                           f"bytes of {url} - the payload is missing, truncated or "
                           "not the dashboard document")}
    result = evaluate(stamp, now, max_age)
    result["url"] = url
    result["generated_at"] = stamp
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail when the published /audit payload's generated_at is "
                    "older than the threshold.")
    parser.add_argument("--url", action="append", default=None, metavar="URL",
                        help="payload URL or local path; repeatable "
                             "(default: every published surface)")
    parser.add_argument("--max-age-hours", type=float, default=None,
                        help="freshness threshold in hours "
                             f"(default: ${ENV_MAX_AGE} or {DEFAULT_MAX_AGE_HOURS})")
    parser.add_argument("--now", default=None,
                        help="override 'now' (ISO-8601); test/demo only")
    parser.add_argument("--warn-only", action="store_true",
                        help="annotate as ::warning:: and exit 0 instead of failing")
    parser.add_argument("--expect-newer-than", default=None, metavar="PATH",
                        help="local payload this run generated; the live copy must "
                             "not be older than it (catches a single failed deploy)")
    parser.add_argument("--timeout", type=int, default=TIMEOUT_SECONDS)
    args = parser.parse_args(argv)

    max_age = args.max_age_hours
    if max_age is None:
        raw = os.environ.get(ENV_MAX_AGE, "").strip()
        try:
            max_age = float(raw) if raw else DEFAULT_MAX_AGE_HOURS
        except ValueError:
            print(f"[warn] {ENV_MAX_AGE}={raw!r} is not a number — "
                  f"using {DEFAULT_MAX_AGE_HOURS}h")
            max_age = DEFAULT_MAX_AGE_HOURS

    now = parse_iso(args.now) if args.now else dt.datetime.now(dt.timezone.utc)

    urls = args.url if args.url else list(DEFAULT_URLS)
    results = [check_url(url, now, max_age, args.timeout) for url in urls]

    # Every surface must serve the SAME document. A 200 from a stale host is the
    # failure this tool exists to catch, and three surfaces disagreeing is that
    # failure already present.
    stamps = {r["url"]: r["generated_at"] for r in results if r.get("generated_at")}
    if len(set(stamps.values())) > 1:
        parsed = [parse_iso(s) for s in set(stamps.values())]
        skew_min = (max(parsed) - min(parsed)).total_seconds() / 60.0
        detail = ("published surfaces disagree on generated_at by %.1f min: " % skew_min
                  + "; ".join(f"{u} -> {s}" for u, s in stamps.items()))
        if skew_min > SURFACE_SKEW_TOLERANCE_MINUTES:
            results.append({"url": "<cross-surface>", "status": "stale",
                            "age_hours": None, "generated_at": None,
                            "detail": detail + " - past the %.0f min deploy tolerance"
                              % SURFACE_SKEW_TOLERANCE_MINUTES})
        else:
            print(f"[notice] surfaces differ by {skew_min:.1f} min "
                  f"(within the {SURFACE_SKEW_TOLERANCE_MINUTES:.0f} min deploy tolerance)")

    if args.expect_newer_than:
        local_head, local_error = read_head(args.expect_newer_than)
        local_stamp = extract_generated_at(local_head or "")
        if local_error or not local_stamp:
            print(f"[notice] {args.expect_newer_than}: "
                  f"{local_error or 'no generated_at'} - deploy-identity check "
                  "skipped (age check only)")
        else:
            for r in results:
                if r["status"] != "fresh" or not r.get("generated_at"):
                    continue
                identity = compare_payload_stamps(r["generated_at"], local_stamp)
                if not identity["ok"]:
                    r["status"] = "stale"
                    r["detail"] = identity["detail"]
                else:
                    print(f"audit-deploy-freshness: deploy identity ok for "
                          f"{r['url']} - {identity['detail']}")

    for r in results:
        if r["status"] == "fresh":
            print(f"audit-deploy-freshness: PASS - {r['url']}: {r['detail']}")
        else:
            title = ("audit-deploy-stale" if r["status"] == "stale"
                     else "audit-deploy-unverifiable")
            _emit("warning" if args.warn_only else "error", title, r["detail"])
            print(f"audit-deploy-freshness: "
                  f"{'WARN' if args.warn_only else 'FAIL'} - {r['url']}: {r['detail']}")

    bad = [r for r in results if r["status"] != "fresh"]
    if not bad:
        return EXIT_FRESH
    if args.warn_only:
        return EXIT_FRESH
    return EXIT_STALE if any(r["status"] == "stale" for r in bad) else EXIT_UNVERIFIABLE


if __name__ == "__main__":
    sys.exit(main())
