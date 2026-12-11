#!/usr/bin/env python3
"""Historical S&P 500 constituents, so a point-in-time universe is possible.

Why this exists
---------------
`tools/pit_universe_check.py` used to build its "universe at each entry date"
from `data/cache/hub_scan/`, which only contains symbols that still exist.
That removes *selection by hindsight* but not *delisting bias*: a company that
was in the index in 2008 and went to zero in 2009 simply is not in the panel,
so the surviving names get a survivorship bonus the rule never earned.

This module supplies the missing half: an ex-ante membership rule, plus as much
price history for removed constituents as free sources will give us, and an
explicit measurement of what is still missing.

Source (free, public, citable)
------------------------------
    https://github.com/fja05680/sp500
      "S&P 500 Historical Components & Changes (Updated).csv"  point-in-time
      membership snapshots: one row per change date, the full ticker list.
      "sp500_ticker_start_end.csv"  first/last membership date per ticker.

The snapshots go back to 1996-01-02 and contain delisted tickers (bankruptcy
tickers such as `AAMRQ`, `CQ`), which is the whole point. Membership is
*reconstructed*, not official: the upstream repo says so, and this module
records the source URL + fetch time in `meta.json` so a reader can judge it.

    python3 tools/index_constituents.py --refresh     # (re)download the source CSVs
    python3 tools/index_constituents.py --stats       # membership + price coverage
    python3 tools/index_constituents.py --fetch-prices [--limit N]
    python3 tools/index_constituents.py --fetch-keyed [--limit N] [--sleep S]

Keyed source (delisted names)
-----------------------------
Yahoo serves nothing for a delisted ticker, so the free path stops at ~63% of the
index. Tiingo keeps delisted US equity history behind an API key, which closes
most of that hole. Two hazards shape the implementation:

  * **Ticker recycling.** Tiingo returns every bar filed under a symbol, so
    `AABA` starts in 1996 although Altaba only existed from 2017 (the symbol was
    used by an unrelated earlier listing). Every series is therefore clipped to
    that ticker's index-membership interval from `sp500_ticker_start_end.csv`,
    plus one lookback of slack before the start and nothing after the end. Bars
    outside the interval belong to some other company and cannot rank.
  * **Free-tier budget.** The key is rate limited (50 requests/hour on the free
    tier, 500 unique symbols/month), so the fetch self-throttles and treats a
    429 as "sleep and retry", never as a failed ticker.

A keyed success is recorded with `source: tiingo` in the manifest and written in
the same CSV shape as the Yahoo path, so `load_prices`/`reconcile` do not need to
know which source produced a file.

PAPER ONLY. No capital, no orders.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import io
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

CACHE = os.path.join(ROOT, "data", "cache", "index_constituents")
COMPONENTS = os.path.join(CACHE, "components.csv")
START_END = os.path.join(CACHE, "ticker_start_end.csv")
META = os.path.join(CACHE, "meta.json")
PRICES = os.path.join(CACHE, "prices")
MANIFEST = os.path.join(CACHE, "price_manifest.json")
RENAMES = os.path.join(ROOT, "data", "index_constituents", "ticker_renames.json")
TIINGO_ALIASES = os.path.join(ROOT, "data", "index_constituents",
                              "tiingo_aliases.json")

SOURCE_REPO = "https://github.com/fja05680/sp500"
SOURCE_COMPONENTS = ("https://raw.githubusercontent.com/fja05680/sp500/master/"
                     "S%26P%20500%20Historical%20Components%20%26%20Changes%20(Updated).csv")
SOURCE_START_END = ("https://raw.githubusercontent.com/fja05680/sp500/master/"
                    "sp500_ticker_start_end.csv")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120 Safari/537.36")


def _get(url, timeout=60):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def yahoo_symbol(ticker):
    """Yahoo writes class shares with a dash: BF.B -> BF-B."""
    return ticker.replace(".", "-").upper()


def safe_name(ticker):
    """Filename for a cached price series (keeps the original ticker readable)."""
    return ticker.replace("/", "_").upper()


# --------------------------------------------------------------------------- #
# membership
# --------------------------------------------------------------------------- #
def load_components():
    """[(date, frozenset(tickers))] sorted by date, from the cached CSV."""
    rows = []
    with open(COMPONENTS, newline="") as fh:
        for rec in csv.DictReader(fh):
            d = (rec.get("date") or "").strip()
            tk = (rec.get("tickers") or "").strip()
            if not d or not tk:
                continue
            rows.append((dt.date.fromisoformat(d),
                         frozenset(t.strip().upper() for t in tk.split(",") if t.strip())))
    rows.sort(key=lambda r: r[0])
    return rows


def members_on(date, snapshots=None):
    """The constituent set in force on `date` (last snapshot on/before it)."""
    snaps = snapshots if snapshots is not None else load_components()
    if not snaps:
        return frozenset()
    d = dt.date.fromisoformat(date) if isinstance(date, str) else date
    lo, hi, found = 0, len(snaps) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if snaps[mid][0] <= d:
            found = snaps[mid][1]
            lo = mid + 1
        else:
            hi = mid - 1
    return found or frozenset()


def intervals():
    """{ticker: (start_date, end_date|None)} from the upstream start/end table."""
    out = {}
    if not os.path.exists(START_END):
        return out
    with open(START_END, newline="") as fh:
        for rec in csv.DictReader(fh):
            t = (rec.get("ticker") or "").strip().upper()
            if not t:
                continue
            s = (rec.get("start_date") or "").strip()
            e = (rec.get("end_date") or "").strip()
            out[t] = (dt.date.fromisoformat(s) if s else None,
                      dt.date.fromisoformat(e) if e else None)
    return out


def all_tickers(snapshots=None):
    """Every ticker that appears in any snapshot."""
    snaps = snapshots if snapshots is not None else load_components()
    seen = set()
    for _, members in snaps:
        seen.update(members)
    return sorted(seen)


# --------------------------------------------------------------------------- #
# prices
# --------------------------------------------------------------------------- #
def price_path(ticker):
    return os.path.join(PRICES, "%s_1d.csv" % safe_name(ticker))


def load_manifest():
    if not os.path.exists(MANIFEST):
        return {}
    try:
        with open(MANIFEST) as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_manifest(man):
    os.makedirs(CACHE, exist_ok=True)
    tmp = MANIFEST + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(man, fh, indent=1, sort_keys=True)
    os.replace(tmp, MANIFEST)


KEYED_NAME = "tiingo"
KEYED_URL = "https://api.tiingo.com/tiingo/daily/%s/prices"
# Counted, not guessed: the throttle prints seconds between RECORDS, but a record
# can cost several HTTP requests (an empty answer plus a rename fallback, plus
# retries), so "12 records" said nothing about how much of the hourly allocation
# a run actually spent. Without this number an exhausted budget cannot be
# attributed to the run that spent it.
REQUESTS = {"n": 0}
KEYED_SLACK_DAYS = 400     # one 126-bar lookback plus holidays, before membership start


class MissingKey(RuntimeError):
    """No keyed-source credential in the environment - a config fault, not data."""


class BudgetExhausted(RuntimeError):
    """The keyed source refused service on quota, which is not a data verdict.

    Tiingo reports the hourly allocation as **HTTP 200 with a plain-text body**
    (`Error: You have run over your hourly request allocation...`), not a 429.
    Parsing that as "no bars" wrote ~140 tickers into the manifest as FAILED when
    they were merely unasked, so an error body is now its own exception and the
    batch stops instead of recording a lie.
    """


def _tiingo_rows(ticker, start, end, token, timeout=30):
    """Daily bars for one symbol, or raises. Returns [(date, open, high, low, close)]."""
    import urllib.error
    import urllib.request
    url = "%s?startDate=%s&endDate=%s&format=csv&token=%s" % (
        KEYED_URL % ticker, start.isoformat(), end.isoformat(), token)
    REQUESTS["n"] += 1
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        # 429 is a budget signal, not a data verdict: let the caller back off.
        if e.code == 429:
            raise BudgetExhausted("HTTP 429") from e
        raise RuntimeError("HTTP %d" % e.code) from e
    # A real CSV always opens with the `date,close,...` header. Anything else is a
    # service message, and quota is the only one that comes back as 200.
    head = body.lstrip()[:200]
    # An empty CSV renders as the literal `[]`: that is a real "this symbol has no
    # bars" answer, and it must reach the rename fallback instead of raising.
    if head.strip() in ("[]", ""):
        return []
    if not head.lower().startswith("date,"):
        if "allocation" in head.lower() or "error" in head.lower():
            raise BudgetExhausted(head.strip().replace("\n", " ")[:180])
        raise RuntimeError("unexpected body: %s" % head.strip()[:120])
    rows = []
    for rec in csv.DictReader(io.StringIO(body)):
        try:
            rows.append((dt.date.fromisoformat((rec["date"])[:10]),
                         float(rec["open"]), float(rec["high"]),
                         float(rec["low"]), float(rec["close"])))
        except (KeyError, TypeError, ValueError):
            continue
    # Clip client-side as well: the URL range is a request, not a guarantee, and
    # importing one recycled-ticker bar re-introduces exactly the bias this fixes.
    rows = [r for r in rows if start <= r[0] <= end]
    rows.sort(key=lambda r: r[0])
    return rows


def write_prices(ticker, rows):
    """Persist bars in the exact column shape `load_prices` reads back."""
    os.makedirs(PRICES, exist_ok=True)
    with open(price_path(ticker), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Date", "Open", "High", "Low", "Close"])
        for d, o, h, l, c in rows:
            w.writerow([d.isoformat(), o, h, l, c])


def load_rename_rows():
    """{old_ticker: row} for every row in the rename table, mapped or not.

    The full row is needed because `changed` is the authoritative end of the old
    symbol's life. The membership table has no end date for some renamed tickers
    (PCLN, VIA), and adopting those from the successor without a cutoff copies
    the successor's bars to the present day - a series that never stopped
    trading under a symbol that did.
    """
    if not os.path.exists(RENAMES):
        return {}
    try:
        with open(RENAMES) as fh:
            doc = json.load(fh)
    except Exception:
        return {}
    out = {}
    for rec in doc.get("renames", []):
        old = (rec.get("from") or "").strip().upper()
        if old:
            out.setdefault(old, rec)
    return out


def load_renames():
    """{old_ticker: new_ticker} for SAME-ENTITY ticker changes only.

    A ticker change keeps the price history; an acquisition does not (holders got
    cash or the acquirer's stock), so mapping an acquired name onto the acquirer
    would invent a return that nobody could have earned. `same_entity` is the
    switch: rows with false are deliberately excluded and stay priced-as-missing.
    """
    if not os.path.exists(RENAMES):
        return {}
    try:
        with open(RENAMES) as fh:
            doc = json.load(fh)
    except Exception:
        return {}
    out = {}
    for rec in doc.get("renames", []):
        old = (rec.get("from") or "").strip().upper()
        new = (rec.get("to") or "").strip().upper()
        if not rec.get("same_entity") or not old or not new or old == new:
            continue
        out.setdefault(old, new)
    return out


def load_tiingo_aliases():
    """{dataset_symbol: vendor_symbol} for companies the vendor files elsewhere.

    Tiingo resolves a bare ticker in a global namespace with no exchange
    disambiguation, so a US ticker reassigned abroad silently returns the foreign
    listing's bars - or, more often, an empty CSV that the manifest then records
    as FAILED. `BK` came back as Canadian Banc Corp (TSX) and `MMC` as Mitre
    Mining (ASX), which is how the two heaviest unpriced names in the ranking
    (364 and 360 member-months) looked like delistings while both still trade.

    This is NOT the rename table: a rename changes the symbol of the same listed
    line at a known date, so it needs a cutoff. An alias is the same series filed
    under a different vendor key, so it needs no cutoff - only the membership
    window clip that every keyed fetch already applies.
    """
    if not os.path.exists(TIINGO_ALIASES):
        return {}
    try:
        with open(TIINGO_ALIASES) as fh:
            doc = json.load(fh)
    except Exception:
        return {}
    out = {}
    for rec in doc.get("aliases", []):
        sym = (rec.get("symbol") or "").strip().upper()
        vendor = (rec.get("tiingo") or "").strip().upper()
        if sym and vendor and sym != vendor:
            out.setdefault(sym, vendor)
    return out


def membership_window(ticker, iv=None):
    """(start, end) a series may cover: index membership ± slack, no post-exit bars."""
    table = iv if iv is not None else intervals()
    start, end = table.get(ticker.upper(), (None, None))
    lo = (start - dt.timedelta(days=KEYED_SLACK_DAYS)) if start else dt.date(1996, 1, 2)
    hi = end or dt.date.today()
    return lo, hi


def fetch_one_keyed(ticker, token=None, retries=3, backoff=90, iv=None):
    """Price one ticker from the keyed source, clipped to its membership window."""
    token = token or os.environ.get("TIINGO_API_KEY")
    if not token:
        return {"status": "NOKEY", "source": KEYED_NAME,
                "reason": "TIINGO_API_KEY not set in this environment",
                "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    lo, hi = membership_window(ticker, iv)
    # A renamed entity keeps its history under the new symbol, so the old symbol
    # is priced from the new one - still clipped to the OLD ticker's window, so a
    # successor that kept trading after the index exit contributes nothing extra.
    sym = load_tiingo_aliases().get(ticker, ticker)
    aliased = sym != ticker
    last = None
    for attempt in range(retries + 1):
        try:
            rows = _tiingo_rows(sym, lo, hi, token) if token else []
            if not token:
                last = "no TIINGO_API_KEY in env"
            elif not rows:
                last = "no bars served for this symbol"
                # A rename fallback is only meaningful when the symbol asked was
                # the dataset's own; an alias already names the surviving line.
                ren = load_renames().get(ticker) if (not aliased and sym == ticker) else None
                if ren:
                    # One extra request, and only once: the mapped symbol must not
                    # map again or the retry budget is spent re-asking the same URL.
                    sym, last = ren, "no bars served for %s" % ticker
                    time.sleep(1.0)
                    continue
                # A valid empty CSV is an ANSWER, not a transient failure. Retrying
                # it up to `retries` was the hourly-quota sink: the ranked queue's
                # head is dominated by long-tenured dead names, each cost 3 requests
                # (3 attempts at an empty answer), and ~15 of them is exactly the
                # 50-request allocation - which is why runs logged "15/40 (0 OK)".
                return {"status": "FAILED", "source": KEYED_NAME, "reason": last,
                        "window": [lo.isoformat(), hi.isoformat()],
                        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
            else:
                write_prices(ticker, rows)
                rec = {"status": "OK", "source": KEYED_NAME, "rows": len(rows),
                       "first": rows[0][0].isoformat(), "last": rows[-1][0].isoformat(),
                       "window": [lo.isoformat(), hi.isoformat()],
                       "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
                if sym != ticker:
                    rec["mapped_to"] = sym
                    if aliased:
                        rec["alias"] = True
                return rec
        except BudgetExhausted as e:
            # Do not record a status: the ticker was never asked. The caller stops.
            return {"status": "BUDGET", "source": KEYED_NAME, "reason": str(e)[:180],
                    "window": [lo.isoformat(), hi.isoformat()],
                    "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        except MissingKey:
            # A cron job runs with an empty environment: finding the key absent is a
            # CONFIGURATION failure, and writing FAILED for the ticker would convert
            # it into a fake data verdict (this is how 40 names were nearly marked).
            return {"status": "NOKEY", "source": KEYED_NAME,
                    "reason": "TIINGO_API_KEY not set in this environment",
                    "window": [lo.isoformat(), hi.isoformat()],
                    "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        except Exception as e:  # noqa: BLE001 - network failures are data
            last = "%s: %s" % (type(e).__name__, str(e)[:120])
            if "429" in str(e) and attempt < retries:
                time.sleep(backoff * (attempt + 1))   # hourly budget: wait it out
                continue
        if attempt < retries:
            time.sleep(2.0 * (attempt + 1))
    return {"status": "FAILED", "source": KEYED_NAME, "reason": last,
            "window": [lo.isoformat(), hi.isoformat()],
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


def settled_failed(manifest=None):
    """Records the keyed source has ALREADY answered with no bars.

    These are not open questions. Re-asking them every hour is not free: the
    ranked queue is rebuilt from the same weights each run, so a head full of
    settled names spends the allocation before the queue reaches anything new,
    and the run stops on budget having learned nothing. A settled record is only
    re-asked explicitly (`--retry-failed`) or when the symbol changes.
    """
    man = manifest if manifest is not None else load_manifest()
    return {t for t, r in man.items()
            if (r or {}).get("status") == "FAILED"
            and (r or {}).get("source") == KEYED_NAME}


def unpriced_ranked(snapshots=None, manifest=None):
    """Unpriced ex-members ordered by how much coverage pricing them restores.

    Weight = month-ends on which the ticker was an index member AND had no price
    series. The queue was alphabetical, which is arbitrary: a name that was a
    member for 350 month-ends is worth 350x one that sat in the index for a
    quarter, and the free tier answers ~40 names an hour, so order IS the
    allocation policy. Calendar month-ends are used rather than the trading
    calendar - only the ORDER comes from this, and the two bases rank alike.

    Returns [(ticker, weight)] high first.
    """
    snaps = snapshots if snapshots is not None else load_components()
    man = manifest if manifest is not None else load_manifest()
    if not snaps:
        return []
    priced = {t for t, r in man.items() if r.get("status") == "OK"}
    current = set(snaps[-1][1])
    ever = {t for _, members in snaps for t in members}
    missing = {t for t in ever if t not in current and t not in priced}
    if not missing:
        return []
    weight = dict.fromkeys(missing, 0)
    y, mo = snaps[0][0].year, snaps[0][0].month
    end = min(snaps[-1][0], dt.date.today())
    while (y, mo) <= (end.year, end.month):
        m = dt.date(y, mo, calendar.monthrange(y, mo)[1])
        for t in members_on(m, snaps) & missing:
            weight[t] += 1
        y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    return sorted(weight.items(), key=lambda kv: (-kv[1], kv[0]))


def stale_failed(manifest=None):
    """Ex-members whose FAILED verdict predates the keyed source.

    The retired yfinance fetcher wrote `no rows (likely delisted)` for every
    symbol it could not serve - including symbols the keyed source serves fine
    (BK, MMC, GPS and TMK were all filed that way, and three of the four priced
    fully once they were asked under the right symbol). Absence of a `source`
    field is the tell: a keyed attempt always records the source that answered,
    so a FAILED record with no source is a stale verdict, not a data fact.
    """
    man = manifest if manifest is not None else load_manifest()
    return sorted(t for t, r in man.items()
                  if (r or {}).get("status") == "FAILED" and "source" not in (r or {}))


def stale_failed_ranked(n=None, manifest=None, snapshots=None):
    """Stale failures ordered by unpriced member-months, largest block first.

    Requeueing 276 names alphabetically spends the first hours of quota on
    names that sat in the index for a quarter. The weight makes the order an
    allocation policy: a long-tenured ex-member restores far more months.
    Names that are still index members (no removal on record) have no weight in
    `unpriced_ranked`, so they follow the ranked ones alphabetically rather than
    dropping out of the queue.
    """
    man = manifest if manifest is not None else load_manifest()
    stale = stale_failed(man)
    rank = {t: i for i, (t, _w) in
            enumerate(unpriced_ranked(snapshots=snapshots, manifest=man))}
    ordered = sorted(stale, key=lambda t: (rank.get(t, 10 ** 6), t))
    return ordered[:n] if n is not None else ordered


def adopt_local_renames(manifest=None, iv=None):
    """Price a renamed ex-member from its successor's CACHED series - no request.

    A ticker change keeps the history, so when the successor is already in the
    cache the old symbol can be rebuilt locally: clip the successor's bars to the
    old symbol's membership window and write them under the old ticker. This is
    the same mapping `--fetch-keyed` applies as a fallback, minus the request, so
    it costs no quota - which matters when the hourly allocation is exhausted and
    the alternative is another hour of dark months.

    Only `load_renames()` rows qualify (same_entity=true). An acquisition mapping
    is never adopted: substituting the acquirer's series invents a return nobody
    could have earned.

    Returns {old: (new, rows)} for what was reconstructed.
    """
    man = manifest if manifest is not None else load_manifest()
    iv = iv if iv is not None else intervals()
    table = load_rename_rows()
    done = {}
    for old, new in sorted(load_renames().items()):
        if (man.get(old) or {}).get("status") == "OK":
            continue
        if (man.get(new) or {}).get("status") != "OK":
            continue
        bars = load_prices(new) or []
        lo, hi = membership_window(old, iv)
        # The old symbol died on the change date. Where the membership table has
        # no end date, or a later one, the rename date is the honest cutoff.
        ch = (table.get(old) or {}).get("changed")
        if ch:
            hi = min(hi, dt.date.fromisoformat(ch))
        rows = [r for r in bars if lo <= r[0] <= hi]
        if not rows:
            # A successor whose own history starts after the old symbol left the
            # index (CBS -> PARA) contributes nothing; say so instead of writing
            # an empty file that would look like a data verdict.
            print("  %s -> %s: 0 bars inside %s..%s, skipped" % (old, new, lo, hi))
            continue
        write_prices(old, rows)
        man[old] = {"status": "OK", "source": "local_copy", "mapped_to": new,
                    "rows": len(rows), "first": rows[0][0].isoformat(),
                    "last": rows[-1][0].isoformat(),
                    "window": [lo.isoformat(), hi.isoformat()],
                    "reason": ("successor %s was already cached; clipped to the old "
                               "symbol's membership window" % new),
                    "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        done[old] = (new, len(rows))
        print("  %s <- %s: %d bars %s..%s" % (old, new, len(rows),
                                              rows[0][0], rows[-1][0]))
    save_manifest(man)
    return done


def fetch_prices_keyed(limit=None, sleep=75, retries=2, tickers=None,
                       retry_failed=False):
    """Fill the unpriced ex-members from the keyed source, throttled.

    Serial by design: the free tier bills per unique symbol per month, and a
    parallel run that trips the hourly cap would burn the retries on 429s.
    """
    man = load_manifest()
    pool = tickers if tickers is not None else all_tickers()
    todo = [t for t in pool if man.get(t, {}).get("status") != "OK"]
    settled = settled_failed(man)
    if not retry_failed:
        keep = [t for t in todo if t not in settled]
        if len(keep) != len(todo):
            print("skipping %d record(s) the keyed source already answered with no "
                  "bars (--retry-failed re-asks them)" % (len(todo) - len(keep)), flush=True)
        todo = keep
    if limit:
        todo = todo[:limit]
    iv = intervals()
    REQUESTS["n"] = 0
    print("%d candidates, %d KEYED OK already, %d to fetch" % (
        len(pool), sum(1 for t in pool if man.get(t, {}).get("status") == "OK"), len(todo)))
    done = ok = 0
    for t in todo:
        rec = fetch_one_keyed(t, retries=retries, iv=iv)
        if rec.get("status") in ("BUDGET", "NOKEY"):
            save_manifest(man)
            why = ("out of hourly quota" if rec["status"] == "BUDGET"
                   else "has no TIINGO_API_KEY in its environment (cron runs empty - "
                        "source the key file in the crontab line)")
            print("STOP: keyed source %s after %d/%d (%d OK, %d HTTP request(s)). "
                  "No record written for %s; fix the cause and re-run."
                  % (why, done, len(todo), ok, REQUESTS["n"], t), flush=True)
            return man
        man[t] = rec
        done += 1
        ok += rec.get("status") == "OK"
        if done % 5 == 0 or done == len(todo):
            save_manifest(man)
            print("  %d/%d (%d OK) last=%s %s" % (
                done, len(todo), ok, t, "OK" if rec.get("status") == "OK" else rec.get("reason")),
                flush=True)
        if done < len(todo):
            time.sleep(sleep)
    save_manifest(man)
    print("done: %d record(s), %d OK, %d HTTP request(s)" % (done, ok, REQUESTS["n"]))
    return man


def fetch_one(ticker, retries=2):
    """Download one ticker's full daily history. Returns a manifest record."""
    import yfinance as yf
    last = None
    for attempt in range(retries + 1):
        try:
            d = yf.download(yahoo_symbol(ticker), period="max", interval="1d",
                            progress=False, auto_adjust=False, threads=False)
            if d is not None and len(d):
                if hasattr(d.columns, "nlevels") and d.columns.nlevels > 1:
                    d.columns = [c[0] for c in d.columns]
                # The index carries the dates. Without this the CSV is a headerless
                # wall of quote columns and every cached series is unusable.
                d = d.reset_index()
                d.columns = [str(c) for c in d.columns]
                if "Date" not in d.columns:
                    raise RuntimeError("no Date column after reset_index: %s"
                                       % list(d.columns))
                os.makedirs(PRICES, exist_ok=True)
                d.to_csv(price_path(ticker), index=False)
                return {"status": "OK", "rows": int(len(d)),
                        "first": str(d.index.min().date()), "last": str(d.index.max().date()),
                        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
            last = "no rows (likely delisted)"
        except Exception as e:  # noqa: BLE001 - network failures are data, not crashes
            last = "%s: %s" % (type(e).__name__, str(e)[:120])
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    # A failed *re-fetch* must not erase data we already hold: rate limits come and
    # go, the cached series does not. Recover the record from the file instead.
    if file_has_dates(ticker):
        bars = load_prices(ticker) or []
        return {"status": "OK", "rows": len(bars),
                "first": str(bars[0][0]) if bars else None,
                "last": str(bars[-1][0]) if bars else None,
                "recovered": True, "reason": last,
                "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    return {"status": "FAILED", "reason": last,
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


def file_has_dates(ticker):
    """True when the cached price CSV starts with a header containing Date."""
    try:
        with open(price_path(ticker)) as fh:
            return "Date" in fh.readline()
    except OSError:
        return False


def fetch_prices(limit=None, workers=4):
    tickers = all_tickers()
    man = load_manifest()
    # An OK record whose file has no Date column is a broken cache entry, not a
    # success: re-fetch it instead of trusting the manifest.
    todo = [t for t in tickers
            if man.get(t, {}).get("status") != "FAILED"
            and not (man.get(t, {}).get("status") == "OK" and file_has_dates(t))]
    if limit:
        todo = todo[:limit]
    print("%d tickers total, %d to fetch (%d cached OK, %d cached FAILED)" % (
        len(tickers), len(todo),
        sum(1 for t in tickers if man.get(t, {}).get("status") == "OK"),
        sum(1 for t in tickers if man.get(t, {}).get("status") == "FAILED")))
    from concurrent.futures import ThreadPoolExecutor, as_completed
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fetch_one, t): t for t in todo}
        for f in as_completed(futs):
            t = futs[f]
            man[t] = f.result()
            done += 1
            if done % 25 == 0 or done == len(todo):
                save_manifest(man)
                ok = sum(1 for v in man.values() if v.get("status") == "OK")
                print("  %d/%d fetched (%d OK so far)" % (done, len(todo), ok), flush=True)
    save_manifest(man)
    return man


def load_prices(ticker):
    """Cached daily bars for a ticker as [(date, open, close, low, high)]."""
    p = price_path(ticker)
    if not os.path.exists(p):
        return None
    out = []
    with open(p, newline="") as fh:
        if "Date" not in (fh.readline() or ""):
            return None          # undated cache entry: unusable, never count it
        fh.seek(0)
        for rec in csv.DictReader(fh):
            try:
                d = dt.date.fromisoformat((rec.get("Date") or "")[:10])
                out.append((d, float(rec["Open"]), float(rec["Close"]),
                            float(rec["Low"]), float(rec["High"])))
            except (KeyError, TypeError, ValueError):
                continue
    out.sort(key=lambda r: r[0])
    return out or None


def reconcile(write=True):
    """Make the manifest agree with the files on disk.

    The source of truth is the cached series, not the last fetch attempt: a run
    that dies on a 429 must not turn 700 good files into "FAILED".
    """
    man = load_manifest()
    fixed = 0
    for t in all_tickers():
        if not file_has_dates(t):
            continue
        rec = man.setdefault(t, {})
        if rec.get("status") == "OK":
            continue
        bars = load_prices(t) or []
        rec.update(status="OK", rows=len(bars),
                   first=str(bars[0][0]) if bars else None,
                   last=str(bars[-1][0]) if bars else None,
                   recovered=True)
        fixed += 1
    if write:
        save_manifest(man)
    print("reconciled %d records from the cached files" % fixed)
    return man


def coverage():
    """How much of each snapshot's membership we can actually price."""
    snaps = load_components()
    man = load_manifest()
    have = {t for t, m in man.items() if m.get("status") == "OK"}
    rows = []
    for d, members in snaps:
        n = len(members)
        rows.append((d, n, len(members & have), round(100.0 * len(members & have) / n, 1) if n else 0.0))
    return rows


def stats():
    snaps = load_components()
    tickers = all_tickers(snaps)
    man = load_manifest()
    have = {t for t, m in man.items() if m.get("status") == "OK"}
    cov = coverage()
    pcts = sorted(c[3] for c in cov)
    print("source: %s (fetched %s)" % (SOURCE_REPO, _meta().get("fetched_at", "never")))
    print("snapshots: %d  %s -> %s" % (len(snaps), snaps[0][0] if snaps else "-",
                                      snaps[-1][0] if snaps else "-"))
    print("unique tickers: %d · priced OK: %d · failed: %d" % (
        len(tickers), len(have), sum(1 for t in tickers if man.get(t, {}).get("status") == "FAILED")))
    if pcts:
        print("snapshot coverage: min %.1f%% · median %.1f%% · max %.1f%%" % (
            pcts[0], pcts[len(pcts) // 2], pcts[-1]))
    print("latest snapshot: %d members, %d priced (%.1f%%)" % (
        cov[-1][1], cov[-1][2], cov[-1][3]) if cov else "no snapshots")


def _meta():
    if not os.path.exists(META):
        return {}
    try:
        with open(META) as fh:
            return json.load(fh)
    except Exception:
        return {}


def refresh():
    """Download both source CSVs and record provenance."""
    os.makedirs(CACHE, exist_ok=True)
    comp = _get(SOURCE_COMPONENTS)
    se = _get(SOURCE_START_END)
    # Validate before replacing the cache: a truncated download must not pass.
    rows = list(csv.DictReader(io.StringIO(comp.decode("utf-8", "replace"))))
    if len(rows) < 2000 or "tickers" not in (rows[0] if rows else {}):
        raise SystemExit("components.csv looks wrong (%d rows, keys %s)" % (
            len(rows), list(rows[0].keys()) if rows else []))
    for name, payload in ((COMPONENTS, comp), (START_END, se)):
        tmp = name + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(payload)
        os.replace(tmp, name)
    snaps = load_components()
    meta = {"source_repo": SOURCE_REPO,
            "source_components": SOURCE_COMPONENTS,
            "source_start_end": SOURCE_START_END,
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "snapshots": len(snaps),
            "first_snapshot": str(snaps[0][0]) if snaps else None,
            "last_snapshot": str(snaps[-1][0]) if snaps else None,
            "unique_tickers": len(all_tickers(snaps)),
            "caveat": ("Membership is reconstructed from public change records, not "
                       "official S&P data. Price history for removed constituents is "
                       "whatever free sources still serve; coverage is measured, and a "
                       "missing price is delisting bias that remains.")}
    with open(META, "w") as fh:
        json.dump(meta, fh, indent=1)
    print("refreshed: %d snapshots %s -> %s, %d unique tickers" % (
        meta["snapshots"], meta["first_snapshot"], meta["last_snapshot"],
        meta["unique_tickers"]))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download the source CSVs")
    ap.add_argument("--stats", action="store_true", help="membership + price coverage")
    ap.add_argument("--fetch-prices", action="store_true", help="download missing price history")
    ap.add_argument("--reconcile", action="store_true",
                    help="rebuild the price manifest from the cached files")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--fetch-keyed", action="store_true",
                    help="fill unpriced ex-members from the keyed source (Tiingo)")
    ap.add_argument("--sleep", type=float, default=75.0,
                    help="seconds between keyed requests (free tier: ~50/hour)")
    ap.add_argument("--tickers", default=None,
                    help="with --fetch-keyed: comma-separated tickers to fetch first "
                         "instead of the alphabetical head of the queue (a named set "
                         "such as the acquisitions cannot be reached that way, and "
                         "waiting for the queue to walk to them burns a day of quota)")
    ap.add_argument("--adopt-renames", action="store_true",
                    help="price renamed ex-members from their successor's CACHED "
                         "series (same_entity renames only, no requests, no quota)")
    ap.add_argument("--ranked", type=int, default=None,
                    help="with --fetch-keyed: take the next N from the queue ORDERED "
                         "by unpriced member-months instead of the alphabetical head "
                         "(see unpriced_ranked)")
    ap.add_argument("--retry-failed", action="store_true",
                    help="with --fetch-keyed: re-ask records the keyed source has "
                         "already answered with no bars (they are skipped by default: "
                         "re-asking them every hour is what starved the queue head)")
    ap.add_argument("--stale-failed", type=int, default=None, metavar="N",
                    help="with --fetch-keyed: requeue N records whose FAILED status "
                         "came from the retired yfinance fetcher (no 'source' field) "
                         "instead of trusting a verdict issued before the keyed "
                         "source was ever asked; ordered by member-months")
    ap.add_argument("--only-missing", action="store_true",
                    help="with --fetch-keyed, restrict to tickers with no cached series",
                    default=True)
    a = ap.parse_args()
    if a.refresh:
        return refresh()
    if a.reconcile:
        reconcile()
        return 0
    if a.adopt_renames:
        done = adopt_local_renames()
        print("%d renamed ex-members reconstructed locally" % len(done))
        return 0
    if a.fetch_keyed:
        named = [t.strip().upper() for t in (a.tickers or "").split(",") if t.strip()]
        if not named and a.stale_failed is not None:
            named = stale_failed_ranked(a.stale_failed)
            print("stale-failed queue: %d of %d yfinance-era FAILED record(s), largest "
                  "block first" % (len(named), len(stale_failed())), flush=True)
            if named:
                print("  queue: %s%s" % (
                    ", ".join(named[:8]), " ..." if len(named) > 8 else ""), flush=True)
        if not named and a.ranked:
            # An explicit --tickers list always wins: it encodes a judgement about
            # what matters (e.g. a specific rename) that a weight cannot.
            order = [t for t, _w in unpriced_ranked()]
            settled = set() if a.retry_failed else settled_failed()
            fresh = [t for t in order if t not in settled]
            if len(fresh) != len(order):
                print("%d settled failure(s) skipped - the queue now starts at a name "
                      "the keyed source has not already answered" % (len(order) - len(fresh)),
                      flush=True)
            named = fresh[:a.ranked]
            if named:
                print("ranked queue: %s%s" % (
                    ", ".join(named[:8]), " ..." if len(named) > 8 else ""), flush=True)
        fetch_prices_keyed(limit=a.limit, sleep=a.sleep, tickers=named or None,
                           retry_failed=a.retry_failed)
        return 0
    if a.fetch_prices:
        fetch_prices(limit=a.limit, workers=a.workers)
        return 0
    stats()
    return 0


if __name__ == "__main__":
    sys.exit(main())
