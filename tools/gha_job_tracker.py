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

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
Re-running is safe and resumable, and a second pass is cheap: a run already
stored as completed, on the same `run_attempt`, with every job's log text on disk
is skipped without fetching its jobs page or its log zip (`--force` overrides).
A rerun bumps `run_attempt`, so it is collected again; an in-progress run is
recorded but not downloaded until it settles.
<<<<<<< HEAD
=======
Re-running is safe and resumable: workflows already having N runs recorded are
skipped, and per-run log extraction is keyed on `run_id`.
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======

Workflow files are fingerprinted (sha256 of the bytes) on every pass. A file
whose hash differs from the stored one means the job graph that produced the
old findings no longer exists, so that workflow's stored logs are re-mined and
its findings re-stamped with the new hash - no API calls, and no re-download:
the run's log text is a fact of the run, not of the current YAML. See
`changed_workflow_files`, `remine_workflows`, `--remine-yaml-changed`.
>>>>>>> origin/main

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
<<<<<<< HEAD
=======
import hashlib
>>>>>>> origin/main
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


<<<<<<< HEAD
=======
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
>>>>>>> origin/main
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
<<<<<<< HEAD
    """
    # Strip before and after the timestamp: some log streams indent the line,
    # so anchoring TIMESTAMP at ^ alone would miss `  2026-...Z # comment`.
    body = TIMESTAMP.sub("", line.strip()).lstrip()
=======

    ANSI escapes come first: GitHub's runner colourises echoed shell with
    `\x1b[36;1m`, so the comment check saw ESC instead of `#` and every
    colourised comment line became a finding (`# ModuleNotFoundError when run by
    path ...` in mysql-trading-sync, `# On API error (e.g. 403 rate limit ...)`
    in deploy-riseoftheclaw).
    """
    # Strip before and after the timestamp: some log streams indent the line,
    # so anchoring TIMESTAMP at ^ alone would miss `  2026-...Z # comment`.
    body = ANSI.sub("", TIMESTAMP.sub("", line.strip())).lstrip()
>>>>>>> origin/main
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
<<<<<<< HEAD
                samples.append(line.strip()[:400])
=======
                samples.append(ANSI.sub("", line.strip())[:400])
>>>>>>> origin/main

    return {k: v for k, v in hits.items() if v}


# ------------------------------------------------------------------- API I/O

class Api:
    def __init__(self, token: str = TOKEN):
        self.token = token
        self.calls = 0
        self.lock = threading.Lock()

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
<<<<<<< HEAD
    yaml_job_count INTEGER
=======
    yaml_job_count INTEGER,
    yaml_sha TEXT
>>>>>>> origin/main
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
<<<<<<< HEAD
    sample TEXT
=======
    sample TEXT,
    yaml_sha TEXT
>>>>>>> origin/main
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
<<<<<<< HEAD
        for column, decl in (("attempt", "INTEGER"),):
            try:
                self.cx.execute(f"ALTER TABLE run_jobs ADD COLUMN {column} {decl}")
            except sqlite3.OperationalError:
                pass  # already present
        self.cx.commit()
<<<<<<< HEAD
=======
        for table, column, decl in (
            ("run_jobs", "attempt", "INTEGER"),
            ("workflows", "yaml_sha", "TEXT"),
            ("findings", "yaml_sha", "TEXT"),
        ):
            try:
                self.cx.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
            except sqlite3.OperationalError:
                pass  # already present
        self.cx.commit()
>>>>>>> origin/main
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
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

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


<<<<<<< HEAD
def workflow_rows() -> list[dict]:
    """Static facts about each workflow file, straight from disk."""
    yaml = load_yaml()
    rows: list[dict] = []
    for path in sorted(WORKFLOW_DIR.glob("*.y*ml")):
        text = path.read_text(encoding="utf-8", errors="replace")
=======
def yaml_hashes(workflow_dir: Path | None = None) -> dict[str, str]:
    """sha256 of each workflow file's bytes, keyed by its repo path.

    Bytes, not parsed content: a comment or a whitespace change is still an edit
    to the file the runs execute, and re-mine should fire on it.
    """
    out: dict[str, str] = {}
    for path in sorted((workflow_dir or WORKFLOW_DIR).glob("*.y*ml")):
        out[f".github/workflows/{path.name}"] = hashlib.sha256(
            path.read_bytes()).hexdigest()
    return out


def changed_workflow_files(store: Store, hashes: dict[str, str]) -> list[str]:
    """Workflow paths whose file content differs from the recorded hash.

    A path with no stored hash is a NEW workflow, not a changed one: there are no
    findings mined under an earlier version of it, so nothing to re-mine. Its
    hash is recorded by the caller's upsert and it becomes eligible next edit.
    """
    stored = dict(store.q("SELECT path, yaml_sha FROM workflows"))
    return sorted(p for p, sha in hashes.items()
                  if stored.get(p) and stored[p] != sha)


