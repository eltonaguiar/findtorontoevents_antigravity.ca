#!/usr/bin/env python3
"""Refresh the two movie databases through their authenticated production APIs."""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


HOSTS = ("https://findtorontoevents.ca", "https://torontoevent.net")

# 5xx from these endpoints is a PHP-side error during the TMDB sync (long-running
# request, remote API hiccup, DB write contention). It has been intermittent rather
# than permanent, so retry before failing the whole job.
#
# Transport failures (URLError, TimeoutError, OSError) get the same budget. They were
# previously terminal on attempt 1, which lost the 2026-12-24 09:03Z fetch-movies-v3
# run: "connection failed or timed out on /MOVIESHOWS3/fetch_new_content.php" while
# the identical endpoint answered 200 in 0.2s a minute later. A dropped socket is no
# more a permanent verdict than a 502 is, so retry it the same way.
SERVER_ERROR_ATTEMPTS = 3


class RefreshError(Exception):
    pass


# PHP error pages and framework 500 pages echo the request URL, and that URL carries
# MS2_SYNC_KEY. Redact before a snippet ever reaches a log.
SECRET_QUERY_RE = __import__("re").compile(r"(key|token|api_key|apikey)=[^&\s\"'<>]+", __import__("re").I)


def redact_secrets(text):
    return SECRET_QUERY_RE.sub(r"\1=[REDACTED]", " ".join(text.split()))


# GoDaddy fronts torontoevent.net with bot protection that answers 200 with an interim page
# ("One moment, please...") plus a 5-second reload. It is transient and IP-based: the GitHub
# runner gets challenged, the FTP upload still works, and the API answers normally moments later.
WAF_MARKERS = ("one moment, please", "window.location.reload", "cf-challenge", "attention required")


def is_waf_challenge(text):
    lowered = text.lower()
    return any(marker in lowered for marker in WAF_MARKERS)


def endpoint_label(url):
    """Path only - never the query string, which carries MS2_SYNC_KEY."""
    return urllib.parse.urlsplit(url).path or "/"


# A 5xx body is withheld from the log by default because PHP error pages can echo the
# request URL (which carries MS2_SYNC_KEY). Redaction already exists for the non-JSON
# path, so the same treatment can be applied here - and it must be, because the body is
# the only place the cause appears. On 2026-12-01 both hosts returned 500 for six days
# and the log only ever said "HTTP 500"; the body said
# "SQLSTATE[28000] [1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost'".
ERROR_BODY_LIMIT = 400

# Failures that retrying cannot fix: they are configuration/authorisation state, so a
# retry only burns 30s and three attempts per run. Match on the text the server sends.
CREDENTIAL_ERROR_MARKERS = (
    "access denied",
    "sqlstate[28000]",
    "[1045]",
    "[1044]",
    "[1049]",
    "unknown database",
    "permission denied",
    "credentials are not configured",
)


def is_credential_failure(text):
    lowered = text.lower()
    return any(marker in lowered for marker in CREDENTIAL_ERROR_MARKERS)


def http_error_detail(error):
    """Read a bounded, secret-redacted snippet of an HTTPError's body.

    Returns "" when the body cannot be read. Never raises: the caller is already
    handling a failure and must not be replaced by a different one.
    """
    try:
        payload = error.read(ERROR_BODY_LIMIT)
    except Exception:
        return ""
    if not payload:
        return ""
    if isinstance(payload, bytes):
        text = payload.decode("utf-8", "replace")
    else:
        text = str(payload)
    return redact_secrets(text)[:ERROR_BODY_LIMIT]


