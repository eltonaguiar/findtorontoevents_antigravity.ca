#!/usr/bin/env bash
# gh_curl_json.sh - GET a JSON endpoint, retrying host REFUSALS and never retrying
# a real answer.
#
# Measured 2026-12-24 on findtorontoevents.ca (shared host, one Apache + PHP pool):
#   * 12 concurrent GETs -> 12/12 `HTTP 412 denied by modsecurity` (21 bytes, ~0.05 s,
#     path-independent), recovering to `200 {"ok":true,...}` in ~0.2 s after ~60 s of
#     quiet. It is a rate rule, not an endpoint verdict.
#   * Under pool pressure the same host answers `HTTP 500` with Apache's own
#     `Server error! ... mod_fcgid: error reading data from FastCGI server` page.
#
# `curl -s` hides both: it exits 0 on an error body, so callers either parsed
# "Parse error: Expecting value" and went red without a retry (Crypto Winner Scanner
# 51641645660, Meme Coin Scanner 51641952975) or blamed the API key (Spike Scanner
# 51644030204 printed a 500 page as "server answered ... if this is Unauthorized").
#
# Classification: a 2xx with a JSON object body is an answer. 412/408/425/429/5xx,
# an empty body and a transport failure are refusals, retried with growing backoff
# plus jitter (so concurrent runners do not re-arrive in one burst and re-trip the
# rule). A 4xx that is not a throttle is the endpoint's own rejection: returned at
# once, never retried.
#
# Usage:  bash tools/gh_curl_json.sh <url> [attempts]
# Stdout: body of the accepted attempt (or of the last attempt when it gives up).
# Exit:   0  a definitive JSON answer arrived - ok:true OR ok:false, caller decides
#         2  every attempt was a refusal/transport error (host, not the endpoint)
#         4  the endpoint itself rejected the request (400/401/403/404/405/410/422)
#         3  bad usage
# Env: GH_CURL_MAX_TIME (default 60), GH_CURL_BACKOFF (default 20, x attempt)
# Env: GH_CURL_ATTEMPTS (default 4) - can be overridden for flaky hosts

set -uo pipefail

URL="${1:-}"
ATTEMPTS="${2:-${GH_CURL_ATTEMPTS:-4}}"
MAX_TIME="${GH_CURL_MAX_TIME:-60}"
BACKOFF="${GH_CURL_BACKOFF:-20}"

if [ -z "$URL" ]; then
  echo "usage: $0 <url> [attempts]" >&2
  exit 3
fi

BODY_FILE="$(mktemp)"
trap 'rm -f "$BODY_FILE"' EXIT

last_status=""
last_rc=""
for attempt in $(seq 1 "$ATTEMPTS"); do
  status=$(curl -sS --max-time "$MAX_TIME" -A 'gh-curl-json/1.0' \
                 -o "$BODY_FILE" -w '%{http_code}' "$URL" 2>/dev/null)
  rc=$?
  body="$(cat "$BODY_FILE" 2>/dev/null)"
  last_status="$status"
  last_rc="$rc"

  if [ "$rc" -eq 0 ] && [ "$status" = "200" ] && printf '%s' "$body" | grep -q '^{'; then
    printf '%s\n' "$body"
    exit 0
  fi

  case "$status" in
    200)  reason="200 with a non-JSON body (${#body} bytes)" ;;
    412)  reason="HTTP 412 denied by modsecurity (rate block)" ;;
    408|425|429) reason="HTTP $status (host throttling)" ;;
    5*)   reason="HTTP $status (server error: FastCGI/WAF)" ;;
    4*)   reason="HTTP $status (request rejected)" ;;
    *)    reason="no HTTP status (transport failure, rc=$rc)" ;;
  esac

  # Case patterns are globs, so `5*`/`4*` above already cover the classes we split on.
  case "$status" in
    400|401|403|404|405|410|422)
      echo "gh_curl_json: $reason - not retried (definitive rejection by the endpoint)" >&2
      printf '%s\n' "$body"
      exit 4
      ;;
  esac

  echo "gh_curl_json: attempt $attempt/$ATTEMPTS refused - $reason" >&2
  if [ "$attempt" -lt "$ATTEMPTS" ]; then
    if [ "$BACKOFF" -gt 0 ]; then
      calc_backoff=$(( BACKOFF * attempt ))
      jitter=$(( RANDOM % calc_backoff + 1 ))
      total_wait=$(( calc_backoff + jitter ))
      sleep "$total_wait"
    fi
  fi
done

echo "gh_curl_json: gave up after $ATTEMPTS attempts (last: HTTP ${last_status:-none}, rc=$last_rc) - the host refused, this is not a verdict on the API key" >&2
printf '%s\n' "$body"
exit 2