def refresh_workflow_rows(store: Store) -> tuple[list[dict], list[str]]:
    """Upsert static workflow facts; report which YAML files changed.

    The comparison happens BEFORE the upsert on purpose. Writing the new hash
    first would make every edit compare equal to itself, and the change would
    never be seen.
    """
    static = workflow_rows()
    changed = changed_workflow_files(store, {wf["path"]: wf["yaml_sha"] for wf in static})
    # ON CONFLICT rather than INSERT OR REPLACE: REPLACE deletes the row first,
    # so it reset `state`/`wf_id` (written by the API pass) to NULL on every
    # pass. That made a disabled scheduled workflow indistinguishable from an
    # active one until the API step happened to run again after it.
    for wf in static:
        store.w("INSERT INTO workflows (path, name, crons, job_names, uses,"
                " coe_jobs, yaml_job_count, yaml_sha) VALUES (?,?,?,?,?,?,?,?)"
                " ON CONFLICT(path) DO UPDATE SET name=excluded.name,"
                " crons=excluded.crons, job_names=excluded.job_names,"
                " uses=excluded.uses, coe_jobs=excluded.coe_jobs,"
                " yaml_job_count=excluded.yaml_job_count, yaml_sha=excluded.yaml_sha",
                (wf["path"], wf["name"], wf["crons"], wf["job_names"], wf["uses"],
                 wf["coe_jobs"], wf["yaml_job_count"], wf["yaml_sha"]))
    return static, changed


def upsert_registry_workflows(store: Store, by_path: dict[str, dict]) -> list[str]:
    """Record every workflow GitHub knows about, including ones with no local file.

    The file scan can only see this checkout. A workflow that exists on the
    default branch but not here (deleted/renamed locally, or never pulled) was
    invisible: no row, no runs, no cron, so "is every scheduled job tracked?"
    could not be answered. These rows come from the API and carry the GitHub
    state; `yaml_sha` stays NULL because there is no file to hash, which is how
    the report tells them apart from file-backed rows.
    """
    file_backed = {r[0] for r in store.q(
        "SELECT path FROM workflows WHERE yaml_sha IS NOT NULL")}
    for path, w in sorted(by_path.items()):
        store.w("INSERT INTO workflows (path, name, wf_id, state) VALUES (?,?,?,?)"
                " ON CONFLICT(path) DO UPDATE SET name=excluded.name,"
                " wf_id=excluded.wf_id, state=excluded.state",
                (path, w.get("name") or path.rsplit("/", 1)[-1], w.get("id"), w.get("state")))
    return sorted(p for p in by_path if p not in file_backed)


def workflow_rows(workflow_dir: Path | None = None) -> list[dict]:
    """Static facts about each workflow file, straight from disk."""
    yaml = load_yaml()
    rows: list[dict] = []
    for path in sorted((workflow_dir or WORKFLOW_DIR).glob("*.y*ml")):
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
>>>>>>> origin/main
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
<<<<<<< HEAD
=======
            "yaml_sha": hashlib.sha256(raw).hexdigest(),
>>>>>>> origin/main
        })
    return rows


<<<<<<< HEAD
# ------------------------------------------------------------------ worker

def extract_logs(api: Api, run_id: int, jobs: list[dict], logs_dir: Path,
                 store: Store, workflow_path: str, run_conclusion: str) -> None:
=======
DEFAULT_BRANCH = os.environ.get("GHA_TRACKER_BRANCH", "main")


def default_branch_workflow_paths(api: "Api") -> set[str] | None:
    """Workflow file paths that exist on the default branch right now.

    Why not the Actions workflow list: GitHub keeps a workflow *record* after
    its file is deleted or renamed ``<name>.disabled`` on the default branch,
    and ``/repos/{repo}/actions/workflows`` keeps returning it. A collector
    that trusts that list re-upserts the row every pass, so it stays
    ``state='active'`` forever -- 16 such rows included 5 with red runs that
    could never clear. Only the tree answers "can this workflow still run?".

    Returns None when the answer cannot be trusted (API error, empty or
    implausibly small listing). Callers must not retire anything then: a
    partial listing would retire live workflows.
    """
    payload = api.get(f"/repos/{REPO}/contents/.github/workflows?ref={DEFAULT_BRANCH}")
    if not isinstance(payload, list):
        return None
    paths = {f".github/workflows/{entry['name']}" for entry in payload
             if isinstance(entry, dict) and entry.get("type") == "file"
             and str(entry.get("name", "")).endswith((".yml", ".yaml"))}
    # A real branch has ~420 workflow files; 50 is far above any error body and
    # far below the real count, so a truncated listing is refused rather than
    # mistaken for "everything else was deleted".
    if len(paths) < 50:
        return None
    return paths


