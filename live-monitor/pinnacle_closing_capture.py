#!/usr/bin/env python3
"""pinnacle_closing_capture.py — capture the Pinnacle closing line in-window.

The pre-registered sports CLV test needs one thing above all: a Pinnacle
no-vig *closing* price for each event, observed inside [kickoff-15min, kickoff].
Nothing in this repo ever produced one. `lm_sports_clv` holds 10,101 legacy
rows and exactly 0 of them are Pinnacle (measured 2026-12-13), so the venue
guard's V5 rule ("close within kickoff-15min") has never had anything to read.

How the capture works:

  1. For each sport, GET /v4/sports/<key>/events. This endpoint costs **0**
     Odds API credits. It gives the event universe and kickoff times.
  2. Keep events whose commence_time falls in [now, now + look_ahead]. With
     the production default (`--look-ahead-minutes 15`) that is exactly
     [kickoff-15min, kickoff].
  3. Only if a sport has an in-window event, GET
     /v4/sports/<key>/odds?bookmakers=pinnacle&markets=h2h&oddsFormat=decimal
     (1 credit for that sport). A sport with nothing closing costs nothing,
     which is what keeps a 5-minute cron inside the 500-credit monthly budget.
  4. Require both legs of the main line (h2h, exactly two outcomes). A
     one-legged market is not a close — you cannot de-vig it.
  5. Write both legs to `lm_sports_clv` (open preserved, close updated,
     no-vig fair probability in `closing_true_prob`) via sports_clv_writer.

The monthly credit meter is read from the DB before anything is spent. If it
cannot be read, the run FAILS CLOSED (exit 5, no /odds call) instead of spending
uncapped: `--ignore-meter` is the explicit escape hatch for probes, and it
neither enforces the cap nor records the spend.

Pinnacle absence is a *result*, not a reason to substitute another book. If
Pinnacle is not offered on an in-window event, it is counted as
`pinnacle_missing` and reported. Falling back to a soft book would produce the
vanity CLV metric the pre-registration forbids.

Usage:
    # production: capture whatever is inside the next 15 minutes
    python3 live-monitor/pinnacle_closing_capture.py --write

    # feasibility measurement: what would we be able to capture over a day?
    python3 live-monitor/pinnacle_closing_capture.py --report-only \
        --look-ahead-minutes 1440 --out reports/sports_clv_capture_probe.json
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Tuple

_API_ROOT = "https://api.the-odds-api.com/v4"

# The pre-registered CLV test universe: only sports where Pinnacle offers a
# reliable two-way h2h main line (the venue guard's V1/V2 rules). College
# basketball (basketball_wncaab / basketball_ncaab) and other leagues were
# observed to return zero/erratic Pinnacle odds, which made an in-window
# event look like a capture failure (pinnacle_missing) instead of a sport
# that is simply outside scope. Keep this list additive: add a sport only
# after confirming Pinnacle main lines exist for it.
DEFAULT_SPORTS = (
    "basketball_nba",
    "icehockey_nhl",
)

SHARP_BOOK = "pinnacle"
MARKET = "h2h"


def _log(msg: str) -> None:
    print("[clv_capture] %s" % msg, file=sys.stderr)


# --------------------------------------------------------------------------
# DB retry + preservation
# --------------------------------------------------------------------------

# A closing line is irrecoverable: once kickoff passes it cannot be re-fetched.
# So a transient DB/network failure must not be the end of the pass: retry the
# connect, and if it still fails, keep the captured legs on disk for backfill.
DB_RETRY_ATTEMPTS = 3
DB_RETRY_DELAY_SECONDS = 30

# pymysql/MySQL codes that mean "the network or the server was momentarily
# unreachable", never "the credential or the query is wrong":
#   2003 can't connect, 2006 server gone away, 2013 lost connection.
_TRANSIENT_DB_ERRNOS = (2003, 2006, 2013)


def _db_error_is_transient(exc: BaseException) -> bool:
    """True for a failure another attempt could fix (network, host, timeout)."""
    if isinstance(exc, socket.gaierror):
        return True
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    args = getattr(exc, "args", ()) or ()
    if args and isinstance(args[0], int) and args[0] in _TRANSIENT_DB_ERRNOS:
        return True
    text = str(exc).lower()
    return any(marker in text for marker in (
        "name resolution", "can't connect", "lost connection", "gone away",
        "timed out", "connection refused", "temporary failure"))


def connect_with_retry(writer, attempts: int = None, delay_seconds: float = None,
                       sleep=None, log=None):
    """writer.connect() with backoff on transient errors only.

    A credential error (1045) or a missing-credential SystemExit is raised on
    the first attempt: retrying it cannot help and would only delay the report.
    """
    attempts = DB_RETRY_ATTEMPTS if attempts is None else attempts
    delay_seconds = DB_RETRY_DELAY_SECONDS if delay_seconds is None else delay_seconds
    sleep = time.sleep if sleep is None else sleep
    log = _log if log is None else log
    last = None
    for attempt in range(1, attempts + 1):
        try:
            return writer.connect()
        except Exception as e:  # SystemExit (no credential) is not an Exception
            if not _db_error_is_transient(e):
                raise
            last = e
            if attempt < attempts:
                log("DB connect failed (%s) - attempt %d/%d, retrying in %ss"
                    % (e, attempt, attempts, delay_seconds))
                sleep(delay_seconds)
    raise last


def preserve_unwritten(rows: Sequence[Dict[str, Any]], error: BaseException,
                       path: str, captured_at: str = "") -> str:
    """Write every captured closing leg to `path` so it can be backfilled."""
    doc = {
        "captured_at_utc": captured_at or _dt.datetime.now(
            _dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "error": str(error),
        "error_type": type(error).__name__,
        "rows_captured": len(rows),
        "clv_rows": list(rows),
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2, default=str)
    return path


def _parse_iso(value: str) -> Optional[_dt.datetime]:
    if not value:
        return None
    s = str(value).strip().replace("Z", "+00:00")
    try:
        dt = _dt.datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = _dt.datetime.strptime(s[:19], fmt)
                break
            except ValueError:
                continue
        else:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.timezone.utc)
    return dt.astimezone(_dt.timezone.utc)


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

def http_get_json(url: str, timeout: int = 30) -> Tuple[Optional[Any], Dict[str, str]]:
    """GET + JSON decode. Returns (payload, headers) — headers carry the quota."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "findtorontoevents-clv-capture/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return json.loads(body), headers
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        _log("HTTP %s for %s %s" % (e.code, url.split("?")[0], detail))
        return None, {}
    except Exception as e:  # transport, JSON, timeout
        _log("fetch error %s for %s" % (e, url.split("?")[0]))
        return None, {}


