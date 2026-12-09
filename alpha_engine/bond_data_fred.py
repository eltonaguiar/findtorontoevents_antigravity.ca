"""
BOND Asset-Class Data — FRED Integration
=========================================
Fills the BOND data desert (n=12 resolved trades) by pulling Treasury yields,
yield-curve spreads, TIPS breakevens, and credit spreads from the St. Louis
Fed (FRED) API.

Primary backend:
    fredapi.Fred(api_key=$FRED_API_KEY)

<<<<<<< HEAD
Fallback (no key required, rate-limited):
    pandas_datareader.data.DataReader(series, 'fred', start, end)
=======
Fallbacks (no key required):
    keyless public mirrors — the primary agencies publish the same three
    net-liquidity inputs (WALCL, RRPONTSYD, WTREGEN) without a key and from
    hosts that are reachable where fred.stlouisfed.org is not (see the
    "Keyless public mirrors" section below), then fredgraph.csv.
>>>>>>> origin/main

Results are cached to disk under alpha_engine/data/fred_cache/ to avoid
re-hitting the API. Cache TTL defaults to 24h; override via `max_age_hours`.

Curated BOND series (see FRED_SERIES dict below):
    DGS2, DGS10, DGS30      — 2/10/30Y Treasury par yields
    T10Y2Y, T10Y3M          — yield-curve spreads (recession signals)
    T10YIE, T5YIE, T5YIFR   — 10Y/5Y/5y5y forward inflation breakevens
    BAMLH0A0HYM2            — ICE BofA US HY option-adjusted spread
    BAMLC0A0CM              — ICE BofA US IG corporate OAS

Usage:
    from alpha_engine.bond_data_fred import fetch_fred_series
    df = fetch_fred_series("DGS10", "2025-04-20", "2026-04-20")

    # Or the bulk helper for strategy research:
    from alpha_engine.bond_data_fred import fetch_bond_bundle
    bundle = fetch_bond_bundle(lookback_days=365)
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# Curated BOND FRED series
# -----------------------------------------------------------------------------
FRED_SERIES: dict[str, dict] = {
    # Treasury par yields (daily, %)
    "DGS2":          {"desc": "2-Year Treasury Constant Maturity Yield",  "unit": "pct"},
    "DGS10":         {"desc": "10-Year Treasury Constant Maturity Yield", "unit": "pct"},
    "DGS30":         {"desc": "30-Year Treasury Constant Maturity Yield", "unit": "pct"},
    # Yield-curve spreads (daily, pp)
    "T10Y2Y":        {"desc": "10Y - 2Y Treasury Spread",  "unit": "pp"},
    "T10Y3M":        {"desc": "10Y - 3M Treasury Spread",  "unit": "pp"},
    # Inflation breakevens (daily, %)
    "T10YIE":        {"desc": "10Y Breakeven Inflation",    "unit": "pct"},
    "T5YIE":         {"desc": "5Y Breakeven Inflation",     "unit": "pct"},
    "T5YIFR":        {"desc": "5y5y Forward Breakeven",     "unit": "pct"},
    # Credit spreads (daily, pp)
    "BAMLH0A0HYM2":  {"desc": "ICE BofA US HY OAS",         "unit": "pp"},
    "BAMLC0A0CM":    {"desc": "ICE BofA US IG Corp OAS",    "unit": "pp"},
}

# -----------------------------------------------------------------------------
# Cache
# -----------------------------------------------------------------------------
_MODULE_DIR = Path(__file__).resolve().parent
CACHE_DIR = _MODULE_DIR / "data" / "fred_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_MAX_AGE_HOURS = 24

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# Per-backend budgets. The keyed JSON API normally answers in <2s, so a short
# cap is enough; the keyless fredgraph.csv endpoint is the only backend that
# works without a key and is regularly slow from CI egress, so it gets its own
# (larger) budget. Override independently via env.
DEFAULT_API_TIMEOUT_S = 30.0
DEFAULT_CSV_TIMEOUT_S = 90.0
# First keyless probe of a run is cheap on purpose: if fredgraph.csv is
# unreachable we want to learn that in seconds, not by paying the full budget
# once per series (6 series x 90s = 9 minutes of dead wall-clock).
<<<<<<< HEAD
DEFAULT_CSV_PROBE_TIMEOUT_S = 10.0
=======
DEFAULT_CSV_PROBE_TIMEOUT_S = 8.0
# A probe timeout is ambiguous: it means either "host unreachable" (skip the
# run cheaply) or "CI egress is slower than the probe" (workable, just slow).
# 2026-12-09 scheduled run 48203008737: the 8s probe timed out from Actions
# egress while the same fetch takes ~1.7s elsewhere, so the whole run lost the
# keyless backend even though it was reachable. A timed-out probe therefore
# earns exactly ONE retry per run with this bounded budget; a slow-but-alive
# endpoint then serves every remaining series, and an unreachable one still
# costs ~8s + ~30s instead of 6 x 90s. Tunable from the workflow.
DEFAULT_CSV_PROBE_RETRY_TIMEOUT_S = 30.0
>>>>>>> origin/main

# Per-process (== per CI run) circuit state. A failing FRED backend must not be
# re-tried for every series: measured 2026-12-08, both keyed backends were dead
# (empty FRED_API_KEY -> HTTP 400) and fredgraph.csv timed out, so the fallback
# chain burned 6 x 30s per run to return nothing.
_RUN_STATE: dict = {
    "key_warning_logged": False,
<<<<<<< HEAD
    "csv_dead": False,
    "csv_dead_reason": "",
    "csv_ok": False,
    "fetch_failure_logged": False,
=======
    "keyed_dead": False,
    "keyed_dead_reason": "",
    "csv_dead": False,
    "csv_dead_reason": "",
    "csv_ok": False,
    # Number of short-probe timeouts so far this run (non-definitive).
    "csv_probe_timeouts": 0,
    # True once the single longer retry has been attempted.
    "csv_retry_used": False,
    # Budget that has actually produced rows — later series reuse it so a
    # slow-but-alive endpoint is not re-probed at the short budget.
    "csv_budget_floor": 0.0,
    "fetch_failure_logged": False,
    # Keyless-mirror circuit state, per host: {host: reason}. One dead host
    # costs one probe per run, not one per series.
    "mirror_dead": {},
    # Parsed H.4.1 release, shared by WALCL and WTREGEN (one HTTP fetch).
    "h41_cache": {},
>>>>>>> origin/main
}


def reset_run_state() -> None:
    """Clear the per-run circuit state (tests / long-lived processes)."""
<<<<<<< HEAD
    _RUN_STATE.update(key_warning_logged=False, csv_dead=False,
                      csv_dead_reason="", csv_ok=False,
                      fetch_failure_logged=False)
=======
    _RUN_STATE.update(key_warning_logged=False, keyed_dead=False,
                      keyed_dead_reason="", csv_dead=False,
                      csv_dead_reason="", csv_ok=False,
                      csv_probe_timeouts=0, csv_retry_used=False,
                      csv_budget_floor=0.0,
                      fetch_failure_logged=False,
                      mirror_dead={}, h41_cache={})
>>>>>>> origin/main


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except (TypeError, ValueError):
        return default

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======

def _csv_retry_budget(full_timeout: float, probe_timeout: float) -> float:
    """Budget for the single longer fredgraph.csv retry of a run."""
    retry = _env_float("FRED_CSV_PROBE_RETRY_TIMEOUT_S",
                       DEFAULT_CSV_PROBE_RETRY_TIMEOUT_S)
    return max(min(float(full_timeout), retry), float(probe_timeout))


def _csv_budget_for_call(capped_timeout: float, full_timeout: float,
                         probe_timeout: float) -> float:
    """Pick this call's ``fredgraph.csv`` budget.

    - first call of a run: the short probe, so an unreachable host costs
      seconds instead of 6 x 90s;
    - after a probe *timeout*: the single longer retry, bounded by
      ``FRED_CSV_PROBE_RETRY_TIMEOUT_S``. A timeout is not evidence of a dead
      endpoint — CI egress can exceed the probe — so it must not condemn the
      whole run;
    - once the endpoint has answered: at least the budget that worked.

    ``capped_timeout`` honours ``max_backend_timeout_s`` (the scan-time
    consumers' 10s per-request ceiling). Only the retry may exceed that
    ceiling: it is the once-per-run escape hatch, and the ceiling would
    otherwise make recovery impossible.
    """
    if _RUN_STATE["csv_ok"]:
        return max(float(_RUN_STATE["csv_budget_floor"]), float(capped_timeout))
    if _RUN_STATE["csv_probe_timeouts"] and not _RUN_STATE["csv_retry_used"]:
        return _csv_retry_budget(full_timeout, probe_timeout)
    return min(float(full_timeout), float(probe_timeout))


def _module_available(name: str) -> bool:
    """True when an optional backend dependency is importable.

    Checked once per call instead of letting the import raise per series —
    that is exactly the `module_not_found: fredapi` noise the tracker counted.
    """
    import importlib.util
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False

>>>>>>> origin/main

def _cache_path(series_id: str, start: str, end: str) -> Path:
    key = hashlib.md5(f"{series_id}|{start}|{end}".encode()).hexdigest()[:16]
    return CACHE_DIR / f"{series_id}_{key}.json"


def _cache_read(path: Path, max_age_hours: float) -> Optional[list]:
    if not path.exists():
        return None
    age_h = (time.time() - path.stat().st_mtime) / 3600
    if age_h > max_age_hours:
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _cache_write(path: Path, rows: list) -> None:
    try:
        path.write_text(json.dumps(rows))
    except Exception as e:
        logger.warning("cache write failed for %s: %s", path.name, e)


# -----------------------------------------------------------------------------
# Backends
# -----------------------------------------------------------------------------
def _call_with_timeout(fn, args, timeout_s: float):
    """Run ``fn(*args)`` with a hard wall-clock timeout (cross-platform).

    A daemon worker thread + ``join(timeout)`` so a hung FRED backend cannot
    block a CI run for minutes — alpha-engine-bond.yml documents a past 10-min
    FRED stall that got FRED disabled entirely. ``signal.alarm`` is Unix-only
    and unusable on the Windows dev box, hence the thread approach. The
    orphaned thread is daemonized so it cannot keep the process alive.
    """
    import threading

    box: dict = {}

    def _worker() -> None:
        try:
            box["value"] = fn(*args)
        except Exception as e:  # noqa: BLE001 — re-raised on the caller thread
            box["error"] = e

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        raise TimeoutError(f"FRED backend exceeded {timeout_s:.0f}s timeout")
    if "error" in box:
        raise box["error"]
    return box.get("value", [])


def _fetch_via_fredapi(series_id: str, start: str, end: str) -> list[dict]:
    from fredapi import Fred
    api_key = os.environ.get("FRED_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("FRED_API_KEY not set")
    fred = Fred(api_key=api_key)
    s = fred.get_series(series_id, observation_start=start, observation_end=end)
    rows = []
    for date, val in s.items():
        try:
            v = float(val)
        except (TypeError, ValueError):
            continue
        if v != v:  # NaN
            continue
        rows.append({"date": date.strftime("%Y-%m-%d"), "value": v})
    return rows


def _fetch_via_pdr(series_id: str, start: str, end: str) -> list[dict]:
    """Fallback: pandas_datareader (no API key required, rate-limited).

    pandas_datareader 0.10.0 is incompatible with pandas >= 3.0 because
    pandas tightened `deprecate_kwarg` argument validation. We monkeypatch
    it to a passthrough decorator before importing pandas_datareader.
    """
    import sys
    import pandas.util._decorators as _pdd
    if not getattr(_pdd, "_bondfred_patched", False):
        def _passthrough(old_arg_name, new_arg_name=None,
                         mapping=None, stacklevel=2):
            def decorator(func):
                return func
            return decorator
        _pdd.deprecate_kwarg = _passthrough
        _pdd._bondfred_patched = True
        for k in list(sys.modules):
            if k.startswith("pandas_datareader"):
                del sys.modules[k]
    from pandas_datareader import data as pdr
    df = pdr.DataReader(series_id, "fred", start, end)
    rows = []
    col = df.columns[0]
    for idx, val in df[col].items():
        try:
            v = float(val)
        except (TypeError, ValueError):
            continue
        if v != v:
            continue
        rows.append({"date": idx.strftime("%Y-%m-%d"), "value": v})
    return rows


def _fetch_via_fred_json(series_id: str, start: str, end: str) -> list[dict]:
    """Direct FRED JSON API (api.stlouisfed.org/fred/series/observations).

    Uses FRED_API_KEY from env. This is the fastest, most reliable backend;
    added 2026-05-18 because fredapi/pandas_datareader are not always installed
    and fredgraph_csv times out on Windows hosts.
    """
    import urllib.request as _urlreq
    api_key = os.environ.get("FRED_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("FRED_API_KEY not set")
    url = (
        f"https://api.stlouisfed.org/fred/series/observations"
        f"?series_id={series_id}&api_key={api_key}&file_type=json"
        f"&observation_start={start}&observation_end={end}&sort_order=asc"
    )
    req = _urlreq.Request(url, headers={"User-Agent": "bond_data_fred/1.0"})
    with _urlreq.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    rows = []
    for obs in data.get("observations", []):
        val_str = obs.get("value", "")
        if val_str in (".", "", "NA"):
            continue
        try:
            rows.append({"date": obs["date"], "value": float(val_str)})
        except (ValueError, KeyError):
            continue
    return rows


def _fetch_via_fredgraph_csv(series_id: str, start: str, end: str) -> list[dict]:
    """Last-resort fallback: public fredgraph.csv endpoint (no key required).

    This is the same endpoint fred.stlouisfed.org/graph uses for CSV export.
    """
    import csv
    import io
    import urllib.request

    url = (f"https://fred.stlouisfed.org/graph/fredgraph.csv"
           f"?id={series_id}&cosd={start}&coed={end}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        text = resp.read().decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        return []
    # Header is either ["DATE", series_id] or ["observation_date", series_id]
    rows = []
    for row in reader:
        if len(row) < 2:
            continue
        date_str, val_str = row[0], row[1]
        if val_str in (".", "", "NA"):
            continue
        try:
            v = float(val_str)
        except ValueError:
            continue
        rows.append({"date": date_str, "value": v})
    return rows


# -----------------------------------------------------------------------------
<<<<<<< HEAD
=======
# Keyless public mirrors (no API key, and not fred.stlouisfed.org)
# -----------------------------------------------------------------------------
# Measured 2026-12-09 (probe dispatch 48235992990): fred.stlouisfed.org is
# blocked from GitHub Actions egress — HTTP/2 is reset in <1s and HTTP/1.1
# receives zero bytes at 60s. The keyed API is reachable but the repo secret is
# stale (FRED answers HTTP 400). The three net-liquidity inputs are published
# keyless by their primary agencies, so they do not depend on either path:
#
#   WALCL     -> Fed H.4.1 "Total assets"                    (federalreserve.gov)
#   WTREGEN   -> Fed H.4.1 "U.S. Treasury, General Account"  (same page)
#   RRPONTSYD -> NY Fed reverse-repo operations              (markets.newyorkfed.org)
#
# Both H.4.1 rows are weekly Wednesday levels in millions of dollars, which is
# exactly the WTREGEN/WALCL definition; verified 2026-12-09: H.4.1 total assets
# 6,737,773 == WALCL and TGA 962,700 == WTREGEN, prior week 6,732,044 /
# 902,038 == the archived H.4.1 and FRED values. The NY Fed amounts are in
# dollars and RRPONTSYD is in billions. Treasury's Daily Treasury Statement is
# kept as a secondary TGA source in case the H.4.1 page changes shape.
H41_URL = "https://www.federalreserve.gov/releases/h41/current/h41.htm"
NYFED_RRP_URL = ("https://markets.newyorkfed.org/api/rp/reverserepo/"
                 "propositions/search.json")
TREASURY_TGA_URL = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service"
                    "/v1/accounting/dts/operating_cash_balance")
DEFAULT_MIRROR_TIMEOUT_S = 20.0
# The NY Fed endpoint takes a date range; 60 days is more than the 10 daily
# points the liquidity consumer asks for and keeps the payload small.
NYFED_MAX_LOOKBACK_DAYS = 60


class _MirrorHostDead(RuntimeError):
    """Raised when a keyless-mirror host already failed earlier this run."""


def _http_get_text(url: str, timeout: float = DEFAULT_MIRROR_TIMEOUT_S) -> str:
    import urllib.request
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (bond_data_fred keyless mirror)",
        "Accept": "*/*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _mirror_get(url: str, host: str, timeout: float = DEFAULT_MIRROR_TIMEOUT_S) -> str:
    """GET with a per-run, per-host circuit breaker.

    An unreachable host is a property of the run, not of the series: after the
    first failure every later call raises :class:`_MirrorHostDead` immediately,
    so an outage costs one probe instead of one per series.
    """
    dead = _RUN_STATE.setdefault("mirror_dead", {})
    if host in dead:
        raise _MirrorHostDead(
            f"{host} unreachable earlier this run: {dead[host]}")
    try:
        return _http_get_text(url, timeout=timeout)
    except Exception as e:  # noqa: BLE001 — recorded and re-raised
        dead[host] = str(e) or e.__class__.__name__
        raise


def _parse_number(text: str):
    """Parse an H.4.1 numeric cell ("6,737,773", "+ 5,729", "(0)")."""
    import re
    s = (text or "").replace(",", "").replace("+", "").strip()
    if s in ("(0)", "-", "", "\u00a0"):
        return 0.0
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        return None
    return float(s)


def _h41_rows() -> dict:
    """Parse the current H.4.1 release into weekly WALCL and WTREGEN rows.

    One HTTP fetch per run; WALCL and WTREGEN share the parsed result. Each
    value is the Wednesday level in millions of dollars and the prior point is
    derived from the release's own "Change since <prior Wednesday>" column, so
    no second page fetch (and no date guessing) is needed.
    """
    cache = _RUN_STATE.setdefault("h41_cache", {})
    if cache:
        return cache

    import html as _html
    import re

    page = _mirror_get(H41_URL, "federalreserve.gov")

    # The as-of cell renders as <span>Wednesday</span><br><span>Dec 2, 2026</span>
    # inside td id="t1h1c3", so strip the inner markup before reading the date.
    asof_cell = re.search(r'<td\b[^>]*id="t1h1c3".*?</td>', page, re.S)
    if not asof_cell:
        raise RuntimeError("H.4.1: as-of cell (t1h1c3) not found")
    asof_text = _html.unescape(re.sub(r"<[^>]+>", " ", asof_cell.group(0)))
    m = re.search(r'([A-Z][a-z]{2} \d{1,2},\s*\d{4})',
                  re.sub(r"\s+", " ", asof_text))
    if not m:
        raise RuntimeError("H.4.1: as-of date not found")
    asof = datetime.strptime(re.sub(r"\s+", " ", m.group(1)), "%b %d, %Y").date()
    prior = asof - timedelta(days=7)

    def _cells(row: str) -> list:
        out = []
        for cell in re.findall(r"<t[dh]\b.*?</t[dh]>", row, re.S):
            text = _html.unescape(re.sub(r"<[^>]+>", " ", cell))
            out.append(re.sub(r"\s+", " ", text).strip())
        return out

    walcl = None
    tga = None
    for row in re.split(r"<tr\b", page):
        idm = re.search(r'id="(t\d+)r\d+c\d+"', row)
        if not idm:
            continue
        table = idm.group(1)
        cells = _cells(row)
        if not cells:
            continue
        label = cells[0]
        # t7 = consolidated statement (Total assets, value then week change).
        if table == "t7" and label == "Total assets" and len(cells) >= 4:
            cur, chg = _parse_number(cells[2]), _parse_number(cells[3])
            if cur and chg is not None:
                walcl = (float(cur), float(cur) - float(chg))
        # t2 = table 1 (U.S. Treasury, General Account: value then week change).
        elif (table == "t2" and label.startswith("U.S. Treasury, General Account")
              and len(cells) >= 3):
            cur, chg = _parse_number(cells[1]), _parse_number(cells[2])
            if cur and chg is not None:
                tga = (float(cur), float(cur) - float(chg))

    out: dict = {}
    if walcl:
        out["WALCL"] = [{"date": prior.isoformat(), "value": walcl[1]},
                        {"date": asof.isoformat(), "value": walcl[0]}]
    if tga:
        out["WTREGEN"] = [{"date": prior.isoformat(), "value": tga[1]},
                          {"date": asof.isoformat(), "value": tga[0]}]
    if not out:
        raise RuntimeError("H.4.1: Total assets / TGA rows not found")
    _RUN_STATE["h41_cache"] = out
    return out


def _fetch_via_fed_h41(series_id: str, start: str, end: str) -> list:
    """WALCL / WTREGEN from the Fed H.4.1 release (millions, weekly)."""
    return list(_h41_rows().get(series_id) or [])


def _fetch_via_nyfed_rrp(series_id: str, start: str, end: str) -> list:
    """RRPONTSYD from the NY Fed reverse-repo operations API (billions).

    Sums the accepted amount per operation date and converts dollars to
    billions; verified against RRPONTSYD for 2026-11-01..2026-12-09 (all 25
    overlapping dates matched).
    """
    import urllib.parse

    end_d = datetime.strptime(end, "%Y-%m-%d").date()
    start_d = datetime.strptime(start, "%Y-%m-%d").date()
    start_d = max(start_d, end_d - timedelta(days=NYFED_MAX_LOOKBACK_DAYS))
    query = urllib.parse.urlencode({"startDate": start_d.isoformat(),
                                    "endDate": end_d.isoformat()})
    payload = _mirror_get(f"{NYFED_RRP_URL}?{query}", "markets.newyorkfed.org")
    data = json.loads(payload)
    by_date: dict = {}
    for op in ((data.get("repo") or {}).get("operations") or []):
        if str(op.get("operationType", "")).strip().lower() != "reverse repo":
            continue
        day = op.get("operationDate")
        amount = op.get("totalAmtAccepted")
        if not day or amount is None:
            continue
        try:
            by_date[day] = by_date.get(day, 0.0) + float(amount)
        except (TypeError, ValueError):
            continue
    return [{"date": d, "value": round(v / 1e9, 6)}
            for d, v in sorted(by_date.items())]


def _fetch_via_treasury_tga(series_id: str, start: str, end: str) -> list:
    """WTREGEN fallback from the Treasury Daily Treasury Statement (millions).

    Only Wednesday rows are kept so the value has the same weekly cadence as
    WTREGEN; the DTS publishes TGA closes daily.
    """
    import urllib.parse

    params = {
        "filter": ("account_type:eq:Treasury General Account (TGA) Closing Balance,"
                   f"record_date:gte:{start},record_date:lte:{end}"),
        "sort": "-record_date",
        "page[size]": "400",
    }
    payload = _mirror_get(f"{TREASURY_TGA_URL}?{urllib.parse.urlencode(params)}",
                          "api.fiscaldata.treasury.gov")
    data = json.loads(payload)
    rows = []
    for rec in (data.get("data") or []):
        day = rec.get("record_date")
        # The current DTS schema puts the close in open_today_bal and sends the
        # literal string "null" for close_today_bal, which is truthy.
        raw = rec.get("close_today_bal")
        if raw in (None, "", "null"):
            raw = rec.get("open_today_bal")
        if not day or raw in (None, "", "null"):
            continue
        try:
            value = float(raw)
            when = datetime.strptime(day, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            continue
        if when.weekday() != 2:  # Wednesday only, WTREGEN cadence
            continue
        rows.append({"date": day, "value": value})
    return sorted(rows, key=lambda r: r["date"])


# Series this module can serve without a key and without fred.stlouisfed.org.
# Tests replace this mapping to keep the suite offline.
_MIRROR_FETCHERS = {
    "WALCL": _fetch_via_fed_h41,
    "WTREGEN": _fetch_via_fed_h41,
    "RRPONTSYD": _fetch_via_nyfed_rrp,
}
# Secondary sources, tried only when the primary mirror returned nothing.
_MIRROR_FALLBACKS = {
    "WTREGEN": _fetch_via_treasury_tga,
}


# -----------------------------------------------------------------------------
>>>>>>> origin/main
# Public API
# -----------------------------------------------------------------------------
def fetch_fred_series(
    series_id: str,
    start: str,
    end: str,
    max_age_hours: float = DEFAULT_MAX_AGE_HOURS,
    use_cache: bool = True,
<<<<<<< HEAD
=======
    max_backend_timeout_s: Optional[float] = None,
>>>>>>> origin/main
) -> list[dict]:
    """Fetch a FRED series as a list of {'date','value'} dicts.

    Args:
        series_id: FRED series code (e.g., "DGS10")
        start, end: ISO dates "YYYY-MM-DD"
        max_age_hours: cache TTL
        use_cache: set False to force a fresh pull
<<<<<<< HEAD
=======
        max_backend_timeout_s: hard ceiling applied to *every* backend budget
            (keyed and keyless). Consumers that own a tight scan budget pass
            10.0 so a stalled backend can never eat more than that per series.
>>>>>>> origin/main

    Returns:
        list of {"date": "YYYY-MM-DD", "value": float}, asc by date
    """
    # 2026-05-14: SKIP_FRED env var to bypass FRED API in headless/GitHub Actions runs.
    if os.environ.get("SKIP_FRED", "0") == "1":
        logger.debug("[bond_data_fred] SKIP_FRED=1 - skipping fetch for %s", series_id)
        return []
    cache_file = _cache_path(series_id, start, end)
    if use_cache:
        cached = _cache_read(cache_file, max_age_hours)
        if cached is not None:
            logger.debug("cache hit %s [%s..%s]", series_id, start, end)
            return cached

    # Per-backend hard timeout. fredapi / pandas_datareader have no native
    # timeout — without this a stalled backend blocks the whole CI run (the
    # 10-min stall documented in alpha-engine-bond.yml). Override via
    # FRED_FETCH_TIMEOUT_S; default 30s (FRED normally responds in <2s).
<<<<<<< HEAD
<<<<<<< HEAD
    _api_timeout = _env_float("FRED_FETCH_TIMEOUT_S", DEFAULT_API_TIMEOUT_S)
    _csv_timeout = _env_float("FRED_CSV_TIMEOUT_S", DEFAULT_CSV_TIMEOUT_S)
    _csv_probe_timeout = _env_float("FRED_CSV_PROBE_TIMEOUT_S",
                                    DEFAULT_CSV_PROBE_TIMEOUT_S)
=======
    _api_timeout = _env_float("FRED_FETCH_TIMEOUT_S", DEFAULT_API_TIMEOUT_S)
    _csv_timeout_full = _env_float("FRED_CSV_TIMEOUT_S", DEFAULT_CSV_TIMEOUT_S)
    _csv_timeout = _csv_timeout_full
    _csv_probe_timeout = _env_float("FRED_CSV_PROBE_TIMEOUT_S",
                                    DEFAULT_CSV_PROBE_TIMEOUT_S)
    if max_backend_timeout_s is not None and max_backend_timeout_s > 0:
        _api_timeout = min(_api_timeout, float(max_backend_timeout_s))
        _csv_timeout = min(_csv_timeout, float(max_backend_timeout_s))
        _csv_probe_timeout = min(_csv_probe_timeout, float(max_backend_timeout_s))
>>>>>>> origin/main

    # Backend chain, built once per call. Keyed backends are omitted entirely
    # when FRED_API_KEY is missing: fred_json would answer HTTP 400 and
    # fredapi/pandas_datareader would only add two more import errors per
    # series (that noise is what the tracker counted as module_not_found).
    backends: list[tuple] = []
    api_key = os.environ.get("FRED_API_KEY", "").strip()
<<<<<<< HEAD
    if api_key:
        backends.extend((
            ("fred_json", _fetch_via_fred_json, _api_timeout),
            ("fredapi", _fetch_via_fredapi, _api_timeout),
            ("pandas_datareader", _fetch_via_pdr, _api_timeout),
        ))
    elif not _RUN_STATE["key_warning_logged"]:
        _RUN_STATE["key_warning_logged"] = True
        logger.warning(
            "FRED_API_KEY not set — keyed FRED backends (fred_json, fredapi, "
            "pandas_datareader) disabled; using keyless fredgraph_csv only")
=======
    if api_key and not _RUN_STATE["keyed_dead"]:
        backends.append(("fred_json", _fetch_via_fred_json, _api_timeout))
        # Only queue an optional backend when its dependency exists: importing
        # it per series is what produced the module_not_found findings.
        if _module_available("fredapi"):
            backends.append(("fredapi", _fetch_via_fredapi, _api_timeout))
        if _module_available("pandas_datareader"):
            backends.append(("pandas_datareader", _fetch_via_pdr, _api_timeout))
    elif not api_key and not _RUN_STATE["key_warning_logged"]:
        _RUN_STATE["key_warning_logged"] = True
        logger.warning(
            "FRED_API_KEY not set — keyed FRED backends (fred_json, fredapi, "
            "pandas_datareader) disabled; using the keyless rungs "
            "(public mirrors, then fredgraph_csv)")

    # Keyless public mirrors answer from hosts Actions can reach, so a covered
    # series (WALCL / WTREGEN / RRPONTSYD) never pays the doomed 8s+30s
    # fredgraph.csv probe. They are rungs in this same chain, not a second
    # fetch path, so the per-run circuit state and caching still apply.
    mirror_budget = _env_float("FRED_MIRROR_TIMEOUT_S", DEFAULT_MIRROR_TIMEOUT_S)
    if max_backend_timeout_s is not None and max_backend_timeout_s > 0:
        mirror_budget = min(mirror_budget, float(max_backend_timeout_s))
    _mirror = _MIRROR_FETCHERS.get(series_id)
    if _mirror is not None:
        backends.append(("keyless_mirror", _mirror, mirror_budget))
        _mirror_fallback = _MIRROR_FALLBACKS.get(series_id)
        if _mirror_fallback is not None:
            backends.append(("keyless_mirror_fallback", _mirror_fallback,
                             mirror_budget))
>>>>>>> origin/main

    if _RUN_STATE["csv_dead"]:
        logger.debug("fredgraph_csv skipped for %s: disabled earlier this run (%s)",
                     series_id, _RUN_STATE["csv_dead_reason"])
    else:
<<<<<<< HEAD
        # Before the first success of the run, probe the csv endpoint with a
        # short budget so an unreachable host costs seconds instead of the
        # full 90s.
        csv_budget = _csv_timeout if _RUN_STATE["csv_ok"] else min(
            _csv_timeout, _csv_probe_timeout)
        backends.append(("fredgraph_csv", _fetch_via_fredgraph_csv, csv_budget))

    last_err: Optional[Exception] = None
    for backend_name, backend, budget in backends:
        try:
            rows = _call_with_timeout(backend, (series_id, start, end), budget)
            if rows:
                logger.info("fetched %s via %s (%d rows)",
                            series_id, backend_name, len(rows))
                if backend_name == "fredgraph_csv":
                    _RUN_STATE["csv_ok"] = True
                _cache_write(cache_file, rows)
                return rows
=======
        # A short probe first (an unreachable host must cost seconds, not
        # 6 x 90s), then exactly one longer retry if that probe *timed out*,
        # then the full budget once the endpoint has answered at all.
        csv_budget = _csv_budget_for_call(_csv_timeout, _csv_timeout_full,
                                          _csv_probe_timeout)
        backends.append(("fredgraph_csv", _fetch_via_fredgraph_csv, csv_budget))

    def _record_success(backend_name: str, rows: list, budget: float) -> list:
        logger.info("fetched %s via %s (%d rows)",
                    series_id, backend_name, len(rows))
        if backend_name == "fredgraph_csv":
            _RUN_STATE["csv_ok"] = True
            # Remember the budget that actually worked so the rest of the run
            # is not re-probed at the short budget.
            _RUN_STATE["csv_budget_floor"] = max(
                float(_RUN_STATE["csv_budget_floor"]), float(budget))
        _cache_write(cache_file, rows)
        return rows

    last_err: Optional[Exception] = None
    for backend_name, backend, budget in backends:
        keyless = (backend_name == "fredgraph_csv"
                   or backend_name.startswith("keyless_mirror"))
        if not keyless and _RUN_STATE["keyed_dead"]:
            continue
        try:
            rows = _call_with_timeout(backend, (series_id, start, end), budget)
            if rows:
                return _record_success(backend_name, rows, budget)
>>>>>>> origin/main
            # An empty result from csv is as useless as an exception — treat it
            # as a backend failure so the rest of the run skips it.
            last_err = RuntimeError("backend returned no rows")
            logger.info("%s returned no rows for %s", backend_name, series_id)
        except Exception as e:
            last_err = e
            logger.info("%s failed for %s: %s", backend_name, series_id, e)
<<<<<<< HEAD

        if backend_name == "fredgraph_csv":
            # Cache the failure for the rest of the run (one dead 90s stall
            # instead of six).
=======
            # A 400/401/403 from the keyed API means the key itself is bad
            # (FRED answers 400 for a malformed/expired key). Retrying it for
            # every remaining series only adds noise, so kill the keyed chain
            # for the rest of the run and fall through to the keyless rungs.
            try:
                code = int(getattr(e, "code", None))
            except (TypeError, ValueError):
                code = None
            if not keyless and code in (400, 401, 403) \
                    and not _RUN_STATE["keyed_dead"]:
                _RUN_STATE["keyed_dead"] = True
                _RUN_STATE["keyed_dead_reason"] = str(e)
                logger.warning(
                    "FRED_API_KEY rejected (HTTP %s: %s) — keyed FRED backends "
                    "disabled for the rest of this run; replace the repo secret "
                    "to restore FRED macro inputs", code, e)
            if backend_name != "fredgraph_csv":
                continue

        if backend_name == "fredgraph_csv":
            # A *timeout* on the short probe is not a verdict: it means either
            # "unreachable" or "CI egress slower than the probe" (2026-12-09
            # scheduled run 48203008737: the 8s probe timed out in Actions
            # while the same fetch takes ~1.7s from a normal host). Retry this
            # same series once with the bounded
            # FRED_CSV_PROBE_RETRY_TIMEOUT_S budget; only that retry's outcome
            # is definitive for the rest of the run.
            if isinstance(last_err, TimeoutError) \
                    and budget <= _csv_probe_timeout + 1e-9 \
                    and not _RUN_STATE["csv_retry_used"]:
                retry_budget = _csv_retry_budget(_csv_timeout_full,
                                                 _csv_probe_timeout)
                _RUN_STATE["csv_retry_used"] = True
                _RUN_STATE["csv_probe_timeouts"] += 1
                logger.info(
                    "fredgraph_csv probe timed out after %.0fs for %s — "
                    "retrying once with %.0fs (FRED_CSV_PROBE_RETRY_TIMEOUT_S) "
                    "before disabling the keyless backend",
                    budget, series_id, retry_budget)
                try:
                    rows = _call_with_timeout(_fetch_via_fredgraph_csv,
                                              (series_id, start, end),
                                              retry_budget)
                except Exception as e:  # noqa: BLE001 — definitive below
                    rows = []
                    last_err = e
                    logger.info("fredgraph_csv retry failed for %s: %s",
                                series_id, e)
                if rows:
                    return _record_success("fredgraph_csv", rows, retry_budget)
            # Cache the definitive failure for the rest of the run (one dead
            # stall instead of one per series).
            _RUN_STATE["csv_retry_used"] = True
>>>>>>> origin/main
            _RUN_STATE["csv_dead"] = True
            _RUN_STATE["csv_dead_reason"] = str(last_err) or last_err.__class__.__name__
            if not api_key:
                logger.warning(
                    "FRED_API_KEY not set — macro inputs disabled: "
                    "fredgraph_csv unavailable (%s); skipping FRED for the "
                    "remaining series this run", last_err)
            else:
                logger.warning(
                    "fredgraph_csv disabled for the rest of this run: %s",
                    last_err)

    if not _RUN_STATE["fetch_failure_logged"]:
        _RUN_STATE["fetch_failure_logged"] = True
        logger.warning("all FRED backends failed for %s: %s", series_id, last_err)
    else:
        logger.debug("all FRED backends failed for %s: %s", series_id, last_err)
<<<<<<< HEAD
=======
    try:
        _fred_timeout = float(os.environ.get("FRED_FETCH_TIMEOUT_S", "30") or 30)
    except (TypeError, ValueError):
        _fred_timeout = 30.0

    last_err: Optional[Exception] = None
    for backend_name, backend in (("fred_json", _fetch_via_fred_json),
                                   ("fredapi", _fetch_via_fredapi),
                                   ("pandas_datareader", _fetch_via_pdr),
                                   ("fredgraph_csv", _fetch_via_fredgraph_csv)):
        try:
            rows = _call_with_timeout(
                backend, (series_id, start, end), _fred_timeout)
            if rows:
                logger.info("fetched %s via %s (%d rows)",
                            series_id, backend_name, len(rows))
                _cache_write(cache_file, rows)
                return rows
        except Exception as e:
            last_err = e
            logger.info("%s failed for %s: %s", backend_name, series_id, e)
            continue

    logger.error("all FRED backends failed for %s: %s", series_id, last_err)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
    return []


=======
    return []


DEFAULT_RECENT_LOOKBACK_DAYS = 90
# Back-compat: the macro/liquidity consumers used a 10s per-request timeout of
# their own before they were routed through this module. Keep that ceiling so
# they cannot inherit the (larger) bond backfill budgets.
CONSUMER_REQUEST_TIMEOUT_S = 10.0


def fetch_fred_recent(
    series_id: str,
    limit: int = 10,
    lookback_days: Optional[int] = None,
    timeout_s: float = CONSUMER_REQUEST_TIMEOUT_S,
) -> list[dict]:
    """Return the ``limit`` most recent observations, newest first.

    Companion to :func:`fetch_fred_series` for the scan-time consumers
    (``macro_data_pipeline``, ``fred_liquidity``) that only need the last few
    points. Returning newest-first matches what those call sites already index
    (``rows[0]`` == latest) — see the 2026-12-08 finding where both modules
    called api.stlouisfed.org directly, warned once per series, and returned
    nothing on a rejected key.

    Shares the whole backend chain with ``fetch_fred_series``: keyed JSON when
    a key is present, keyless fredgraph.csv otherwise, and the per-run circuit
    breaker so a dead backend costs one probe instead of one per series.
    ``timeout_s`` is a hard ceiling for every backend of every request, except
    the single per-run fredgraph.csv probe retry, which is bounded by
    ``FRED_CSV_PROBE_RETRY_TIMEOUT_S`` instead — capping that retry at the
    consumer ceiling is what made the keyless path unrecoverable in CI.
    """
    if limit <= 0:
        return []
    if lookback_days is None:
        # Weekly series (WALCL, WTREGEN) need a few calendar weeks of slack per
        # requested point; daily series are covered by the 90-day floor.
        lookback_days = max(DEFAULT_RECENT_LOOKBACK_DAYS, int(limit) * 3)
    end = datetime.utcnow().date()
    start = end - timedelta(days=lookback_days)
    rows = fetch_fred_series(
        series_id,
        start.isoformat(),
        end.isoformat(),
        max_backend_timeout_s=timeout_s,
    )
    if not rows:
        return []
    # Sort defensively rather than trusting the backend's ordering: the CSV
    # export is ascending, the keyed JSON API is asked for asc, but a backend
    # change must not silently hand the consumers last week's value.
    ordered = sorted(rows, key=lambda r: r.get("date", ""))
    return list(reversed(ordered[-int(limit):]))


>>>>>>> origin/main
def fetch_bond_bundle(lookback_days: int = 365,
                      series: Optional[list[str]] = None) -> dict[str, list[dict]]:
    """Pull the full curated BOND series bundle for the last N days."""
    if os.environ.get("SKIP_FRED", "0").strip() == "1":
        return {sid: [] for sid in (series or list(FRED_SERIES.keys()))}
    end = datetime.utcnow().date()
    start = end - timedelta(days=lookback_days)
    ids = series or list(FRED_SERIES.keys())
    out = {}
    for sid in ids:
        out[sid] = fetch_fred_series(sid, start.isoformat(), end.isoformat())
    return out


def summary_stats(rows: list[dict]) -> dict:
    """Compute min/max/median, recent, and 12m-ago comparison."""
    if not rows:
        return {"n": 0}
    vals = [r["value"] for r in rows]
    vals_sorted = sorted(vals)
    n = len(vals)
    median = (vals_sorted[n // 2] if n % 2
              else (vals_sorted[n // 2 - 1] + vals_sorted[n // 2]) / 2)
    latest = rows[-1]
    earliest = rows[0]
    return {
        "n": n,
        "start_date": earliest["date"],
        "end_date": latest["date"],
        "min": min(vals),
        "max": max(vals),
        "median": median,
        "mean": sum(vals) / n,
        "latest_value": latest["value"],
        "latest_date": latest["date"],
        "earliest_value": earliest["value"],
        "earliest_date": earliest["date"],
        "change_abs": latest["value"] - earliest["value"],
        "change_pct": ((latest["value"] - earliest["value"]) / earliest["value"] * 100
                       if earliest["value"] else None),
    }


# -----------------------------------------------------------------------------
# Self-demo
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    for sid in ("DGS10", "T10Y2Y"):
        rows = fetch_fred_series(
            sid,
            (datetime.utcnow().date() - timedelta(days=365)).isoformat(),
            datetime.utcnow().date().isoformat(),
        )
        print(f"\n{sid} ({FRED_SERIES[sid]['desc']})")
        print(json.dumps(summary_stats(rows), indent=2, default=str))