def reconcile_workflows(store: Store, live_paths, prune: bool = True) -> dict:
    """Retire -- and by default remove -- rows whose workflow file is gone.

    Collection only ever upserts, so a workflow deleted upstream (or renamed
    ``.disabled``) kept its row and its last conclusion forever. A path with no
    file on the default branch can never run again, so it is marked
    ``retired`` first -- a reader that only excludes ``retired`` still cannot
    mistake it for active -- and then, unless ``prune=False``, deleted together
    with everything keyed to it (runs, their jobs, their findings), because no
    future pass can ever update them.

    Returns ``{"retired": [paths], "pruned": n, "runs": n}``.
    """
    live = set(live_paths or ())
    if not live:
        # Fail safe: an empty/unknown live set must never look like "all gone".
        return {"retired": [], "pruned": 0, "runs": 0}
    paths = {row[0] for row in store.q(
        "SELECT path FROM workflows WHERE path LIKE '.github/workflows/%'")}
    paths |= {row[0] for row in store.q(
        "SELECT DISTINCT path FROM runs WHERE path LIKE '.github/workflows/%'")}
    gone = sorted(path for path in paths if path not in live)
    if not gone:
        return {"retired": [], "pruned": 0, "runs": 0}

    store.w_many("UPDATE workflows SET state='retired' WHERE path=?",
                 [(path,) for path in gone])
    if not prune:
        return {"retired": gone, "pruned": 0, "runs": 0}

    runs = 0
    for path in gone:
        runs += store.q("SELECT COUNT(*) FROM runs WHERE path=?", (path,))[0][0]
        store.w("DELETE FROM findings WHERE workflow=?", (path,))
        store.w("DELETE FROM run_jobs WHERE run_id IN"
                " (SELECT run_id FROM runs WHERE path=?)", (path,))
        store.w("DELETE FROM runs WHERE path=?", (path,))
    store.w_many("DELETE FROM workflows WHERE path=?", [(path,) for path in gone])
    return {"retired": gone, "pruned": len(gone), "runs": runs}


def trackable_paths(by_path: dict, live_paths) -> dict:
    """The API's workflow records, limited to workflows that still have a file.

    `/actions/workflows` returns a record for a file deleted (or renamed
    `<name>.disabled`) on the default branch -- measured 2026-12-09: 11 of the
    16 pruned ghost paths were still listed. Reconciling the DB is not enough
    when the registry upsert then re-inserts those records in the same pass; the
    list has to be filtered at the point it is used. Non-`.github/workflows`
    entries are kept: `dynamic/*` records (dependabot, pages) have no file and
    are legitimate.
    """
    if live_paths is None:
        return dict(by_path)  # fail safe: unverified list, change nothing
    return {path: w for path, w in by_path.items()
            if not path.startswith(".github/workflows/") or path in live_paths}


# ------------------------------------------------------------------ worker

def extract_logs(api: Api, run_id: int, jobs: list[dict], logs_dir: Path,
                 store: Store, workflow_path: str, run_conclusion: str,
                 yaml_sha: str | None = None) -> None:
>>>>>>> origin/main
    """Download a run's log zip, split per job, mine it, persist findings."""
    raw = api.get_raw(f"/repos/{REPO}/actions/runs/{run_id}/logs")
    if not raw:
        return
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        return

    outdir = logs_dir / str(run_id)
    outdir.mkdir(parents=True, exist_ok=True)
<<<<<<< HEAD
    # zip members look like "<job name>/<n>_<step>.txt"
    by_job_name: dict[str, list[str]] = {}
    for member in zf.namelist():
        job_name = member.split("/", 1)[0]
        by_job_name.setdefault(job_name, []).append(member)
=======
    # zip members look like "<job name>/<n>_<step>.txt", "<job name>/system.txt",
    # and top-level "<n>_<job name>.txt" (the combined full job log).
    by_job_dir: dict[str, list[str]] = {}
    by_job_top: dict[str, list[str]] = {}
    for member in zf.namelist():
        if "/" in member:
            job_name = member.split("/", 1)[0]
            by_job_dir.setdefault(job_name, []).append(member)
        elif member.endswith(".txt"):
            stem = member[:-4]
            m_top = re.match(r"^\d+_(.+)$", stem)
            if m_top:
                by_job_top.setdefault(m_top.group(1), []).append(member)
>>>>>>> origin/main

    final_attempt = max((j.get("run_attempt") or 1) for j in jobs) if jobs else 1
    consumed = 0
    for job in jobs:
        job_id = job.get("id")
<<<<<<< HEAD
        members = by_job_name.get(job.get("name", ""), [])
=======
        jname = job.get("name", "")
        dir_members = by_job_dir.get(jname, [])
        step_members = [m for m in dir_members if not m.endswith("/system.txt")]
        if step_members:
            members = dir_members
        elif by_job_top.get(jname):
            # Directory has only the ~600B system.txt runner preamble (or is absent);
            # use the top-level <n>_<job>.txt combined log instead of freezing a preamble.
            members = by_job_top[jname]
        else:
            members = dir_members
>>>>>>> origin/main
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
<<<<<<< HEAD
        failed = sum(1 for s in steps if s.get("conclusion") == "failure")
        # Only the final attempt decides whether a failure is masked: a step
        # that failed in a superseded attempt is a flake, not a mask.
        attempt = job.get("run_attempt") or 1
        masked = failed if (job.get("conclusion") == "success"
                            and attempt == final_attempt) else 0
=======
        attempt = job.get("run_attempt") or 1
        masked = masked_step_count(steps, job.get("conclusion"), attempt,
                                   final_attempt)
>>>>>>> origin/main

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
<<<<<<< HEAD
                             category, severity, sample))
        if rows:
            store.w_many(
                "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
                " category, severity, sample) VALUES (?,?,?,?,?,?,?)", rows)
=======
                             category, severity, sample, yaml_sha))
        if rows:
            store.w_many(
                "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
                " category, severity, sample, yaml_sha) VALUES (?,?,?,?,?,?,?,?)", rows)
>>>>>>> origin/main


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