def fetch_events(sport: str, api_key: str, timeout: int = 30) -> Optional[List[Dict[str, Any]]]:
    """The free event-universe call (0 credits)."""
    url = "%s/sports/%s/events/?apiKey=%s" % (
        _API_ROOT, urllib.parse.quote(sport), urllib.parse.quote(api_key))
    payload, _ = http_get_json(url, timeout=timeout)
    if payload is None:
        return None
    if isinstance(payload, dict) and "data" in payload:
        payload = payload["data"]
    return payload if isinstance(payload, list) else None


def fetch_pinnacle_odds(sport: str, api_key: str, timeout: int = 30):
    """The paid call (1 credit/market). Scoped to Pinnacle and the main line only."""
    qs = urllib.parse.urlencode({
        "bookmakers": SHARP_BOOK,
        "markets": MARKET,
        "oddsFormat": "decimal",
        "apiKey": api_key,
    })
    url = "%s/sports/%s/odds/?%s" % (_API_ROOT, urllib.parse.quote(sport), qs)
    payload, headers = http_get_json(url, timeout=timeout)
    if isinstance(payload, dict) and "data" in payload:
        payload = payload["data"]
    return (payload if isinstance(payload, list) else None), headers


# --------------------------------------------------------------------------
# market parsing (pure, unit-tested)
# --------------------------------------------------------------------------

