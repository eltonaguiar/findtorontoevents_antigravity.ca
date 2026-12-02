#!/usr/bin/env python3
"""Sweep every failed GitHub Actions run in a time window and name the error.

Why this exists
    The per-workflow view ("latest run per workflow") hides history: on 2026-12-02
    it reported 1 failure across 156 workflows, which is true of *now* and useless
    for a post-mortem. The repo-wide runs API can filter by outcome, so the whole
    failure population in a window costs one page per 100 runs instead of one
    request per workflow.

    It also separates the two things that get conflated in triage:
      * the run's conclusion (what GitHub recorded), and
      * the first specific `::error::` line in the log (what actually broke).

Usage
    python3 tools/gha_error_sweep.py --days 7
    python3 tools/gha_error_sweep.py --days 7 --statuses failure,cancelled
    python3 tools/gha_error_sweep.py --days 7 --no-logs      # metadata only
    python3 tools/gha_error_sweep.py --days 7 --out reports/gha_error_sweep

Exit codes
    0 sweep completed · 2 the API could not be read (never reported as "clean")
"""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

DEFAULT_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Ordered: the first pattern that matches a log wins, so the most specific
# signatures are tested first. Every entry is a defect class this repo has
# actually produced, not a guess.
SIGNATURES = [
    ("push_race", r"cannot lock ref|! \[remote rejected\]|failed to push some refs"),
    ("push_guard", r"A prior push was rejected|local HEAD is not present on origin"),
    ("secret_missing", r"Input required and not supplied|secret .* is not set|"
                       r"FTP (?:login|authentication) failed|530 Login incorrect|"
                       r"Access denied for user"),
    ("db_column", r"Unknown column '([^']+)'|1054 \("),
    ("db_table", r"Table '([^']+)' doesn't exist|1146 \("),
    ("db_connect", r"Can't connect to (?:local )?MySQL|2003 \(|2002 \(|"
                   r"Lost connection to MySQL|MySQL server has gone away"),
    ("module_missing", r"ModuleNotFoundError: No module named '([^']+)'"),
    ("import_error", r"ImportError: cannot import name '([^']+)'"),
    ("attribute_error", r"AttributeError: '([^']+)' object has no attribute '([^']+)'"),
    ("key_error", r"KeyError: '([^']+)'"),
    ("type_error", r"TypeError: (.{0,90})"),
    ("value_error", r"ValueError: (.{0,90})"),
    ("json_decode", r"json\.decoder\.JSONDecodeError|Expecting value: line (\d+)"),
    # This repo's own gates. Added after v1 post-processed them by hand in a
    # separate script, which meant the tool could never reproduce its own report.
    ("db_freshness_gate", r"DB freshness RED|genuine staleness in"),
    ("sign_coherence", r"Sign-flip count regressed|Sign-coherence scan failed"),
    ("build_failed", r"BUILD FAILED"),
    ("nan_json", r"Out of range float values are not JSON compliant|"
                 r"ValueError: Out of range float values"),
    ("http_4xx", r"(?:HTTP|status(?: code)?)[ =:]+4\d\d|Error: 4\d\d "),
    ("http_5xx", r"(?:HTTP|status(?: code)?)[ =:]+5\d\d|Error: 5\d\d "),
    # A bare `Timeout` matched `pytest-timeout` and `--timeout=120` on the
    # install and pytest command lines, so EVERY ci-tests failure that reached
    # this rule was labelled a timeout — including plain assertions. Require
    # error context, never a bare word. (2026-12-02, found by the timeout
    # profiler: 11/11 "CI Tests timeouts" were assertion failures.)
    ("timeout", r"\btimed out\b|TimeoutError|ETIMEDOUT|operation was canceled|"
                r"exceeded the .{0,20}timeout|the job running on runner .{0,40}has exceeded"),
    ("disk", r"No space left on device"),
    ("inotify", r"Inotify limit reached|ENOSPC"),
    # Assertions were the real content of the 11 runs v1 called "timeouts".
    # Log lines carry a timestamp prefix, so `^\s*assert` never matched a real
    # log — anchor on the word instead. (Found by the test below, not by luck.)
    ("assert_failure", r"AssertionError|\bassert .{0,80}(?:==|!=|\bis \b)|FAILED tests?/[\w./]+\.py"),
    ("segfault", r"Segmentation fault|core dumped|Killed"),
    ("npm", r"npm ERR!|ERESOLVE"),
    ("playwright", r"Executable doesn't exist.*playwright|browserType\.launch"),
    ("empty_output", r"no rows|0 picks|0 signals|0 records|0 results"),
]

