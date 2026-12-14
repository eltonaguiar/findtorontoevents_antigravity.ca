#!/usr/bin/env python3
"""sports_clv_writer.py — the missing writer for the sports CLV ledger.

Two destinations, both on `ejaguiar1_sportsbet` (MySQL, shared host):

  1. `lm_sports_clv`      — per-book open/close line movement. The existing
                            read path (`live-monitor/api/sports_ml.php`,
                            `sports_bets.php`, `sports_picks.php`,
                            `sports_forensics.php`) reads this table. This
                            module writes it; it never reads it back.
  2. `lm_sports_clv_bets` — the per-bet ledger frozen in §8 of
                            `deliverables/sports_clv/PREREGISTRATION_sports_clv_2026-12-13.md`.
                            New table; see live-monitor/sql/sports_clv_v3_2026_12_13.sql.

Why this exists: `live-monitor/oddsharvester_clv_backfill.py` was the intended
writer, but its only persist path POSTs to
`live-monitor/api/sports_clv.php?action=inject` — an endpoint that has never
existed in this repo. `--save-json` writes to the GitHub Actions ephemeral
runner and vanishes when the job ends. Net effect: `clv_pct` has had a reader
and no writer since 2026-02-12.

Design notes:
  * Direct MySQL rather than an admin-key-gated PHP endpoint. The 50webs PHP
    host cannot set env vars and a new endpoint would need an FTP deploy to
    take effect; the DB is reachable from Actions and from this box, so the
    writer is verifiable end to end without shipping PHP to production.
  * `opening_price` is write-once: the first price we see for an outcome is
    the open, and later snapshots only update the close. This is what makes
    `clv_pct` meaningful instead of a copy of itself — 5,515 of the 10,101
    legacy rows have `closing_price == opening_price`.
  * `clv_pct` follows the convention already in the table
    (`(closing/opening - 1) * 100`), verified against the stored rows.
  * Idempotent. Re-running the same snapshot writes the same values.

Usage:
    python3 live-monitor/sports_clv_writer.py --migrate
    python3 live-monitor/sports_clv_writer.py --inject-clv rows.json
    python3 live-monitor/sports_clv_writer.py --inject-bets bets.json
    python3 live-monitor/sports_clv_writer.py --inject-bets bets.json --dry-run
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

CLV_TABLE = "lm_sports_clv"
BETS_TABLE = "lm_sports_clv_bets"

# §8 requires the row to be stamped with the pre-registration date.
DEFAULT_REGISTERED_AT = "2026-12-13"

_SQL_CLV_UPSERT = """
INSERT INTO `lm_sports_clv`
  (event_id, sport, home_team, away_team, commence_time, bookmaker_key,
   market, outcome_name, outcome_point, opening_price, closing_price,
   opening_implied_prob, closing_implied_prob, closing_true_prob, clv_pct,
   first_seen, last_updated)
VALUES
  (%(event_id)s, %(sport)s, %(home_team)s, %(away_team)s, %(commence_time)s,
   %(bookmaker_key)s, %(market)s, %(outcome_name)s, %(outcome_point)s,
   %(opening_price)s, %(closing_price)s, %(opening_implied_prob)s,
   %(closing_implied_prob)s, %(closing_true_prob)s, %(clv_pct)s,
   %(now)s, %(now)s)
ON DUPLICATE KEY UPDATE
  -- the open is write-once; a later snapshot must not overwrite it
  opening_price        = IF(opening_price > 0, opening_price, VALUES(opening_price)),
  opening_implied_prob = IF(opening_price > 0,
                            COALESCE(opening_implied_prob, VALUES(opening_implied_prob)),
                            VALUES(opening_implied_prob)),
  closing_price        = VALUES(closing_price),
  closing_implied_prob = VALUES(closing_implied_prob),
  closing_true_prob    = VALUES(closing_true_prob),
  clv_pct              = ROUND((VALUES(closing_price) / NULLIF(opening_price, 0) - 1) * 100, 4),
  last_updated         = VALUES(last_updated)