def pinnacle_h2h(bookmakers: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Return Pinnacle's h2h market dict, or None when Pinnacle is absent."""
    for bm in bookmakers or []:
        if str(bm.get("key", "")).lower() != SHARP_BOOK:
            continue
        for mkt in bm.get("markets") or []:
            if mkt.get("key") == MARKET:
                return mkt
        # Pinnacle present but no h2h (e.g. only player props)
        return {}
    return None


def main_line(market: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    """Both legs of the two-way main line, or None.

    'Both legs' is the requirement: a single price cannot be de-vigged, and
    a 3-way market (soccer 1X2) is a different product than the pre-registered
    two-way no-vig close. Returning None is the honest answer for both.
    """
    outcomes = market.get("outcomes") or []
    if len(outcomes) != 2:
        return None
    names = [str(o.get("name", "")) for o in outcomes]
    if not all(names) or names[0] == names[1]:
        return None
    prices = []
    for o in outcomes:
        try:
            p = float(o.get("price"))
        except (TypeError, ValueError):
            return None
        if p <= 1.0:
            return None
        prices.append(p)
    if abs(sum(1.0 / p for p in prices) - 1.0) > 0.25:
        # >25% overround is not a real two-way price pair
        return None
    return outcomes


def analyse_event(event: Dict[str, Any]) -> Dict[str, Any]:
    """Turn one /odds event into capture facts, without any DB access."""
    bookmakers = event.get("bookmakers") or []
    pinnacle = pinnacle_h2h(bookmakers)
    if pinnacle is None:
        return {"status": "pinnacle_missing", "legs": None, "market": None}
    if not pinnacle:
        return {"status": "pinnacle_no_h2h", "legs": None, "market": None}
    legs = main_line(pinnacle)
    if legs is None:
        return {"status": "no_two_way_main_line", "legs": None, "market": pinnacle}
    return {"status": "ok", "legs": legs, "market": pinnacle}


def in_window(event: Dict[str, Any], now: _dt.datetime,
              look_ahead_minutes: int) -> bool:
    """True when kickoff is in [now, now + look_ahead].

    With look_ahead=15 this is exactly [kickoff-15min, kickoff]: the close
    window the venue guard's V5 rule requires.
    """
    commence = _parse_iso(event.get("commence_time", ""))
    if commence is None:
        return False
    delta = (commence - now).total_seconds()
    return 0.0 <= delta <= look_ahead_minutes * 60.0


def _next_event_utc(events: Sequence[Dict[str, Any]]) -> str:
    """Earliest kickoff among listed events, formatted for the capture report.

    Empty string when nothing parses. Lets the freshness gate say WHEN the next
    closable event exists instead of only that none is in the window now.
    """
    stamps = [t for t in (_parse_iso(e.get("commence_time", "")) for e in events) if t]
    return min(stamps).strftime("%Y-%m-%d %H:%M:%S UTC") if stamps else ""


# --------------------------------------------------------------------------
# capture
# --------------------------------------------------------------------------

def capture(sports: Sequence[str], api_key: str, now: Optional[_dt.datetime] = None,
            look_ahead_minutes: int = 15,
            writer_module=None,
            budget: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """Run one capture pass. Returns a report dict; never raises on API error.

    `budget` is {"used": n, "limit": m} for the current calendar month. When it
    is supplied and exhausted, no /odds call is made: the pass degrades to a
    free probe instead of burning the account's 500-credit allowance.
    """
    now = now or _dt.datetime.now(_dt.timezone.utc)
    per_sport: List[Dict[str, Any]] = []
    clv_rows: List[Dict[str, Any]] = []
    credits_used = 0
    credits_by_sport: Dict[str, int] = {}

    def budget_left() -> bool:
        if not budget:
            return True
        return int(budget.get("used", 0)) + credits_used < int(budget.get("limit", 0))

    for sport in sports:
        try:
            evs = fetch_events(sport, api_key)
        except Exception as e:  # one broken sport must not kill the pass
            _log("events fetch raised for %s: %s" % (sport, e))
            evs = None
        if evs is None:
            per_sport.append({"sport": sport, "error": "events_unavailable"})
            continue

        window = [e for e in evs if in_window(e, now, look_ahead_minutes)]
        entry: Dict[str, Any] = {
            "sport": sport,
            "events_listed": len(evs),
            "events_in_window": len(window),
            "next_event_utc": _next_event_utc(evs),
            "events_with_pinnacle": 0,
            "events_captured": 0,
            "pinnacle_missing": 0,
            "no_two_way_main_line": 0,
        }
        if not window:
            per_sport.append(entry)
            continue

        if not budget_left():
            entry["error"] = "monthly_budget_exhausted"
            entry["skipped_events"] = len(window)
            per_sport.append(entry)
            continue

        payload, headers = fetch_pinnacle_odds(sport, api_key)
        credits_used += 1
        credits_by_sport[sport] = credits_by_sport.get(sport, 0) + 1
        entry["credits"] = credits_by_sport[sport]
        if payload is None:
            entry["error"] = "odds_unavailable"
            per_sport.append(entry)
            continue

        by_id = {str(e.get("id")): e for e in payload}
        for ev in window:
            eid = str(ev.get("id"))
            full = by_id.get(eid)
            if full is None:
                # The odds endpoint returned no row for an event the events
                # endpoint listed — treat as missing rather than inventing one.
                entry["pinnacle_missing"] += 1
                continue
            full.setdefault("sport", sport)
            res = analyse_event(full)
            if res["status"] == "pinnacle_missing":
                entry["pinnacle_missing"] += 1
                continue
            if res["status"] != "ok":
                entry["no_two_way_main_line"] += 1
                continue

            entry["events_with_pinnacle"] += 1
            entry["events_captured"] += 1
            legs = res["legs"]
            if writer_module is not None:
                fair, overround = writer_module.devig_proportional(
                    [o["price"] for o in legs])
            else:
                fair, overround = [], None
            for i, oc in enumerate(legs):
                row = (writer_module or _FallbackWriter()).build_clv_row(
                    full, oc, fair[i] if i < len(fair) else None,
                    bookmaker_key=SHARP_BOOK,
                    observed_at=now.strftime("%Y-%m-%d %H:%M:%S"))
                row["overround"] = round(overround, 6) if overround is not None else None
                clv_rows.append(row)

        per_sport.append(entry)

    report = {
        "captured_at_utc": now.strftime("%Y-%m-%d %H:%M:%S"),
        "look_ahead_minutes": look_ahead_minutes,
        "sports": per_sport,
        "captured_events": _summarise_events(clv_rows),
        "totals": {
            "sports_polled": len(sports),
            "events_listed": sum(s.get("events_listed", 0) for s in per_sport),
            "events_in_window": sum(s.get("events_in_window", 0) for s in per_sport),
            "next_event_utc": min(
                (s["next_event_utc"] for s in per_sport if s.get("next_event_utc")),
                default="",
            ),
            "events_with_pinnacle": sum(s.get("events_with_pinnacle", 0) for s in per_sport),
            "events_captured": sum(s.get("events_captured", 0) for s in per_sport),
            "pinnacle_missing": sum(s.get("pinnacle_missing", 0) for s in per_sport),
            "no_two_way_main_line": sum(s.get("no_two_way_main_line", 0) for s in per_sport),
            "clv_rows": len(clv_rows),
            "odds_api_credits": credits_used,
            "budget": budget or None,
            },
        "clv_rows": clv_rows,
    }
    return report


def _summarise_events(clv_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One compact record per captured event, with both legs of the close.

    This is the evidence the report needs to stand on its own: without it the
    artifact says "10 captured" and cannot show a single price.
    """
    by_event: Dict[str, Dict[str, Any]] = {}
    for row in clv_rows:
        eid = str(row.get("event_id", ""))
        rec = by_event.setdefault(eid, {
            "event_id": eid,
            "sport": row.get("sport", ""),
            "home_team": row.get("home_team", ""),
            "away_team": row.get("away_team", ""),
            "commence_time": row.get("commence_time", ""),
            "observed_at": row.get("now", ""),
            "book": row.get("bookmaker_key", SHARP_BOOK),
            "legs": {},
        })
        rec["legs"][str(row.get("outcome_name", ""))] = {
            "price": row.get("closing_price"),
            "p_fair": row.get("closing_true_prob"),
        }
    return list(by_event.values())


class _FallbackWriter:
    """Keeps capture importable when the writer module is absent (tests, probes)."""

    devig_proportional = staticmethod(
        lambda prices: ([], None))  # replaced by the real module in production

    def build_clv_row(self, event, outcome, fair_prob, bookmaker_key="pinnacle",
                      observed_at=None):
        return {
            "event_id": event.get("id", ""),
            "sport": event.get("sport", ""),
            "home_team": event.get("home_team", ""),
            "away_team": event.get("away_team", ""),
            "commence_time": event.get("commence_time", ""),
            "bookmaker_key": bookmaker_key,
            "market": "h2h",
            "outcome_name": outcome.get("name", ""),
            "outcome_point": None,
            "opening_price": outcome.get("price"),
            "closing_price": outcome.get("price"),
            "closing_true_prob": fair_prob,
            "now": observed_at,
        }


def _credits_by_sport(report: Dict[str, Any]) -> List[tuple]:
    """[(sport, credits)] from a capture report's per-sport entries."""
    out = []
    for entry in report.get("sports", []):
        n = int(entry.get("credits") or 0)
        if n:
            out.append((entry.get("sport", "all"), n))
    return out


def _load_writer():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import sports_clv_writer as w  # noqa: E402
    return w


def _meter_unreadable_report(now: _dt.datetime, look_ahead_minutes: int,
                             error: str) -> Dict[str, Any]:
    """The report a fail-closed run emits: it spent nothing, so it captured nothing.

    Same shape as a capture report (sports[] + totals), because the workflow's
    stats step reads totals.events_in_window: a missing key would raise there and
    hide this run's real reason.
    """
    return {
        "captured_at_utc": now.strftime("%Y-%m-%d %H:%M:%S"),
        "look_ahead_minutes": look_ahead_minutes,
        "sports": [],
        "captured_events": [],
        "totals": {
            "sports_polled": 0,
            "events_listed": 0,
            "events_in_window": 0,
            "next_event_utc": "",
            "events_with_pinnacle": 0,
            "events_captured": 0,
            "pinnacle_missing": 0,
            "no_two_way_main_line": 0,
            "clv_rows": 0,
            "odds_api_credits": 0,
            "budget": None,
            "meter": {"status": "unreadable", "error": error},
        },
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sport", action="append",
                    help="sport key (repeatable); default: the scanned set")
    ap.add_argument("--look-ahead-minutes", type=int, default=15,
                    help="capture events kicking off within N minutes (default 15)")
    ap.add_argument("--write", action="store_true",
                    help="persist rows to lm_sports_clv (requires SPORTS_DB_PASS)")
    ap.add_argument("--report-only", action="store_true",
                    help="measure and report; never touch the DB")
    ap.add_argument("--out", metavar="FILE",
                    help="write the capture report JSON here")
    ap.add_argument("--monthly-budget", type=int, default=450,
                    help="refuse to spend past this many Odds API credits this "
                         "month (account cap is 500; default 450 leaves headroom)")
    ap.add_argument("--ignore-meter", "--no-budget-guard", dest="ignore_meter",
                    action="store_true",
                    help="proceed without the monthly credit meter (probes only): "
                         "the cap is not enforced and the spend is not recorded")
    ap.add_argument("--now", metavar="ISO8601",
                    help="override 'now' (reproducible probes)")
    ap.add_argument("--preserve-path", default="reports/sports_clv_preserved_last.json",
                    help="where captured-but-unwritten legs are kept when the DB "
                         "is unreachable (default: reports/sports_clv_preserved_last.json)")
    args = ap.parse_args(argv)

    api_key = os.environ.get("THE_ODDS_API_KEY", "").strip()
    if not api_key:
        _log("THE_ODDS_API_KEY is not set — cannot poll the odds API.")
        return 3

    sports = args.sport or list(DEFAULT_SPORTS)
    now = _parse_iso(args.now) if args.now else _dt.datetime.now(_dt.timezone.utc)

    writer = _load_writer()

    # Read the month's spend before spending anything. The meter is the same
    # table sports_odds.php charges to, so the two writers cannot double-count
    # or ignore each other.
    #
    # Fail closed: an unreadable meter used to leave budget=None, which made
    # budget_left() always true -- every /odds call ran with NO monthly cap --
    # and if the DB was still unreachable at write time the credits just spent
    # were never recorded either. Spending is not reversible; a skipped capture
    # is. So a run that cannot read the meter does not spend, unless the caller
    # asks for it explicitly with --ignore-meter (probes only).
    budget = None
    meter_conn = None
    meter_error = None
    if args.ignore_meter:
        _log("credit meter ignored (--ignore-meter): the monthly cap is NOT "
             "enforced and this run's spend is NOT recorded")
    elif not os.environ.get("SPORTS_DB_PASS"):
        meter_error = "SPORTS_DB_PASS is not set, so the credit meter cannot be read"
    else:
        try:
            meter_conn = connect_with_retry(writer)
            budget = {"used": writer.month_credits_used(meter_conn),
                      "limit": args.monthly_budget}
        except Exception as e:  # any meter failure must stop the spend
            meter_error = str(e)
    if meter_error is not None:
        if meter_conn is not None:
            try:
                meter_conn.close()
            except Exception:  # an unusable meter must not mask the verdict
                pass
            meter_conn = None
        _log("credit meter unavailable (%s): refusing to spend un-metered "
             "credits (pass --ignore-meter for a probe)." % meter_error)
        report = _meter_unreadable_report(now, args.look_ahead_minutes, meter_error)
        _emit(report, args.out)
        print("::error title=CREDIT_METER_UNREADABLE::%s; no odds credits were "
              "spent. Restore DB reachability, or pass --ignore-meter for a "
              "probe that is neither capped nor recorded." % meter_error)
        return 5

    report = capture(sports, api_key, now=now,
                     look_ahead_minutes=args.look_ahead_minutes,
                     writer_module=writer, budget=budget)

    rows = report.pop("clv_rows", [])
    written = 0
    # Credits are spent whenever the odds endpoint is polled, even if no CLV
    # rows can be written (pinnacle_missing, no_two_way_main_line). The meter
    # must record that spend regardless of whether rows is non-empty (#2303).
    if args.write and not args.report_only:
        try:
            conn = meter_conn or connect_with_retry(writer)
            try:
                writer.migrate(conn)
                if rows:
                    written = writer.write_clv_rows(conn, rows)
                for sport, n in _credits_by_sport(report):
                    writer.record_credit_use(conn, sport, n)
            finally:
                if conn is not meter_conn:
                    conn.close()
        except Exception as e:
            # The lines were captured and cannot be re-fetched. Keep them, and
            # do not report success: a distinct exit code plus an explicit
            # marker, so the workflow cannot read this as a clean run.
            if meter_conn is not None:
                meter_conn.close()
            kept = preserve_unwritten(rows, e, args.preserve_path,
                                      captured_at=report.get("captured_at_utc", ""))
            report["rows_written"] = 0
            report["mode"] = "write"
            report["preserve"] = {"path": kept, "rows_captured": len(rows),
                                 "error": str(e)}
            _emit(report, args.out)
            print("::error title=CAPTURE_LOST_DB_UNREACHABLE::%d closing leg(s) "
                  "captured but not written (DB unreachable: %s); preserved to %s"
                  % (len(rows), e, kept))
            return 4
    if meter_conn is not None:
        meter_conn.close()
    report["rows_written"] = written
    report["mode"] = "report-only" if args.report_only or not args.write else "write"

    _emit(report, args.out)
    return 0


def _emit(report: Dict[str, Any], out: Optional[str]) -> None:
    """Print the report and, when asked, write it to `out`."""
    text = json.dumps(report, indent=2, default=str)
    print(text)
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text)


if __name__ == "__main__":
    sys.exit(main())