def request_json(url, timeout):
    label = endpoint_label(url)
    last_error = None
    for attempt in range(1, SERVER_ERROR_ATTEMPTS + 1):
        request = urllib.request.Request(url, headers={
            "User-Agent": "MovieShowsRefresh/1.0",
            "Cache-Control": "no-cache",
        })
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read()
            try:
                return json.loads(payload.decode("utf-8", "replace"))
            except ValueError:
                body = payload.decode("utf-8", "replace")
                if is_waf_challenge(body) and attempt < SERVER_ERROR_ATTEMPTS:
                    wait = 10 * attempt
                    print(f"WARN: {label} answered with a host WAF challenge (attempt {attempt}/{SERVER_ERROR_ATTEMPTS}), retrying in {wait}s",
                          file=sys.stderr, flush=True)
                    time.sleep(wait)
                    continue
                snippet = redact_secrets(body[:400])
                if is_waf_challenge(body):
                    raise RefreshError(
                        f"{label}: host WAF challenge blocked verification, files uploaded OK: {snippet}"
                    ) from None
                # A 2xx carrying HTML that is NOT a challenge is a PHP fatal raised after the key
                # check; its text is the only thing that identifies the cause. Redacted for the key.
                raise RefreshError(f"{label} returned 200 but not JSON: {snippet}") from None
        except urllib.error.HTTPError as error:
            # The body is reported only after redact_secrets() strips the sync key: it is
            # the sole place a 5xx names its cause, and hiding it entirely cost six days
            # of "HTTP 500" logs with no diagnosis.
            detail = http_error_detail(error)
            reason = f"HTTP {error.code} from {label}"
            if detail:
                reason = f"{reason}: {detail}"
            if detail and is_credential_failure(detail):
                # Authorisation/config state, not a transient hiccup: retrying cannot help.
                raise RefreshError(reason) from None
            if error.code >= 500 and attempt < SERVER_ERROR_ATTEMPTS:
                last_error = reason
                wait = 10 * attempt
                print(f"WARN: {last_error} (attempt {attempt}/{SERVER_ERROR_ATTEMPTS}), retrying in {wait}s",
                      file=sys.stderr, flush=True)
                time.sleep(wait)
                continue
            raise RefreshError(reason) from None
        except urllib.error.URLError as error:
            reason = f"transport failure contacting {label}"
            if attempt < SERVER_ERROR_ATTEMPTS:
                last_error = reason
                wait = 10 * attempt
                print(f"WARN: {last_error} ({error.reason}) (attempt {attempt}/{SERVER_ERROR_ATTEMPTS}), retrying in {wait}s",
                      file=sys.stderr, flush=True)
                time.sleep(wait)
                continue
            raise RefreshError(reason) from None
        except (TimeoutError, OSError) as error:
            reason = f"connection failed or timed out on {label}"
            if attempt < SERVER_ERROR_ATTEMPTS:
                last_error = reason
                wait = 10 * attempt
                print(f"WARN: {last_error} ({error}) (attempt {attempt}/{SERVER_ERROR_ATTEMPTS}), retrying in {wait}s",
                      file=sys.stderr, flush=True)
                time.sleep(wait)
                continue
            raise RefreshError(reason) from None
        except (ValueError, UnicodeError):
            raise RefreshError(f"{label} did not return valid JSON") from None
    raise RefreshError(last_error or f"{label} failed")



def successful_object(value, label):
    if not isinstance(value, dict) or value.get("success") is not True:
        # The endpoint's own error string is the only thing that separates "the database
        # is down" from "this build is stale", so quote it instead of a bare "failure".
        detail = value.get("error") if isinstance(value, dict) else None
        if isinstance(detail, str) and detail.strip():
            raise RefreshError(f"{label} reported failure: {redact_secrets(detail)[:ERROR_BODY_LIMIT]}")
        raise RefreshError(f"{label} reported failure")
    return value


def count(value, key):
    number = value.get(key)
    if type(number) is not int or number < 0:
        raise RefreshError(f"Invalid or missing count: {key}")
    return number


# The row-count oracle is a thin, separately deployed file (MOVIESHOWS3/log/api_status.php).
# When it drifts, the stale build keeps its own inline MySQL login and answers HTTP 500 with
# "[1045] Access denied" while the site's real credential in api/db-config.php is healthy -
# api/get-movies.php and api/test-db.php still serve rows. That 1045 was read as "the database
# password was revoked" and sent the fix in the wrong direction, so name the ambiguity here
# instead of letting the MySQL error imply a repair it does not justify.
ORACLE_DRIFT_HINT = (
    "the row-count oracle ships in its own deploy step and a stale build carries its own MySQL "
    "login, so this does not by itself prove the site credential is wrong; confirm the deployed "
    "build answers OPTIONS with 204 (and that api/get-movies.php still serves titles) before "
    "rotating the database password"
)


def status_oracle(endpoint, stage):
    """Read the pre/post row-count oracle, naming deploy drift when it fails."""
    try:
        return successful_object(request_json(endpoint + "log/api_status.php", 45), stage)
    except RefreshError as error:
        text = str(error)
        if is_credential_failure(text):
            raise RefreshError(f"{text} - {ORACLE_DRIFT_HINT}") from None
        raise


