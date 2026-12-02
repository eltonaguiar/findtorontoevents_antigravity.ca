#!/usr/bin/env python3
"""gha_log_sweep.py - read the actual log of every workflow's latest run.

The 2026-12-02 classification of all 411 workflows in this repo read **one**
field per workflow (`conclusion`) and concluded "success" for 394 of them. That is
weak evidence: a success run proves the job did not fail, not that the job did the
work. Jobs guarded by ``if:`` are skipped, ``continue-on-error: true`` steps turn a
failure into a green job, and a script that catches its own exception exits 0.

This sweep asks GitHub for the parts the conclusion hides:

* every job of the latest run and the conclusion of each step,
* failed steps inside a run GitHub reports as success,
* skipped steps/jobs (and the log text around the skip),
* ``::error`` / ``::warning`` annotations and tracebacks in the log text,
* runs whose log GitHub no longer serves (a green tick with no evidence),
* every workflow that is not active (disabled / never run), listed separately.

Output is one JSON line per workflow (``--out``), written as it goes, and already
seen workflows are skipped on rerun: the sweep costs thousands of API calls, so it
must survive a quota wall mid-run.

Usage::

    python3 tools/gha_log_sweep.py --active-only --limit 100
    python3 tools/gha_log_sweep.py --account active.yml disabled.yml
    python3 tools/gha_log_sweep.py --summary          # rebuild the summary only
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Import the pull ledger so this sweep never re-requests a log GitHub has already
# refused once. See the Wire-Up Rule in CLAUDE.md: an unwired helper is an orphan.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from tools.gha_pull_ledger import (
        append_record,
        assess,
        load_records,
        make_record,
    )
    _LEDGER_OK = True
except Exception:  # pragma: no cover - ledger must never break the sweep
    _LEDGER_OK = False

REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
DEFAULT_OUT = Path("/tmp/gha_log_sweep/rows.jsonl")
DEFAULT_LEDGER = _REPO_ROOT / "reports" / "gha_pull_ledger.jsonl"

# Loaded once per run: reading the JSONL once per workflow would mean 411 file
# reads for no benefit. Keyed by ledger key.
_LEDGER_CACHE: dict[str, dict] = {}
_LEDGER_PATH: Path = DEFAULT_LEDGER


def _ledger_prime(path: Path) -> None:
    """Load the ledger once and index it by key (newest record wins)."""
    global _LEDGER_PATH
    _LEDGER_PATH = Path(path)
    _LEDGER_CACHE.clear()
    if not _LEDGER_OK:
        return
    for rec in load_records(_LEDGER_PATH):
        key = str(rec.get("key"))
        prev = _LEDGER_CACHE.get(key)
        if prev is None or str(rec.get("ts", "")) > str(prev.get("ts", "")):
            _LEDGER_CACHE[key] = rec


def _ledger_blocked(key: str) -> str | None:
    """Return a recorded reason if this fetch is already known to be impossible.

    Only ``status="blocked"`` records short-circuit the call. A log GitHub has
    already refused to serve has no text to fetch, so retrying it within the TTL
    can only burn quota. A successful scan is *not* skipped, because the ledger
    stores counts rather than the raw text and a caller may need the text.
    """
    rec = _LEDGER_CACHE.get(key)
    if rec is None or rec.get("status") != "blocked":
        return None
    if assess(rec)["state"] != "fresh":
        return None
    return str(rec.get("summary") or "blocked (recorded in pull ledger)")


def _ledger_note(key: str, summary: str, status: str, cost: int) -> None:
    """Record the outcome so the next agent does not repeat this call."""
    if not _LEDGER_OK:
        return
    rec = make_record(
        kind="run_logs",
        key=key,
        summary=summary,
        source="api",
        cost=cost,
        status=status,
        agent="gha_log_sweep",
    )
    try:
        append_record(_LEDGER_PATH, rec)
    except (OSError, ValueError):
        return
    _LEDGER_CACHE[key] = rec

PATTERNS = {
    "symbol_not_found": re.compile(r"(?i)\b(symbol|module|command|package) not found\b"),
    "permission_denied": re.compile(r"(?i)\bpermission denied\b|\b403\b"),
    "deprecation": re.compile(r"(?i)\bdeprecat(?:e|ed|ion)\b"),
    "error_annotation": re.compile(r"::error(?:::|\s)"),
    "warning_annotation": re.compile(r"::warning(?:::|\s)"),
    "traceback": re.compile(r"Traceback \(most recent call last\)"),
    "error_line": re.compile(r"(?m)^[A-Za-z_.]*Error: "),
    "error_marker": re.compile(r"(?m)^##\[error\]"),
    "skipping": re.compile(r"(?im)^.*\b(skipp(?:ed|ing)|not run because).*$"),
}
MAX_LOG_CHARS = 4_000_000


def sh(args: list[str], timeout: int = 180) -> tuple[int, str, str]:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def core_quota() -> tuple[int, int]:
    rc, out, _ = sh(["gh", "api", "rate_limit"])
    if rc != 0:
        return 0, 0
    core = (json.loads(out or "{}").get("resources") or {}).get("core") or {}
    return int(core.get("remaining") or 0), int(core.get("reset") or 0)


def wait_for_quota(floor: int = 60) -> None:
    while True:
        rem, reset = core_quota()
        if rem >= floor:
            print(f"[quota] remaining={rem}", flush=True)
            return
        pause = max(30, reset - int(time.time()) + 5)
        print(f"[quota] remaining={rem}; sleeping {pause}s until reset", flush=True)
        time.sleep(min(pause, 3600))


def gh_json(args: list[str], timeout: int = 180):
    rc, out, err = sh(args, timeout=timeout)
    if rc != 0:
        return None, err.strip()
    try:
        return json.loads(out), None
    except json.JSONDecodeError as e:
        return None, f"non-JSON response: {e}"


def workflows() -> list[dict]:
    out: list[dict] = []
    for page in range(1, 20):
        data, err = gh_json(
            ["gh", "api", f"repos/{REPO}/actions/workflows?per_page=100&page={page}"])
        if data is None:
            raise RuntimeError(f"workflow list failed: {err}")
        part = data.get("workflows") or []
        out += part
        if len(part) < 100:
            break
    return out


def latest_run_id(path: str) -> tuple[int | None, str, dict]:
    base = path.split("/")[-1]
    data, err = gh_json(
        ["gh", "api", f"repos/{REPO}/actions/workflows/{base}/runs?per_page=1"])
    if data is None:
        return None, f"list failed: {err}", {}
    runs = data.get("workflow_runs") or []
    if not runs:
        return None, "no runs", {}
    return int(runs[0]["id"]), "", runs[0]


def jobs_of(run_id: int) -> tuple[list[dict], str]:
    data, err = gh_json(["gh", "run", "view", str(run_id), "--json", "jobs"])
    if data is None:
        return [], f"jobs failed: {err}"
    return data.get("jobs") or [], ""


def _log_via_api(run_id: int) -> tuple[str, str]:
    """Fetch the run's log ZIP from the API.

    `gh run view --log` returns 0 bytes on this host, which silently turns the
    log review into "nothing to see". The API serves the same text as a ZIP and
    is what actually works here.
    """
    rc, token, _ = sh(["gh", "auth", "token"], timeout=30)
    if rc != 0 or not token.strip():
        return "", "no gh token for the log API"
    import io
    import tempfile
    import zipfile

    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as fh:
        zip_path = fh.name
    url = f"https://api.github.com/repos/{REPO}/actions/runs/{run_id}/logs"
    rc, code, err = sh(["curl", "-sSL", "--max-time", "180", "-w", "%{http_code}",
                        "-H", "Authorization: token " + token.strip(),
                        "-o", zip_path, url], timeout=200)
    code = (code or "").strip()[-3:]
    if rc != 0:
        return "", f"log zip download failed: {err.strip()[:180]}"
    if code in ("403", "429"):
        # A rate-limited response is JSON, not a ZIP, and calling it "not a zip
        # file" hid the real cause. It is also temporary: recording it as blocked
        # would make every later run skip a log that is readable after reset.
        return "", "RATE_LIMITED: API quota exhausted, retry after reset"
    if code not in ("200", ""):
        return "", f"log download HTTP {code}"
    try:
        with zipfile.ZipFile(zip_path) as zf:
            parts = []
            for name in sorted(zf.namelist()):
                info = zf.getinfo(name)
                if info.file_size == 0 or not name.lower().endswith(".txt"):
                    continue
                parts.append(f"===== {name} =====\n" + zf.read(name).decode("utf-8", "replace"))
            body = "\n".join(parts)[:MAX_LOG_CHARS]
    except (OSError, zipfile.BadZipFile) as exc:
        return "", f"log zip unreadable: {exc}"
    finally:
        try:
            Path(zip_path).unlink()
        except OSError:
            pass
    if not body.strip():
        return "", "log zip held no text"
    return body, ""


def log_of(run_id: int) -> tuple[str, str]:
    key = f"logs:run-{run_id}"
    blocked = _ledger_blocked(key)
    if blocked is not None:
        return "", blocked
    rc, out, err = sh(["gh", "run", "view", str(run_id), "--log"], timeout=240)
    if rc != 0 or not out.strip():
        body, api_err = _log_via_api(run_id)
        if not body:
            reason = ((err.strip().splitlines() or [api_err or "log unavailable"])[-1])[:200]
            if "RATE_LIMITED" in (api_err or ""):
                return "", api_err          # retryable: never cached as blocked
            _ledger_note(key, f"log unavailable, do not re-request: {reason}",
                         status="blocked", cost=1)
            return "", reason
        out = body
    body = out[:MAX_LOG_CHARS]
    _ledger_note(key, f"scanned {len(body)} chars, {len(body.splitlines())} lines",
                 status="ok", cost=1)
    return body, ""


def scan_log(text: str) -> dict:
    counts = {k: len(p.findall(text)) for k, p in PATTERNS.items()}
    skip_lines = [s.strip()[:220] for s in PATTERNS["skipping"].findall(text)][:6]
    counts["skipping_sample"] = skip_lines
    # A count tells you a green run is noisy; the line tells you whether it
    # matters. Keep the first few verbatim so the report quotes GitHub, not us.
    samples = []
    for line in text.splitlines():
        low = line.lstrip()
        if ("::error" in line or low.startswith("##[error]")
                or re.search(r"^[A-Za-z_.]*Error: ", low)
                or "Traceback (most recent call last)" in line
                or PATTERNS["symbol_not_found"].search(line)):
            samples.append(line.strip()[:200])
            if len(samples) >= 3:
                break
    counts["error_sample"] = samples
    counts["chars"] = len(text)
    return counts


def classify(wf: dict, run: dict | None, jobs: list[dict], log: str, log_err: str) -> dict:
    steps = [s for j in jobs for s in (j.get("steps") or [])]
    failed = [s.get("name") for s in steps if s.get("conclusion") == "failure"]
    skipped = [s.get("name") for s in steps if s.get("conclusion") == "skipped"]
    no_steps = [j.get("name") for j in jobs if not (j.get("steps") or [])]
    verdict = "no_jobs"
    if jobs:
        if failed:
            verdict = "FAILED_STEP"
        elif skipped and not steps:
            verdict = "ALL_JOBS_SKIPPED"
        elif steps and len(skipped) == len(steps):
            verdict = "ALL_STEPS_SKIPPED"
        elif skipped:
            verdict = "PARTLY_SKIPPED"
        elif log:
            verdict = "LOG_READ"
        else:
            verdict = "LOG_UNAVAILABLE"
    return {
        "workflow": wf["name"], "path": wf["path"], "state": wf.get("state"),
        "conclusion": (run or {}).get("conclusion") or (run or {}).get("status"),
        "run_id": (run or {}).get("id"),
        "created_at": (run or {}).get("created_at"),
        "event": (run or {}).get("event"),
        "n_timed_out": sum(1 for j in jobs if j.get("conclusion") == "timed_out"),
        "n_jobs": len(jobs), "n_steps": len(steps),
        "failed_steps": failed[:12], "skipped_steps": skipped[:30],
        "jobs_without_steps": no_steps[:10],
        "log": scan_log(log) if log else None, "log_error": log_err,
        "verdict": verdict,
    }


def proceed(args, out_path: Path) -> list[dict]:
    seen = set()
    _ledger_prime(Path(getattr(args, "ledger", DEFAULT_LEDGER)))
    if getattr(args, "wait_for_reset", False):
        # Must come before any API call: workflows() needs quota too, and asking
        # first is exactly how this flag used to die on the 403 it waits for.
        wait_for_quota()
    if not args.reset and out_path.exists():
        for line in out_path.read_text().splitlines():
            try:
                seen.add(json.loads(line)["path"])
            except (ValueError, KeyError):
                continue
        print(f"resume: {len(seen)} workflows already swept", flush=True)

    wfs = workflows()
    if args.account:
        wfs = [w for w in wfs if w["path"] in set(args.account)]
    elif args.active_only:
        wfs = [w for w in wfs if w.get("state") == "active"]
    todo = [w for w in wfs if w["path"] not in seen]
    if args.limit:
        todo = todo[: args.limit]
    print(f"todo: {len(todo)} workflows", flush=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lock = __import__("threading").Lock()
    done = 0

    def one(wf: dict) -> dict:
        nonlocal done
        run_id, why, run = latest_run_id(wf["path"])
        if run_id is None:
            # "No run" and "we could not ask" are different facts. A quota 403 was
            # being reported as "never run", which would have put 30+ healthy
            # workflows on a list of dead ones.
            why_s = (why or "").lower()
            throttle = "rate limit" in why_s or "403" in why_s or "429" in why_s
            row = {"workflow": wf["name"], "path": wf["path"],
                   "state": wf.get("state"), "run_id": None,
                   "verdict": "NOT_SCANNED" if throttle else "NO_RUN",
                   "log_error": why}
        else:
            jobs, jerr = jobs_of(run_id)
            log, lerr = log_of(run_id)
            row = classify(wf, run, jobs, log, lerr or jerr)
        with lock:
            with out_path.open("a") as fh:
                fh.write(json.dumps(row, default=str) + "\n")
            done += 1
            if done % 10 == 0:
                print(f"  {done}/{len(todo)} {wf['name']}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for _ in ex.map(one, todo):
            pass
    return todo


def summarise(out_path: Path) -> dict:
    rows = [json.loads(l) for l in out_path.read_text().splitlines() if l.strip()] \
        if out_path.exists() else []
    v = Counter(r.get("verdict") for r in rows)
    failures_in_success = [r for r in rows
                           if r.get("conclusion") == "success" and r.get("failed_steps")]
    errors_in_success = [r for r in rows
                         if r.get("conclusion") == "success" and r.get("log")
                         and (r["log"].get("error_annotation") or r["log"].get("traceback"))]
    summary = {
        "n": len(rows), "verdicts": dict(v),
        "success_with_failed_steps": len(failures_in_success),
        "success_with_errors_in_log": len(errors_in_success),
        "log_unavailable": v.get("LOG_UNAVAILABLE", 0),
        "all_steps_skipped": v.get("ALL_STEPS_SKIPPED", 0),
        "partly_skipped": v.get("PARTLY_SKIPPED", 0),
        "examples_failed_steps": [
            {"workflow": r["workflow"], "run_id": r["run_id"],
             "steps": r["failed_steps"]} for r in failures_in_success[:25]],
        "examples_errors_in_log": [
            {"workflow": r["workflow"], "run_id": r["run_id"],
             "errors": r["log"]["error_annotation"],
             "tracebacks": r["log"]["traceback"]} for r in errors_in_success[:25]],
        "states": dict(Counter(r.get("state") for r in rows)),
        "disabled_or_never_run": [
            {"workflow": r["workflow"], "path": r["path"], "state": r.get("state")}
            for r in rows if (r.get("state") or "") != "active" or r.get("verdict") == "NO_RUN"][:40],
    }
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--active-only", action="store_true", help="only state=active workflows")
    ap.add_argument("--account", nargs="*", help="explicit workflow paths to sweep")
    ap.add_argument("--limit", type=int, default=0, help="max workflows this run (0=all)")
    ap.add_argument("--jobs", type=int, default=4, help="concurrent gh calls")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--wait-for-reset", action="store_true",
                    help="sleep until the core quota allows the sweep")
    ap.add_argument("--reset", action="store_true", help="ignore existing progress")
    ap.add_argument("--summary", action="store_true", help="only rebuild the summary")
    ap.add_argument("--ledger", default=str(DEFAULT_LEDGER),
                    help="pull ledger path; a log already recorded as blocked is "
                         "not re-requested")
    args = ap.parse_args(argv)
    out_path = Path(args.out)
    if not args.summary:
        proceed(args, out_path)
    summary = summarise(out_path)
    Path(str(out_path) + ".summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
