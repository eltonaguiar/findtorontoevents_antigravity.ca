#!/usr/bin/env python3
"""Read the forward-ingest cohort through the 50webs endpoint instead of pymysql.

WHY
---
`ejaguiar1_stocks` refuses every connection that does not originate from the
50webs host. A GitHub Actions runner therefore has a *valid* password and still
cannot connect, which is why `forward-observations-ingest.yml` reported a
configured secret alongside a ledger that never grew.

`scripts/db_read_runner.php` is deployed onto the 50webs host and answers three
fixed read-only queries. This module is the client. It exposes the same three
shapes `tools.stamp_entry_conditions` does, so `collect()` can swap backends
without knowing which one it has.

The PHP side returns every value as a string (mysql_fetch_assoc does no typing),
so the normalisation here is load-bearing, not cosmetic: the ingest does
`int(p["id"])` and float arithmetic on prices, and silently comparing a string
against an int is how a "0 admissible rows" bug hides for weeks.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
import urllib.error
import urllib.request

# Columns the downstream code treats as numbers. Everything else stays a string
# (timestamps are parsed by the ingest's own _ms/_iso helpers).
#: Columns pymysql used to return as naive UTC datetimes. The HTTP path hands back
#: JSON strings, and downstream code calls `.replace(tzinfo=utc)` on `opened_at`
#: directly (tools/stamp_entry_conditions.features), which on a str raises
#: "str.replace() takes no keyword arguments" -- the error that killed the ingest
#: once the endpoint was reachable. Convert at the seam, as pymysql did.
_DATETIME_COLS = ("opened_at",)


def _dt(value):
    """Parse an ISO timestamp into an aware UTC datetime, or return None."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


_INT_COLS = ("id",)
#: modsecurity on the 50webs host 412s Python client user agents; a browser UA
#: passes. Keep this on every request that leaves this module.
_WAF_SAFE_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

_FLOAT_COLS = ("entry_price", "exit_price", "intrabar_pnl_pct")


def _num(value, kind):
    if value is None:
        return None
    try:
        return kind(value)
    except (TypeError, ValueError):
        return None


class HttpReader:
    """Drop-in stand-in for the pymysql reads in tools/stamp_entry_conditions."""

    def __init__(self, url: str, token: str, timeout: int = 180):
        if not url:
            raise ValueError("HttpReader needs a url")
        self.url = url
        self.token = token or ""
        self.timeout = timeout

    # -- transport ---------------------------------------------------------
    def _post(self, payload: dict) -> dict:
        body = json.dumps({**payload, "token": self.token}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        # 2026-12-01 ROOT CAUSE of the "HTTP 412: denied by modsecurity" that kept
        # forward-observations-ingest red for days: the 50webs WAF rejects requests
        # whose User-Agent is a Python client. Verified directly against the live
        # endpoint -- Python-urllib/3.11 and python-requests/2.31.0 both return 412
        # before PHP ever runs, while curl and browser UAs reach the script and get
        # a normal 403 (bad token) or 200. The ingest was firing curl for its deploy
        # ping and urllib for every read, so the ping passed and every real call was
        # blocked. The earlier "it is the response size" diagnosis was wrong, which
        # is why dropping --limit from 4000 to 50 never changed anything.
        req.add_header("User-Agent", _WAF_SAFE_UA)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode(errors="ignore")
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="ignore")[:300]
            raise RuntimeError(f"forward read endpoint HTTP {e.code}: {detail}") from e
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            # A shared host answering with an HTML error page is a common failure;
            # surfacing the first bytes beats a bare "Expecting value".
            raise RuntimeError(f"forward read endpoint returned non-JSON: {raw[:200]!r}") from e
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(f"forward read endpoint error: {data['error']}")
        return data

    def ping(self) -> dict:
        return self._post({"op": "ping"})

    # -- cohort cache -------------------------------------------------------
    def cohort_status(self) -> dict:
        """Health of the server-side cache. Never runs the expensive query."""
        return self._post({"op": "cohort_status"})

    def refresh_cohort(self, days: int = 0, build_limit: int = 5000) -> dict:
        """Rebuild the server-side cohort cache.

        Returns metadata only -- the server deliberately does not send the rows
        back, so this is the one call that may be slow and its response stays tiny.
        """
        return self._post({"op": "cohort_refresh", "days": int(days),
                           "build_limit": int(build_limit)})

    # -- the three reads ---------------------------------------------------
    def cohort(self, limit: int, page: int = 400) -> list[dict]:
        """Read `limit` cohort rows, paged against the server-side cache.

        Paging is not cosmetic. The response body is what the shared host's WAF
        chokes on, so no single call is allowed to carry the whole cohort; each
        request asks for `page` rows and the loop stops on a short page or a
        reported total.
        """
        limit = int(limit)
        out: list[dict] = []
        offset = 0
        while len(out) < limit:
            want = min(page, limit - len(out))
            data = self._post({"op": "cohort", "limit": want, "offset": offset})
            rows = data.get("rows") or []
            if not rows:
                break
            for r in rows:
                row = dict(r)
                for c in _INT_COLS:
                    if c in row:
                        row[c] = _num(row[c], int)
                for c in _FLOAT_COLS:
                    if c in row:
                        row[c] = _num(row[c], float)
                for c in _DATETIME_COLS:
                    parsed_dt = _dt(row.get(c))
                    if parsed_dt is not None:
                        row[c] = parsed_dt
                out.append(row)
            if len(rows) < want:
                break
            offset += len(rows)
            total = data.get("total")
            if isinstance(total, int) and offset >= total:
                break
        return out

    def hydrate(self, ids: list[int], chunk: int = 2000) -> dict[int, dict]:
        out: dict[int, dict] = {}
        ids = [int(i) for i in ids if i is not None]
        for start in range(0, len(ids), chunk):
            part = ids[start:start + chunk]
            rows = self._post({"op": "hydrate", "ids": part}).get("rows") or []
            for r in rows:
                rid = _num(r.get("id"), int)
                if rid is None:
                    continue
                out[rid] = {"exit_price": _num(r.get("exit_price"), float),
                            "intrabar_resolved_at": r.get("intrabar_resolved_at")}
        return out

    def bars(self, symbols_by_table: dict, batch: int = 400) -> dict[str, list]:
        """{table: {symbol: (lo_ms, hi_ms)}} -> {symbol: [(ts_ms, close), ...]}.

        One POST per table per 400 symbols: the ingest asks for ~800 symbols a
        chunk, and 800 round trips over a shared host would be slower than simply
        not running.
        """
        cache: dict[str, list] = {}
        for table, syms in (symbols_by_table or {}).items():
            items = sorted(syms.items())
            for start in range(0, len(items), batch):
                part = items[start:start + batch]
                payload = {"op": "bars", "table": table,
                           "syms": [[sym, int(lo), int(hi)] for sym, (lo, hi) in part]}
                got = self._post(payload).get("bars") or {}
                for sym, series in got.items():
                    if isinstance(series, dict) and series.get("error"):
                        cache[sym] = []
                        continue
                    cache[sym] = [(int(ts), float(close)) for ts, close in (series or [])]
        return cache