<<<<<<< HEAD
<<<<<<< HEAD
def record_run_level_finding(store: Store, run_id: int, workflow: str,
                             run_conclusion: str | None, category: str,
                             severity: str, sample: str) -> None:
=======
def record_run_level_finding(store: Store, run_id: int, workflow: str,
                             run_conclusion: str | None, category: str,
                             severity: str, sample: str,
                             yaml_sha: str | None = None) -> None:
>>>>>>> origin/main
    """Insert a finding that belongs to the run rather than to one job.

    Written once per run. Without this guard a second collection pass added a
    duplicate: the job-scoped cleanup in `extract_logs` deletes only
    `WHERE job_id=?`, which never touches a `job_id IS NULL` row.
    """
    store.w(
        "INSERT OR IGNORE INTO findings (run_id, job_id, workflow, run_conclusion,"
<<<<<<< HEAD
        " category, severity, sample)"
        " SELECT ?,NULL,?,?,?,?,? WHERE NOT EXISTS ("
        "  SELECT 1 FROM findings WHERE run_id=? AND category=? AND sample=?)",
        (run_id, workflow, run_conclusion, category, severity, sample,
         run_id, category, sample))
=======
        " category, severity, sample, yaml_sha)"
        " SELECT ?,NULL,?,?,?,?,?,? WHERE NOT EXISTS ("
        "  SELECT 1 FROM findings WHERE run_id=? AND category=? AND sample=?)",
        (run_id, workflow, run_conclusion, category, severity, sample,
         yaml_sha, run_id, category, sample))
>>>>>>> origin/main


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
<<<<<<< HEAD
        "SELECT COUNT(*), SUM(CASE WHEN log_path IS NOT NULL THEN 1 ELSE 0 END)"
=======
        "SELECT COUNT(*), SUM(CASE WHEN log_path IS NOT NULL"
        " AND NOT (log_bytes IS NOT NULL AND log_bytes <= 1024"
        "          AND steps IS NOT NULL AND steps != '[]')"
        " THEN 1 ELSE 0 END)"
>>>>>>> origin/main
        " FROM run_jobs WHERE run_id=?", (run_id,))[0]
    return bool(total) and (with_logs or 0) == total


def track_workflow(api: Api, store: Store, wf: dict, runs_per: int,
                   logs_dir: Path, args_force: bool = False) -> tuple[str, int]:
<<<<<<< HEAD
=======
def track_workflow(api: Api, store: Store, wf: dict, runs_per: int,
                   logs_dir: Path) -> tuple[str, int]:
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    """Record the last `runs_per` runs of one workflow, logs and findings included."""
    runs = api.get(f"/repos/{REPO}/actions/workflows/{urllib.parse.quote(wf['path'].split('/')[-1])}"
                   f"/runs?per_page={runs_per}")
    if not runs or "workflow_runs" not in runs:
        return wf["path"], 0
    recorded = 0
    for run in runs["workflow_runs"][:runs_per]:
        run_id = run["id"]
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        # Ask BEFORE the row is replaced: this check compares the incoming
        # attempt against the stored one, and the upsert below would overwrite
        # the stored attempt first, making a rerun look unchanged.
        fresh = (not args_force
                 and run_is_fresh(store, run_id, run.get("run_attempt")))
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
        store.w(
            "INSERT OR REPLACE INTO runs (run_id, path, event, status, conclusion,"
            " created_at, head_sha, attempt, duration_s) VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, wf["path"], run.get("event"), run.get("status"),
             run.get("conclusion"), run.get("created_at"), (run.get("head_sha") or "")[:12],
             run.get("run_attempt"),
             _duration(run.get("run_started_at"), run.get("updated_at"))),
        )
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
        # Already collected on this attempt: jobs are stored and every job has
        # its log text. Re-fetching the jobs page and the log zip costs 2 API
        # calls and the same I/O to produce the same rows. The stored log text is
        # the authority here; the conclusion is not.
        if fresh:
            recorded += 1
            continue
<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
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
        store.w_many(
            "INSERT OR REPLACE INTO run_jobs (job_id, run_id, name, status, conclusion,"
            " steps_failed, attempt, steps) VALUES (?,?,?,?,?,?,?,?)", rows)
        if fail_then_pass(verdicts, run.get("conclusion")):
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
            record_run_level_finding(
                store, run_id, wf["path"], run.get("conclusion"), "flaky_retry_pass",
                "medium",
                "failed jobs per attempt " + json.dumps(verdicts, sort_keys=True)
<<<<<<< HEAD
                + " -> final attempt passed after a retry")
        if run.get("status") == "completed":
            extract_logs(api, run_id, jobs, logs_dir, store, wf["path"],
                         run.get("conclusion"))
        else:
            # Nothing to download yet. Re-checked next pass, when the run settles.
            print(f"  [skip] run {run_id} is {run.get('status')}, no log yet", flush=True)
=======
            store.w(
                "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
                " category, severity, sample) VALUES (?,NULL,?,?,?,?,?)",
                (run_id, wf["path"], run.get("conclusion"), "flaky_retry_pass", "medium",
                 "failed jobs per attempt " + json.dumps(verdicts, sort_keys=True)
                 + " -> final attempt passed after a retry"))
        extract_logs(api, run_id, jobs, logs_dir, store, wf["path"], run.get("conclusion"))
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
                + " -> final attempt passed after a retry",
                yaml_sha=wf.get("yaml_sha"))
        if run.get("status") == "completed":
            extract_logs(api, run_id, jobs, logs_dir, store, wf["path"],
                         run.get("conclusion"), wf.get("yaml_sha"))
        else:
            # Nothing to download yet. Re-checked next pass, when the run settles.
            print(f"  [skip] run {run_id} is {run.get('status')}, no log yet", flush=True)