ERROR_LINE = re.compile(r"##\[error\]|::error::|\bERROR\b|\bTraceback \(most recent call last\)")
NOISE = re.compile(r"Process completed with exit code|##\[error\]Process completed|"
                   r"::error::Process completed|The process '.*' failed with exit code")


def gh(*args, timeout=120):
    """Run a gh command, returning (stdout, ok). Never raises on API failure."""
    proc = subprocess.run(["gh", *args], capture_output=True, text=True,
                          timeout=timeout, cwd=REPO_ROOT)
    return proc.stdout, proc.returncode == 0


def api(path, paginate=False, timeout=120):
    args = ["api", path]
    if paginate:
        args.append("--paginate")
    out, ok = gh(*args, timeout=timeout)
    if not ok:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def fetch_runs(repo, status, since, cap):
    """Every run with a given outcome created after `since`, newest first."""
    runs, page = [], 1
    while len(runs) < cap:
        path = (f"/repos/{repo}/actions/runs?status={status}&per_page=100"
                f"&created=%3E%3D{since}&page={page}")
        data = api(path)
        if data is None:
            print(f"  ! run list failed for status={status} page={page}", file=sys.stderr)
            return runs, False
        batch = data.get("workflow_runs") or []
        runs.extend(batch)
        if len(batch) < 100:
            break
        page += 1
        if page > 30:
            break
    return runs[:cap], True


def fetch_jobs(repo, run_id):
    data = api(f"/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100")
    return (data or {}).get("jobs") or []


def fetch_job_log(repo, job_id):
    """Job logs via the API redirect; returns text or '' (never invents content)."""
    proc = subprocess.run(
        ["gh", "api", f"/repos/{repo}/actions/jobs/{job_id}/logs"],
        capture_output=True, text=True, timeout=180, cwd=REPO_ROOT)
    if proc.returncode != 0:
        return "", False
    text = proc.stdout
    if not text.strip():
        return "", False
    return text, True


# Lines that are COMMANDS, not outcomes. A signature must never match one of
# these: `python -m pip install ... pytest-timeout` is why every ci-tests failure
# was labelled a timeout, and `--timeout=120` in the pytest invocation does the
# same. This is a deny-list of command-echo shapes, not of keywords, so a real
# "TimeoutError: ..." traceback still matches.
BENIGN_LINE = re.compile(
    r"^\s*(?:##\[group\]\s*Run\b|Run\s+/|Run\s+python|Run\s+bash|Run\s+git|Run\s+npm|Run\s+node)"
    r"|\bpip(?:3)?\s+install\b|\bpython(?:3)?\s+-m\s+pip\b"
    r"|\buses:\s|\bwith:\s|\benv:\s"
    r"|\bpytest\b.*--timeout|--timeout-method|\bpytest-timeout\b"
    r"|\bDuration:\s|\bFetching\b|\bCollecting\b|\bDownloading\b",
    re.IGNORECASE,
)


def usable_lines(text):
    """The log minus command echoes — what actually happened, not what was run."""
    return [ln for ln in text.splitlines() if ln.strip() and not BENIGN_LINE.search(ln)]


def fatal_window(text, before=15, after=3):
    """The last non-noise `::error::` annotation plus the lines leading to it.

    Recommended independently by the HTTP 4xx triager: 10/10 of this tool's
    "451" hits were benign warnings in runs that also failed for another reason,
    because a log-wide substring search cannot tell a fatal error from a warning
    printed 400 lines earlier. The LAST non-noise annotation is the one the step
    died on; a traceback prints immediately above it.
    """
    lines = text.splitlines()
    idx = None
    for i in range(len(lines) - 1, -1, -1):
        ln = lines[i]
        if ("##[error]" in ln or "::error::" in ln) and not NOISE.search(ln):
            idx = i
            break
    if idx is None:
        return []
    return lines[max(0, idx - before): idx + after + 1]