""".strip()

_BET_COLUMNS = [
    "bet_id", "registered_at", "event_id", "sport", "league", "home_team",
    "away_team", "commence_time", "market", "selection", "point",
    "taken_price", "taken_at", "soft_book", "soft_book_available_at",
    "sharp_book", "sharp_entry_selection", "sharp_entry_other",
    "sharp_close_selection", "sharp_close_other", "closing_snapshot_at",
    "snapshot_count_24h", "devig_method", "p_fair_entry", "p_fair_close",
    "entry_ev", "clv_fair", "clv_raw_vs_sharp", "overround_entry",
    "overround_close", "venue_eligible", "venue_reasons", "venue_quarantined",
    "stake_pct", "result", "pnl_pct", "bankroll_after", "created_at",
    "updated_at",
]

_SQL_BETS_UPSERT = (
    "INSERT INTO `%s` (" % BETS_TABLE
    + ", ".join("`%s`" % c for c in _BET_COLUMNS)
    + ") VALUES ("
    + ", ".join("%%(%s)s" % c for c in _BET_COLUMNS)
    + ") ON DUPLICATE KEY UPDATE "
    + ", ".join(
        "`%s` = VALUES(`%s`)" % (c, c)
        for c in _BET_COLUMNS
        if c not in ("bet_id", "created_at")
    )
)


# --------------------------------------------------------------------------
# pure helpers (unit-tested offline, no DB, no network)
# --------------------------------------------------------------------------

def implied_prob(decimal_price: float) -> Optional[float]:
    """Decimal odds -> raw implied probability, or None for a non-price."""
    try:
        p = float(decimal_price)
    except (TypeError, ValueError):
        return None
    if p <= 1.0:
        return None
    return 1.0 / p


def devig_proportional(prices: Sequence[float]) -> Tuple[List[float], Optional[float]]:
    """Proportional (normalised) de-vig.

    Returns (fair probabilities in input order, overround). Overround is
    sum(1/price) - 1, i.e. the bookmaker's margin as a fraction of the true
    probability mass. Proportional is the pre-registered primary method;
    power/Shin are sensitivity-only and are not implemented here on purpose
    (a method the plan does not use must not quietly appear in the ledger).
    """
    probs: List[float] = []
    for p in prices:
        q = implied_prob(p)
        if q is None:
            return [], None
        probs.append(q)
    total = sum(probs)
    if total <= 0:
        return [], None
    return [q / total for q in probs], total - 1.0


def clv_pct(opening_price: float, closing_price: float) -> Optional[float]:
    """Line movement in percent: (close/open - 1) * 100 — the table's own convention."""
    try:
        o, c = float(opening_price), float(closing_price)
    except (TypeError, ValueError):
        return None
    if o <= 1.0 or c <= 1.0:
        return None
    return round((c / o - 1.0) * 100.0, 4)