>>>>>>> origin/main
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
<<<<<<< HEAD
<<<<<<< HEAD
            record_run_level_finding(
                store, run_id, wf[0][0], conclusion[0][0], "flaky_retry_pass", "medium",
                "failed jobs per attempt " + json.dumps(verdicts, sort_keys=True)
                + " -> final attempt passed after a retry")
=======
            exists = store.q(
                "SELECT 1 FROM findings WHERE run_id=? AND category='flaky_retry_pass'",
                (run_id,))
            if not exists:
                store.w(
                    "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
                    " category, severity, sample) VALUES (?,NULL,?,?,?,?,?)",
                    (run_id, wf[0][0], conclusion[0][0], "flaky_retry_pass", "medium",
                     "failed jobs per attempt " + json.dumps(verdicts, sort_keys=True)
                     + " -> final attempt passed after a retry"))
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
            record_run_level_finding(
                store, run_id, wf[0][0], conclusion[0][0], "flaky_retry_pass", "medium",
                "failed jobs per attempt " + json.dumps(verdicts, sort_keys=True)
                + " -> final attempt passed after a retry",
                yaml_sha=_workflow_sha(store, wf[0][0]))
>>>>>>> origin/main
    print(f"backfilled attempts for {updated} jobs across {len(run_ids)} runs")
    return updated


<<<<<<< HEAD
def remine(store: Store) -> None:
=======
def masked_step_count(steps: list[dict], job_conclusion: str | None,
                      attempt: int, final_attempt: int) -> int:
    """Steps that failed while the job still reported success.

    Steps reach here in two shapes: the API's `{"name", "conclusion"}` and the
    compact `{"n", "c"}` written to `run_jobs.steps`. Only the second shape is
    stored, and reading `.get("conclusion")` off it is always None - which is
    why every job recorded masked_step_failures=0 and the report section never
    showed anything, while 254 stored jobs carried a "failure" step.

    Only the final attempt decides whether a failure is masked: a step that
    failed in a superseded attempt is a flake, not a mask.
    """
    failed = sum(1 for s in steps
                 if (s.get("c") or s.get("conclusion")) == "failure")
    if job_conclusion != "success" or attempt != final_attempt:
        return 0
    return failed


def log_file_path(log_path: str, logs_dir: Path | None = None) -> Path:
    """Resolve `run_jobs.log_path` to a file on disk.

    Rows written from a checkout other than --logs-dir store the path relative to
    *that* checkout (`reports/gha_tracker/logs/<run>/<job>.log.gz`). Joining it
    onto this module's ROOT silently pointed at a worktree that never held those
    logs, so re-mining deleted the findings and could not re-read the text. When
    --logs-dir is known, the last two components (run id and job id) are joined
    onto it instead, which is where the caller says the logs live.
    """
    path = Path(log_path)
    if path.is_absolute():
        return path
    if logs_dir is not None:
        candidate = Path(logs_dir) / Path(*path.parts[-2:])
        if candidate.exists():
            return candidate
    return ROOT / path


def _workflow_sha(store: Store, workflow_path: str) -> str | None:
    row = store.q("SELECT yaml_sha FROM workflows WHERE path=?", (workflow_path,))
    return row[0][0] if row else None


def _remine_job(store: Store, job_id: int, run_id: int, log_path: str,
                run_conclusion: str | None, workflow: str,
                yaml_sha: str | None, logs_dir: Path | None = None) -> int:
    """Replace one job's findings by mining its stored log again.

    Returns the number of findings written, or -1 when the log file is not
    readable from here. Unreadable is not the same as clean: the previous
    behaviour deleted the rows and then could not re-read the text, which
    silently destroyed 132 findings for rows whose log paths were recorded by
    another checkout or whose logs had been pruned. Those rows are now left
    alone and counted separately, so the loss is visible instead of inferred.
    """
    path = log_file_path(log_path, logs_dir)
    if not path.exists():
        return -1
    store.w("DELETE FROM findings WHERE job_id=?", (job_id,))
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    hits = mine_log(text)
    out = []
    for category, samples in hits.items():
        severity = next((sev for cat, sev, _ in PATTERNS if cat == category), "medium")
        for sample in samples:
            out.append((run_id, job_id, workflow, run_conclusion, category, severity,
                        sample, yaml_sha))
    if out:
        store.w_many(
            "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
            " category, severity, sample, yaml_sha) VALUES (?,?,?,?,?,?,?,?)", out)
    # Re-mine is also the repair path for the stored step summary, so history is
    # fixed on the next pass instead of only for jobs collected from now on.
    row = store.q("SELECT steps, conclusion, COALESCE(attempt, 1) FROM run_jobs"
                  " WHERE job_id=?", (job_id,))
    if row and row[0][0]:
        try:
            steps = json.loads(row[0][0])
        except (TypeError, ValueError):
            steps = []
        final = store.q("SELECT MAX(COALESCE(attempt, 1)) FROM run_jobs WHERE run_id=?",
                        (run_id,))
        final_attempt = (final[0][0] if final else 1) or 1
        store.w("UPDATE run_jobs SET masked_step_failures=? WHERE job_id=?",
                (masked_step_count(steps, row[0][1], row[0][2], final_attempt), job_id))
    return len(out)


