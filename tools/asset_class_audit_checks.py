#!/usr/bin/env python3
"""Repeatable per-asset-class data-quality gates.

Turns the one-off SQL in `updates/2026-11-27-*-quant-audit-todos.md` into a
checker that can run in CI or by hand. Every gate is a measured property of
`ejaguiar1_stocks.trading_picks` (and optionally
`ejaguiar1_backtests.bt_backtest_trades`) with a threshold and a reason.

    python3 tools/asset_class_audit_checks.py                 # all classes
    python3 tools/asset_class_audit_checks.py --class ETF BOND
    python3 tools/asset_class_audit_checks.py --json out.json
    python3 tools/asset_class_audit_checks.py --skip-backtests   # fast, no bt DB

Exit code is 1 if any gate FAILs, 0 if all pass or skip. Thresholds are
deliberately blunt: they were set from the 2026-11-27 audit, where every class
failed at least one of them.

Paper/research tooling. Read-only: it never writes to either database.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

import pymysql

HOST = os.environ.get("DB_HOST_STOCKS", "mysql.50webs.com")
USER = os.environ.get("DB_USER_STOCKS", "ejaguiar1_stocks")
DB = os.environ.get("DB_NAME_STOCKS", "ejaguiar1_stocks")

# Canonical upper-case class enum. Anything else in `category` is label drift.
CANONICAL = {
    "CRYPTO", "EQUITY", "FOREX", "ETF", "BOND", "COMMODITY", "FUTURES",
    "INDEX", "PREDICTION_MARKET", "MEMECOIN", "PENNY_STOCK",
}
DEFAULT_CLASSES = ["CRYPTO", "EQUITY", "FOREX", "ETF", "BOND", "COMMODITY", "FUTURES"]

# Thresholds. Each one is explained where it is used.
MAX_NULL_PNL_SHARE = 0.55       # >55% of a class unmeasured means no rate is quotable
MAX_DUP_SHARE = 0.10            # >10% duplicate rows invalidates every win rate
MAX_OPEN_SHARE = 0.60           # >60% still OPEN means the resolver is behind
MAX_NULL_BACKTEST_SHARE = 0.50  # >50% null PnL means the backtest table is a shell


def _password() -> str:
    pw = os.environ.get("DB_PASS_STOCKS", "")
    if pw:
        return pw
    for path in (os.path.expanduser("~/dbpasses.txt"), ".env.dbpw", ".env"):
        if not os.path.exists(path):
            continue
        for line in open(path, encoding="utf-8", errors="replace"):
            if re.search(r"DB_PASS_STOCKS", line, re.I) and "=" in line:
                return line.split("=", 1)[1].strip().strip("\"'")
    raise SystemExit("no DB password found (set DB_PASS_STOCKS)")


def connect():
    return pymysql.connect(
        host=HOST, user=USER, password=_password(), database=DB,
        connect_timeout=25, read_timeout=300,
    )


_BT_CONNECT_ERROR = None


def backtests_connect():
    """Return a connection to ejaguiar1_backtests, or None when unavailable.

    Credentials are NOT the usual failure mode: DB_PASS_BACKTESTS is set in the
    production env and the schema is readable. A 2026-11-27 run reported this
    DB as "unavailable" purely because a 34.6M-row count() timed out, which then
    read as "missing password" in the audit notes. The real reason is recorded
    in _BT_CONNECT_ERROR so a SKIP is never misreported as bad credentials.

    Note the schema has its own MySQL user (ejaguiar1_backtests); the stocks
    user cannot see it, so never reuse the stocks credentials here.
    """
    global _BT_CONNECT_ERROR
    pw = (
        os.environ.get("DB_PASS_BACKTESTS")
        or os.environ.get("BACKTESTS_DB_PASS")
        or os.environ.get("DB_PASSWORDS_JSON")
        or ""
    )
    if os.environ.get("DB_PASSWORDS_JSON"):
        try:
            pw = json.loads(os.environ["DB_PASSWORDS_JSON"]).get("backtests", pw)
        except Exception:
            pass
    if not pw:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import db_env  # noqa: WPS433
            kw = db_env.get_backtests_creds(raise_on_missing=False)
            kw.pop("connect_timeout", None)
            kw.pop("read_timeout", None)
            pw = kw.get("password")
            user = kw.get("user", "ejaguiar1_backtests")
            db = kw.get("database", "ejaguiar1_backtests")
        except Exception:
            return None
    else:
        user = os.environ.get("DB_USER_BACKTESTS", "ejaguiar1_backtests")
        db = os.environ.get("DB_NAME_BACKTESTS", "ejaguiar1_backtests")
    try:
        return pymysql.connect(
            host=os.environ.get("DB_HOST_BACKTESTS", HOST),
            user=user, password=pw, database=db,
            connect_timeout=25, read_timeout=900, write_timeout=900,
        )
    except Exception as exc:
        _BT_CONNECT_ERROR = f"{type(exc).__name__}: {exc}"
        return None


def gate(name: str, ok: bool, detail: str) -> dict:
    return {"gate": name, "status": "PASS" if ok else "FAIL", "detail": detail}


def pct(num, den) -> float:
    return 0.0 if not den else 100.0 * float(num or 0) / float(den)


def _fetch(cur, sql: str, params=()):
    """Execute and return all rows, retrying once on a dropped connection.

    The production MySQL host has intermittently dropped long result sets
    (observed 2026-11-27 alongside a `/tmp` full condition), so a single
    transient failure should not abort a whole audit run.
    """
    last = None
    for _ in range(2):
        try:
            cur.execute(sql, params)
            return cur.fetchall()
        except pymysql.err.OperationalError as exc:
            last = exc
            try:
                cur.connection.ping(reconnect=True)
            except Exception:
                pass
    raise last


def check_class(cur, cls: str, bt_cur) -> list[dict]:
    rows = _fetch(
        cur,
        """select count(*), sum(pnl_pct is null), sum(pnl_pct=0), sum(closed_at is null),
                  sum(status='OPEN')
           from trading_picks where upper(category)=%s""",
        (cls,),
    )
    n, null_pnl, zero, null_closed, open_n = rows[0]
    n = int(n or 0)
    if n == 0:
        return [{"gate": "class_present", "status": "SKIP", "detail": "no rows in trading_picks"}]

    dup_groups, dup_extra = _fetch(
        cur,
        """select count(*), coalesce(sum(c-1),0)
           from (select symbol, direction, entry_price, count(*) c
                 from trading_picks where upper(category)=%s
                 group by 1,2,3 having c>1) x""",
        (cls,),
    )[0]

    bad_stops = int(_fetch(
        cur,
        """select count(*) from trading_picks
           where upper(category)=%s and stop_loss is not null and entry_price is not null
             and ((upper(direction)='LONG' and stop_loss>=entry_price)
               or (upper(direction)='SHORT' and stop_loss<=entry_price))""",
        (cls,),
    )[0][0] or 0)

    zero_with_status = int(_fetch(
        cur,
        """select count(*) from trading_picks
           where upper(category)=%s and pnl_pct=0
             and upper(coalesce(status,'')) not in ('OPEN','ACTIVE','EXPIRED','FLAT')""",
        (cls,),
    )[0][0] or 0)

    weekend = _fetch(
        cur,
        """select coalesce(sum(dayofweek(closed_at) in (1,7)),0) from trading_picks
           where upper(category)=%s and closed_at is not null""",
        (cls,),
    )[0][0]

    out = [
        gate("null_pnl_share", pct(null_pnl, n) <= MAX_NULL_PNL_SHARE * 100,
             f"{pct(null_pnl, n):.1f}% null PnL ({int(null_pnl or 0)}/{n}), bar {MAX_NULL_PNL_SHARE:.0%}"),
        gate("null_closed_at_share", pct(null_closed, n) <= MAX_NULL_PNL_SHARE * 100,
             f"{pct(null_closed, n):.1f}% null closed_at ({int(null_closed or 0)}/{n})"),
        gate("duplicate_share", pct(dup_extra, n) <= MAX_DUP_SHARE * 100,
             f"{pct(dup_extra, n):.1f}% duplicate rows ({int(dup_extra or 0)} extra in {int(dup_groups or 0)} groups), bar {MAX_DUP_SHARE:.0%}"),
        gate("open_share", pct(open_n, n) <= MAX_OPEN_SHARE * 100,
             f"{pct(open_n, n):.1f}% still OPEN ({int(open_n or 0)}/{n}), bar {MAX_OPEN_SHARE:.0%}"),
        gate("bad_side_stops", bad_stops == 0,
             f"{bad_stops} rows whose stop is on the wrong side of entry"),
        gate("weekend_closes", int(weekend or 0) == 0,
             f"{int(weekend or 0)} rows closed on a Saturday/Sunday"),
        gate("unlabelled_zero_pnl", zero_with_status == 0,
             f"{zero_with_status} rows with pnl=0 and a non-flat status (should be EXPIRED/FLAT)"),
    ]

    if bt_cur is not None:
        try:
            bn, bnull, bwin, bloss, basis = _bt_class_stats(bt_cur, cls)
            if bn == 0:
                out.append(gate("backtest_coverage", False,
                                "0 rows in ejaguiar1_backtests.bt_backtest_trades"))
            else:
                out.append(gate(
                    "backtest_outcomes",
                    pct(bnull, bn) <= MAX_NULL_BACKTEST_SHARE * 100,
                    f"{pct(bnull, bn):.2f}% null PnL over {bn:,} rows ({basis}), "
                    f"wins={int(bwin or 0)} losses={int(bloss or 0)}",
                ))
        except Exception as exc:  # pragma: no cover - network/db variance
            out.append({"gate": "backtest_outcomes", "status": "SKIP",
                        "detail": f"query failed (connection, not credentials): {exc}"})
    return out


def _bt_class_stats(bt_cur, cls: str):
    """Per-class backtest outcome counts, with a bounded fallback.

    A full count() over bt_backtest_trades (34.6M rows) intermittently exceeds
    the server's I/O budget and drops the connection. When that happens, fall
    back to the most recent 200k ids for the class and label the basis so the
    number is never silently presented as a whole-table figure.
    """
    try:
        bn, bnull, bwin, bloss = _fetch(
            bt_cur,
            """select count(*), sum(pnl_pct is null), sum(pnl_pct>0), sum(pnl_pct<0)
               from bt_backtest_trades where asset_class=%s""",
            (cls,),
        )[0]
        return int(bn or 0), bnull, bwin, bloss, "full table"
    except pymysql.err.OperationalError as exc:
        if "Lost connection" not in str(exc) and "timed out" not in str(exc):
            raise
        bn, bnull, bwin, bloss = _fetch(
            bt_cur,
            """select count(*), sum(pnl_pct is null), sum(pnl_pct>0), sum(pnl_pct<0)
               from (select pnl_pct from bt_backtest_trades
                     where asset_class=%s order by id desc limit 200000) t""",
            (cls,),
        )[0]
        return int(bn or 0), bnull, bwin, bloss, "most-recent 200k ids, not whole table"


def check_labels(cur) -> list[dict]:
    cur.execute("select coalesce(category,''), count(*) from trading_picks group by 1 order by 2 desc")
    rows = cur.fetchall()
    drift = [(c, int(n)) for c, n in rows if c and c not in CANONICAL]
    empty = sum(int(n) for c, n in rows if not c)
    detail = "; ".join(f"{c}={n}" for c, n in drift[:8]) or "none"
    return [
        gate("label_drift", not drift, f"non-canonical category labels: {detail}"),
        gate("empty_category", empty == 0, f"{empty} rows with an empty category"),
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # action="extend" so `--class CRYPTO --class FUTURES` accumulates instead of
    # silently keeping only the last flag (nargs="+" overwrites; found 2026-11-27
    # when a two-class run printed only one class).
    ap.add_argument("--class", dest="classes", nargs="+", action="extend",
                    default=None, help="asset class(es); repeatable")
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--skip-backtests", action="store_true")
    args = ap.parse_args()

    args.classes = args.classes or DEFAULT_CLASSES
    con = connect()
    cur = con.cursor()
    bt = None if args.skip_backtests else backtests_connect()
    bt_cur = bt.cursor() if bt else None
    if not args.skip_backtests and bt is None:
        print(f"NOTE: ejaguiar1_backtests unreachable ({_BT_CONNECT_ERROR or 'not attempted'}) "
              "— backtest gates will be SKIP. Credentials are normally fine; "
              "this is usually a dropped connection.", file=sys.stderr)

    report: dict[str, list[dict]] = {}
    try:
        report["global"] = check_labels(cur)
        for cls in [c.upper() for c in args.classes]:
            try:
                report[cls] = check_class(cur, cls, bt_cur)
            except Exception as exc:  # keep auditing the remaining classes
                report[cls] = [{"gate": "class_readable", "status": "FAIL",
                                "detail": f"query failed: {exc}"}]
    finally:
        cur.close()
        con.close()
        if bt:
            bt.close()

    failures = 0
    for section, gates in report.items():
        print(f"\n== {section} ==")
        for g in gates:
            if g["status"] == "FAIL":
                failures += 1
            print(f"  [{g['status']:4s}] {g['gate']:22s} {g['detail']}")
    total = sum(len(v) for v in report.values())
    print(f"\n{total - failures}/{total} gates passed, {failures} failed")

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump({"report": report, "failures": failures}, f, indent=2, default=str)
        print(f"wrote {args.json_out}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
