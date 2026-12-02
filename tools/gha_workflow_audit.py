#!/usr/bin/env python3
"""Local, git-first GitHub Actions workflow auditor.

Parses .github/workflows/*.yml|*.yaml, builds an expected-state matrix from
cron schedules, caches run state in SQLite, and (optionally) uses the `gh` CLI
to audit the latest run per workflow. Offline modes make no API calls.

Design goals:
  * read-only with respect to the repo, workflows, and databases it audits
  * deterministic/offline matrix whenever possible
  * cache run IDs so unchanged runs are never re-audited
  * redact secret-looking text before it is stored or printed

Usage:
  python3 /tmp/kilo/gha_workflow_audit.py --offline-matrix
  python3 /tmp/kilo/gha_workflow_audit.py --sync --scan-logs --digest
  python3 /tmp/kilo/gha_workflow_audit.py --digest
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Iterable

import yaml

try:  # optional dependency; the fallback is explicitly "interval unknown"
    from croniter import croniter  # type: ignore

    CRONITER_AVAILABLE = True
    CRONITER_ERROR = ""
except Exception as exc:  # pragma: no cover - depends on environment
    croniter = None  # type: ignore
    CRONITER_AVAILABLE = False
    CRONITER_ERROR = f"{type(exc).__name__}: {exc}"

DEFAULT_REPO_ROOT = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
DEFAULT_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
DEFAULT_DB = "/tmp/kilo/gha_audit.db"
DEFAULT_MATRIX = "/tmp/kilo/gha_workflow_matrix.json"
DEFAULT_DIGEST = "/tmp/kilo/gha_workflow_digest.md"

# Reused (copied) from tools/gha_daily_log_review.py so this script stays
# standalone in /tmp and never imports or writes into the repo.
HARD = re.compile(
    r"##\[error\]|Traceback \(most recent call last\)|pymysql\.err\.|CRITICAL|FATAL|"
    r"ERROR:|npm ERR!|Permission denied|Access denied|No such file or directory",
    re.I,
)
SOFT = re.compile(r"::warning|WARNING|WARN\b|deprecated|timeout", re.I)
BENIGN = re.compile(
    r"0 failed|no errors?|0 errors?|0 warnings?|expected|skipp(ed|ing)|dry.run|"
    r"on failure|allow.failure|continue-on-error|non-fatal|echo [\"']|print\(|cat <<|"
    r"heredoc|# matching",
    re.I,
)
REQUIRED = re.compile(
    r"\b(run|scan|train|backtest|validate|deploy|import|optimize|resolve|write|"
    r"export|fetch|pipeline|engine|screener|tracker|generator)\b",
    re.I,
)
ALLOW_SKIP = re.compile(
    r"on failure|notify|alert|upload|optional|dry.run|if changed|manual|informational|"
    r"weekly|post setup|skip notification|deliberate failure|no test files|other arm|"
    r"report final state|install chromium|surface failure|compute last-known-good|"
    r"open failure issue|job health|backup email|failure summary|re-resolve corrected "
    r"rows|closure breakdown|pick count summary|post combo findings|push results",
    re.I,
)

SECRET = re.compile(
    r"\b(token|password|passwd|secret|api[_-]?key|authorization|bearer)\b\s*[=:]\s*(\S+)",
    re.I,
)
BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._\-]+", re.I)
GH_TOKEN = re.compile(r"\b(gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+)\b")
URL_CREDS = re.compile(r"(https?://[^/\s:@]+:)[^/\s@]+@")

QUOTA_RE = re.compile(
    r"rate limit|secondary rate|quota|API limit|HTTP 403|HTTP 429", re.I
)
AUTH_RE = re.compile(
    r"not logged in|authentication|Bad credentials|HTTP 401|requires authentication",
    re.I,
)
FAILURE_CONCLUSIONS = {"failure", "timed_out", "startup_failure", "action_required"}


# --------------------------------------------------------------------------- #
# Redaction / small helpers
# --------------------------------------------------------------------------- #
def redact(value: Any) -> str:
    """Remove secret-looking material from text before storing/printing it."""
    s = str(value)
    s = SECRET.sub(lambda m: f"{m.group(1)}=***", s)
    s = BEARER.sub("Bearer ***", s)
    s = GH_TOKEN.sub("***", s)
    s = URL_CREDS.sub(r"\1***@", s)
    return s


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso(d: dt.datetime | None = None) -> str:
    d = d or utcnow()
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def is_true(v: Any) -> bool:
    if v is True:
        return True
    if isinstance(v, str):
        return v.strip().lower() in {"true", "yes", "on", "1"}
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v == 1
    return False


def median_or_none(values: Iterable[float], min_n: int = 1) -> tuple[float | None, int]:
    vals = [float(v) for v in values if v is not None]
    if len(vals) < min_n:
        return None, len(vals)
    return float(statistics.median(vals)), len(vals)


# --------------------------------------------------------------------------- #
# Workflow parsing
# --------------------------------------------------------------------------- #
def get_on(doc: dict) -> Any:
    """YAML 1.1 parses the key `on` as boolean True; accept every spelling."""
    for key in ("on", True, "true", "True", "ON"):
        try:
            if key in doc:
                return doc[key]
        except TypeError:
            continue
    return None


def extract_triggers(on_val: Any) -> tuple[list[str], bool, bool]:
    crons: list[str] = []
    dispatch = False
    push = False

    def visit(node: Any) -> None:
        nonlocal dispatch, push
        if isinstance(node, str):
            if node == "workflow_dispatch":
                dispatch = True
            elif node == "push":
                push = True
        elif isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            for key, val in node.items():
                k = str(key)
                if k == "schedule":
                    if isinstance(val, list):
                        for entry in val:
                            if isinstance(entry, dict):
                                cron = entry.get("cron") or entry.get("CRON")
                                if cron is not None and str(cron).strip():
                                    crons.append(str(cron).strip())
                    elif isinstance(val, dict):
                        cron = val.get("cron")
                        if cron is not None and str(cron).strip():
                            crons.append(str(cron).strip())
                elif k == "workflow_dispatch":
                    dispatch = True
                elif k == "push":
                    push = True

    visit(on_val)
    return crons, dispatch, push


def walk_flags(node: Any, out: dict[str, bool]) -> None:
    """Flag continue-on-error / cancel-in-progress anywhere in the document."""
    if isinstance(node, dict):
        for key, val in node.items():
            k = str(key)
            if k == "continue-on-error" and is_true(val):
                out["continue_on_error"] = True
            if k == "cancel-in-progress" and is_true(val):
                out["cancel_in_progress"] = True
            walk_flags(val, out)
    elif isinstance(node, list):
        for item in node:
            walk_flags(item, out)


def _nums(field: str) -> list[int]:
    out: list[int] = []
    for part in field.split(","):
        if "-" in part:
            try:
                a, b = part.split("-", 1); out.extend(range(int(a), int(b) + 1))
            except ValueError:
                continue
        elif part.isdigit():
            out.append(int(part))
    return sorted(set(out))

def _fallback_cron_interval(cron: str) -> tuple[int | None, str | None]:
    """Best-effort interval for common crons when croniter is unavailable."""
    parts = cron.split()
    if len(parts) != 5:
        return None, "unsupported cron shape"
    minute, hour, dom, month, dow = parts
    if minute.startswith("*/"):
        try: return int(minute[2:]) * 60, "fallback minute-step"
        except ValueError: return None, "bad minute step"
    if "/" in minute:
        try: return int(minute.split("/", 1)[1]) * 60, "fallback minute-step"
        except ValueError: return None, "bad minute step"
    mins = _nums(minute)
    hrs = _nums(hour)
    if minute != "*" and hour == "*" and len(mins) == 1:
        return 3600, "fallback hourly"
    if len(mins) >= 2:
        gaps = [b - a for a, b in zip(mins, mins[1:])] + [60 + mins[0] - mins[-1]]
        return min(gaps) * 60, "fallback minute-list"
    if len(hrs) >= 2:
        gaps = [b - a for a, b in zip(hrs, hrs[1:])] + [24 + hrs[0] - hrs[-1]]
        return min(gaps) * 3600, "fallback hour-list"
    if len(hrs) == 1 and minute.isdigit():
        if dom == "*" and month == "*" and dow == "*":
            return 86400, "fallback daily"
        if dom == "*" and dow != "*":
            return 86400, "fallback weekday"
        return 30 * 86400, "fallback monthly"
    if minute == "*" and hour == "*":
        return 60, "fallback every-minute"
    return None, "unsupported cron expression"


def cron_interval_seconds(cron: str) -> tuple[int | None, str | None]:
    if not CRONITER_AVAILABLE or croniter is None:
        return _fallback_cron_interval(cron)
    try:
        base = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        it = croniter(cron, base)
        first = it.get_next(dt.datetime)
        second = it.get_next(dt.datetime)
        seconds = int(round((second - first).total_seconds()))
        if seconds <= 0:
            return None, "croniter returned a non-positive interval"
        return seconds, None
    except Exception as exc:
        return None, f"croniter error: {type(exc).__name__}: {exc}"


def parse_workflow_file(path: Path, rel: str) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "path": rel,
        "name": path.stem,
        "crons": [],
        "scheduled": False,
        "workflow_dispatch": False,
        "push": False,
        "interval_sec": None,
        "stale_threshold_sec": None,
        "interval_unknown": False,
        "interval_unknown_reason": None,
        "flags": {"continue_on_error": False, "cancel_in_progress": False},
        "parse_error": None,
    }
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        doc = yaml.safe_load(text)
    except Exception as exc:
        entry["parse_error"] = f"{type(exc).__name__}: {exc}"
        return entry

    if not isinstance(doc, dict):
        entry["parse_error"] = f"top-level YAML is {type(doc).__name__}, not a mapping"
        return entry

    name = doc.get("name")
    if name is not None:
        entry["name"] = str(name)

    crons, dispatch, push = extract_triggers(get_on(doc))
    entry["crons"] = crons
    entry["scheduled"] = bool(crons)
    entry["workflow_dispatch"] = dispatch
    entry["push"] = push
    walk_flags(doc, entry["flags"])

    if crons:
        known: list[int] = []
        errors: list[str] = []
        for cron in crons:
            seconds, err = cron_interval_seconds(cron)
            if seconds is not None:
                known.append(seconds)
            else:
                errors.append(f"{cron}: {err}")
        if known:
            interval = min(known)
            entry["interval_sec"] = interval
            entry["stale_threshold_sec"] = int(interval * 1.5)
            # Some crons may still be unknown; keep the first reason as context.
            if errors:
                entry["interval_unknown_reason"] = "; ".join(errors)
        else:
            entry["interval_unknown"] = True
            entry["interval_unknown_reason"] = (
                "; ".join(errors) if errors else "no interval could be computed"
            )
    return entry


def build_matrix(repo_root: Path) -> dict[str, Any]:
    wf_dir = repo_root / ".github" / "workflows"
    files = sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml")))
    entries = [
        parse_workflow_file(p, p.relative_to(repo_root).as_posix()) for p in files
    ]
    counts = {
        "workflow_files": len(entries),
        "scheduled": sum(1 for e in entries if e["scheduled"]),
        "workflow_dispatch": sum(1 for e in entries if e["workflow_dispatch"]),
        "push": sum(1 for e in entries if e["push"]),
        "continue_on_error": sum(
            1 for e in entries if e["flags"]["continue_on_error"]
        ),
        "cancel_in_progress": sum(
            1 for e in entries if e["flags"]["cancel_in_progress"]
        ),
        "parse_errors": sum(1 for e in entries if e["parse_error"]),
        "interval_known": sum(
            1 for e in entries if e["scheduled"] and e["interval_sec"] is not None
        ),
        "interval_unknown": sum(1 for e in entries if e["interval_unknown"]),
    }
    return {
        "generated_at": iso(),
        "repo_root": str(repo_root),
        "workflows_dir": str(wf_dir),
        "croniter_available": CRONITER_AVAILABLE,
        "croniter_error": CRONITER_ERROR or None,
        "counts": counts,
        "workflows": entries,
    }


def matrix_summary(matrix: dict[str, Any], sample: int = 5) -> dict[str, Any]:
    scheduled = [e for e in matrix["workflows"] if e["scheduled"]]
    chosen = scheduled[:sample] if sample > 0 else scheduled
    return {
        "generated_at": matrix["generated_at"],
        "repo_root": matrix["repo_root"],
        "croniter_available": matrix["croniter_available"],
        "croniter_error": matrix["croniter_error"],
        "counts": matrix["counts"],
        "sample_scheduled": [
            {
                "path": e["path"],
                "name": e["name"],
                "crons": e["crons"],
                "interval_sec": e["interval_sec"],
                "stale_threshold_sec": e["stale_threshold_sec"],
                "interval_unknown": e["interval_unknown"],
                "interval_unknown_reason": e["interval_unknown_reason"],
            }
            for e in chosen
        ],
    }


# --------------------------------------------------------------------------- #
# SQLite cache
# --------------------------------------------------------------------------- #
def connect_db(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS workflows (
            path TEXT PRIMARY KEY,
            name TEXT,
            cron TEXT,
            interval_sec INTEGER,
            flags TEXT
        );
        CREATE TABLE IF NOT EXISTS runs (
            workflow_path TEXT NOT NULL,
            run_id INTEGER NOT NULL,
            status TEXT,
            conclusion TEXT,
            created_at TEXT,
            duration_sec REAL,
            audited_at TEXT,
            hard_error INTEGER DEFAULT 0,
            skipped_required INTEGER DEFAULT 0,
            duration_anomaly INTEGER DEFAULT 0,
            evidence TEXT,
            PRIMARY KEY (workflow_path, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_runs_workflow ON runs(workflow_path);
        CREATE INDEX IF NOT EXISTS idx_runs_audited ON runs(audited_at);
        CREATE TABLE IF NOT EXISTS workflow_stats (
            workflow_path TEXT PRIMARY KEY,
            median_duration_sec REAL,
            sample_n INTEGER,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS sync_state (
            workflow_path TEXT PRIMARY KEY,
            workflow_id INTEGER,
            last_synced_at TEXT,
            sync_status TEXT,
            last_error TEXT
        );
        """
    )
    conn.commit()
    return conn