def bet_id_for(event_id: str, market: str, selection: str,
               taken_at: str, taken_price: Any) -> str:
    """Stable identity: event+market+selection+taken_at+taken_price (§8)."""
    raw = "|".join([
        str(event_id).strip(),
        str(market).strip().lower(),
        str(selection).strip().lower(),
        str(taken_at).strip(),
        "%.4f" % float(taken_price),
    ])
    return "sha1:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _norm_dt(value: Any) -> Optional[str]:
    """Accept '2026-12-13T19:00:00Z' / '2026-12-13 19:00:00' / datetime -> SQL string."""
    if value is None or value == "":
        return None
    if isinstance(value, _dt.datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    s = str(value).strip().replace("T", " ")
    if s.endswith("Z"):
        s = s[:-1]
    s = s.split("+")[0].strip()
    return s[:19]


def flatten_bet_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """§8 JSON (nested) -> flat column dict for `lm_sports_clv_bets`.

    Unknown keys are ignored on purpose: the frozen row shape is the contract,
    and silently absorbing extra fields would let the schema drift.
    """
    venue = row.get("venue") or {}
    entry = row.get("sharp_snapshot_at_entry") or {}
    close = row.get("sharp_snapshot_at_close") or {}
    selection = row.get("selection", "")
    reasons = venue.get("reasons")
    if isinstance(reasons, (list, tuple)):
        reasons = ",".join(str(r) for r in reasons)

    now = _dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    bet_id = row.get("bet_id") or bet_id_for(
        row.get("event_id", ""), row.get("market", "h2h"), selection,
        row.get("taken_at", ""), row.get("taken_price", 0),
    )

    return {
        "bet_id": bet_id,
        "registered_at": row.get("registered_at") or DEFAULT_REGISTERED_AT,
        "event_id": row.get("event_id", ""),
        "sport": row.get("sport", ""),
        "league": row.get("league", ""),
        "home_team": row.get("home_team", ""),
        "away_team": row.get("away_team", ""),
        "commence_time": _norm_dt(row.get("commence_time")),
        "market": row.get("market", "h2h"),
        "selection": selection,
        "point": row.get("point"),
        "taken_price": row.get("taken_price"),
        "taken_at": _norm_dt(row.get("taken_at")),
        "soft_book": row.get("soft_book", ""),
        "soft_book_available_at": _norm_dt(row.get("soft_book_available_at")),
        "sharp_book": row.get("sharp_book", "pinnacle"),
        "sharp_entry_selection": entry.get("selection"),
        "sharp_entry_other": entry.get("other"),
        "sharp_close_selection": close.get("selection"),
        "sharp_close_other": close.get("other"),
        "closing_snapshot_at": _norm_dt(row.get("closing_snapshot_at")),
        "snapshot_count_24h": row.get("snapshot_count_24h"),
        "devig_method": row.get("devig_method", "proportional"),
        "p_fair_entry": row.get("p_fair_entry"),
        "p_fair_close": row.get("p_fair_close"),
        "entry_ev": row.get("entry_ev"),
        "clv_fair": row.get("clv_fair"),
        "clv_raw_vs_sharp": row.get("clv_raw_vs_sharp"),
        "overround_entry": row.get("overround_entry"),
        "overround_close": row.get("overround_close"),
        "venue_eligible": 1 if venue.get("eligible") else 0,
        "venue_reasons": reasons,
        "venue_quarantined": 1 if venue.get("quarantined") else 0,
        "stake_pct": row.get("stake_pct"),
        "result": row.get("result"),
        "pnl_pct": row.get("pnl_pct"),
        "bankroll_after": row.get("bankroll_after"),
        "created_at": now,
        "updated_at": now,
    }


def build_clv_row(event: Dict[str, Any], outcome: Dict[str, Any],
                  fair_prob: Optional[float], bookmaker_key: str = "pinnacle",
                  observed_at: Optional[str] = None) -> Dict[str, Any]:
    """One row for `lm_sports_clv` from one outcome of one book's market."""
    price = outcome.get("price")
    now = _norm_dt(observed_at) or _dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    return {
        "event_id": event.get("id", ""),
        "sport": event.get("sport", ""),
        "home_team": event.get("home_team", ""),
        "away_team": event.get("away_team", ""),
        "commence_time": _norm_dt(event.get("commence_time")),
        "bookmaker_key": bookmaker_key,
        "market": "h2h",
        "outcome_name": outcome.get("name", ""),
        # h2h has no line; keeping NULL is what avoids the point-collision
        # that made the legacy spreads/totals rows unreadable.
        "outcome_point": None,
        "opening_price": price,
        "closing_price": price,
        "opening_implied_prob": implied_prob(price),
        "closing_implied_prob": implied_prob(price),
        "closing_true_prob": fair_prob,
        "clv_pct": None,  # computed by SQL from the preserved open
        "now": now,
    }


# --------------------------------------------------------------------------
# DB layer
# --------------------------------------------------------------------------

DB_ENV = {
    "host": "SPORTS_DB_HOST",
    "user": "SPORTS_DB_USER",
    "password": "SPORTS_DB_PASS",
    "database": "SPORTS_DB_NAME",
}

DB_DEFAULTS = {
    "host": "mysql.50webs.com",
    "user": "ejaguiar1_sportsbet",
    "database": "ejaguiar1_sportsbet",
}


def connect(env: Optional[Dict[str, str]] = None):
    """Open the sports DB. Credentials come from env; never from source."""
    env = env or os.environ
    try:
        import pymysql  # type: ignore
    except ImportError:  # pragma: no cover - depends on the runner
        raise SystemExit(
            "pymysql is required: pip install pymysql"
        )
    password = env.get(DB_ENV["password"], "")
    if not password:
        raise SystemExit(
            "SPORTS_DB_PASS is not set. The writer refuses to run without an "
            "explicit credential (no hardcoded fallback)."
        )
    return pymysql.connect(
        host=env.get(DB_ENV["host"], DB_DEFAULTS["host"]),
        user=env.get(DB_ENV["user"], DB_DEFAULTS["user"]),
        password=password,
        database=env.get(DB_ENV["database"], DB_DEFAULTS["database"]),
        charset="utf8mb3",
        connect_timeout=20,
        read_timeout=120,
        write_timeout=120,
        autocommit=False,
    )


def migrate(conn) -> List[str]:
    """Create `lm_sports_clv_bets` if absent. Additive only."""
    here = os.path.dirname(os.path.abspath(__file__))
    sql_path = os.path.join(here, "sql", "sports_clv_v3_2026_12_13.sql")
    with open(sql_path, "r", encoding="utf-8") as fh:
        ddl = fh.read()
    applied: List[str] = []
    cur = conn.cursor()
    for stmt in [s.strip() for s in ddl.split(";") if s.strip()]:
        if stmt.startswith("--") and "\n" not in stmt:
            continue
        body = "\n".join(
            ln for ln in stmt.splitlines() if not ln.strip().startswith("--")
        ).strip()
        if not body:
            continue
        cur.execute(body)
        applied.append(body.splitlines()[0][:80])
    conn.commit()
    return applied


def write_clv_rows(conn, rows: Iterable[Dict[str, Any]]) -> int:
    cur = conn.cursor()
    n = 0
    for row in rows:
        cur.execute(_SQL_CLV_UPSERT, row)
        n += 1
    conn.commit()
    return n


def write_bet_rows(conn, rows: Iterable[Dict[str, Any]]) -> int:
    cur = conn.cursor()
    n = 0
    for row in rows:
        cur.execute(_SQL_BETS_UPSERT, flatten_bet_row(row))
        n += 1
    conn.commit()
    return n



# --------------------------------------------------------------------------
# Odds API credit meter (the table the PHP endpoints already use)
# --------------------------------------------------------------------------

def month_credits_used(conn) -> int:
    """Credits charged in the current calendar month, per lm_sports_credit_usage.

    The boundary is computed by the server from its own clock -- the same clock
    that writes `request_time` -- and the format string travels as a BOUND
    PARAMETER, never as SQL text.

    That distinction is the bug this replaced. PyMySQL only interpolates when
    args are supplied, so a doubled percent inside an unparameterised query
    reached MySQL intact; DATE_FORMAT then returned the format string itself,
    which compares as the zero date, so every lifetime row matched and the
    "monthly" guard returned the lifetime total. Measured on
    lm_sports_credit_usage 2026-12-14: shipped 589, corrected 0, lifetime
    SUM 589, cap 450. Keeping the literal out of the SQL text leaves nothing
    to escape, whether or not a caller ever adds parameters.
    """
    cur = conn.cursor()
    cur.execute(
        "SELECT COALESCE(SUM(credits_used),0) FROM lm_sports_credit_usage "
        "WHERE request_time >= DATE_FORMAT(NOW(), %s)",
        ("%Y-%m-01 00:00:00",),
    )
    row = cur.fetchone()
    return int(row[0] or 0) if row else 0


def record_credit_use(conn, sport: str, credits: int) -> None:
    """Write one meter row so the monthly budget survives a restart."""
    if credits <= 0:
        return
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO lm_sports_credit_usage (request_time, sport, credits_used) "
        "VALUES (NOW(), %s, %s)",
        (sport or "all", int(credits)),
    )
    conn.commit()


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _load_json_list(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        for key in ("rows", "bets", "data"):
            if isinstance(data.get(key), list):
                return data[key]
        raise SystemExit("%s: expected a list, or a dict with rows/bets/data" % path)
    if not isinstance(data, list):
        raise SystemExit("%s: expected a JSON list" % path)
    return data


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--migrate", action="store_true",
                    help="create lm_sports_clv_bets if it does not exist")
    ap.add_argument("--inject-clv", metavar="FILE",
                    help="JSON list of lm_sports_clv rows (from pinnacle_closing_capture.py)")
    ap.add_argument("--inject-bets", metavar="FILE",
                    help="JSON list of §8 bet rows")
    ap.add_argument("--dry-run", action="store_true",
                    help="validate and print counts without touching the DB")
    args = ap.parse_args(argv)

    if not (args.migrate or args.inject_clv or args.inject_bets):
        ap.print_help()
        return 2

    if args.dry_run:
        out = {}
        if args.migrate:
            out["migrate"] = "skipped (dry run)"
        if args.inject_clv:
            rows = _load_json_list(args.inject_clv)
            out["clv_rows"] = len(rows)
            out["clv_sample"] = rows[0] if rows else None
        if args.inject_bets:
            bets = _load_json_list(args.inject_bets)
            flat = [flatten_bet_row(b) for b in bets]
            out["bet_rows"] = len(flat)
            out["bet_sample"] = flat[0] if flat else None
        print(json.dumps(out, indent=2, default=str))
        return 0

    conn = connect()
    try:
        report: Dict[str, Any] = {}
        if args.migrate:
            report["migrate"] = migrate(conn)
        if args.inject_clv:
            rows = _load_json_list(args.inject_clv)
            report["clv_written"] = write_clv_rows(conn, rows)
        if args.inject_bets:
            bets = _load_json_list(args.inject_bets)
            report["bets_written"] = write_bet_rows(conn, bets)
    finally:
        conn.close()

    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