def remine_workflows(store: Store, paths: list[str],
                     logs_dir: Path | None = None) -> tuple[int, int]:
    """Re-mine only the given workflows' stored logs. Returns (jobs, findings).

    Called when a workflow's YAML file changes. Findings are mined from log
    text, so nothing about the *pattern set* changed: what changed is the config
    that produced those logs, and the findings stamped with the old hash now
    describe a job graph that no longer runs. Re-mining re-stamps them with the
    current hash and re-applies the current filter, which is what makes
    "this finding predates the fix" answerable in the report.
    """
    if not paths:
        return 0, 0
    marks = ",".join("?" * len(paths))
    rows = store.q(
        "SELECT j.job_id, j.run_id, j.log_path, r.path, r.conclusion "
        "FROM run_jobs j JOIN runs r ON r.run_id = j.run_id "
        f"WHERE j.log_path IS NOT NULL AND r.path IN ({marks})", tuple(paths))
    sha_by_path = dict(store.q("SELECT path, yaml_sha FROM workflows"))
    total = unreadable = 0
    for job_id, run_id, log_path, wf, run_conclusion in rows:
        n = _remine_job(store, job_id, run_id, log_path, run_conclusion,
                        wf, sha_by_path.get(wf), logs_dir)
        if n < 0:
            unreadable += 1
        else:
            total += n
    if unreadable:
        print(f"  {unreadable} job(s) kept their findings: log file not readable")
    return len(rows), total


def note_yaml_changes(store: Store, changed: list[str], jobs: int,
                      findings: int) -> None:
    """Record the change set so the next pass and the status page can tell a
    re-mined finding apart from a newly discovered one."""
    if not changed:
        return
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for key, value in (
        ("yaml_changed_at", stamp),
        ("yaml_changed_paths", json.dumps(changed)),
        ("yaml_changed_remine", json.dumps({"jobs": jobs, "findings": findings})),
    ):
        store.w("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)", (key, value))


def remine(store: Store, logs_dir: Path | None = None) -> None:
>>>>>>> origin/main
    """Re-run the pattern set over logs already on disk (no API calls).

    Kept separate from collection so pattern tuning is cheap: precision fixes
    are the common change, and re-downloading 800 run logs to apply them would
    burn the API budget for nothing.
    """
<<<<<<< HEAD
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
=======
    rows = store.q(
        "SELECT j.job_id, j.run_id, j.log_path, r.path, r.conclusion "
        "FROM run_jobs j LEFT JOIN runs r ON r.run_id = j.run_id "
        "WHERE j.log_path IS NOT NULL")
    sha_by_path = dict(store.q("SELECT path, yaml_sha FROM workflows"))
    total = unreadable = 0
    for job_id, run_id, log_path, wf, run_conclusion in rows:
        n = _remine_job(store, job_id, run_id, log_path, run_conclusion,
                        wf or "?", sha_by_path.get(wf or ""), logs_dir)
        if n < 0:
            unreadable += 1
        else:
            total += n
    print(f"remined {len(rows) - unreadable} jobs -> {total} findings; "
          f"{unreadable} job(s) kept their findings (log file not readable)")
>>>>>>> origin/main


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
<<<<<<< HEAD
    total_wf = store.q("SELECT COUNT(*) FROM workflows")[0][0]
=======
    # `retired` rows are workflows whose file is gone from the default branch:
    # they can never run again, so counting them as live workflows (or listing
    # their last red run as a live failure) is the bug this report used to have.
    total_wf = store.q(
        "SELECT COUNT(*) FROM workflows WHERE COALESCE(state, '') != 'retired'")[0][0]
>>>>>>> origin/main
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

<<<<<<< HEAD
=======
    lines += ["", "## Findings mined under a superseded workflow file", "",
              "The workflow's YAML changed after these findings were recorded, so the job",
              "graph that produced the logs is not the one that runs now. A changed file is",
              "re-mined automatically (next collection pass, or `--remine-yaml-changed`);",
              "rows still listed here were not reached by that re-mine.", ""]
    stale = store.q(
        "SELECT f.workflow, COUNT(*) FROM findings f "
        "JOIN workflows w ON w.path = f.workflow "
        "WHERE f.yaml_sha IS NOT NULL AND w.yaml_sha IS NOT NULL "
        "AND f.yaml_sha != w.yaml_sha GROUP BY f.workflow"
        " ORDER BY COUNT(*) DESC LIMIT 15")
    if stale:
        lines += ["| Workflow | Findings on an older YAML |", "|---|---|"]
        lines += [f"| `{wf}` | {n} |" for wf, n in stale]
    else:
        lines.append("_None: every stored finding was mined against the current file._")
    yaml_at = store.q("SELECT value FROM meta WHERE key='yaml_changed_at'")
    if yaml_at:
        lines += ["", f"Last workflow-file change detected: {yaml_at[0][0]}."]