def upsert_workflows(conn: sqlite3.Connection, matrix: dict[str, Any]) -> None:
    now = iso()
    for e in matrix["workflows"]:
        conn.execute(
            """
            INSERT INTO workflows(path, name, cron, interval_sec, flags)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                name=excluded.name,
                cron=excluded.cron,
                interval_sec=excluded.interval_sec,
                flags=excluded.flags
            """,
            (
                e["path"],
                e["name"],
                json.dumps(e["crons"]),
                e["interval_sec"],
                json.dumps(e["flags"]),
            ),
        )
    conn.commit()


def upsert_sync_state(
    conn: sqlite3.Connection,
    path: str,
    workflow_id: int | None,
    status: str,
    error: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO sync_state(workflow_path, workflow_id, last_synced_at, sync_status, last_error)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(workflow_path) DO UPDATE SET
            workflow_id=COALESCE(excluded.workflow_id, sync_state.workflow_id),
            last_synced_at=excluded.last_synced_at,
            sync_status=excluded.sync_status,
            last_error=excluded.last_error
        """,
        (path, workflow_id, iso(), status, redact(error) if error else None),
    )


def prior_durations(
    conn: sqlite3.Connection, workflow_path: str, exclude_run_id: int | None = None
) -> list[float]:
    if exclude_run_id is None:
        rows = conn.execute(
            """
            SELECT duration_sec FROM runs
            WHERE workflow_path=? AND status='completed' AND duration_sec IS NOT NULL
            ORDER BY created_at DESC LIMIT 20
            """,
            (workflow_path,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT duration_sec FROM runs
            WHERE workflow_path=? AND run_id<>? AND status='completed'
              AND duration_sec IS NOT NULL
            ORDER BY created_at DESC LIMIT 20
            """,
            (workflow_path, exclude_run_id),
        ).fetchall()
    return [float(r["duration_sec"]) for r in rows]