def refresh_host(base, key, kind, pages, mode):
    endpoint = base + "/MOVIESHOWS3/"
    before = status_oracle(endpoint, "Pre-refresh row-count oracle")
    initial_count = count(before, "total_records")
    query = urllib.parse.urlencode({"key": key, "type": kind, "pages": pages, "mode": mode})
    result = successful_object(
        request_json(endpoint + "fetch_new_content.php?" + query, 360),
        "TMDB refresh",
    )
    summary = result.get("summary")
    if not isinstance(summary, dict):
        raise RefreshError("Refresh summary is missing")
    if count(summary, "errors") != 0:
        raise RefreshError("Refresh reported errors")
    fetched = count(summary, "fetched_from_tmdb")
    added = count(summary, "movies_added") + count(summary, "tv_added")
    skipped = count(summary, "skipped")
    if fetched == 0 or fetched != added + skipped:
        raise RefreshError("Refresh returned empty or inconsistent TMDB results")
    after = status_oracle(endpoint, "Post-refresh row-count oracle")
    final_count = count(after, "total_records")
    if final_count - initial_count != added:
        raise RefreshError("Post-refresh row count does not match added titles")
    logs = request_json(endpoint + "log/pull_log.json", 45)
    entry = result.get("log_entry")
    if (not isinstance(entry, dict) or entry.get("status") != "success" or
            not isinstance(entry.get("timestamp"), str) or not entry["timestamp"] or
            not isinstance(logs, list) or entry not in logs):
        raise RefreshError("Refresh persisted log is missing or does not match this run")
    return {"total_records": final_count, "added": added, "skipped": skipped, "fetched": fetched}

def refresh_ratings(base, key):
    query = urllib.parse.urlencode({"key": key, "mode": "ratings"})
    result = successful_object(request_json(
        base + "/MOVIESHOWS3/fetch_new_content.php?" + query, 600,
    ), "Existing-title rating refresh")
    if count(result, "errors") != 0:
        raise RefreshError("Rating refresh reported errors")
    ratings = result.get("ratings")
    if not isinstance(ratings, list) or count(result, "refreshed") != len(ratings):
        raise RefreshError("Rating refresh counts are inconsistent")
    if not ratings:
        return 0
    feed = successful_object(request_json(
        base + "/MOVIESHOWS3/api/get-movies.php", 45,
    ), "Rating verification feed")
    movies = feed.get("movies")
    if not isinstance(movies, list):
        raise RefreshError("Rating verification feed is invalid")
    by_id = {int(movie["id"]): movie for movie in movies}
    verified = 0
    for rating in ratings:
        movie = by_id.get(rating["id"])
        if movie is None:
            continue  # Titles without playable trailers are intentionally absent from the feed.
        if (float(movie.get("imdb_rating") or 0) != float(rating["rating"])
                or movie.get("rating_vote_count") != rating["vote_count"]
                or movie.get("rating_provisional") != rating["provisional"]
                or movie.get("rating_checked_at") != rating["checked_at"]):
            raise RefreshError("Persisted rating metadata does not match refresh results")
        verified += 1
    if verified == 0:
        raise RefreshError("No refreshed ratings could be verified in the production feed")
    return verified


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--type", choices=("both", "movie", "tv"), default="both")
    parser.add_argument("--pages", type=int, choices=range(1, 11), default=3)
    parser.add_argument("--ratings-only", action="store_true", help="Refresh the tracked rating cohort without importing titles")
    parser.add_argument("--mode", choices=(
        "trending", "upcoming", "popular", "top_rated", "now_playing", "on_the_air",
    ), default="trending")
    args = parser.parse_args(argv)
    key = os.environ.get("MS2_SYNC_KEY")
    if not key:
        print("ERROR: MS2_SYNC_KEY is required; no refresh was attempted", file=sys.stderr)
        return 1
    failed = False
    for base in HOSTS:
        print(f"Refreshing {base}: type={args.type}, pages={args.pages}, mode={args.mode}", flush=True)
        try:
            result = {} if args.ratings_only else refresh_host(base, key, args.type, args.pages, args.mode)
            result["ratings_verified"] = refresh_ratings(base, key)
        except RefreshError as error:
            print(f"ERROR: {base}: {error}", file=sys.stderr, flush=True)
            failed = True
        else:
            print(f"VERIFIED {base}: {json.dumps(result, sort_keys=True)}", flush=True)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())