>>>>>>> origin/main
    lines += ["", "## Symbol / asset-class mismatch evidence", ""]
    rows = store.q("SELECT workflow, sample FROM findings WHERE category='asset_class_mismatch' LIMIT 15")
    lines += [f"- `{wf}`: {sample}" for wf, sample in rows] or ["_None recorded._"]

    lines += ["", "## Symbol lookup failures", ""]
    rows = store.q("SELECT workflow, sample FROM findings WHERE category='symbol_lookup_failed' LIMIT 15")
    lines += [f"- `{wf}`: {sample}" for wf, sample in rows] or ["_None recorded._"]

    lines += ["", "## Coverage and limitations", ""]
    disabled = store.q("SELECT COUNT(*) FROM workflows WHERE state LIKE 'disabled%'")[0][0]
<<<<<<< HEAD
    no_runs = store.q(
        "SELECT COUNT(*) FROM workflows WHERE path NOT IN (SELECT DISTINCT path FROM runs)")[0][0]
    no_log = store.q("SELECT COUNT(*) FROM run_jobs WHERE log_path IS NULL")[0][0]
    lines += [
        f"- Workflows disabled on GitHub: **{disabled}**",
=======
    retired = store.q("SELECT COUNT(*) FROM workflows WHERE COALESCE(state,'') = 'retired'")[0][0]
    def _on_disk(path: str) -> bool:
        return (WORKFLOW_DIR / path.rsplit("/", 1)[-1]).exists()

    all_paths = [r[0] for r in store.q(
        "SELECT path FROM workflows WHERE COALESCE(state,'') != 'retired'")]
    registry_only = len([p for p in all_paths if not _on_disk(p)])
    unregistered = store.q(
        "SELECT COUNT(*) FROM workflows WHERE state IS NULL")[0][0]
    no_runs = store.q(
        "SELECT COUNT(*) FROM workflows WHERE COALESCE(state,'') != 'retired'"
        " AND path NOT IN (SELECT DISTINCT path FROM runs)")[0][0]
    no_log = store.q("SELECT COUNT(*) FROM run_jobs WHERE log_path IS NULL")[0][0]
    lines += [
        f"- Workflows retired (file deleted/renamed off the default branch, excluded): **{retired}**",
        f"- Workflows disabled on GitHub: **{disabled}**",
        f"- Workflows known only from the API (no local file, schedule not read): **{registry_only}**",
        f"- Workflows declared in a local file but unknown to GitHub (state NULL, never runs): **{unregistered}**",
>>>>>>> origin/main
        f"- Workflows with no run in the window: **{no_runs}** (never triggered, or disabled)",
        f"- Jobs with **no log retained**: **{no_log}** (GitHub expires run logs; a 410 means gone)",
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
<<<<<<< HEAD
        "SELECT path, MAX(created_at), conclusion FROM runs GROUP BY path "
        "HAVING conclusion != 'success' ORDER BY path")
    lines += [f"- `{p}` ({c}, {t})" for p, t, c in rows] or ["_None._"]

=======
        "SELECT path, MAX(created_at), conclusion FROM runs "
        "WHERE path NOT IN (SELECT path FROM workflows WHERE COALESCE(state,'') = 'retired') "
        "GROUP BY path HAVING conclusion != 'success' ORDER BY path")
    lines += [f"- `{p}` ({c}, {t})" for p, t, c in rows] or ["_None._"]

    lines += ["", "## Scheduled workflows that are disabled on GitHub", "",
              "These declare a cron but will never fire until re-enabled. They look",
              "scheduled in a file-only inventory; `state` comes from the API.", ""]
    dormant = store.q(
        "SELECT w.path, w.crons, MAX(r.created_at) FROM workflows w"
        " LEFT JOIN runs r ON r.path = w.path"
        " WHERE w.state LIKE 'disabled%' AND w.crons NOT IN ('', '[]')"
        " GROUP BY w.path ORDER BY MAX(r.created_at)")
    if dormant:
        lines += ["| Workflow | Cron | Last run |", "|---|---|---|"]
        lines += [f"| `{p}` | `{json.loads(c)[0]}` | {t or 'never'} |" for p, c, t in dormant]
    else:
        lines.append("_None: every scheduled workflow is active._")

>>>>>>> origin/main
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
<<<<<<< HEAD
    ap.add_argument("--backfill-attempts", action="store_true",
                    help="re-fetch attempt numbers for rows written before filter=all")
<<<<<<< HEAD
    ap.add_argument("--force", action="store_true",
                    help="re-fetch jobs and logs even when the run is already "
                         "stored complete on the same attempt")
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
    ap.add_argument("--remine", action="store_true",
                    help="re-scan stored logs with the current patterns, no API calls")
=======
    ap.add_argument("--summary", default=str(SUMMARY),
                    help="path for SUMMARY.md (cron runs write it into the repo that "
                         "owns the DB, not into the worktree the tool lives in)")
    ap.add_argument("--backfill-attempts", action="store_true",
                    help="re-fetch attempt numbers for rows written before filter=all")
    ap.add_argument("--force", action="store_true",
                    help="re-fetch jobs and logs even when the run is already "
                         "stored complete on the same attempt")
    ap.add_argument("--remine", action="store_true",
                    help="re-scan stored logs with the current patterns, no API calls")
    ap.add_argument("--remine-yaml-changed", action="store_true",
                    help="re-mine only the workflows whose YAML file changed; no API calls")
