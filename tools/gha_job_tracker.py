"""Track every GitHub Actions workflow, its jobs, and its last N runs — logs included.

Why this exists
---------------
A conclusion badge is not evidence. Three separate failure classes are invisible
in `gh run list`:

1. **Masked failures.** A step with `continue-on-error: true` can fail while the
   job and the run still report `success`. The badge is green; the work did not
   happen.
2. **Symbol / asset-class mismatches.** Logs like `symbol lookup failed: BTCUSDT`
   mean a crypto ticker was resolved against the stock database. The run is
   "successful" because the strategy layer swallowed the miss.
3. **Warning-level rot.** Node runtime deprecations, shellcheck hits, 404s on a
   missing artefact — all pass, all noise that hides the next real break.

So this tool stores the *log text*, not just the metadata, and mines it.

Data layout
-----------
    reports/gha_tracker/gha_job_tracker.sqlite3   the index (queryable)
    reports/gha_tracker/logs/<run_id>/<job_id>.log.gz   per-job log text

Tables: `workflows`, `runs`, `run_jobs`, `findings`, `meta`. Logs are gzipped on
disk and referenced from `run_jobs.log_path`; the log text is never stored in
SQLite (it would bloat the file past usefulness).

Re-running is safe and resumable, and a second pass is cheap: a run already
stored as completed, on the same `run_attempt`, with every job's log text on disk
is skipped without fetching its jobs page or its log zip (`--force` overrides).
A rerun bumps `run_attempt`, so it is collected again; an in-progress run is
recorded but not downloaded until it settles.

Usage
-----
    GH_TOKEN=$(gh auth token) python3 tools/gha_job_tracker.py --runs-per-workflow 2
    python3 tools/gha_job_tracker.py --report          # rewrite SUMMARY.md from the DB

Rate limits
-----------
Roughly 2k API calls for ~410 workflows x 2 runs x (runs + jobs + logs). The
token bucket is 5,000/hour, so a full pass fits; `--max-api-calls` stops cleanly
and the next invocation resumes.
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "reports" / "gha_tracker" / "gha_job_tracker.sqlite3"
DEFAULT_LOGS = ROOT / "reports" / "gha_tracker" / "logs"
SUMMARY = ROOT / "reports" / "gha_tracker" / "SUMMARY.md"
WORKFLOW_DIR = ROOT / ".github" / "workflows"

REPO = os.environ.get("GHA_TRACKER_REPO", "eltonaguiar/findtorontoevents_antigravity.ca")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""

# ---------------------------------------------------------------- log mining

# severity: 'mask' means the run can be green while this is true.
PATTERNS: list[tuple[str, str, re.Pattern]] = [
    ("symbol_lookup_failed", "high", re.compile(
        r"symbol lookup failed|symbol .{0,40}not found|could not resolve symbol|"
        r"unknown symbol|unable to resolve symbol|no data (?:for|on) symbol",
        re.I)),
    # Precision matters more than recall here. A *bare* co-occurrence of the
    # words "crypto" and "stocks" is usually a page title ("Crypto, Forex &
    # Stocks") or a count line ("Stocks: 0 | Crypto: 0"), not a defect. Only a
    # stated category conflict counts.
    ("asset_class_mismatch", "high", re.compile(
        r"upstream category=\S+\s+but\s+classifier=\S+|classifier=\S+\s+but\s+upstream|"
        r"mistag(?:ged| override)?\b|"
        r"not found in (?:the )?(?:stock|equity) (?:database|db)|"
        r"(?:stock|equity) (?:symbol|ticker)[^\n]{0,40}(?:not found|unknown|missing)",
        re.I)),
    ("http_401_403", "high", re.compile(r"\b(?:HTTP )?(?:401|403)\b.{0,40}(?:unauthor|forbidden|denied)|"
                                        r"(?:unauthori[sz]ed|forbidden) access", re.I)),
    # Numeric HTTP codes must carry protocol context: a bare "429" in a
    # `git diff --stat` row (`| 429 ++`) is a line count, not a status code.
    ("rate_limited", "medium", re.compile(
        r"rate limit|too many requests|"
        r"\b(?:HTTP|status|code|error|response)\b[^\n]{0,80}?(?<![\w-])429(?![\w-])|"
        r"(?<![\w-])429(?![\w-])[^\n]{0,20}too many",
        re.I)),
    ("http_404", "medium", re.compile(
        # Lookarounds, not \b: a `\b` treats `-` as a boundary, so the branch
        # name `docs/hub-code-links-404-2026-12-03` matched as a status code.
        r"\b(?:HTTP|status|code|error|response|url|GET|POST)\b[^\n]{0,80}?(?<![\w-])404(?![\w-])|"
        r"(?<![\w-])404(?![\w-])[^\n]{0,20}not found|not found \(404\)",
        re.I)),
    ("module_not_found", "high", re.compile(r"ModuleNotFoundError|No module named", re.I)),
    ("missing_file", "medium", re.compile(r"No such file or directory", re.I)),
    ("timeout", "medium", re.compile(r"timed out|TimeoutError|exceeded the (?:maximum|timeout)", re.I)),
    ("node_deprecation", "low", re.compile(r"Node\.js (?:16|20) (?:actions|is being)|"
                                           r"runs using Node\.js|deprecated.*node", re.I)),
    ("python_traceback", "high", re.compile(r"^Traceback \(most recent call last\)", re.M)),
    ("gha_error_annotation", "high", re.compile(r"^##\[error\]", re.M)),
    ("gha_warning_annotation", "low", re.compile(r"^##\[warning\]", re.M)),
    ("failed_assert", "high", re.compile(r"^\s*(?:AssertionError|assert\b.*failed)", re.M)),
    ("empty_result", "medium", re.compile(
        r"(?:0|zero) (?:rows|results|picks|trades|symbols) (?:returned|written|emitted)|"
        r"returned no (?:rows|results|data)", re.I)),
]

MAX_LOG_BYTES = 25 * 1024 * 1024      # cap uncompressed per run
MAX_LINE_SAMPLES = 3                   # evidence lines stored per (job, category)


DIFF_NOISE = re.compile(
    r"^\s*(?:\d+\s+\||\+{3}|-{3}|@@|diff --git|\d+ files? changed)|^\s*[+-]\s*$")
TIMESTAMP = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z\s?")


def useful_line(line: str) -> bool:
    """Drop log plumbing that can never be a defect.

    Three recurring sources of false positives in this repo's logs:
      - echoed source/comments (`# tools/db_env and die with ModuleNotFoundError`)
      - `git diff --stat` rows, where `| 429 ++` is a line count, not a status
      - pytest skip lines (`SKIPPED [1] ... could not import 'pydantic'`), which
        describe a deliberately skipped test, not a broken workflow
    """
    # Strip before and after the timestamp: some log streams indent the line,
    # so anchoring TIMESTAMP at ^ alone would miss `  2026-...Z # comment`.
    body = TIMESTAMP.sub("", line.strip()).lstrip()
    if not body:
        return False
    if body[0] in "#>":
        return False
    if "SKIPPED [" in body:
        return False
    return not DIFF_NOISE.match(line)


def mine_log(text: str) -> dict[str, list[str]]:
    """Return {category: [sample lines]} for everything worth flagging."""
    hits: dict[str, list[str]] = {}
    lines = [ln for ln in text.splitlines() if useful_line(ln)]
    for category, _severity, rx in PATTERNS:
        samples = hits.setdefault(category, [])
        if len(samples) >= MAX_LINE_SAMPLES:
            continue
        for line in lines:
            if len(samples) >= MAX_LINE_SAMPLES:
                break
            if rx.search(line):
                samples.append(line.strip()[:400])

    return {k: v for k, v in hits.items() if v}


# ------------------------------------------------------------------- API I/O

class Api:
    def __init__(self, token: str = TOKEN):
        self.token = token
        self.calls = 0
        self.lock = threading.Lock()
        # Last HTTP status seen by _request, so a caller can tell "the archive
        # expired upstream (410)" from "this run has no log yet (404)" instead
        # of both collapsing into None.
        self.last_status: int | None = None

    def _request(self, url: str, raw: bool = False):
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json" if not raw else "*/*",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "gha-job-tracker",
        })
        for attempt in range(4):
            with self.lock:
                self.calls += 1
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    self.last_status = resp.status
                    return resp.read() if raw else json.loads(resp.read() or b"{}")
            except urllib.error.HTTPError as exc:
                if exc.code in (403, 429) and attempt < 3:
                    reset = exc.headers.get("X-RateLimit-Reset")
                    wait = 60
                    if reset:
                        try:
                            wait = max(5, min(300, int(reset) - int(time.time())))
                        except ValueError:
                            pass
                    print(f"  [api] {exc.code} rate limited, sleeping {wait}s", flush=True)
                    time.sleep(wait)
                    continue
                if exc.code in (404, 410):
                    # 410 = the log artefact expired. Metadata is still valid, so
                    # this must not abort the workflow's remaining runs.
                    self.last_status = exc.code
                    return None
                if exc.code in (410, 422, 500, 502, 503, 504) and attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise
        return None

    def get(self, path: str):
        return self._request(f"https://api.github.com{path}")

    def get_raw(self, path: str):
        return self._request(f"https://api.github.com{path}", raw=True)


# --------------------------------------------------------------------- store

SCHEMA = """
CREATE TABLE IF NOT EXISTS workflows (
    path TEXT PRIMARY KEY,
    name TEXT,
    wf_id INTEGER,
    state TEXT,
    crons TEXT,
    job_names TEXT,
    uses TEXT,
    coe_jobs TEXT,
    yaml_job_count INTEGER
);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY,
    path TEXT,
    event TEXT,
    status TEXT,
    conclusion TEXT,
    created_at TEXT,
    head_sha TEXT,
    attempt INTEGER,
    duration_s REAL
);
CREATE TABLE IF NOT EXISTS run_jobs (
    job_id INTEGER PRIMARY KEY,
    run_id INTEGER,
    name TEXT,
    status TEXT,
    conclusion TEXT,
    steps_failed INTEGER,
    masked_step_failures INTEGER,
    log_path TEXT,
    log_bytes INTEGER,
    log_truncated INTEGER,
    attempt INTEGER,
    steps TEXT,
    findings TEXT
);
CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    job_id INTEGER,
    workflow TEXT,
    run_conclusion TEXT,
    category TEXT,
    severity TEXT,
    sample TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS idx_runs_path ON runs(path);
