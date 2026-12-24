#!/usr/bin/env python3
"""Watch the live-monitor endpoints and the credentials that feed them.

Why this exists: on 2026-12-10 the same production outage happened three times — a
different actor re-set TORONTOEVENT_DB_PASS to a 13-character value, the GoDaddy host
answered `error_code 1045`, and nothing noticed until someone ran a deploy. The deploy
probe is *after* the damage; this runs independently of any deploy.

Two checks, both cheap:

1. **Liveness** — GET the critical endpoints on both hosts. A 200 with `"ok": true` passes.
   A 5xx, or a 200 whose body carries `error_code`, fails. Transient network errors are
   retried, then reported as a warning rather than a failure, so a blip is not a red run.
   A 200 whose body is not JSON is retried too: on 2026-12-11 the shared host intermittently
   answered torontoevents.net with an HTML/empty body from the hosted runner while 12/12
   probes from outside returned JSON seconds later (runs 48692522596, 48714681485,
   48716639785). One non-JSON body is a nudge, not a verdict — but every attempt being
   non-JSON still fails the run, and the failure then carries a short excerpt of the body
   it got (see `body_excerpt`) so the next occurrence says *what* came back instead of
   only that it was not JSON. Five reds on 2026-12-11 were unreadable for exactly that
   reason. One exception: the host's bot/rate interstitial (a 200 HTML holding page whose
   <title> is "One moment, please...") is a host-side condition, not a property of the
   endpoint, and after all retries it is reported as a warning (inconclusive) rather than
   a failure — see CHALLENGE_MARKERS.

2. **Credential drift** — ask GitHub when the four TORONTOEVENT_DB_* secrets were last
   updated and compare against the committed baseline. If a secret changed AND the host is
   answering 1045, the two facts together name the cause instead of the symptom. Drift on
   its own is a warning (a legitimate rotation looks identical), never a failure.

Exit codes: 0 all good, 1 a real failure, 2 the check itself could not run.

Usage:
    python3 tools/deploy_health_watchdog.py                      # human output
    python3 tools/deploy_health_watchdog.py --json               # machine output
    python3 tools/deploy_health_watchdog.py --update-baseline    # after a deliberate rotation
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASELINE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "config", "endpoint_watchdog_baseline.json")

# (label, url, expect_ok_json)
ENDPOINTS: list[tuple[str, str, bool]] = [
    ("net_pair_fingerprint",
     "https://torontoevent.net/live-monitor/api/pair_fingerprint.php?action=status", True),
    ("net_goldmine_maintenance",
     "https://torontoevent.net/live-monitor/api/goldmine_maintenance.php?action=status", True),
    ("ca_pair_fingerprint",
     "https://findtorontoevents.ca/live-monitor/api/pair_fingerprint.php?action=status", True),
    ("ca_spike_scanner",
     "https://findtorontoevents.ca/live-monitor/api/spike_scanner.php?action=status", True),
]

SECRETS = ["TORONTOEVENT_DB_USER", "TORONTOEVENT_DB_PASS",
           "TORONTOEVENT_DB_HOST", "TORONTOEVENT_DB_NAME"]
REPO = os.environ.get("GITHUB_REPOSITORY", "eltonaguiar/findtorontoevents_antigravity.ca")


def classify(status: int | None, body: str, error: str | None) -> tuple[str, str]:
    """Return (verdict, reason) where verdict is 'ok' | 'fail' | 'warn'.

    Pure function so the decision table is testable without a network.
    """
    if error:
        return "warn", f"transport error: {error}"
    if status is None:
        return "warn", "no response"
    if status == 503 and "1045" in body:
        return "fail", "503 + error_code 1045 — database credentials rejected (see secret drift check)"
    if status >= 500:
        # A 5xx says the host answered and refused. That is a real failure either way,
        # but "HTTP 500" alone throws away the one line that names the cause: on
        # 2026-12-24 four reds (51579197749, 51586028347, 51592568914, 51598545234)
        # printed two bare "HTTP 500"s and nothing else, and only external probing
        # could show the endpoints were healthy seconds later. Keep the verdict,
        # keep the excerpt.
        crash = matched_host_crash_marker(body)
        if crash:
            # Match the crash markers against the FULL body, not the excerpt: Apache's
            # page opens with an XML declaration and a Strict DOCTYPE, so both markers
            # land past the 120-character cut and the reason read only "...(\'<?xml
            # version=" — the one fact that names the cause was thrown away again.
            return "fail", (f"HTTP {status} (Apache's FastCGI crash page, matched {crash!r} — "
                            f"the host could not start a PHP worker, so this says nothing "
                            f"about the endpoint)")
        excerpt = body_excerpt(body)
        return "fail", (f"HTTP {status} ({excerpt})" if body.strip() else f"HTTP {status}")
    if status in RATE_BLOCK_CODES:
        # Only reached when every attempt was blocked (probe retries these now), so it
        # is a real failure - but of the host's firewall, not of the endpoint, and the
        # reason has to say which or the next reader hunts a code bug that is not there.
        return "fail", (f"HTTP {status} after every attempt ({body_excerpt(body)}) — the host's "
                        f"mod_security rate rule refused this runner's IP; the endpoint was "
                        f"never asked. Re-run now that the window has passed.")
    if status != 200:
        return "fail", f"HTTP {status}"
    try:
        payload = json.loads(body)
    except ValueError:
        if any(marker in body for marker in CHALLENGE_MARKERS):
            return "warn", "200 but body is the host's bot/rate interstitial (holding page) — host-side condition, not the endpoint"
        return "fail", f"200 but body is not JSON ({body_excerpt(body)}){challenge_note(body)}"
    if payload.get("ok") is False:
        code = payload.get("error_code")
        detail = payload.get("error") or ""
        return "fail", f"ok:false {detail} error_code={code}".strip()
    if payload.get("ok") is None:
        return "warn", "200 but no 'ok' field"
    return "ok", "ok:true"


# The shared host answers a throttled or screened client with an HTML holding page whose
# <title> reads "One moment, please...". Seen on 2026-12-11 in run 48842561816, whose
# status step printed exactly that page while the endpoint served JSON to everyone else.
CHALLENGE_MARKERS = ("One moment, please",)


def challenge_note(body: str) -> str:
    """Name the host's holding page for what it is, without changing the verdict.

    A 200 whose body is the host's bot/rate interstitial is a host-side condition: the
    endpoint may be perfectly healthy, and the owner of the fix is the host, not this
    repo's PHP. `classify()` now reports such a body as a warning (inconclusive), not a
    failure — the host throttle says nothing about the endpoint being watched, and a
    real outage (5xx, error_code 1045, or non-JSON that is NOT the challenge page) still
    fails. This function survives for the non-challenge fail path, where it returns "".
    """
    if any(marker in body for marker in CHALLENGE_MARKERS):
        return " - host bot/rate interstitial, not the endpoint"
    return ""


def body_excerpt(body: str, limit: int = 120) -> str:
    """A one-line, bounded sample of a body that did not parse as JSON.

    Diagnostic text, never a verdict: `classify()` still fails, and the reason keeps
    its "not JSON" prefix. On 2026-12-11 five watchdog reds (48692522596,
    48714681485, 48716639785, 48774165536, 48837464236) reported only "200 but body
    is not JSON", so the single fact needed to tell an HTML error page from a
    parked-domain page from a throttle page was thrown away every time.

    Whitespace is collapsed and other control characters dropped, so the excerpt
    stays on one line inside a job summary; an empty body is named rather than
    shown as two empty quotes.
    """
    flat = "".join(ch for ch in " ".join(body.split()) if ch.isprintable())
    if not flat:
        return "empty body"
    return repr(flat[:limit] + (u"\u2026" if len(flat) > limit else ""))


def body_is_json(body: str) -> bool:
    """Whether `body` parses as JSON. Pure, so the retry rule is testable."""
    try:
        json.loads(body)
    except ValueError:
        return False
    return True


# Set by probe() on every call: the status of its FIRST attempt, or None when that
# attempt never reached the host. main() reports a first-attempt 5xx that a later
# attempt survived, so a host flap is visible instead of hidden behind a PASS.
LAST_PROBE_FIRST_STATUS: int | None = None


# A host crash is not a verdict: this host answers `mod_fcgid: error reading data
# from FastCGI server` as a plain 500 while the next request succeeds.
TRANSIENT_5XX = (500, 502, 503, 504)

# A host RATE BLOCK is not a verdict either, and until 2026-12-24 this module had no
# concept of one. Measured on findtorontoevents.ca at 20:44Z: 12 concurrent GETs ->
# 12/12 `HTTP 412` body exactly `denied by modsecurity` (21 bytes, ~0.05 s, identical
# on `/audit/`, `/live-monitor/` and the two API paths, so it is path-independent);
# a single probe 60 s later returned `200 {"ok":true,...}` in 0.09 s and the next 20
# sequential GETs at 1/s were all 200. `classify()` rendered that as a bare
# "HTTP 412" failure and `probe()` never retried it (`is_transient_http_error` only
# covered 5xx), so every watchdog run that overlapped a burst went red on the host's
# firewall rather than on the endpoint it is supposed to watch.
RATE_BLOCK_CODES = (412, 429)

# A rate block clears in ~45-60 s of quiet, not in the 2-4 s a 5xx flap needs. The
# budget is shared across the whole run because the rule keys on the client IP: the
# first endpoint that clears unblocks the rest, so four endpoints must not each pay
# the full wait. 180 s keeps the 8-minute job cap intact even if every probe blocks.
RATE_BLOCK_BACKOFF_S = (20, 45)
RATE_BLOCK_SLEEP_BUDGET_S = 180
_RATE_BLOCK_SPENT_S = 0.0


def is_transient_http_error(status: int | None, body: str) -> bool:
    """Whether a 5xx is worth another attempt instead of an immediate verdict.

    Pure, so the retry rule is testable without a network. `503 + error_code 1045`
    is deliberately NOT transient: that is the database rejecting a rotated
    credential, which retrying cannot fix and which must page someone on the
    first look (see the 2026-12-10 incident in the header comment).
    """
    if status in RATE_BLOCK_CODES:
        # mod_security's rate rule and HTTP 429 both say "you are too fast", which is
        # the one thing waiting genuinely fixes. It says nothing about the endpoint.
        return True
    if status not in TRANSIENT_5XX:
        return False
    return not (status == 503 and "1045" in body)


# The shared host's PHP process pool, exhausted, answers with Apache's own error page
# instead of the endpoint's JSON: `<?xml version="1.0" ...` + `<!DOCTYPE html ...XHTML 1.0
# Strict...` headed `Server error!`, or the bare FastCGI line. It is the *host* refusing to
# start a worker, so it says nothing about the endpoint being watched.
HOST_CRASH_MARKERS = (
    "<title>Server error!</title>",
    "mod_fcgid: error reading data from FastCGI server",
)


def matched_host_crash_marker(body: str) -> str:
    """The Apache crash string found in `body`, or "" — so the reason can name it.

    `classify()` reports the marker it actually matched rather than a 120-character
    excerpt, which for this page begins inside the XML declaration and never reaches
    "<title>Server error!</title>" or the mod_fcgid line.
    """
    for marker in HOST_CRASH_MARKERS:
        if marker in body:
            return marker
    return ""


def is_host_pool_crash(body: str) -> bool:
    """Whether a 5xx body is Apache's crash page rather than this endpoint's own answer.

    Pure, so the rule is testable without a network. Deliberately narrow: only the two
    strings Apache itself writes when a PHP worker dies. A 500 carrying the endpoint's
    own JSON, an empty body, or the host's bot interstitial is NOT this.
    """
    return any(marker in body for marker in HOST_CRASH_MARKERS)


def _answered_200(host: str, results: list[dict[str, Any]]) -> bool:
    """Whether `host` served at least one check with a real HTTP 200 this run.

    Deliberately wider than verdict == "ok": the shared host answers a screened client
    with its holding page, which classify() reports as "warn" precisely because it is the
    host talking, not the endpoint. On 2026-12-24 every red had net_* = warn (200 +
    interstitial) beside ca_* = fail, so requiring a clean "ok" suppressed the very note
    that explains the red. A transport error carries no status and does not count.
    """
    return any(r.get("status") == 200 and r.get("verdict") in ("ok", "warn")
               for r in results if host_of(r["url"]) == host)


def host_pool_note(results: list[dict[str, Any]]) -> str:
    """Name one shared host's exhausted pool when the evidence is the whole host, not a check.

    Fires only when every failure is on ONE host, that host had no passing check at all,
    every one of its failures carried Apache's crash page, and some other host answered
    a real HTTP 200 (clean or host-interstitial) in the same run. Anything narrower (a single endpoint failing, another host
    failing too, a 500 that is not the crash page) returns "" — those are verdicts about an
    endpoint or a wider outage, and this note must never paper over one.
    """
    failures = [r for r in results if r.get("verdict") == "fail"]
    if not failures or not all(r.get("host_crash") for r in failures):
        return ""
    hosts = {host_of(r["url"]) for r in results}
    crashed = {host_of(r["url"]) for r in failures}
    if len(crashed) != 1:
        return ""
    (host,) = crashed
    if any(r.get("verdict") == "ok" for r in results if host_of(r["url"]) == host):
        return ""
    served = sorted(h for h in hosts - crashed
                    if _answered_200(h, results))
    if not served:
        return ""
    return (f"{host}: every check on this host answered Apache's FastCGI crash page "
            f"(\"Server error!\") while {', '.join(served)} served every check — that is the "
            f"shared host's PHP process pool exhausted (db-sync-to-mirror's export produces the "
            f"same page on this host, 41 times in run 51610971877), not a defect in these "
            f"endpoints. The run stays red so the outage is not hidden; re-check after the "
            f"export finishes and raise the host's FastCGI/memory limit if it repeats.")


def host_of(url: str) -> str:
    """Hostname of an endpoint URL, for grouping checks by the machine behind them."""
    try:
        return urllib.parse.urlsplit(url).netloc or url
    except ValueError:
        return url


def probe(url: str, attempts: int = 3, timeout: int = 20) -> tuple[int | None, str, str | None]:
    """GET `url`, retrying transport errors, non-JSON 200 bodies, and transient 5xx.

    Retrying inside probe keeps `classify` a pure single-sample decision: the
    "200 but body is not JSON" failure still fires, but only after every attempt
    returned a non-JSON body, and a 5xx only after every attempt returned one.
    A deterministic rejection (4xx, or 503 + error_code 1045) is returned
    immediately: nothing about waiting turns those into a different answer.
    """
    global LAST_PROBE_FIRST_STATUS
    LAST_PROBE_FIRST_STATUS = None
    last: tuple[int | None, str, str | None] = (None, "", None)
    for i in range(attempts):
        req = urllib.request.Request(url, headers={"User-Agent": "deploy-health-watchdog/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
                last = (resp.status, body, None)
                if i == 0:
                    LAST_PROBE_FIRST_STATUS = resp.status
                if resp.status != 200 or body_is_json(body):
                    return last
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            last = (exc.code, body, None)
            if i == 0:
                LAST_PROBE_FIRST_STATUS = exc.code
            if not is_transient_http_error(exc.code, body):
                return last
        except Exception as exc:  # noqa: BLE001 - transport layer, reported not raised
            last = (None, "", str(exc))
        if i + 1 < attempts:
            _sleep_before_retry(last[0], i + 1, attempts)
    return last


def _rate_block_wait(attempt_index: int) -> float:
    """Seconds to wait after a rate block on `attempt_index` (0-based)."""
    if attempt_index < len(RATE_BLOCK_BACKOFF_S):
        return RATE_BLOCK_BACKOFF_S[attempt_index]
    return RATE_BLOCK_BACKOFF_S[-1]


def _sleep_before_retry(status: int | None, completed: int, attempts: int) -> None:
    """Wait between probe attempts: short for a 5xx flap, ~a minute for a rate block.

    Pure apart from the sleep, so the two budgets stay testable (tests monkeypatch
    `time.sleep`). `RATE_BLOCK_SLEEP_BUDGET_S` is module state on purpose: the wait is
    for this RUNNER's IP to leave the firewall's window, so once any endpoint has
    waited it out, the others do not need to pay it again.
    """
    global _RATE_BLOCK_SPENT_S
    if status in RATE_BLOCK_CODES:
        want = _rate_block_wait(completed - 1)
        room = max(0.0, RATE_BLOCK_SLEEP_BUDGET_S - _RATE_BLOCK_SPENT_S)
        wait = min(want, room)
        if wait > 0:
            _RATE_BLOCK_SPENT_S += wait
            time.sleep(wait)
        return
    time.sleep(2 * completed)


def secret_timestamps(token: str | None) -> dict[str, str]:
    """updated_at per secret, read through the REST API. Never returns values."""
    if not token:
        return {}
    out: dict[str, str] = {}
    for name in SECRETS:
        url = f"https://api.github.com/repos/{REPO}/actions/secrets/{name}"
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "deploy-health-watchdog/1.0",
        })
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                out[name] = json.load(resp).get("updated_at", "")
        except Exception as exc:  # noqa: BLE001
            out[name] = f"unavailable: {exc}"
    return out


def compute_drift(current: dict[str, str], baseline: dict[str, str]) -> dict[str, tuple[str, str]]:
    """Secrets whose recorded update time moved since the baseline was taken."""
    drift: dict[str, tuple[str, str]] = {}
    for name, ts in current.items():
        if name in baseline and baseline[name] != ts and not ts.startswith("unavailable"):
            drift[name] = (baseline[name], ts)
    return drift


def failure_hint(drift: dict[str, tuple[str, str]], failures: list[dict[str, Any]]) -> str:
    """The "restore the value that last worked" hint — only for a real 1045/503.

    Before 2026-12-11 this fired on any drift + failure pair, so a transient
    non-JSON body printed "drift + 1045" (neither string appeared in the log) and,
    in a repo sitting at the 100-secret cap, invited overwriting a working
    credential. Gate it on an actual 1045/503 in a failure reason.
    """
    if not drift or not failures:
        return ""
    if not any("1045" in r["reason"] or "503" in r["reason"] for r in failures):
        return ""
    return ("  -> drift + 1045 in the same check: one of these secrets was changed and the host "
            "now rejects it. Restore the value that last worked (docs: updates/2026-12-10-torontoevent-"
            "live-monitor-500-instrumentation.md) and re-run the deploy.")


def load_baseline() -> dict[str, Any]:
    try:
        with open(BASELINE_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--update-baseline", action="store_true")
    args = ap.parse_args(argv)

    results = []
    for label, url, _ in ENDPOINTS:
        status, body, err = probe(url)
        first_status = LAST_PROBE_FIRST_STATUS
        verdict, reason = classify(status, body, err)
        results.append({"check": label, "url": url, "status": status,
                        "verdict": verdict, "reason": reason,
                        "host_crash": bool(status and status >= 500 and is_host_pool_crash(body)),
                        "first_status": first_status if first_status not in (None, 200) else None})

    current = secret_timestamps(os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN_WITH_SECRETS"))
    baseline = load_baseline()
    drift = compute_drift(current, baseline.get("secrets", {}))

    if args.update_baseline:
        with open(BASELINE_PATH, "w", encoding="utf-8") as fh:
            json.dump({"secrets": current, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                      fh, indent=2, sort_keys=True)
            fh.write("\n")

    failures = [r for r in results if r["verdict"] == "fail"]
    warnings = [r for r in results if r["verdict"] == "warn"]
    recovered = [r for r in results if r["verdict"] == "ok" and r.get("first_status")]

    if args.json:
        print(json.dumps({"results": results, "drift": drift, "failures": len(failures)}, indent=2))
    else:
        for r in results:
            mark = {"ok": "PASS", "warn": "WARN", "fail": "FAIL"}[r["verdict"]]
            print(f"{mark} {r['check']:28s} {r['reason']}")
        if drift:
            print("\ncredential drift since baseline:")
            for name, (was, now) in sorted(drift.items()):
                print(f"  {name}: {was} -> {now}")

    hint = failure_hint(drift, failures)

    for r in failures:
        print(f"::error title={r['check']}:: {r['reason']}{hint}")
    for name, (was, now) in drift.items():
        print(f"::warning title=secret rotated:: {name} changed at {now} (baseline {was}) — "
              f"expected if this was a planned rotation; run --update-baseline if so.")
    pool = host_pool_note(results)
    if pool:
        print(f"::warning title=shared host pool::{pool}")
    for r in warnings:
        print(f"::warning title={r['check']}:: {r['reason']}")
    for r in recovered:
        print(f"::warning title={r['check']}:: answered HTTP {r['first_status']} and recovered on a "
              f"later attempt — host-side flap, not a first-try pass")

    if failures:
        return 1
    if len(warnings) == len(results):
        return 2  # nothing reached the network; the check itself is blind
    return 0


if __name__ == "__main__":
    sys.exit(main())