def recompute_workflow_stats(conn: sqlite3.Connection, workflow_path: str) -> None:
    durations = prior_durations(conn, workflow_path)
    med, n = median_or_none(durations, 1)
    conn.execute(
        """
        INSERT INTO workflow_stats(workflow_path, median_duration_sec, sample_n, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(workflow_path) DO UPDATE SET
            median_duration_sec=excluded.median_duration_sec,
            sample_n=excluded.sample_n,
            updated_at=excluded.updated_at
        """,
        (workflow_path, med, n, iso()),
    )


def anomaly_for_run(
    conn: sqlite3.Connection, workflow_path: str, run_id: int, duration: float | None
) -> tuple[int, float | None, int]:
    if duration is None:
        return 0, None, 0
    med, n = median_or_none(prior_durations(conn, workflow_path, run_id), 3)
    if med is None or med <= 0:
        return 0, med, n
    flagged = int(duration < 0.3 * med or duration > 2.5 * med)
    return flagged, med, n


# --------------------------------------------------------------------------- #
# gh CLI
# --------------------------------------------------------------------------- #
class GhError(RuntimeError):
    pass


class GhQuotaError(GhError):
    pass


class GhAuthError(GhError):
    pass


def run_gh(args: list[str], timeout: int = 180) -> str:
    if not shutil.which("gh"):
        raise GhError("gh CLI not installed")
    try:
        proc = subprocess.run(
            ["gh", *args], capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        raise GhError(f"gh timed out after {timeout}s: {' '.join(args[:3])}")
    except Exception as exc:
        raise GhError(f"could not run gh: {type(exc).__name__}: {exc}")
    if proc.returncode != 0:
        msg = redact((proc.stderr or proc.stdout or "").strip())[:600]
        if QUOTA_RE.search(msg):
            raise GhQuotaError(msg)
        if AUTH_RE.search(msg):
            raise GhAuthError(msg)
        raise GhError(msg or f"gh exited {proc.returncode}")
    return proc.stdout


def gh_precheck() -> tuple[bool, str]:
    if not shutil.which("gh"):
        return False, "gh CLI not installed"
    try:
        proc = subprocess.run(
            ["gh", "auth", "status"], capture_output=True, text=True, timeout=20
        )
    except Exception as exc:
        return False, f"gh auth status failed: {type(exc).__name__}: {exc}"
    if proc.returncode != 0:
        msg = redact((proc.stdout + proc.stderr).strip())[:400]
        return False, msg or "gh is not authenticated"
    return True, "ok"


def parse_json_stream(text: str) -> list[dict[str, Any]]:
    """Parse gh --paginate output: concatenated objects/arrays, or --slurp arrays."""
    decoder = json.JSONDecoder()
    items: list[dict[str, Any]] = []
    i = 0
    n = len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        try:
            obj, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            break
        i = end
        if isinstance(obj, list):
            items.extend(x for x in obj if isinstance(x, dict))
        elif isinstance(obj, dict):
            wrapped = False
            for key in ("workflows", "workflow_runs", "jobs"):
                if isinstance(obj.get(key), list):
                    items.extend(x for x in obj[key] if isinstance(x, dict))
                    wrapped = True
                    break
            if not wrapped:
                items.append(obj)
    return items


# --------------------------------------------------------------------------- #
# Sync
# --------------------------------------------------------------------------- #
def sync_latest_runs(
    conn: sqlite3.Connection,
    matrix: dict[str, Any],
    repo: str,
    sleep_s: float,
    max_workflows: int = 0,
) -> dict[str, Any]:
    ok, msg = gh_precheck()
    if not ok:
        return {
            "status": "unavailable",
            "reason": msg,
            "hint": "run `gh auth login` (or restore the token) and retry; no API calls were made",
        }

    try:
        raw = run_gh(
            ["api", f"repos/{repo}/actions/workflows?per_page=100", "--paginate"]
        )
        remote = parse_json_stream(raw)
    except GhQuotaError as exc:
        return {"status": "quota", "reason": str(exc), "fetched": 0, "cached": 0}
    except GhAuthError as exc:
        return {"status": "auth", "reason": str(exc), "fetched": 0, "cached": 0}
    except GhError as exc:
        return {"status": "error", "reason": str(exc), "fetched": 0, "cached": 0}

    id_by_path: dict[str, int] = {}
    for w in remote:
        p = str(w.get("path") or "").replace("\\", "/")
        if p and w.get("id") is not None:
            id_by_path[p] = int(w["id"])

    workflows = matrix["workflows"]
    if max_workflows and max_workflows > 0:
        workflows = workflows[:max_workflows]

    fetched = cached = updated = errors = 0
    status = "ok"
    error_samples: list[str] = []
    stopped_reason: str | None = None

    for index, wf in enumerate(workflows, 1):
        path = wf["path"]
        wid = id_by_path.get(path)
        if wid is None:
            upsert_sync_state(conn, path, None, "not_on_remote")
            continue
        try:
            raw = run_gh(
                ["api", f"repos/{repo}/actions/workflows/{wid}/runs?per_page=1"]
            )
            payload = json.loads(raw) if raw.strip() else {}
            run_list = payload.get("workflow_runs") or []
        except (GhQuotaError, GhAuthError) as exc:
            status = "quota" if isinstance(exc, GhQuotaError) else "auth"
            stopped_reason = str(exc)
            upsert_sync_state(conn, path, wid, status, stopped_reason)
            break
        except GhError as exc:
            errors += 1
            if len(error_samples) < 5:
                error_samples.append(f"{path}: {exc}")
            upsert_sync_state(conn, path, wid, "error", str(exc))
            continue

        if not run_list:
            upsert_sync_state(conn, path, wid, "ok")
            continue

        run = run_list[0]
        run_id = int(run["id"])
        run_status = run.get("status")
        conclusion = run.get("conclusion")
        created_at = run.get("created_at")

        existing = conn.execute(
            "SELECT status, audited_at FROM runs WHERE workflow_path=? AND run_id=?",
            (path, run_id),
        ).fetchone()
        if (
            existing
            and existing["status"] == "completed"
            and existing["audited_at"] is not None
        ):
            cached += 1
            upsert_sync_state(conn, path, wid, "ok")
            continue

        started = parse_ts(run.get("run_started_at") or run.get("created_at"))
        updated_ts = parse_ts(run.get("updated_at"))
        duration = None
        if run_status == "completed" and started and updated_ts:
            duration = max(0.0, (updated_ts - started).total_seconds())

        anomaly, _med, _n = anomaly_for_run(conn, path, run_id, duration)

        if existing:
            conn.execute(
                """
                UPDATE runs SET status=?, conclusion=?, created_at=?, duration_sec=?,
                    audited_at=NULL, hard_error=0, skipped_required=0,
                    duration_anomaly=?, evidence=NULL
                WHERE workflow_path=? AND run_id=?
                """,
                (
                    run_status,
                    conclusion,
                    created_at,
                    duration,
                    anomaly,
                    path,
                    run_id,
                ),
            )
            updated += 1
        else:
            conn.execute(
                """
                INSERT INTO runs(workflow_path, run_id, status, conclusion, created_at,
                    duration_sec, audited_at, hard_error, skipped_required,
                    duration_anomaly, evidence)
                VALUES (?, ?, ?, ?, ?, ?, NULL, 0, 0, ?, NULL)
                """,
                (
                    path,
                    run_id,
                    run_status,
                    conclusion,
                    created_at,
                    duration,
                    anomaly,
                ),
            )
            fetched += 1

        recompute_workflow_stats(conn, path)
        upsert_sync_state(conn, path, wid, "ok")
        conn.commit()

        if index < len(workflows) and sleep_s > 0:
            time.sleep(sleep_s)

    conn.commit()
    return {
        "status": status,
        "fetched": fetched,
        "updated": updated,
        "cached": cached,
        "errors": errors,
        "error_samples": error_samples,
        "stopped_reason": stopped_reason,
        "remote_workflows": len(id_by_path),
    }


# --------------------------------------------------------------------------- #
# Log scan
# --------------------------------------------------------------------------- #
def scan_run(repo: str, run_id: int, max_lines: int) -> tuple[int, int, dict[str, Any]]:
    evidence: dict[str, Any] = {
        "hard": [],
        "soft": [],
        "skipped_required": [],
        "log_error": None,
        "jobs_error": None,
    }
    try:
        log = run_gh(
            ["run", "view", str(run_id), "-R", repo, "--log"], timeout=600
        )
    except (GhQuotaError, GhAuthError):
        raise
    except GhError as exc:
        evidence["log_error"] = str(exc)
        return 0, 0, evidence

    hard: list[str] = []
    soft: list[str] = []
    for line in log.splitlines():
        clean = redact(line.strip())
        if not clean or BENIGN.search(clean):
            continue
        if HARD.search(clean):
            hard.append(clean[-300:])
        elif SOFT.search(clean):
            soft.append(clean[-300:])
        if len(hard) >= max_lines:
            break
    evidence["hard"] = hard
    evidence["soft"] = soft[:max_lines]

    skipped: list[str] = []
    try:
        raw = run_gh(
            ["api", f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"],
            timeout=120,
        )
        jobs = json.loads(raw) if raw.strip() else {}
        for job in jobs.get("jobs", []):
            for step in job.get("steps") or []:
                if step.get("conclusion") != "skipped":
                    continue
                name = step.get("name") or ""
                if REQUIRED.search(name) and not ALLOW_SKIP.search(name):
                    skipped.append(f"{job.get('name')} :: {name}")
    except (GhQuotaError, GhAuthError):
        raise
    except Exception as exc:
        evidence["jobs_error"] = redact(f"{type(exc).__name__}: {exc}")[:300]

    evidence["skipped_required"] = [redact(s) for s in skipped[:max_lines]]
    return len(hard), len(skipped), evidence


def scan_new_runs(
    conn: sqlite3.Connection, repo: str, max_lines: int, sleep_s: float
) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT workflow_path, run_id FROM runs
        WHERE audited_at IS NULL AND status='completed'
        ORDER BY created_at ASC
        """
    ).fetchall()
    scanned = hard_runs = skipped_runs = 0
    status = "ok"
    stopped_reason: str | None = None
    errors: list[str] = []

    for index, row in enumerate(rows):
        try:
            hard_n, skip_n, evidence = scan_run(repo, int(row["run_id"]), max_lines)
        except (GhQuotaError, GhAuthError) as exc:
            status = "quota" if isinstance(exc, GhQuotaError) else "auth"
            stopped_reason = str(exc)
            break
        except GhError as exc:
            errors.append(f"{row['workflow_path']}#{row['run_id']}: {exc}")
            continue

        now = iso()
        conn.execute(
            """
            UPDATE runs SET audited_at=?, hard_error=?, skipped_required=?, evidence=?
            WHERE workflow_path=? AND run_id=?
            """,
            (
                now,
                hard_n,
                skip_n,
                json.dumps(evidence),
                row["workflow_path"],
                row["run_id"],
            ),
        )
        conn.commit()
        scanned += 1
        if hard_n:
            hard_runs += 1
        if skip_n:
            skipped_runs += 1
        if index < len(rows) - 1 and sleep_s > 0:
            time.sleep(sleep_s)

    conn.commit()
    return {
        "status": status,
        "pending_before": len(rows),
        "scanned": scanned,
        "hard_error_runs": hard_runs,
        "skipped_required_runs": skipped_runs,
        "errors": len(errors),
        "error_samples": errors[:5],
        "stopped_reason": stopped_reason,
    }


# --------------------------------------------------------------------------- #
# Digest
# --------------------------------------------------------------------------- #
def load_json(text: str | None) -> dict[str, Any]:
    if not text:
        return {}
    try:
        val = json.loads(text)
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "n/a"
    return f"{seconds:.1f}s" if seconds < 120 else f"{seconds / 60:.1f}m"


def fmt_age(seconds: float) -> str:
    if seconds < 3600:
        return f"{seconds / 60:.1f}m"
    if seconds < 86400:
        return f"{seconds / 3600:.1f}h"
    return f"{seconds / 86400:.1f}d"


def write_digest(conn: sqlite3.Connection, matrix: dict[str, Any], out_path: str) -> dict[str, Any]:
    now = utcnow()
    wf_by_path = {e["path"]: e for e in matrix["workflows"]}

    # Latest stored run per workflow.
    latest: dict[str, sqlite3.Row] = {}
    for row in conn.execute(
        "SELECT * FROM runs ORDER BY created_at ASC, run_id ASC"
    ).fetchall():
        latest[row["workflow_path"]] = row

    sync_rows = {
        r["workflow_path"]: r
        for r in conn.execute("SELECT * FROM sync_state").fetchall()
    }
    stats = {
        r["workflow_path"]: r
        for r in conn.execute("SELECT * FROM workflow_stats").fetchall()
    }

    critical: list[str] = []
    silent: list[str] = []
    anomaly: list[str] = []
    stale: list[str] = []
    never_ran: list[str] = []
    unknown_interval: list[str] = []
    not_synced: list[str] = []

    # Findings from cached run rows.
    for row in conn.execute(
        "SELECT * FROM runs ORDER BY created_at DESC, run_id DESC"
    ).fetchall():
        ev = load_json(row["evidence"])
        path = row["workflow_path"]
        entry = wf_by_path.get(path, {"name": path})
        label = f"`{entry['name']}` (`{path}`) run `{row['run_id']}`"
        if row["hard_error"]:
            lines = ev.get("hard") or []
            detail = "; ".join(f"`{redact(x)}`" for x in lines[:3]) or "hard-error pattern matched"
            critical.append(f"- {label}: conclusion={row['conclusion']} hard={row['hard_error']} — {detail}")
        elif row["conclusion"] in FAILURE_CONCLUSIONS:
            critical.append(
                f"- {label}: conclusion={row['conclusion']} (no hard-error log pattern captured)"
            )
        if row["skipped_required"]:
            skips = ev.get("skipped_required") or []
            detail = "; ".join(f"`{redact(x)}`" for x in skips[:3]) or "required step skipped"
            silent.append(
                f"- {label}: skipped_required={row['skipped_required']} — {detail}"
            )
        if row["duration_anomaly"]:
            s = stats.get(path)
            med = s["median_duration_sec"] if s else None
            n = s["sample_n"] if s else 0
            anomaly.append(
                f"- {label}: duration={fmt_duration(row['duration_sec'])} vs rolling median "
                f"{fmt_duration(med)} (n={n}); flag rule <0.3x or >2.5x"
            )
        if ev.get("log_error"):
            # Not a required group; retain as exact evidence in a note block.
            pass

    # Expected-state findings.
    for entry in matrix["workflows"]:
        path = entry["path"]
        srow = sync_rows.get(path)
        sync_status = srow["sync_status"] if srow else None
        latest_run = latest.get(path)

        if entry["scheduled"]:
            if entry["interval_sec"] is None:
                unknown_interval.append(
                    f"- `{entry['name']}` (`{path}`) cron={entry['crons']} — "
                    f"{entry['interval_unknown_reason'] or 'interval unknown'}"
                )
            elif latest_run is None:
                if sync_status == "ok":
                    never_ran.append(
                        f"- `{entry['name']}` (`{path}`) cron={entry['crons']} — "
                        "no runs returned by a successful sync"
                    )
                elif sync_status is None:
                    not_synced.append(
                        f"- `{entry['name']}` (`{path}`) cron={entry['crons']} — "
                        "no sync_state (run --sync to classify never-ran)"
                    )
            else:
                created = parse_ts(latest_run["created_at"])
                if created is not None:
                    age = (now - created).total_seconds()
                    threshold = entry["stale_threshold_sec"] or int(
                        1.5 * entry["interval_sec"]
                    )
                    if age > threshold:
                        stale.append(
                            f"- `{entry['name']}` (`{path}`) last_run={latest_run['created_at']} "
                            f"run={latest_run['run_id']} age={fmt_age(age)} > "
                            f"threshold={fmt_age(threshold)} (1.5x interval "
                            f"{fmt_duration(entry['interval_sec'])})"
                        )
        else:
            # Non-scheduled workflows can still never have run; report only when
            # a successful sync confirmed an empty run list.
            if latest_run is None and sync_status == "ok":
                never_ran.append(
                    f"- `{entry['name']}` (`{path}`) — no runs (manual/push workflow)"
                )

    counts = {
        "workflows": len(matrix["workflows"]),
        "scheduled": matrix["counts"]["scheduled"],
        "manual": matrix["counts"]["workflow_dispatch"],
        "push": matrix["counts"]["push"],
        "continue_on_error": matrix["counts"]["continue_on_error"],
        "cancel_in_progress": matrix["counts"]["cancel_in_progress"],
        "croniter_available": CRONITER_AVAILABLE,
        "critical": len(critical),
        "silent": len(silent),
        "anomaly": len(anomaly),
        "stale": len(stale),
        "never_ran": len(never_ran),
        "unknown_interval": len(unknown_interval),
        "not_synced": len(not_synced),
    }

    sync_status_counts: dict[str, int] = {}
    for r in sync_rows.values():
        key = r["sync_status"] or "unknown"
        sync_status_counts[key] = sync_status_counts.get(key, 0) + 1
    for e in matrix["workflows"]:
        if e["path"] not in sync_rows:
            sync_status_counts["no_sync_state"] = (
                sync_status_counts.get("no_sync_state", 0) + 1
            )

    lines: list[str] = [
        f"# GHA workflow audit digest — {now:%Y-%m-%dT%H:%MZ}",
        "",
        f"Repo root: `{matrix['repo_root']}`",
        f"croniter: {'available' if CRONITER_AVAILABLE else 'NOT INSTALLED — intervals marked unknown'}",
        "",
        "## Counts",
        "",
        f"- workflows: **{counts['workflows']}**",
        f"- scheduled: **{counts['scheduled']}** · workflow_dispatch: **{counts['manual']}** · push: **{counts['push']}**",
        f"- continue-on-error: **{counts['continue_on_error']}** · cancel-in-progress: **{counts['cancel_in_progress']}**",
        f"- CRITICAL: **{counts['critical']}** · SILENT: **{counts['silent']}** · ANOMALY: **{counts['anomaly']}** · STALE: **{counts['stale']}** · NEVER_RAN: **{counts['never_ran']}**",
        f"- unknown interval: **{counts['unknown_interval']}** · scheduled not yet synced: **{counts['not_synced']}**",
        "",
        "## CRITICAL",
        "",
    ]
    lines.extend(critical or ["- none"])
    lines.extend(["", "## SILENT", ""])
    lines.extend(silent or ["- none"])
    lines.extend(["", "## ANOMALY", ""])
    lines.extend(anomaly or ["- none"])
    lines.extend(["", "## STALE", ""])
    lines.extend(stale or ["- none"])
    lines.extend(["", "## NEVER_RAN", ""])
    lines.extend(never_ran or ["- none"])

    if unknown_interval:
        lines.extend(["", "## UNKNOWN_INTERVAL", ""])
        lines.extend(unknown_interval)

    lines.extend(
        [
            "",
            "## Sync coverage",
            "",
            ", ".join(f"{k}={v}" for k, v in sorted(sync_status_counts.items()))
            or "no sync state (run --sync)",
            "",
            "## Notes",
            "",
            "- STALE uses 1.5x the cron-derived interval (hourly >90m, daily >36h).",
            "- NEVER_RAN means a successful sync returned an empty run list; unsynced workflows are not classified.",
            "- Run evidence is redacted at capture time; only matched log lines are stored.",
            "",
        ]
    )

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text("\n".join(lines), encoding="utf-8")
    return {"path": out_path, "counts": counts, "sync_status": sync_status_counts}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def write_matrix(matrix: dict[str, Any], out_path: str) -> None:
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(out_path).with_suffix(Path(out_path).suffix + ".tmp")
    tmp.write_text(json.dumps(matrix, indent=2, sort_keys=False), encoding="utf-8")
    tmp.replace(out_path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Local git-first GitHub Actions workflow auditor"
    )
    ap.add_argument("--repo-root", default=DEFAULT_REPO_ROOT)
    ap.add_argument("--repo", default=DEFAULT_REPO, help="owner/repo for gh API")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--matrix-out", default=DEFAULT_MATRIX)
    ap.add_argument("--digest-out", default=DEFAULT_DIGEST)
    ap.add_argument(
        "--offline-matrix",
        action="store_true",
        help="parse workflows and write/print the matrix; no API calls",
    )
    ap.add_argument("--sync", action="store_true", help="fetch latest run per workflow")
    ap.add_argument("--scan-logs", action="store_true", help="scan logs for new run IDs")
    ap.add_argument("--digest", action="store_true", help="write grouped markdown digest")
    ap.add_argument(
        "--max-workflows",
        type=int,
        default=0,
        help="sync only the first N workflows (0 = all; debugging aid)",
    )
    ap.add_argument(
        "--sleep",
        type=float,
        default=0.1,
        help="seconds between gh API calls (default 0.1; avoids secondary limits)",
    )
    ap.add_argument(
        "--max-lines", type=int, default=5, help="max evidence lines per run"
    )
    ap.add_argument(
        "--sample", type=int, default=5, help="scheduled workflows in stdout sample"
    )
    ap.add_argument(
        "--print-full",
        action="store_true",
        help="with --offline-matrix, print the full JSON matrix to stdout",
    )
    args = ap.parse_args(argv)

    if not any([args.offline_matrix, args.sync, args.scan_logs, args.digest]):
        args.offline_matrix = True

    repo_root = Path(args.repo_root).expanduser().resolve()
    if not (repo_root / ".github" / "workflows").is_dir():
        print(
            json.dumps(
                {
                    "status": "error",
                    "reason": f"no .github/workflows under {repo_root}",
                },
                indent=2,
            )
        )
        return 2

    matrix = build_matrix(repo_root)
    write_matrix(matrix, args.matrix_out)

    conn = connect_db(args.db)
    upsert_workflows(conn, matrix)

    result: dict[str, Any] = {
        "matrix": matrix_summary(matrix, sample=args.sample),
        "matrix_path": args.matrix_out,
        "db_path": args.db,
    }

    if args.sync:
        result["sync"] = sync_latest_runs(
            conn, matrix, args.repo, args.sleep, args.max_workflows
        )
    if args.scan_logs:
        result["scan"] = scan_new_runs(conn, args.repo, args.max_lines, args.sleep)
    if args.digest:
        result["digest"] = write_digest(conn, matrix, args.digest_out)

    conn.close()

    if args.offline_matrix and args.print_full:
        print(json.dumps(matrix, indent=2))
    else:
        print(json.dumps(result, indent=2, default=str))

    # Exit codes: 0 fully ok, 2 for unavailable/partial/quota/auth so callers
    # can distinguish "no API" from "audit found findings".
    for key in ("sync", "scan"):
        status = result.get(key, {}).get("status")
        if status in {"unavailable", "quota", "auth", "error"}:
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
