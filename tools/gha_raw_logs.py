#!/usr/bin/env python3
"""Fetch GitHub Actions *raw* job logs and extract the actual failure cause.

The UI's "View raw logs" link is just a redirect to a signed Azure blob URL that
expires in ~10 minutes. That redirect can be followed directly with the
authenticated session, so raw logs are available programmatically:

    gh api /repos/{repo}/actions/jobs/{job_id}/logs   -> plain-text job log

Three modes:

    # one job (accepts a full .../actions/runs/<run>/job/<job> URL)
    python3 tools/gha_raw_logs.py --job https://github.com/o/r/actions/runs/1/job/2

    # every job in one run
    python3 tools/gha_raw_logs.py --run 45722879024

    # latest run of every workflow seen recently; pull logs for the failing ones
    python3 tools/gha_raw_logs.py --latest-failing --limit 250

Written logs land in reports/gha_logs/<run>-<job>-<slug>.log and the summary in
reports/gha_raw_logs_latest.{json,md}.

API cost: 1 paginated run-list call, then 1 job-list + 1 log call per failing
job. Roughly 40 calls for a repo with ~15 currently-failing workflows.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
LOG_DIR = Path("reports/gha_logs")

# Timestamps prefixed to every line by the runner: "2026-11-25T23:23:22.6916319Z ".
TS_RE = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ?")

# ANSI/terminal escapes. Job logs are full of colour codes, and newer `gh` refuses
# to print them at all (see _supports_escape_flag). Stripping them here means an
# extracted cause never carries `\x1b[31m` noise into the digest issue.
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[@-Z\\-_]")

# `gh api .../logs` on gh >= 2.60 aborts with "the response contains terminal
# escape sequences; pass --allow-escape-sequences" instead of printing the log.
# That flag does not exist on older gh (2.45.0 on this box), so it is probed once
# and only appended when the local binary actually knows it. Without this the
# GHA Failure Digest printed `fetch error` for EVERY failing job and shipped no
# diagnosis at all (issue #1389, 2026-12-04).
_ESCAPE_FLAG: bool | None = None


def _supports_escape_flag() -> bool:
    global _ESCAPE_FLAG
    if _ESCAPE_FLAG is None:
        try:
            p = subprocess.run(["gh", "api", "--help"], capture_output=True, timeout=30)
            help_text = (p.stdout + p.stderr).decode("utf-8", "replace")
            _ESCAPE_FLAG = "allow-escape-sequences" in help_text
        except Exception:
            _ESCAPE_FLAG = False
    return bool(_ESCAPE_FLAG)

# Ordered by diagnostic value: a specific annotation beats a bare exit code.
# `##[error]` is the runner's own annotation format and is authoritative. The bare
# `::error::` workflow command must be matched too, but ONLY when it is real output —
# the log also contains the step's script source, so `echo "::error::..."` and
# `print(f"::error::...")` lines are source, not events (see SOURCE_LINE_RE).
CAUSE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("error_command", re.compile(r"##\[error\](.+)")),
    ("error_annotation", re.compile(r"^::error::(.+)")),
    ("fatal", re.compile(r"\bfatal: (.+)")),
    ("python_error", re.compile(r"^(\w*(?:Error|Exception|Exit)\b.*)$")),
    ("failed_assert", re.compile(r"\b(?:AssertionError|assert .* failed)(.*)")),
    ("failure_line", re.compile(r"^(?:FAILED|FAIL|✗|✘)\b(.*)")),
    ("exit_code", re.compile(r"exit code (\d+)")),
]

# These only restate that something already failed; they cannot identify a cause.
GENERIC = (
    "Process completed with exit code",
    "The process '/usr/bin/git' failed",
    "The process '/usr/bin/bash' failed",
)

# The job log embeds the step's own script (heredocs, echo/print of ::error:: commands).
# Matching those would report the source line instead of the runtime failure.
SOURCE_LINE_RE = re.compile(
    r'(?:echo\s+"::error::|print\(f?"::error::|print\(f?\'::error::|^\s*#|^\s*(?:echo|print|printf)\b)'
)


# Rate-limit resilience (2026-12-02): this tool is the GHA Failure Digest's
# first call, and `gh run list` 403ing on an exhausted 5000/hr bucket turned the
# reporter itself red exactly when failures were happening (run 46828875962,
# 06:59Z, and 46829843096, 07:06Z). A reporter should wait out the window once,
# not die. Total sleep is capped so the job (timeout-minutes: 20) still fails
# cleanly instead of getting cancelled.
_RATE_RE = re.compile(r"API rate limit exceeded|rate limit exceeded", re.IGNORECASE)
_MAX_RATE_RETRIES = 2       # additional attempts after the first
_MAX_RATE_WAIT = 480        # seconds, total across all waits


def _rate_limit_wait() -> int:
    """Seconds until the REST core window resets, capped by _MAX_RATE_WAIT.

    `gh api rate_limit` stays answerable while core is exhausted (it has its own
    tiny budget), so the reset epoch is readable even during a 403 storm.
    """
    try:
        p = subprocess.run(["gh", "api", "rate_limit"], capture_output=True, timeout=30)
        core = (json.loads(p.stdout.decode("utf-8", "replace"))
                .get("resources", {}).get("core", {}))
        remaining = int(core.get("remaining") or 0)
        reset = int(core.get("reset") or 0)
        if remaining > 0 and reset:
            return 5  # already recovered; retry almost immediately
        wait = reset - int(time.time()) + 5
        if 0 < wait <= _MAX_RATE_WAIT:
            return wait
    except Exception:
        pass
    return 60  # unknown -> short polite backoff (a few of these beat one crash)


def sh(cmd: list[str], binary: bool = False, _rate_retries: int = 0) -> bytes:
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", "replace").strip()
        out = p.stdout.decode("utf-8", "replace").strip()
        if _RATE_RE.search(err + " " + out) and _rate_retries < _MAX_RATE_RETRIES:
            wait = _rate_limit_wait()
            print(f"::warning::{' '.join(cmd[:3])} hit the API rate limit; "
                  f"waiting {wait}s (retry {_rate_retries + 1}/{_MAX_RATE_RETRIES})",
                  flush=True)
            time.sleep(wait)
            return sh(cmd, binary, _rate_retries + 1)
        detail = err or out or "no output"
        if _RATE_RE.search(detail):
            print(f"::warning::{' '.join(cmd[:3])} still rate-limited after "
                  f"{_MAX_RATE_RETRIES} waits; reporting partial coverage", flush=True)
        raise RuntimeError(f"{' '.join(cmd[:3])}... failed rc={p.returncode}: {detail[:300]}")
    return p.stdout if binary else p.stdout.decode("utf-8", "replace")


def api_json(path: str) -> dict:
    return json.loads(sh(["gh", "api", path]))


def api_raw(path: str) -> bytes:
    """GET a raw endpoint, tolerating gh's escape-sequence refusal on job logs.

    Two failure modes have to be covered, because the fleet runs several gh
    versions: the flag exists and must be passed (gh >= 2.60), or the flag does
    not exist and the call works anyway (gh 2.45). A third case is a gh that
    refuses without listing the flag in --help, so the message itself triggers
    one retry with the flag appended.
    """
    cmd = ["gh", "api", path]
    wants_logs = path.split("?")[0].rstrip("/").endswith("/logs")
    if wants_logs and _supports_escape_flag():
        cmd.append("--allow-escape-sequences")
    try:
        return sh(cmd, binary=True)
    except RuntimeError as exc:
        if wants_logs and "--allow-escape-sequences" not in cmd and "escape sequence" in str(exc):
            return sh(cmd + ["--allow-escape-sequences"], binary=True)
        raise


# Markers used by the digest workflow to strip the excluded-reds block out of the
# issue body while keeping it in the step summary and the artifact.
EXCLUDED_START = "<!-- excluded-reds:start -->"
EXCLUDED_END = "<!-- excluded-reds:end -->"


def workflow_state_map(repo: str) -> dict[str, str]:
    """workflow name -> state ('active', 'disabled_manually', ...).

    Returns {} when the lookup cannot be made (rate limit, missing permission).
    The caller records that no state filtering happened rather than pretending
    every workflow was checked — a silently-unfiltered digest is tolerable, a
    digest that claims to have filtered and did not is not.
    """
    states: dict[str, str] = {}
    try:
        page, total = 1, None
        while True:
            data = api_json(f"/repos/{repo}/actions/workflows?per_page=100&page={page}")
            wfs = data.get("workflows") or []
            for wf in wfs:
                if wf.get("name"):
                    states[wf["name"]] = wf.get("state") or "unknown"
            if total is None:
                total = data.get("total_count")
            if not wfs or not total or page * 100 >= int(total):
                break
            page += 1
    except Exception as exc:  # noqa: BLE001 — degrade, never break the digest
        print(f"::warning::workflow state lookup failed ({exc}); disabled-workflow "
              f"filtering is SKIPPED for this run", file=sys.stderr)
        return {}
    return states


def repo_default_branch(repo: str) -> str:
    try:
        return api_json(f"/repos/{repo}").get("default_branch") or "main"
    except Exception:  # noqa: BLE001 — "main" is the right guess in this repo
        return "main"


def exclusion_reason(entry: dict, states: dict[str, str], default_branch: str,
                     exclude_disabled: bool, exclude_branch_runs: bool) -> str | None:
    """Why a latest-run red is not a live failure, or None if it is one.

    Only two classes are excluded, deliberately: a workflow someone disabled, and
    a `push` run on a branch other than the default one. Both are unattended work
    nobody can act on. A `workflow_dispatch` one-off is NOT excluded — somebody
    asked for that run and may still be waiting for its result.
    """
    if exclude_disabled and (states.get(entry["workflow"]) or "").startswith("disabled"):
        return "disabled_workflow"
    if (exclude_branch_runs and entry.get("event") == "push"
            and entry.get("branch") and entry["branch"] != default_branch):
        return "push_on_non_default_branch"
    return None


def parse_id(value: str, kind: str = "run") -> int:
    """Accept a bare id or any GitHub URL containing /runs/<n> or /job/<n>."""
    if value.isdigit():
        return int(value)
    marker = "/job/" if kind == "job" else "/runs/"
    if marker in value:
        tail = value.split(marker, 1)[1]
        num = re.match(r"(\d+)", tail)
        if num:
            return int(num.group(1))
    raise SystemExit(f"cannot parse {kind} id from: {value!r}")


def clean_lines(raw: bytes) -> list[str]:
    text = ANSI_RE.sub("", raw.decode("utf-8", "replace"))
    return [TS_RE.sub("", ln) for ln in text.splitlines()]


def extract_cause(lines: list[str]) -> tuple[str, list[str], str | None]:
    """Return (best cause line, up to 6 supporting lines, terminal outcome).

    The FIRST authoritative error is usually the root cause; the LAST one is how the
    job actually ended (timeout, cancelled, exit code). Both matter, so both are kept.
    """
    hits: dict[str, list[str]] = {}
    for idx, ln in enumerate(lines):
        if not ln.strip():
            continue
        for name, pat in CAUSE_PATTERNS:
            m = pat.search(ln)
            if not m:
                continue
            if any(g in ln for g in GENERIC):
                continue  # recorded under exit_code only, never as the cause
            # A pytest PASS line can contain `fatal:` inside a parametrized test id
            # (e.g. `...[1-fatal: HTTP 401] PASSED [ 79%]`). Quoting a PASSED line as
            # the failure cause is worse than quoting nothing - the live 04:39Z
            # digest did exactly that for CI Tests (issue #1389).
            if ln.startswith("PASSED") or " PASSED " in ln:
                continue
            if name in ("error_annotation", "python_error", "failure_line") and SOURCE_LINE_RE.search(ln):
                continue  # script source being echoed, not an event
            hits.setdefault(name, []).append(ln.strip()[:400])
            if name == "python_error" and idx + 1 < len(lines):
                nxt = lines[idx + 1].strip()
                if nxt and not nxt.startswith(("File ", "at ")):
                    hits["python_error"].append(nxt[:400])
            break

    # `outcome` is how the job ENDED, so a bare "Process completed with exit code N"
    # is legitimate here even though it is useless as a cause. Filtering GENERIC out
    # of the outcome too (as this did until 2026-12-04) made exit-code-only failures
    # report neither a cause nor an outcome — the digest said "no error line found in
    # log" for a log that plainly says `exit code 56` (issue #1389).
    annotated = [ln.strip()[:400] for ln in lines if ln.startswith("##[error]")]
    outcome = annotated[-1] if annotated else None

    for name, _ in CAUSE_PATTERNS:
        found = hits.get(name)
        if found:
            support = [ln for ln in found[1:6] if ln != outcome]
            return found[0], support, outcome
    # No specific cause survived the generic filter. Report the terminal annotation
    # rather than claiming nothing was found: "exit code 56" is the diagnosis a human
    # needs (curl 56 = receive failure), and inventing a root cause from it would be
    # exactly the fabrication docs/AGENT_DIFF_FABRICATION_PATTERN_2026-05-31.md warns about.
    if outcome:
        return outcome, [], outcome
    return "no error line found in log", [], outcome


def fetch_job(repo: str, job_id: int, job_name: str, run_id: int, save: bool) -> dict:
    raw = api_raw(f"/repos/{repo}/actions/jobs/{job_id}/logs")
    lines = clean_lines(raw)
    cause, support, outcome = extract_cause(lines)
    log_path = None
    if save:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^A-Za-z0-9._-]+", "-", job_name).strip("-")[:60] or "job"
        log_path = LOG_DIR / f"{run_id}-{job_id}-{slug}.log"
        log_path.write_bytes(raw)
    return {
        "job_id": job_id,
        "job_name": job_name,
        "log_bytes": len(raw),
        "log_lines": len(lines),
        "log_path": str(log_path) if log_path else None,
        "cause": cause,
        "outcome": outcome,
        "support": support,
        "tail": [ln for ln in lines if ln.strip()][-5:],
    }


def failing_step(job: dict) -> str:
    for step in job.get("steps") or []:
        if step.get("conclusion") in ("failure", "timed_out"):
            return step.get("name", "?")
    return "-"


def run_jobs(repo: str, run_id: int) -> list[dict]:
    data = api_json(f"/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100")
    return data.get("jobs") or []


def summarise_run(repo: str, run: dict, save: bool, workers: int) -> dict:
    jobs = run_jobs(repo, run["id"])
    bad = [j for j in jobs if j.get("conclusion") in ("failure", "timed_out")]
    if not bad:  # whole-run failure with no failed job (e.g. setup error)
        bad = [j for j in jobs if j.get("conclusion") != "success"]

    def one(job: dict) -> dict:
        info = fetch_job(repo, job["id"], job.get("name", "job"), run["id"], save)
        info["step"] = failing_step(job)
        info["job_url"] = f"https://github.com/{repo}/actions/runs/{run['id']}/job/{job['id']}"
        return info

    with ThreadPoolExecutor(max_workers=min(workers, max(len(bad), 1))) as pool:
        results = list(pool.map(one, bad))
    return {**run, "failed_jobs": results}


def latest_failing(repo: str, limit: int, save: bool, workers: int,
                   include_cancelled: bool, exclude_disabled: bool = False,
                   exclude_branch_runs: bool = False,
                   default_branch_override: str | None = None,
                   include_skipped: bool = False) -> dict:
    list_command = [
        "gh", "run", "list", "--repo", repo, "--limit", str(limit),
        "--json", "databaseId,workflowDatabaseId,name,workflowName,"
                  "conclusion,createdAt,event,headBranch,headSha",
    ]
    runs = json.loads(sh(list_command))
    # gh returns newest first. Keep every run per workflow so the latest run and the
    # latest COMPLETED run can differ: a workflow still running must not hide the
    # failure of the run before it.
    per_wf: dict[str, list[dict]] = {}
    for r in runs:
        wf = r.get("workflowName") or r.get("name") or "unknown"
        per_wf.setdefault(wf, []).append(r)

    DONE = {"success", "failure", "cancelled", "timed_out", "skipped",
            "action_required", "stale", "neutral", "startup_failure"}
    latest: dict[str, dict] = {}
    for wf, rs in per_wf.items():
        newest = rs[0]
        completed = next((r for r in rs if (r.get("conclusion") or "") in DONE), newest)
        latest[wf] = {
            "workflow": wf,
            "id": completed["databaseId"],
            "workflow_id": completed.get("workflowDatabaseId"),
            "conclusion": completed.get("conclusion"),
            "created_at": completed.get("createdAt"),
            "event": completed.get("event"),
            "branch": completed.get("headBranch"),
            "sha": (completed.get("headSha") or "")[:9],
            "newest_run_id": newest["databaseId"],
            "newest_in_progress": (newest.get("conclusion") or "") not in DONE,
        }

    wanted = {"failure", "timed_out", "startup_failure"} | ({"cancelled"} if include_cancelled else set())
    candidates = [v for v in latest.values() if v["conclusion"] in wanted]
    candidates.sort(key=lambda v: v["workflow"].lower())

    # Split live failures from reds nobody can act on (issue #1389 round 3).
    # Excluded entries never have their logs fetched: they are counted and named
    # only, which is also what keeps the digest's API cost down.
    states: dict[str, str] = {}
    branch = default_branch_override or "main"
    if exclude_disabled:
        states = workflow_state_map(repo)
    if exclude_branch_runs and not default_branch_override:
        branch = repo_default_branch(repo)

    targets: list[dict] = []
    excluded: list[dict] = []
    for v in candidates:
        reason = exclusion_reason(v, states, branch, exclude_disabled, exclude_branch_runs)
        if reason:
            excluded.append({
                "workflow": v["workflow"],
                "id": v["id"],
                "conclusion": v["conclusion"],
                "event": v["event"],
                "branch": v["branch"],
                "created_at": v["created_at"],
                "excluded_reason": reason,
            })
        else:
            targets.append(v)

    detailed = []
    for t in targets:
        try:
            detailed.append(summarise_run(repo, t, save, workers))
        except RuntimeError as exc:
            detailed.append({**t, "error": str(exc), "failed_jobs": []})

    recheck_failed = False
    if detailed:
        try:
            recent = json.loads(sh(list_command))
            if not isinstance(recent, list):
                raise ValueError("unexpected run list")
            completed_by_workflow = {}
            for run in recent:
                key = (run.get("workflowDatabaseId"), run.get("headBranch"))
                if key[0] is not None and key[1] and run.get("conclusion") in DONE:
                    completed_by_workflow.setdefault(key, run)
            for entry in detailed:
                newest = completed_by_workflow.get((entry["workflow_id"], entry["branch"]))
                if (newest and newest.get("conclusion") == "success"
                        and newest.get("createdAt") and entry.get("created_at")
                        and (newest["createdAt"] > entry["created_at"]
                             or newest.get("databaseId") == entry["id"])):
                    entry["recovered_by"] = {
                        "id": newest["databaseId"],
                        "created_at": newest["createdAt"],
                    }
        except (RuntimeError, ValueError, TypeError, KeyError):
            recheck_failed = True

    # A run whose conclusion is `skipped` is not a failure — it ran and did no
    # work. In this repo that is exactly the shape of the AsterDEX silence
    # (2026-12-06): the cron fired every hour for ~10h and every run concluded
    # `skipped` because a job guard could never be true, so a failure-only digest
    # could not see the workflow at all. Skipped runs get their own section, are
    # never counted as live failures, and cost no log fetch (there is no failing
    # job to read). The same non-actionable filters as reds apply, so a skipped
    # push on an abandoned branch does not reappear here.
    skipped: list[dict] = []
    if include_skipped:
        for v in latest.values():
            if v["conclusion"] != "skipped":
                continue
            if exclusion_reason(v, states, branch, exclude_disabled, exclude_branch_runs):
                continue
            skipped.append({
                "workflow": v["workflow"],
                "id": v["id"],
                "conclusion": v["conclusion"],
                "event": v["event"],
                "branch": v["branch"],
                "sha": v["sha"],
                "created_at": v["created_at"],
                "newest_run_id": v["newest_run_id"],
                "newest_in_progress": v["newest_in_progress"],
            })
        skipped.sort(key=lambda v: v["workflow"].lower())

    mix: dict[str, int] = {}
    for v in latest.values():
        mix[v["conclusion"] or "unknown"] = mix.get(v["conclusion"] or "unknown", 0) + 1

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": repo,
        "runs_scanned": len(runs),
        "workflows_seen": len(latest),
        "mix": mix,
        "latest_failing": detailed,
        "latest_skipped": skipped,
        "excluded": excluded,
        "recheck_failed": recheck_failed,
        "filters": {
            "exclude_disabled": exclude_disabled,
            "exclude_branch_runs": exclude_branch_runs,
            "include_skipped": include_skipped,
            "default_branch": branch,
            # False => the state lookup failed and disabled workflows could NOT
            # be excluded; render_md says so out loud.
            "workflow_states_known": (not exclude_disabled) or bool(states),
        },
    }


def render_md(report: dict) -> str:
    out = [
        f"# GitHub Actions raw-log triage — {report['generated_at']}",
        "",
        f"Repo: `{report['repo']}`  ",
        f"Runs scanned: **{report['runs_scanned']}** · workflows seen: **{report['workflows_seen']}**  ",
        "Latest-run mix: " + ", ".join(f"{k}={v}" for k, v in sorted(report["mix"].items())),
        "",
        "Each entry below was the **latest completed** run of that workflow at the initial scan, with the",
        "raw job log fetched and the",
        "first diagnostic line extracted (specific `::error::` beats a bare exit code).",
        "",
    ]
    flt = report.get("filters") or {}
    notes = []
    if flt.get("exclude_disabled"):
        notes.append("disabled workflows excluded")
        if flt.get("workflow_states_known") is False:
            notes.append("**workflow-state lookup FAILED on this run, so disabled workflows "
                         "could not be excluded**")
    if flt.get("exclude_branch_runs"):
        notes.append(f"`push` runs on branches other than `{flt.get('default_branch')}` excluded")
    if notes:
        out.append("Filters: " + "; ".join(notes) + ". Non-live reds are counted below, never silently dropped.")
        out.append("")
    if report.get("recheck_failed"):
        out.append("**Recovery recheck failed:** entries may already have newer successful runs.")
        out.append("")

    runs = report.get("latest_failing") or []
    excluded = report.get("excluded") or []
    skipped = report.get("latest_skipped") or []
    if not runs:
        out.append("No live failures among the latest runs scanned.")
        if skipped:
            out.append("")
            out.extend(_render_skipped(skipped, report.get("repo", "")))
        if excluded:
            out.append("")
            out.extend(_render_excluded(excluded))
        return "\n".join(out) + "\n"

    for r in runs:
        out.append(f"## {r['workflow']}")
        out.append(f"- run `{r['id']}` · {r['conclusion']} · {r.get('event')} on `{r.get('branch')}` "
                   f"@ `{r.get('sha')}` · {r.get('created_at')}")
        out.append(f"- https://github.com/{report['repo']}/actions/runs/{r['id']}")
        if r.get("recovered_by"):
            recovery = r["recovered_by"]
            label = "rerun" if recovery["id"] == r["id"] else "newer run"
            out.append(f"- _{label} `{recovery['id']}` succeeded (created {recovery['created_at']}); "
                       "this failure was superseded after the initial snapshot_")
        elif r.get("newest_in_progress"):
            out.append(f"- _newer run `{r['newest_run_id']}` is still in progress; this is the last "
                       f"completed run_")
        elif r.get("newest_run_id") and r["newest_run_id"] != r["id"]:
            out.append(f"- _latest run is `{r['newest_run_id']}`_")
        if r.get("error"):
            out.append(f"- **fetch error:** {r['error']}")
        for job in r.get("failed_jobs") or []:
            out.append(f"- job `{job['job_name']}` — failing step: **{job['step']}** "
                       f"({job['log_lines']} log lines)")
            out.append(f"  - cause: `{job['cause']}`")
            if job.get("outcome") and job["outcome"] != job["cause"]:
                out.append(f"  - outcome: `{job['outcome']}`")
            for s in job.get("support") or []:
                out.append(f"  - {s}")
            if job.get("log_path"):
                out.append(f"  - log: `{job['log_path']}`")
        out.append("")
    if skipped:
        out.extend(_render_skipped(skipped, report.get("repo", "")))
    if excluded:
        out.extend(_render_excluded(excluded))
    return "\n".join(out) + "\n"


def _render_skipped(skipped: list[dict], repo: str = "") -> list[str]:
    """Latest runs that concluded `skipped`.

    Deliberately worded as "did no work", not "failed": a skipped run exits 0 and
    reports green, which is why it is invisible to every failure-based digest and
    why the AsterDEX cron sat unusable for ~10h without a single red.
    """
    out = [
        f"## Latest-run skipped: {len(skipped)} workflow(s) that ran and did no work",
        "",
        "These are **not failures** — the run exited successfully with every job skipped.",
        "They are listed because a permanently skipped schedule looks identical to a",
        "healthy one in every failure-only view. A job `if:` that can never be true in CI",
        "is the usual cause (see the AsterDEX guard inversion, 2026-12-06).",
        "",
    ]
    for s in skipped:
        out.append(f"- **{s['workflow']}** — run `{s['id']}` · {s.get('event')} on "
                   f"`{s.get('branch')}` @ `{s.get('sha')}` · {s.get('created_at')}")
        if repo:
            out.append(f"  - https://github.com/{repo}/actions/runs/{s['id']}")
        else:
            out.append(f"  - run id `{s['id']}` — `gh run view {s['id']} --log` to see which job skipped")
        if s.get("newest_in_progress"):
            out.append(f"  - _newer run `{s['newest_run_id']}` is still in progress; this is the "
                       f"last completed run_")
    out.append("")
    return out


def _render_excluded(excluded: list[dict]) -> list[str]:
    """The excluded block, wrapped in markers the digest workflow strips for the issue."""
    out = [
        EXCLUDED_START,
        f"<details><summary>Excluded: {len(excluded)} latest-run red(s) that are not live "
        f"failures (disabled workflows / `push` runs on other branches)</summary>",
        "",
    ]
    for e in excluded:
        out.append(f"- **{e['workflow']}** — `{e.get('excluded_reason')}` — run `{e['id']}` "
                   f"{e.get('conclusion')} · {e.get('event')} on `{e.get('branch')}` · {e.get('created_at')}")
    out.extend(["", "</details>", EXCLUDED_END, ""])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--job", help="job id or .../actions/runs/<run>/job/<job> URL")
    ap.add_argument("--run", help="run id or .../actions/runs/<run> URL")
    ap.add_argument("--latest-failing", action="store_true",
                    help="latest run per workflow; fetch logs for the failing ones")
    ap.add_argument("--limit", type=int, default=250, help="runs to scan for latest-per-workflow")
    ap.add_argument("--include-cancelled", action="store_true")
    ap.add_argument("--include-skipped", action="store_true",
                    help="also list workflows whose latest run concluded `skipped` "
                         "(green-but-did-nothing schedules; never counted as failures)")
    ap.add_argument("--exclude-disabled", action="store_true",
                    help="drop workflows whose state is disabled_* (issue #1389 round 3)")
    ap.add_argument("--exclude-branch-runs", action="store_true",
                    help="drop `push` runs whose branch is not the default branch")
    ap.add_argument("--default-branch", default=None,
                    help="override the default branch used by --exclude-branch-runs")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-save", action="store_true", help="do not write raw .log files")
    ap.add_argument("--out", default="reports/gha_raw_logs_latest")
    args = ap.parse_args()

    save = not args.no_save

    if args.job:
        jid = parse_id(args.job, "job")
        info = fetch_job(args.repo, jid, f"job-{jid}", 0, save)
        print(json.dumps(info, indent=2))
        return 0

    if args.run:
        rid = parse_id(args.run, "run")
        meta = api_json(f"/repos/{args.repo}/actions/runs/{rid}")
        run = {"workflow": meta.get("name"), "id": rid, "conclusion": meta.get("conclusion"),
               "created_at": meta.get("created_at"), "event": meta.get("event"),
               "branch": meta.get("head_branch"), "sha": (meta.get("head_sha") or "")[:9]}
        report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "repo": args.repo, "runs_scanned": 1, "workflows_seen": 1,
                  "mix": {meta.get("conclusion") or "unknown": 1},
                  "latest_failing": [summarise_run(args.repo, run, save, args.workers)]}
    elif args.latest_failing:
        report = latest_failing(args.repo, args.limit, save, args.workers, args.include_cancelled,
                                exclude_disabled=args.exclude_disabled,
                                exclude_branch_runs=args.exclude_branch_runs,
                                default_branch_override=args.default_branch,
                                include_skipped=args.include_skipped)
    else:
        ap.print_help()
        return 2

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(report, indent=2))
    md = render_md(report)
    out.with_suffix(".md").write_text(md)
    print(md)
    print(f"wrote {out.with_suffix('.json')} and {out.with_suffix('.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