>>>>>>> origin/main
    args = ap.parse_args()

    store = Store(Path(args.db))
    if args.report:
<<<<<<< HEAD
        write_report(store, SUMMARY)
        return 0
    if args.backfill_attempts:
        backfill_attempts(Api(), store)
        write_report(store, SUMMARY)
        return 0
    if args.remine:
        remine(store)
        write_report(store, SUMMARY)
=======
        write_report(store, Path(args.summary))
        return 0
    if args.backfill_attempts:
        backfill_attempts(Api(), store)
        write_report(store, Path(args.summary))
        return 0
    if args.remine:
        remine(store, Path(args.logs_dir))
        write_report(store, Path(args.summary))
        return 0
    if args.remine_yaml_changed:
        static, changed = refresh_workflow_rows(store)
        jobs, found = remine_workflows(store, changed, Path(args.logs_dir))
        note_yaml_changes(store, changed, jobs, found)
        print(f"{len(static)} workflow files; {len(changed)} changed since last pass; "
              f"remined {jobs} jobs -> {found} findings")
        write_report(store, Path(args.summary))
>>>>>>> origin/main
        return 0
    if not TOKEN:
        print("ERROR: set GH_TOKEN=$(gh auth token)", file=sys.stderr)
        return 2

<<<<<<< HEAD
    static = workflow_rows()
    for wf in static:
        store.w("INSERT OR REPLACE INTO workflows (path, name, crons, job_names, uses,"
                " coe_jobs, yaml_job_count) VALUES (?,?,?,?,?,?,?)",
                (wf["path"], wf["name"], wf["crons"], wf["job_names"], wf["uses"],
                 wf["coe_jobs"], wf["yaml_job_count"]))
    print(f"{len(static)} workflow files; DB {args.db}")

    api = Api()
=======
    api = Api()
    # Reconcile BEFORE the static upsert: refresh_workflow_rows re-inserts every
    # file in this checkout, and the collector's checkout can still hold a
    # workflow that was deleted on the default branch. Reconciling only at the
    # end of the pass left those rows behind whenever a later API call failed
    # (measured 2026-12-09: two ghost rows returned on a pass that died on 403).
    live_paths = default_branch_workflow_paths(api)
    static, changed = refresh_workflow_rows(store)
    print(f"{len(static)} workflow files; DB {args.db}")
    retired: set[str] = set()
    if live_paths is None:
        print("  [warn] default-branch workflow list unavailable; "
              "skipping ghost reconciliation this pass", flush=True)
    else:
        reconciled = reconcile_workflows(store, live_paths)
        retired = set(reconciled["retired"])
        if reconciled["pruned"]:
            print(f"  reconciled: retired {reconciled['pruned']} row(s) with no file "
                  f"on {DEFAULT_BRANCH} ({reconciled['runs']} runs removed)",
                  flush=True)
    if changed:
        jobs, found = remine_workflows(store, changed, Path(args.logs_dir))
        note_yaml_changes(store, changed, jobs, found)
        print(f"  yaml changed: {len(changed)} workflow(s); remined {jobs} jobs "
              f"-> {found} findings", flush=True)

>>>>>>> origin/main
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

<<<<<<< HEAD
    targets = [wf for wf in static if wf["path"] in by_path]
    if args.only:
        targets = [wf for wf in targets if args.only in wf["path"]]
    for wf in targets:
        api_wf = by_path[wf["path"]]
        store.w("UPDATE workflows SET wf_id=?, state=? WHERE path=?",
                (api_wf["id"], api_wf.get("state"), wf["path"]))
=======
    # Only paths that can still run are tracked: the Actions list keeps
    # returning records for files deleted on the default branch, which is how
    # 16 ghost rows (5 permanently red) survived here.
    by_path = trackable_paths(by_path, live_paths)

    registry_only = upsert_registry_workflows(store, by_path)
    if registry_only:
        print(f"  {len(registry_only)} registered workflow(s) with no local file "
              f"added from the API", flush=True)

    # Track everything the API lists, not just the files on disk: a workflow
    # that only exists on the default branch has runs to record.
    sha_by_path = {wf["path"]: wf.get("yaml_sha") for wf in static}
    targets = [{"path": p, "yaml_sha": sha_by_path.get(p)} for p in sorted(by_path)]
    if args.only:
        targets = [wf for wf in targets if args.only in wf["path"]]
>>>>>>> origin/main

    done = 0
    logs_dir = Path(args.logs_dir)
    logs_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(track_workflow, api, store, wf,
<<<<<<< HEAD
<<<<<<< HEAD
                               args.runs_per_workflow, logs_dir,
                               getattr(args, "force", False)): wf["path"]
=======
                               args.runs_per_workflow, logs_dir): wf["path"]
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
                               args.runs_per_workflow, logs_dir,
                               getattr(args, "force", False)): wf["path"]
>>>>>>> origin/main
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
<<<<<<< HEAD
    write_report(store, SUMMARY)
=======
    write_report(store, Path(args.summary))
>>>>>>> origin/main
    print(f"api calls used: {api.calls}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