def classify(text):
    """Classify from the fatal annotation window, then fall back to the whole log.

    Scope history — both extremes were wrong, and both were caught by a peer:
      v1: whole log -> `pip install pytest-timeout` labelled 11 assertion
          failures as "timeouts" (caught by the timeout profiler); log-wide
          "Access denied" also swept up 5 collateral runs (caught by the
          credential mapper); log-wide "451" hit benign warnings in 10/10 (caught
          by the HTTP 4xx triager).
      v2: annotations + last 60 lines only -> 307/350 unclassified, because most
          failures here print as ordinary Python log lines mid-file.
      v3 (this): the window around the LAST non-noise annotation, then the whole
          log minus command echoes. Precision first, recall second.
    """
    for scope in (fatal_window(text), usable_lines(text)):
        if not scope:
            continue
        blob = "\n".join(scope)
        for name, pattern in SIGNATURES:
            m = re.search(pattern, blob, re.IGNORECASE | re.MULTILINE)
            if m:
                groups = " / ".join(g for g in (m.groups() or ()) if g)
                return name, (groups or m.group(0))[:160]
    return None, None


def first_error_line(text):
    """The most specific error line: prefer one that names a cause."""
    candidates = []
    for line in text.splitlines():
        s = line.strip()
        if not s or NOISE.search(s):
            continue
        if "##[error]" in s or "::error::" in s:
            candidates.append(re.sub(r"^.*?(?:##\[error\]|::error::)", "", s))
        elif s.startswith(("Traceback", "pymysql.err", "psycopg2.", "ValueError",
                           "TypeError", "KeyError", "ModuleNotFoundError",
                           "ImportError", "AttributeError", "json.decoder")):
            candidates.append(s)
    if not candidates:
        for line in text.splitlines():
            s = line.strip()
            if s and ERROR_LINE.search(s) and not NOISE.search(s):
                candidates.append(s)
                break
    # Shortest non-trivial candidate is usually the specific one.
    candidates = [c for c in candidates if len(c) > 12]
    if not candidates:
        return ""
    candidates.sort(key=lambda c: ("Process completed" in c, len(c)))
    return candidates[0][:220]