CREATE INDEX IF NOT EXISTS idx_find_cat ON findings(category, severity);
CREATE INDEX IF NOT EXISTS idx_find_wf ON findings(workflow);
"""


class Store:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.cx = sqlite3.connect(db_path, check_same_thread=False)
        self.cx.execute("PRAGMA journal_mode=WAL")
        self.cx.execute("PRAGMA synchronous=NORMAL")
        self.cx.executescript(SCHEMA)
        # `CREATE TABLE IF NOT EXISTS` will not add a column to an older DB, so
        # migrate explicitly. Each migration is idempotent.
        for column, decl in (("attempt", "INTEGER"),):
            try:
                self.cx.execute(f"ALTER TABLE run_jobs ADD COLUMN {column} {decl}")
            except sqlite3.OperationalError:
                pass  # already present
        self.cx.commit()
        self.dedupe_findings()

    def dedupe_findings(self) -> int:
        """Collapse duplicate finding rows, then make run-level ones impossible.

        `flaky_retry_pass` is a property of the RUN, not of a job, so it is
        written with `job_id IS NULL`. Nothing guarded that insert, so every
        collection pass re-inserted it: a run collected three times carried
        three identical rows. Undistinguished duplicate rows make the
        per-category counts in the report (and in any peer cross-compare)
        overstate the number of distinct problems.

        Dedupe key is (run_id, job_id, category, sample) with NULL job_id folded
        to -1, because a UNIQUE index would otherwise treat NULLs as distinct.
        A sample is the mined log line, so two genuinely different findings in
        the same run never collide; only byte-identical repeats collapse.
        Returns the number of rows removed (0 on an already-clean DB).
        """
        with self.lock:
            before = self.cx.execute("SELECT COUNT(*) FROM findings").fetchone()[0]
            self.cx.execute(
                "DELETE FROM findings WHERE id NOT IN ("
                "  SELECT MIN(id) FROM findings"
                "  GROUP BY run_id, COALESCE(job_id, -1), category, sample)")
            removed = before - self.cx.execute("SELECT COUNT(*) FROM findings").fetchone()[0]
            # Only run-level rows are unique per (run, category, sample); a
            # job-scoped duplicate is legitimate (two jobs hitting one 404).
            self.cx.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_find_runlevel"
                " ON findings(run_id, category, sample) WHERE job_id IS NULL")
            self.cx.commit()
        if removed:
            print(f"deduped findings: removed {removed} duplicate row(s)")
        return removed

    def w(self, sql: str, args=()):
        with self.lock:
            self.cx.execute(sql, args)
            self.cx.commit()

    def w_many(self, sql: str, rows):
        with self.lock:
            self.cx.executemany(sql, rows)
            self.cx.commit()

    def q(self, sql: str, args=()):
        with self.lock:
            return self.cx.execute(sql, args).fetchall()


# ---------------------------------------------------------- static YAML side

def load_yaml():
    try:
        import yaml  # type: ignore
        return yaml
    except Exception:  # pragma: no cover - fallback keeps the tool usable
        return None


def workflow_rows() -> list[dict]:
    """Static facts about each workflow file, straight from disk."""
    yaml = load_yaml()
    rows: list[dict] = []
    for path in sorted(WORKFLOW_DIR.glob("*.y*ml")):
        text = path.read_text(encoding="utf-8", errors="replace")
        # Drop comments first: a commented-out cron is not a schedule (this repo
        # has shipped that mistake before - see docs/GITHUB_ACTIONS_INVENTORY).
        live = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
        crons = re.findall(r"cron:\s*['\"]([^'\"]+)['\"]", live)
        uses = sorted(set(re.findall(r"uses:\s*([\w./-]+)@", live)))
        doc = {}
        if yaml is not None:
            try:
                doc = yaml.safe_load(text) or {}
            except Exception:
                doc = {}
        jobs = (doc.get("jobs") or {}) if isinstance(doc, dict) else {}
        coe = []
        for jname, jdef in (jobs.items() if isinstance(jobs, dict) else []):
            if isinstance(jdef, dict):
                if str(jdef.get("continue-on-error")).lower() == "true":
                    coe.append(jname)
                for step in jdef.get("steps") or []:
                    if isinstance(step, dict) and str(step.get("continue-on-error")).lower() == "true":
                        coe.append(f"{jname}:{step.get('name') or step.get('uses') or 'step'}")
        rows.append({
            "path": f".github/workflows/{path.name}",
            "name": (doc.get("name") if isinstance(doc, dict) else None) or path.stem,
            "crons": json.dumps(crons),
            "job_names": json.dumps(sorted(jobs) if isinstance(jobs, dict) else []),
            "uses": json.dumps(uses),
            "coe_jobs": json.dumps(coe),
            "yaml_job_count": len(jobs) if isinstance(jobs, dict) else 0,
        })
    return rows


# ------------------------------------------------------------------ worker

def extract_logs(api: Api, run_id: int, jobs: list[dict], logs_dir: Path,
                 store: Store, workflow_path: str, run_conclusion: str) -> str:
    """Download a run's log zip, split per job, mine it, persist findings.

    Returns "ok", "expired" (410 - GitHub deleted the archive, so no capture is
    possible), "empty" (no archive returned) or "badzip". The caller records
    "expired" so a permanently unverifiable run is distinguishable from a run the
    tracker simply has not fetched yet.
    """
    raw = api.get_raw(f"/repos/{REPO}/actions/runs/{run_id}/logs")
    if not raw:
        return "expired" if api.last_status == 410 else "empty"
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        return "badzip"

    outdir = logs_dir / str(run_id)
    outdir.mkdir(parents=True, exist_ok=True)
    # GitHub's archive does NOT use the raw job name as the directory: it
    # flattens "/" to "_" and keeps the spaces ("trust-tuner / scan" ->
    # "trust-tuner _ scan"), and for a single-job run it ALSO emits the first
    # step log at the archive root as "<n>_<flat name>.txt". Matching members on
    # the raw job name found nothing for every such run, so `members` came back
    # empty, `continue` skipped the job, and run_jobs.log_path stayed NULL even
    # though the download succeeded (measured: 5 active workflows with runs and
    # jobs but no captured log). Normalise both sides instead.
    def _norm(name: str) -> str:
        return " ".join(name.replace("/", "_").split()).lower()

    all_members = zf.namelist()
    by_job_name: dict[str, list[str]] = {}
    root_steps: dict[str, list[str]] = {}
    for member in all_members:
        head, sep, _rest = member.partition("/")
        if not sep:  # "<n>_<flat job name>.txt" at the archive root
            stem = head.rsplit(".", 1)[0]
            leaf = re.sub(r"^\d+_", "", stem)
            root_steps.setdefault(_norm(leaf), []).append(member)
            continue
        by_job_name.setdefault(_norm(head), []).append(member)

    final_attempt = max((j.get("run_attempt") or 1) for j in jobs) if jobs else 1
    consumed = 0
    for job in jobs:
        job_id = job.get("id")
        key = _norm(job.get("name") or "")
        members = by_job_name.get(key, []) + root_steps.get(key, [])
        if not members and len(jobs) == 1:
            # Only one job in the run: every member belongs to it. Last-resort
            # guard so a future archive-name change cannot silently drop a log.
            members = list(all_members)
        if not members:
            continue
        chunks: list[str] = []
        for m in sorted(members):
            if consumed >= MAX_LOG_BYTES:
                break
            try:
                data = zf.read(m)
            except Exception:
                continue
            consumed += len(data)
            chunks.append(data.decode("utf-8", errors="replace"))
        if not chunks:
            continue
        text = "".join(chunks)
        truncated = 1 if consumed >= MAX_LOG_BYTES else 0

        gz_path = outdir / f"{job_id}.log.gz"
        with gzip.open(gz_path, "wt", encoding="utf-8") as fh:
            fh.write(text)
        try:
            rel = str(gz_path.relative_to(ROOT))
        except ValueError:  # --logs-dir outside the repo
            rel = str(gz_path)

        hits = mine_log(text)
        steps = job.get("steps") or []
        failed = sum(1 for s in steps if s.get("conclusion") == "failure")
        # Only the final attempt decides whether a failure is masked: a step
        # that failed in a superseded attempt is a flake, not a mask.
        attempt = job.get("run_attempt") or 1
        masked = failed if (job.get("conclusion") == "success"
                            and attempt == final_attempt) else 0

        store.w(
            "UPDATE run_jobs SET log_path=?, log_bytes=?, log_truncated=?, "
            "masked_step_failures=?, findings=? WHERE job_id=?",
            (rel, len(text), truncated, masked, json.dumps(hits), job_id),
        )

        # Idempotent re-runs: this job's previous findings are replaced, so a
        # resumed pass cannot double-count the same log line.
        store.w("DELETE FROM findings WHERE job_id=?", (job_id,))
        rows = []
        for category, samples in hits.items():
            severity = next((sev for cat, sev, _ in PATTERNS if cat == category), "medium")
            for sample in samples:
                rows.append((run_id, job_id, workflow_path, run_conclusion,
                             category, severity, sample))
        if rows:
            store.w_many(
                "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
                " category, severity, sample) VALUES (?,?,?,?,?,?,?)", rows)
    return "ok"


def _gzip_uncompressed_size(path: Path) -> int | None:
    """Uncompressed size from the gzip trailer (ISIZE) without decompressing."""
    try:
        with open(path, "rb") as fh:
            fh.seek(-4, os.SEEK_END)
            return int.from_bytes(fh.read(4), "little")
    except Exception:
        return None


def repair_log_paths(store: Store, logs_dir: Path) -> tuple[int, int]:
    """Re-point `run_jobs.log_path` at log files that are already on disk.

    Why this exists: log_path is the only pointer from a job row to its captured
    log. The peer-snapshot merge used to reinsert peer rows with log_path NULL
    (INSERT OR REPLACE deletes the local row first), so every merge blanked the
    path on every job a peer also held while the `.log.gz` files stayed on disk -
    measured 0 of 4203 rows pointing at 3317 existing files. The files are the
    authority: `<logs-dir>/<run_id>/<job_id>.log.gz` is deterministic, so the
    pointer is rebuilt here with no API call at all.
    """
    rows = store.q("SELECT job_id, run_id FROM run_jobs"
                   " WHERE log_path IS NULL OR log_path = ''")
    fixed = 0
    for job_id, run_id in rows:
        gz_path = logs_dir / str(run_id) / f"{job_id}.log.gz"
        if not gz_path.exists():
            continue
        try:
            rel = str(gz_path.relative_to(ROOT))
        except ValueError:
            rel = str(gz_path)
        store.w("UPDATE run_jobs SET log_path=?, log_bytes=? WHERE job_id=?",
                (rel, _gzip_uncompressed_size(gz_path), job_id))
        fixed += 1
    return fixed, len(rows)


def _expired_runs(store: Store) -> list[dict]:
    row = store.q("SELECT value FROM meta WHERE key='log_expired_runs'")
    try:
        return json.loads(row[0][0]) if row and row[0][0] else []
    except (ValueError, TypeError):
        return []


def note_expired_log(store: Store, run_id: int, workflow_path: str) -> None:
    """Record that GitHub already deleted this run's log archive (HTTP 410).

    Why: a job with no log is unverified, not passing, and "the tracker has not
    fetched it yet" and "the archive is gone forever" need different answers.
    Kept in meta as a JSON list so it cannot be mistaken for a mined finding
    category (findings come from regexes over log text; this never had text).
    """
    runs = _expired_runs(store)
    if any(r.get("run_id") == run_id for r in runs):
        return
    runs.append({"run_id": run_id, "path": workflow_path,
                 "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    store.w("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)",
            ("log_expired_runs", json.dumps(runs[-500:])))


def attempt_verdicts(jobs: list[dict]) -> dict[int, int]:
    """{run_attempt: failed_job_count} across EVERY attempt of one run."""
    out: dict[int, int] = {}
    for job in jobs:
        att = job.get("run_attempt") or 1
        out.setdefault(att, 0)
        if job.get("conclusion") == "failure":
            out[att] += 1
    return out


def fail_then_pass(verdicts: dict[int, int], run_conclusion: str | None) -> bool:
    """Did an earlier attempt fail and the final attempt succeed?

    This is only visible with `jobs?filter=all`. The jobs API defaults to
    `filter=latest`, which returns the final attempt alone — the one view that
    erases fail-then-pass evidence entirely. A red badge that was quietly
    re-run to green is a flake, and a flake is a defect in the thing being
    tested even though the conclusion says `success`.
    """
    if run_conclusion != "success" or len(verdicts) < 2:
        return False
    ordered = [verdicts[att] for att in sorted(verdicts)]
    return ordered[-1] == 0 and any(v > 0 for v in ordered[:-1])


def record_run_level_finding(store: Store, run_id: int, workflow: str,
                             run_conclusion: str | None, category: str,
                             severity: str, sample: str) -> None:
    """Insert a finding that belongs to the run rather than to one job.

    Written once per run. Without this guard a second collection pass added a
    duplicate: the job-scoped cleanup in `extract_logs` deletes only
    `WHERE job_id=?`, which never touches a `job_id IS NULL` row.
    """
    store.w(
        "INSERT OR IGNORE INTO findings (run_id, job_id, workflow, run_conclusion,"
        " category, severity, sample)"
        " SELECT ?,NULL,?,?,?,?,? WHERE NOT EXISTS ("
        "  SELECT 1 FROM findings WHERE run_id=? AND category=? AND sample=?)",
        (run_id, workflow, run_conclusion, category, severity, sample,
         run_id, category, sample))


def run_is_fresh(store: Store, run_id: int, attempt: int | None) -> bool:
    """True when this run is already stored complete, with every job's log text,
    on the same attempt.

    Why each clause exists:
    * `status != 'completed'` - an in-progress run has no final log artefact;
      downloading it spends a call to get a redirect or a 404.
    * `attempt` mismatch - a rerun keeps `run_id` and bumps `run_attempt`, and the
      new attempt produces new logs. Skipping on run_id alone would keep the
      superseded attempt's findings forever.
    * `with_logs < total` - a partial download (log expired upstream, zip split,
      interrupted pass) must be retried, not frozen as "done".
    """
    row = store.q("SELECT status, attempt FROM runs WHERE run_id=?", (run_id,))
    if not row:
        return False
    status, stored_attempt = row[0]
    if status != "completed" or (attempt or 1) != (stored_attempt or 1):
        return False
    total, with_logs = store.q(
        "SELECT COUNT(*), SUM(CASE WHEN log_path IS NOT NULL THEN 1 ELSE 0 END)"
        " FROM run_jobs WHERE run_id=?", (run_id,))[0]
    return bool(total) and (with_logs or 0) == total


def track_workflow(api: Api, store: Store, wf: dict, runs_per: int,
                   logs_dir: Path, args_force: bool = False) -> tuple[str, int]:
    """Record the last `runs_per` runs of one workflow, logs and findings included."""
    runs = api.get(f"/repos/{REPO}/actions/workflows/{urllib.parse.quote(wf['path'].split('/')[-1])}"
                   f"/runs?per_page={runs_per}")
    if not runs or "workflow_runs" not in runs:
        return wf["path"], 0
    recorded = 0
    for run in runs["workflow_runs"][:runs_per]:
        run_id = run["id"]
        # Ask BEFORE the row is replaced: this check compares the incoming
        # attempt against the stored one, and the upsert below would overwrite
        # the stored attempt first, making a rerun look unchanged.
        fresh = (not args_force
                 and run_is_fresh(store, run_id, run.get("run_attempt")))
        store.w(
            "INSERT OR REPLACE INTO runs (run_id, path, event, status, conclusion,"
            " created_at, head_sha, attempt, duration_s) VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, wf["path"], run.get("event"), run.get("status"),
             run.get("conclusion"), run.get("created_at"), (run.get("head_sha") or "")[:12],
             run.get("run_attempt"),
             _duration(run.get("run_started_at"), run.get("updated_at"))),
        )
        # Already collected on this attempt: jobs are stored and every job has
        # its log text. Re-fetching the jobs page and the log zip costs 2 API
        # calls and the same I/O to produce the same rows. The stored log text is
        # the authority here; the conclusion is not.
        if fresh:
            recorded += 1
            continue
        # filter=all, not the default: the default is the latest attempt only.
        jobs_payload = api.get(
            f"/repos/{REPO}/actions/runs/{run_id}/jobs?filter=all&per_page=100")
        jobs = (jobs_payload or {}).get("jobs") or []
        verdicts = attempt_verdicts(jobs)
        latest_attempt = max(verdicts) if verdicts else 1
        rows = []
        for job in jobs:
            steps = job.get("steps") or []
            rows.append((
                job.get("id"), run_id, job.get("name"), job.get("status"),
                job.get("conclusion"),
                sum(1 for s in steps if s.get("conclusion") == "failure"),
                job.get("run_attempt") or 1,
                json.dumps([{"n": s.get("name"), "c": s.get("conclusion")} for s in steps]),
            ))
        # Upsert, not INSERT OR REPLACE: REPLACE deletes the row first, which
        # would drop log_path/findings for a job whose log cannot be re-downloaded
        # this pass (an expired upstream archive). The 8 rewritten columns are
        # the API's; the rest stay local.
        store.w_many(
            "INSERT INTO run_jobs (job_id, run_id, name, status, conclusion,"
            " steps_failed, attempt, steps) VALUES (?,?,?,?,?,?,?,?)"
            " ON CONFLICT(job_id) DO UPDATE SET"
            "  run_id=excluded.run_id, name=excluded.name, status=excluded.status,"
            "  conclusion=excluded.conclusion, steps_failed=excluded.steps_failed,"
            "  attempt=excluded.attempt, steps=excluded.steps", rows)
        if fail_then_pass(verdicts, run.get("conclusion")):
            record_run_level_finding(
                store, run_id, wf["path"], run.get("conclusion"), "flaky_retry_pass",
                "medium",
                "failed jobs per attempt " + json.dumps(verdicts, sort_keys=True)
                + " -> final attempt passed after a retry")
        if run.get("status") == "completed":
            log_state = extract_logs(api, run_id, jobs, logs_dir, store, wf["path"],
                                     run.get("conclusion"))
            if log_state == "expired":
                note_expired_log(store, run_id, wf["path"])
        else:
            # Nothing to download yet. Re-checked next pass, when the run settles.
            print(f"  [skip] run {run_id} is {run.get('status')}, no log yet", flush=True)
        recorded += 1
    return wf["path"], recorded


def backfill_attempts(api: Api, store: Store) -> int:
    """Re-fetch attempt numbers for jobs recorded before `filter=all`.

    Rows written by an older version carry `attempt = NULL`, because the default
    jobs view cannot distinguish attempt 1 from a re-run. Fixed here rather than
    defaulted to 1: writing 1 would silently assert "never retried" for a run
    that was in fact retried.
    """
    run_ids = [r[0] for r in store.q(
        "SELECT DISTINCT run_id FROM run_jobs WHERE attempt IS NULL")]
    updated = 0
    for run_id in run_ids:
        payload = api.get(
            f"/repos/{REPO}/actions/runs/{run_id}/jobs?filter=all&per_page=100")
        jobs = (payload or {}).get("jobs") or []
        for job in jobs:
            store.w("UPDATE run_jobs SET attempt=? WHERE job_id=?",
                    (job.get("run_attempt") or 1, job.get("id")))
            updated += 1
        verdicts = attempt_verdicts(jobs)
        conclusion = store.q("SELECT conclusion FROM runs WHERE run_id=?", (run_id,))
        wf = store.q("SELECT path FROM runs WHERE run_id=?", (run_id,))
        if wf and fail_then_pass(verdicts, conclusion[0][0] if conclusion else None):
            record_run_level_finding(
                store, run_id, wf[0][0], conclusion[0][0], "flaky_retry_pass", "medium",
                "failed jobs per attempt " + json.dumps(verdicts, sort_keys=True)
                + " -> final attempt passed after a retry")
    print(f"backfilled attempts for {updated} jobs across {len(run_ids)} runs")
    return updated


def remine(store: Store) -> None:
    """Re-run the pattern set over logs already on disk (no API calls).

    Kept separate from collection so pattern tuning is cheap: precision fixes
    are the common change, and re-downloading 800 run logs to apply them would
    burn the API budget for nothing.
    """
    rows = store.q("SELECT job_id, run_id, log_path FROM run_jobs WHERE log_path IS NOT NULL")
    # Findings from a job whose log has since disappeared cannot be re-verified,
    # so drop them rather than leave pre-tuning rows in the table.
    store.w("DELETE FROM findings WHERE job_id IN "
            "(SELECT job_id FROM run_jobs WHERE log_path IS NOT NULL)")
    total = 0
    for job_id, run_id, log_path in rows:
        path = Path(log_path)
        if not path.is_absolute():
            path = ROOT / log_path
        if not path.exists():
            continue
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        hits = mine_log(text)
        conclusion = store.q("SELECT conclusion FROM runs WHERE run_id=?", (run_id,))
        workflow = store.q("SELECT path FROM runs WHERE run_id=?", (run_id,))
        run_conclusion = conclusion[0][0] if conclusion else None
        wf = workflow[0][0] if workflow else "?"
        store.w("DELETE FROM findings WHERE job_id=?", (job_id,))
        out = []
        for category, samples in hits.items():
            severity = next((sev for cat, sev, _ in PATTERNS if cat == category), "medium")
            for sample in samples:
                out.append((run_id, job_id, wf, run_conclusion, category, severity, sample))
        if out:
            store.w_many(
                "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
                " category, severity, sample) VALUES (?,?,?,?,?,?,?)", out)
            total += len(out)
    print(f"remined {len(rows)} jobs -> {total} findings")


def _duration(start: str | None, end: str | None) -> float | None:
    if not start or not end:
        return None
    try:
        from datetime import datetime
        a = datetime.fromisoformat(start.replace("Z", "+00:00"))
        b = datetime.fromisoformat(end.replace("Z", "+00:00"))
        return round((b - a).total_seconds(), 1)
    except Exception:
        return None


# ----------------------------------------------------------------- reporting

def write_report(store: Store, out: Path) -> None:
    total_wf = store.q("SELECT COUNT(*) FROM workflows")[0][0]
    total_runs = store.q("SELECT COUNT(*) FROM runs")[0][0]
    total_jobs = store.q("SELECT COUNT(*) FROM run_jobs")[0][0]
    with_logs = store.q("SELECT COUNT(*) FROM run_jobs WHERE log_path IS NOT NULL")[0][0]

    lines = [
        "# GitHub Actions job tracker — summary",
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} from the API.",
        "",
        f"- Workflows: **{total_wf}**",
        f"- Runs recorded: **{total_runs}**",
        f"- Jobs recorded: **{total_jobs}**",
        f"- Jobs with extracted log text: **{with_logs}**",
        "",
        "Full data: `reports/gha_tracker/gha_job_tracker.sqlite3`",
        "Logs: `reports/gha_tracker/logs/<run_id>/<job_id>.log.gz`",
        "",
        "## Masked failures — green run, failed step",
        "",
        "A step failed under `continue-on-error`, so the job and run still say `success`.",
        "",
    ]
    masked = store.q(
        "SELECT r.path, j.run_id, j.name, j.masked_step_failures FROM run_jobs j "
        "JOIN runs r ON r.run_id = j.run_id "
        "WHERE COALESCE(j.masked_step_failures,0) > 0 ORDER BY r.path")
    if masked:
        lines += ["| Workflow | Run | Job | Failed steps |", "|---|---|---|---|"]
        for wf, run, name, n in masked:
            lines.append(f"| `{wf}` | {run} | {name} | {n} |")
    else:
        lines.append("_None recorded._")

    lines += ["", "## Fail-then-pass (retried to green)", "",
              "A red run that was re-run until it went green. `filter=all` is required to",
              "see this at all: the jobs API defaults to the latest attempt.", ""]
    flaky = store.q(
        "SELECT workflow, run_id, sample FROM findings WHERE category='flaky_retry_pass' "
        "ORDER BY workflow")
    if flaky:
        lines += ["| Workflow | Run | Attempts |", "|---|---|---|"]
        lines += [f"| `{w}` | {r} | {s.replace('failed jobs per attempt ', '')} |"
                  for w, r, s in flaky]
    else:
        lines.append("_None recorded._")

    lines += ["", "## Findings by category", "",
              "| Category | Severity | Hits | In green runs | Workflows |", "|---|---|---|---|---|"]
    for cat, sev, n, green, wfs in store.q(
        "SELECT category, MAX(severity), COUNT(*), "
        "SUM(CASE WHEN run_conclusion='success' THEN 1 ELSE 0 END), "
        "COUNT(DISTINCT workflow) FROM findings GROUP BY category "
        "ORDER BY CASE MAX(severity) WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, COUNT(*) DESC"):
        lines.append(f"| `{cat}` | {sev} | {n} | {green} | {wfs} |")

    lines += ["", "## Symbol / asset-class mismatch evidence", ""]
    rows = store.q("SELECT workflow, sample FROM findings WHERE category='asset_class_mismatch' LIMIT 15")
    lines += [f"- `{wf}`: {sample}" for wf, sample in rows] or ["_None recorded._"]

    lines += ["", "## Symbol lookup failures", ""]
    rows = store.q("SELECT workflow, sample FROM findings WHERE category='symbol_lookup_failed' LIMIT 15")
    lines += [f"- `{wf}`: {sample}" for wf, sample in rows] or ["_None recorded._"]

    lines += ["", "## Coverage and limitations", ""]
    disabled = store.q("SELECT COUNT(*) FROM workflows WHERE state LIKE 'disabled%'")[0][0]
    no_runs = store.q(
        "SELECT COUNT(*) FROM workflows WHERE path NOT IN (SELECT DISTINCT path FROM runs)")[0][0]
    no_log = store.q("SELECT COUNT(*) FROM run_jobs WHERE log_path IS NULL")[0][0]
    lines += [
        f"- Workflows disabled on GitHub: **{disabled}**",
        f"- Workflows with no run in the window: **{no_runs}** (never triggered, or disabled)",
        f"- Jobs with **no log retained**: **{no_log}** (GitHub expires run logs; a 410 means gone)",
        f"- Runs whose log archive is **gone upstream (410)**: **{len(_expired_runs(store))}**"
        f" (permanently unverifiable, not a tracker gap)",
        "",
        "A job with no log cannot be cleared: it is *unverified*, not passing. The",
        "`##[notice]`/comment filter drops echoed source lines and pytest skip lines,",
        "which removes the common false positives but also any real failure quoted",
        "inside a comment block.",
        "",
        "## Workflows with a non-success latest run",
        "",
        "Check each against its previous run before treating it as live: a single",
        "`startup_failure` that the next scheduled run clears is transient GitHub",
        "scheduling, not a repo defect.",
        "",
    ]
    rows = store.q(
        "SELECT path, MAX(created_at), conclusion FROM runs GROUP BY path "
        "HAVING conclusion != 'success' ORDER BY path")
    lines += [f"- `{p}` ({c}, {t})" for p, t, c in rows] or ["_None._"]

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"WROTE {out}")


# ---------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--logs-dir", default=str(DEFAULT_LOGS))
    ap.add_argument("--runs-per-workflow", type=int, default=2)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-api-calls", type=int, default=4500)
    ap.add_argument("--only", default=None, help="substring filter on workflow path")
    ap.add_argument("--report", action="store_true", help="rewrite SUMMARY.md only")
    ap.add_argument("--backfill-attempts", action="store_true",
                    help="re-fetch attempt numbers for rows written before filter=all")
    ap.add_argument("--force", action="store_true",
                    help="re-fetch jobs and logs even when the run is already "
                         "stored complete on the same attempt")
    ap.add_argument("--repair-log-paths", action="store_true",
                    help="rebuild run_jobs.log_path from log files already on "
                         "disk; no API calls")
    ap.add_argument("--remine", action="store_true",
                    help="re-scan stored logs with the current patterns, no API calls")
    args = ap.parse_args()

    store = Store(Path(args.db))
    if args.report:
        write_report(store, SUMMARY)
        return 0
    if args.backfill_attempts:
        backfill_attempts(Api(), store)
        write_report(store, SUMMARY)
        return 0
    if args.repair_log_paths:
        fixed, missing = repair_log_paths(store, Path(args.logs_dir))
        print(f"log_path repaired on {fixed} of {missing} rows with no pointer")
        write_report(store, SUMMARY)
        return 0
    if args.remine:
        remine(store)
        write_report(store, SUMMARY)
        return 0
    if not TOKEN:
        print("ERROR: set GH_TOKEN=$(gh auth token)", file=sys.stderr)
        return 2

    fixed, missing = repair_log_paths(store, Path(args.logs_dir))
    if fixed:
        print(f"  log_path repaired from disk on {fixed}/{missing} rows", flush=True)
    static = workflow_rows()
    for wf in static:
        store.w("INSERT OR REPLACE INTO workflows (path, name, crons, job_names, uses,"
                " coe_jobs, yaml_job_count) VALUES (?,?,?,?,?,?,?)",
                (wf["path"], wf["name"], wf["crons"], wf["job_names"], wf["uses"],
                 wf["coe_jobs"], wf["yaml_job_count"]))
    print(f"{len(static)} workflow files; DB {args.db}")

    api = Api()
    by_path: dict[str, dict] = {}
    page = 1
    while True:
        payload = api.get(f"/repos/{REPO}/actions/workflows?per_page=100&page={page}")
        batch = (payload or {}).get("workflows", [])
        for w in batch:
            by_path[w["path"]] = w
        if len(batch) < 100:
            break
        page += 1
    print(f"{len(by_path)} workflows visible via API")

    targets = [wf for wf in static if wf["path"] in by_path]
    if args.only:
        targets = [wf for wf in targets if args.only in wf["path"]]
    for wf in targets:
        api_wf = by_path[wf["path"]]
        store.w("UPDATE workflows SET wf_id=?, state=? WHERE path=?",
                (api_wf["id"], api_wf.get("state"), wf["path"]))

    done = 0
    logs_dir = Path(args.logs_dir)
    logs_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(track_workflow, api, store, wf,
                               args.runs_per_workflow, logs_dir,
                               getattr(args, "force", False)): wf["path"]
                   for wf in targets}
        for fut in as_completed(futures):
            path = futures[fut]
            try:
                _, n = fut.result()
            except Exception as exc:  # keep going; one bad workflow must not stop the pass
                print(f"  [warn] {path}: {exc}", flush=True)
                continue
            done += 1
            if done % 25 == 0:
                print(f"  {done}/{len(targets)} workflows, {api.calls} api calls", flush=True)
            if api.calls >= args.max_api_calls:
                print("  api budget reached; re-run to resume", flush=True)
                break

    store.w("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)",
            ("last_run", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
    store.w("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)",
            ("api_calls", str(api.calls)))
    write_report(store, SUMMARY)
    print(f"api calls used: {api.calls}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
