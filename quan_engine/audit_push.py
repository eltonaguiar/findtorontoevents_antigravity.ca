"""
QuanEngine Audit Push — Records active signals into the central audit trail.

Follows the same pattern as cross_aggregation/aggregator.py:
  1. start_run()
  2. record_raw_pick() for each signal
  3. finish_run()
  4. WAL checkpoint so git picks up the SQLite changes
"""

import argparse
import json
import logging
import os
import pathlib
import sys
<<<<<<< HEAD
<<<<<<< HEAD
from datetime import datetime, timezone
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
from datetime import datetime, timezone
>>>>>>> origin/main

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("quan_engine.audit_push")

# Ensure repo root is on sys.path for audit_trail package
_REPO_ROOT = str(pathlib.Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# Path to active signals output
SIGNALS_PATH = os.path.join(
    os.path.dirname(__file__), "data", "active_signals.json"
)

SOURCE_SYSTEM = "QuanEngine"

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# Written by every push so the workflow can verify MySQL persistence by run_id
# without re-deriving it from the SQLite file (which is ephemeral on runners).
LAST_RUN_PATH = os.path.join(os.path.dirname(__file__), "data", "last_audit_run.json")

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

def refresh_active_signals() -> dict:
    """Validate active signals and re-export the source ledger before pushing."""
    try:
        from quan_engine.forward_tracker import ForwardTracker
    except ImportError:
        from forward_tracker import ForwardTracker

    tracker = ForwardTracker()
    try:
        closed = tracker.validate_active_signals()
        output_path = tracker.export_active_json()
        active = tracker.get_active_signals()
        summary = {
            "closed": len(closed),
            "active": len(active),
            "output_path": output_path,
        }
        log.info(
            "Refreshed QuanEngine source ledger: closed=%d active=%d output=%s",
            summary["closed"],
            summary["active"],
            summary["output_path"],
        )
        return summary
    except Exception as exc:
        log.warning("QuanEngine refresh failed: %s", exc)
        return {}
    finally:
        tracker.close()


def load_signals(refresh: bool = True) -> list:
    """Load active_signals.json, handling both list and dict formats."""
    if refresh:
        refresh_active_signals()

    if not os.path.exists(SIGNALS_PATH):
        log.warning("No active_signals.json found at %s", SIGNALS_PATH)
        return []

    with open(SIGNALS_PATH, "r") as f:
        data = json.load(f)

    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("active_picks", data.get("signals", data.get("picks", [])))
    return []


def push_to_audit(signals: list) -> dict:
    """Push signals to the central audit trail SQLite + MySQL dual-write."""
    try:
        from audit_trail import (
            start_run,
            finish_run,
            record_raw_pick,
            record_event,
        )
    except ImportError as e:
        log.error("audit_trail package not available: %s", e)
        return {"status": "skip", "reason": "audit_trail not importable"}

    run_id = start_run(regime_data={"source": SOURCE_SYSTEM})
    recorded = 0
    skipped = 0

    for sig in signals:
        # Normalize the pick dict for the recorder's field extractors
        _conf = float(sig.get("confidence", sig.get("ml_score", 0.5)) or 0.5)
        pick = {
            "symbol": sig.get("symbol", ""),
            "direction": sig.get("direction", sig.get("signal_type", "BUY")),
            "entry_price": sig.get("entry_price", sig.get("entry", 0)),
            "take_profit": sig.get("tp", sig.get("take_profit", sig.get("tp_price", 0))),
            "stop_loss": sig.get("sl", sig.get("stop_loss", sig.get("sl_price", 0))),
            "confidence": _conf,
            "strategy": sig.get("strategy", sig.get("mode", "quan_engine")),
            "timestamp": sig.get("timestamp", sig.get("generated_at", "")),
            # Propagate source score; fall back to confidence*100 so the dashboard
            # doesn't treat quan_engine picks as unscored (avoids elite_scorer backfill)
            "score": sig.get("score") or sig.get("elite_score") or round(_conf * 100),
        }

        pick_id = record_raw_pick(SOURCE_SYSTEM, pick, run_id)
        if pick_id:
            recorded += 1
        else:
            skipped += 1

    finish_run(run_id, consensus_count=recorded, systems_loaded=1, raw_count=len(signals))

    record_event(
        "QUAN_ENGINE_SCAN_COMPLETE",
        run_id=run_id,
        payload={
            "total_signals": len(signals),
            "recorded": recorded,
            "skipped": skipped,
        },
        origin=SOURCE_SYSTEM,
    )

    log.info(
        "Audit push complete: %d recorded, %d skipped (run_id=%s)",
        recorded, skipped, run_id,
    )

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    try:
        _write_last_run(
            run_id=run_id,
            recorded=recorded,
            skipped=skipped,
            signal_count=len(signals),
        )
    except Exception as e:  # never fail the push over the evidence file
        log.warning("Could not write %s: %s", LAST_RUN_PATH, e)

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    # Flush WAL so git can pick up changes
    try:
        from audit_trail.db import get_connection, close as audit_close

        conn = get_connection()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        audit_close()
        log.info("WAL checkpoint complete")
    except Exception as e:
        log.warning("WAL checkpoint failed (non-fatal): %s", e)

    return {"status": "ok", "recorded": recorded, "skipped": skipped, "run_id": run_id}


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# ---------------------------------------------------------------------------
# MySQL persistence verification
#
# Decision (issue #1564 item E): the audit trail persists to MySQL, not to git.
# The SQLite file at data/audit_trail.db matches .gitignore's `**/*.db`, so
# `git add data/audit_trail.db` can never stage it — the old "Commit results"
# line was a permanent no-op. audit_trail/recorder.py already dual-writes every
# row through audit_trail.mysql_client, so this module now *proves* that the
# write landed instead of trusting a fire-and-forget path.
# See docs/AUDIT_TRAIL_PERSISTENCE_DECISION_2026-12-08.md.
# ---------------------------------------------------------------------------


def _write_last_run(run_id: str, recorded: int, skipped: int, signal_count: int) -> dict:
    """Persist the run_id + counts so CI can verify this exact run later."""
    payload = {
        "run_id": run_id,
        "source_system": SOURCE_SYSTEM,
        "recorded": recorded,
        "skipped": skipped,
        "signals": signal_count,
        "pushed_at": datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    path = pathlib.Path(LAST_RUN_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    log.info("Wrote run evidence to %s", path)
    return payload


def _resolve_mysql_creds():
    """Return pymysql kwargs for the audit DB, or None when unconfigured.

    Prefers tools.db_env so this path honours the canonical resolution used by
    the rest of the pipeline (DB_PASSWORDS_JSON -> MYSQL_PASSWORD ->
    DB_STOCKS_PASSWORD -> DB_PASS_STOCKS -> AUDIT_DB_PASS). Falls back to the
    same order inline because quan-engine-live.yml checks out a sparse tree that
    does not include tools/ — the verify step must still work there.
    Returns None instead of raising so callers can distinguish "not configured"
    from "configured but broken".
    """
    try:
        from tools.db_env import get_stocks_creds
    except ImportError:
        log.info("tools.db_env not on PYTHONPATH (sparse checkout); resolving DB creds from env")
    except Exception as e:
        log.warning("tools.db_env failed (%s); resolving DB creds from env", e)
    else:
        try:
            creds = get_stocks_creds(raise_on_missing=False) or {}
        except Exception as e:
            log.warning("Could not resolve MySQL credentials via tools.db_env: %s", e)
            creds = {}
        if creds.get("password"):
            return creds
    return _resolve_mysql_creds_from_env()


def _resolve_mysql_creds_from_env():
    """Inline mirror of tools.db_env's stocks-credential order (no tools/ needed)."""
    password = None
    raw = (os.environ.get("DB_PASSWORDS_JSON") or "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {}
        if isinstance(parsed, dict):
            password = (parsed.get("stocks") or "").strip() or None
    for name in (
        "MYSQL_PASSWORD",
        "DB_STOCKS_PASSWORD",
        "DB_PASS_STOCKS",
        "DB_PASSWORD",
        "AUDIT_DB_PASS",
    ):
        if password:
            break
        value = (os.environ.get(name) or "").strip()
        if value:
            password = value
    if not password:
        return None
    try:
        port = int((os.environ.get("AUDIT_DB_PORT") or os.environ.get("DB_PORT_STOCKS") or "3306").strip())
    except ValueError:
        port = 3306
    return {
        "host": (os.environ.get("AUDIT_DB_HOST") or os.environ.get("DB_HOST_STOCKS") or "mysql.50webs.com").strip(),
        "user": (os.environ.get("AUDIT_DB_USER") or os.environ.get("DB_USER_STOCKS") or "ejaguiar1_stocks").strip(),
        "password": password,
        "database": (os.environ.get("AUDIT_DB_NAME") or os.environ.get("DB_NAME_STOCKS") or "ejaguiar1_stocks").strip(),
        "port": port,
        "connect_timeout": 30,
        "read_timeout": 60,
    }


def verify_mysql_persistence(run_id: str, expected: int = None,
                             connect=None, creds: dict = None) -> dict:
    """Confirm this run's picks exist in MySQL at_raw_picks + at_aggregation_runs.

    Parameters
    ----------
    run_id   : aggregation run id returned by start_run().
    expected : number of picks the SQLite push recorded (None = skip the count check).
    connect  : injectable callable(creds) -> DB connection (tests use a fake).
    creds    : pre-resolved pymysql kwargs (None = resolve from the environment).

    Returns
    -------
    dict with ``status`` in {"ok", "missing", "partial", "error", "skipped"}.
    Anything other than "ok" means the audit trail did NOT persist as intended.
    """
    if not run_id:
        return {"status": "error", "reason": "no run_id supplied"}

    creds = _resolve_mysql_creds() if creds is None else creds
    if not creds or not creds.get("password"):
        return {
            "status": "skipped",
            "run_id": run_id,
            "reason": (
                "no MySQL credentials resolved — set DB_PASSWORDS_JSON, "
                "MYSQL_PASSWORD, DB_STOCKS_PASSWORD or DB_PASS_STOCKS"
            ),
        }

    conn = None
    try:
        if connect is None:
            import pymysql  # imported lazily: SQLite-only runs do not need it
            conn = pymysql.connect(**creds)
        else:
            conn = connect(creds)
        cur = conn.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM at_raw_picks WHERE aggregation_run_id=%s",
            (run_id,),
        )
        row = cur.fetchone()
        rows = int(row[0]) if row and row[0] is not None else 0
        cur.execute(
            "SELECT status, raw_picks_count FROM at_aggregation_runs WHERE run_id=%s",
            (run_id,),
        )
        run_row = cur.fetchone()
    except Exception as e:
        return {
            "status": "error",
            "run_id": run_id,
            "reason": "%s: %s" % (type(e).__name__, e),
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    run_status = str(run_row[0]) if run_row else None
    problems = []
    if rows == 0:
        problems.append("no at_raw_picks rows carry this aggregation_run_id")
    if expected is not None and rows != expected:
        problems.append("expected %d rows, found %d" % (expected, rows))
    if not run_row:
        problems.append("no at_aggregation_runs row for this run_id")
    elif run_status.upper() != "COMPLETED":
        problems.append("run status is %r, not COMPLETED" % (run_status,))

    if rows == 0:
        status = "missing"
    elif problems:
        status = "partial"
    else:
        status = "ok"

    return {
        "status": status,
        "run_id": run_id,
        "rows": rows,
        "expected": expected,
        "run_status": run_status,
        "reasons": problems,
    }


def read_run_evidence(target: str) -> dict:
    """Read a run reference: a raw run_id or a JSON file from _write_last_run.

    Returns a dict with at least ``run_id`` (plus ``recorded``/``pushed_at``
    when the target is a JSON evidence file), or an empty dict.
    """
    if not target:
        return {}
    path = pathlib.Path(target)
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            log.warning("Could not read run evidence %s: %s", path, e)
            return {}
        return data if isinstance(data, dict) else {}
    return {"run_id": str(target).strip()}


def load_run_reference(target: str):
    """Resolve a run reference into (run_id, expected_row_count)."""
    data = read_run_evidence(target)
    if not data:
        return None, None
    return data.get("run_id"), data.get("recorded")


def _evidence_age_minutes(pushed_at):
    """Minutes since a run evidence file was written, or None if unparseable."""
    try:
        stamped = datetime.strptime(str(pushed_at), "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None
    stamped = stamped.replace(tzinfo=timezone.utc)
    return (datetime.now(tz=timezone.utc) - stamped).total_seconds() / 60.0


def main(argv=None) -> int:
<<<<<<< HEAD
=======
def main():
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    parser = argparse.ArgumentParser(description="Push QuanEngine signals into the central audit trail")
    parser.add_argument(
        "--refresh-only",
        action="store_true",
        help="Refresh active_signals.json without pushing anything to audit_trail",
    )
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    parser.add_argument(
        "--verify-last-run",
        action="store_true",
        help="Verify the most recent pushed run is present in MySQL (reads %s)" % LAST_RUN_PATH,
    )
    parser.add_argument(
        "--verify-run",
        metavar="RUN_ID_OR_JSON",
        help="Verify a specific run id, or a JSON file written by a previous push",
    )
    parser.add_argument(
        "--max-age-minutes",
        type=float,
        default=120.0,
        help=(
            "With --verify-last-run, fail when the evidence file is older than this "
            "many minutes (default 120) — a stale file means this cycle pushed nothing"
        ),
    )
    parser.add_argument(
        "--require-mysql",
        action="store_true",
        help="Exit non-zero when MySQL verification does not come back ok",
    )
    args = parser.parse_args(argv)

    if args.verify_last_run or args.verify_run:
        target = args.verify_run or LAST_RUN_PATH
        evidence = read_run_evidence(target)
        run_id, expected = evidence.get("run_id"), evidence.get("recorded")
        if not run_id:
            log.error("No run_id resolved from %s", target)
            return 2 if args.require_mysql else 0
        if args.verify_last_run:
            age = _evidence_age_minutes(evidence.get("pushed_at"))
            if age is None or age > args.max_age_minutes:
                log.error(
                    "Audit run evidence %s is stale (pushed_at=%s, age=%s min); "
                    "this cycle did not push any picks.",
                    target, evidence.get("pushed_at"), "?" if age is None else round(age, 1),
                )
                return 2 if args.require_mysql else 0
        result = verify_mysql_persistence(run_id, expected=expected)
        log.info("MySQL verification: %s", result)
        if result["status"] == "ok":
            return 0
        if not args.require_mysql:
            return 0
        log.error(
            "AUDIT TRAIL NOT PERSISTED: %s (run_id=%s)",
            result.get("reasons") or result.get("reason") or result["status"],
            run_id,
        )
        return 2

    refresh_active_signals()
    if args.refresh_only:
        return 0
<<<<<<< HEAD
=======
    args = parser.parse_args()

    refresh_active_signals()
    if args.refresh_only:
        return
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

    signals = load_signals(refresh=False)
    if not signals:
        log.info("No active signals to push to audit trail")
<<<<<<< HEAD
<<<<<<< HEAD
        return 0
=======
        return
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        return 0
>>>>>>> origin/main

    log.info("Pushing %d signals to audit trail...", len(signals))
    result = push_to_audit(signals)
    log.info("Result: %s", result)

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    if result.get("status") != "ok":
        return 3 if args.require_mysql else 0

    if args.require_mysql:
        verification = verify_mysql_persistence(
            result["run_id"], expected=result["recorded"]
        )
        log.info("MySQL verification: %s", verification)
        if verification["status"] != "ok":
            log.error("AUDIT TRAIL NOT PERSISTED: %s", verification)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
<<<<<<< HEAD
=======

if __name__ == "__main__":
    main()
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