def skipped_census(jobs):
    skipped_jobs = sum(1 for j in jobs if (j.get("conclusion") or "") == "skipped")
    skipped_steps = 0
    total_steps = 0
    for j in jobs:
        for s in j.get("steps") or []:
            total_steps += 1
            if (s.get("conclusion") or "") == "skipped":
                skipped_steps += 1
    return skipped_jobs, skipped_steps, total_steps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--statuses", default="failure")
    ap.add_argument("--cap", type=int, default=400, help="max runs per status")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--no-logs", action="store_true")
    ap.add_argument("--out", default="reports/gha_error_sweep")
    args = ap.parse_args()

    since = (datetime.now(timezone.utc) - timedelta(days=args.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    statuses = [s.strip() for s in args.statuses.split(",") if s.strip()]

    all_runs, ok_all = [], True
    for status in statuses:
        runs, ok = fetch_runs(args.repo, status, since, args.cap)
        ok_all = ok_all and ok
        print(f"status={status}: {len(runs)} runs since {since}")
        all_runs.extend(runs)

    if not ok_all:
        print("!! at least one run list could not be read — results are incomplete",
              file=sys.stderr)

    # Dedupe (a run can move between statuses while being paged).
    seen, runs = set(), []
    for r in all_runs:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        runs.append(r)

    def enrich(run):
        jobs = fetch_jobs(args.repo, run["id"])
        failing = [j for j in jobs if (j.get("conclusion") or "") in ("failure", "timed_out")]
        sk_jobs, sk_steps, tot_steps = skipped_census(jobs)
        record = {
            "run_id": run["id"],
            "workflow": run.get("name"),
            "path": (run.get("path") or "").split("/")[-1],
            "conclusion": run.get("conclusion"),
            "event": run.get("event"),
            "branch": run.get("head_branch"),
            "created_at": run.get("created_at"),
            "sha": (run.get("head_sha") or "")[:10],
            "jobs_total": len(jobs),
            "jobs_skipped": sk_jobs,
            "steps_total": tot_steps,
            "steps_skipped": sk_steps,
            "failing_step": None,
            "signature": None,
            "detail": None,
            "error_line": None,
            "log_lines": 0,
            "log_readable": False,
        }
        if failing:
            job = failing[0]
            record["failing_job"] = job.get("name")
            failed_steps = [s for s in job.get("steps") or []
                            if (s.get("conclusion") or "") in ("failure", "timed_out")]
            if failed_steps:
                record["failing_step"] = failed_steps[0].get("name")
            if not args.no_logs:
                text, readable = fetch_job_log(args.repo, job["id"])
                record["log_readable"] = readable
                record["log_lines"] = text.count("\n")
                if readable:
                    sig, detail = classify(text)
                    record["signature"] = sig
                    record["detail"] = detail
                    record["error_line"] = first_error_line(text) or None
        return record

    print(f"enriching {len(runs)} runs (jobs + logs, {args.workers} workers)...")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        records = list(pool.map(enrich, runs))

    sig_counts = Counter(r["signature"] or "unclassified" for r in records)
    wf_counts = Counter(r["workflow"] for r in records)
    detail_groups = defaultdict(list)
    for r in records:
        key = (r["signature"], (r["detail"] or "")[:60])
        detail_groups[key].append(r)

    total_sk_jobs = sum(r["jobs_skipped"] for r in records)
    total_sk_steps = sum(r["steps_skipped"] for r in records)
    total_steps = sum(r["steps_total"] for r in records)
    unreadable = sum(1 for r in records if not r["log_readable"] and r.get("failing_job"))

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out + ".json", "w", encoding="utf-8") as fh:
        json.dump({"generated_at": datetime.now(timezone.utc).isoformat(),
                   "repo": args.repo, "since": since, "days": args.days,
                   "statuses": statuses, "runs": records}, fh, indent=2)

    lines = []
    lines.append(f"# GitHub Actions error sweep — {args.days}d to {since}\n")
    lines.append(f"Repo `{args.repo}` · statuses `{','.join(statuses)}` · "
                 f"**{len(records)} runs** · {len(wf_counts)} workflows\n")
    lines.append(f"Logs read: {len(records) - unreadable}/{len(records)}"
                 f"{f' · **{unreadable} unreadable**' if unreadable else ''}\n")
    lines.append(f"Skipped inside these runs: **{total_sk_jobs} jobs**, "
                 f"**{total_sk_steps}/{total_steps} steps**\n")

    lines.append("## Error signatures\n")
    lines.append("| signature | runs |")
    lines.append("|---|---:|")
    for sig, n in sig_counts.most_common():
        lines.append(f"| `{sig}` | {n} |")

    lines.append("\n## Most affected workflows\n")
    lines.append("| workflow | failed runs |")
    lines.append("|---|---:|")
    for wf, n in wf_counts.most_common(20):
        lines.append(f"| {wf} | {n} |")

    lines.append("\n## Distinct causes\n")
    lines.append("| signature | detail | runs | workflows | example run |")
    lines.append("|---|---|---:|---|---|")
    for (sig, detail), group in sorted(detail_groups.items(),
                                       key=lambda kv: -len(kv[1]))[:40]:
        wfs = sorted({g["workflow"] for g in group})
        lines.append(f"| `{sig}` | {detail.replace('|', '/')} | {len(group)} | "
                     f"{', '.join(wfs[:3])} | {group[0]['run_id']} |")

    with open(args.out + ".md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    print("\n".join(lines[:60]))
    print(f"\nwrote {args.out}.json and {args.out}.md")
    return 0 if ok_all else 2


if __name__ == "__main__":
    sys.exit(main())
