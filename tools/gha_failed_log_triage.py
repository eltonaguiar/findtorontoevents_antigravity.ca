#!/usr/bin/env python3
"""Read the ACTUAL failed-log body for every workflow that has a failed step.

The coverage ledger (`gha_workflow_coverage_audit.py`) attributes failures to
job/step NAMES. A step name is a claim; the log body is the evidence. This tool
closes that gap: for each workflow whose ledger row has a non-empty
`failed_steps`, it pulls the most recent failed run's `--log-failed` text and
classifies the root cause with an explicit, auditable signature table.

Why classification rather than just storing raw logs: 101 workflows x full logs
is hundreds of MB of mostly-progress-bar noise. The useful artefact is "which
of these failures are the SAME failure", which is how a fleet-wide fix gets
prioritised (e.g. one FTP credential problem vs one real code bug).

Signature matching is deliberately narrow and ordered — a generic
"##[error]Process completed with exit code" line matches everything and is
excluded so it cannot mask a specific cause.

Usage:
    python3 tools/gha_failed_log_triage.py [--max 101] [--out reports/gha_failed_log_triage.json]

Requires: gh CLI authenticated. One `gh run list` + one `gh run view` per
workflow (~2 API calls each). Resumable: rows already present in --out are kept
unless --refresh is passed.

Exit codes: 0 completed (findings or not), 2 no gh CLI / no ledger input.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
LEDGER_ROWS = Path("/tmp/gha_coverage/rows.jsonl")

# Ordered, narrow signatures. First match wins, so put specific before generic.
# `nature` groups each label so the report separates "the system correctly
# reported a problem" from "the system is broken".
#   code      — the workflow's own code/env is wrong
#   infra     — runner, network, or dependency availability
#   auth      — credentials rejected
#   data-gate — a deliberate freshness/quality gate firing as designed
#   external  — a third-party host or API misbehaving
SIGNATURES: list[tuple[str, str, str]] = [
    # ---- data-gate: a deliberate gate firing exactly as designed ----
    # These are RED RUNS THAT ARE WORKING. They must never be "fixed" by
    # loosening the gate; they are red because the data is stale.
    (r"is [\d.]+ days old \(limit [\d.]+\)|ledger is .*old \(limit",
     "staleness_gate_fired", "data-gate"),
    # ---- credentials / auth ----
    (r"530 Login incorrect|Login authentication failed|530 Authentication",
     "ftp_auth_failed", "auth"),
    (r"Could not resolve host|Name or service not known",
     "dns_resolve_failed", "infra"),
    # ---- database ----
    (r"Access denied for user|ERROR 1045", "db_access_denied", "auth"),
    (r"Can't connect to MySQL|ERROR 2003|Lost connection to MySQL",
     "db_connect_failed", "infra"),
    (r"Unknown database|ERROR 1049", "db_missing_database", "code"),
    # ---- python/env ----
    (r"ModuleNotFoundError|No module named", "python_module_missing", "code"),
    (r"ImportError", "python_import_error", "code"),
    (r"SyntaxError", "python_syntax_error", "code"),
    (r"json\.decoder\.JSONDecodeError|Expecting value: line 1 column 1",
     "json_decode_error", "code"),
    (r"can't open file|No such file or directory", "missing_file", "code"),
    (r"Permission denied", "permission_denied", "infra"),
    (r"spawn EPERM", "sandbox_eperm", "infra"),
    (r"pwsh: command not found|powershell: command not found",
     "missing_shell_binary", "code"),
    # ---- playwright / browsers ----
    (r"Failed to set up chrome-headless-shell|PUPPETEER_SKIP_DOWNLOAD|"
     r"Could not find browser|Executable doesn't exist|playwright install|"
     r"browserType\.launch", "browser_install_failed", "infra"),
    (r"Timed out \d+ms|Timeout of \d+ms exceeded", "test_timeout", "code"),
    # ---- network / server ----
    (r"mod_security|ModSecurity|Not Acceptable|406 Not Acceptable",
     "modsecurity_block", "external"),
    (r"502 Bad Gateway|503 Service Unavailable|504 Gateway|"
     r"Failed to fetch .*: 50[234]\b", "upstream_unavailable", "external"),
    (r"HTTP 429|status[: ]+429|Too Many Requests|API rate limit exceeded",
     "rate_limited", "external"),
    (r"ECONNRESET|ETIMEDOUT|socket hang up", "connection_reset", "infra"),
    # ---- runner / infra ----
    (r"The job was cancelled|was canceled", "cancelled", "infra"),
    (r"The operation was canceled|##\[canceled\]", "cancelled", "infra"),
    (r"runner has received a shutdown signal|The runner has received",
     "runner_shutdown", "infra"),
    (r"No space left on device", "disk_full", "infra"),
    (r"exit code 137|Killed\b.*memory|OOMKilled", "oom_killed", "infra"),
    (r"The process .* failed because you have an error in your",
     "yaml_error", "code"),
    (r"Invalid workflow file", "yaml_error", "code"),
    (r"\[runner-label\]|label .* is unknown|is unknown\. available labels",
     "unknown_runner_label", "code"),
    # ---- assertions / tests ----
    (r"AssertionError", "assertion_failed", "code"),
    (r"FAILED .*::", "test_failed", "code"),
    (r"pytest.*failed|=========== .* failed", "test_failed", "code"),
    # ---- git ----
    (r"failed to push some refs|non-fast-forward", "git_push_rejected", "code"),
    (r"CONFLICT .*Merge conflict in", "git_merge_conflict", "code"),
    (r"could not read Username|Authentication failed for",
     "git_auth_failed", "auth"),
    # ---- deploy verification ----
    (r"::error::.*[Vv]erify", "verify_step_failed", "code"),
    (r"did not return 200|expected 200|HTTP 404", "http_check_failed", "code"),
    # ---- secrets ----
    (r"Input required and not supplied|secret .* not set",
     "missing_secret_input", "code"),
]

COMPILED = [(re.compile(p, re.IGNORECASE), label, nature)
            for p, label, nature in SIGNATURES]
NATURE = {label: nature for _p, label, nature in SIGNATURES}

# Tail signatures: matched against the END of the log, because these phrases
# also appear in logs of runs that started fine ("Waiting for a runner..." is
# printed once the job is queued, then real output follows). Only when the log
# STOPS there did the job actually never run. Line-scanning the whole body
# would mislabel every successful run of a self-hosted workflow.
TAIL_SIGNATURES: list[tuple[str, str, str]] = [
    (r"Waiting for a runner to pick up this job|"
     r"Job is waiting for a hosted runner to come online|"
     r"about to start running on the (?:self-)?hosted runner|"
     r"No runner matching the specified labels|"
     r"self-hosted runner .* lost communication",
     "runner_never_started", "infra"),
    (r"push failed after \d+ attempts?|push failed after retr",
     "git_push_retry_exhausted", "code"),
]
TAIL_COMPILED = [(re.compile(p, re.IGNORECASE), label, nature)
                 for p, label, nature in TAIL_SIGNATURES]
NATURE.update({label: nature for _p, label, nature in TAIL_SIGNATURES})
# Labels produced by classify_step_name() when a run's log body carries no
# diagnostic (typically a self-hosted runner dying during environment setup).
NATURE.update({
    "setup_python_failed": "infra",
    "setup_node_failed": "infra",
    "browser_install_failed": "infra",
    "dependency_install_failed": "infra",
    "checkout_failed": "infra",
    "artifact_upload_failed": "infra",
    "job_setup_or_cleanup_failed": "infra",
    "step_failed_no_diagnostic": "code",
})

# Lines that match every failure and would poison the classification if the
# generic patterns above ever allowed them through.
NOISE = re.compile(
    r"##\[error\]Process completed with exit code|##\[error\]The process .* "
    r"failed with exit code|Error: Process completed with exit code"
    # pytest PASS lines name their parametrisation, e.g.
    #   test_auth_failure_aborts_without_retry[1-Permission denied] PASSED
    # which matched `Permission denied` and `failed`. A passing line is never
    # the cause of a red run.
    r"|\bPASSED\b|\b\d+ passed\b|\[gw\d+\] \[ *\d+%\]"
    # Handled-degradation messages: the code already caught it and carried on.
    r"|not available \(using defaults\)|using defaults\)|optional dependency",
    re.IGNORECASE,
)

# A log archive contains EVERY step, so a benign early line ("Commit: <sha>",
# a dependency URL containing "429") can out-match the real failure. Restrict
# the first pass to lines that actually read like diagnostics. Verified failure
# on a bare-`429` pattern: "Commit: b8a594ea514ff44cadb5342986c68" matched
# inside the sha and mislabelled a runner-label error as rate limiting.
LOOKS_LIKE_ERROR = re.compile(
    r"##\[error\]|::error|\[runner-label\]|\b(?:error|fatal|failed|failure|"
    r"exception|traceback|denied|refused|not found|unknown)\b",
    re.IGNORECASE,
)


def _scan(lines: list[str]) -> tuple[str, str, str]:
    for line in lines:
        if not line.strip() or NOISE.search(line):
            continue
        for rx, label, nature in COMPILED:
            if rx.search(line):
                return label, nature, line.strip()[:300]
    return "", "", ""


def classify_step_name(steps: list[dict]) -> tuple[str, str]:
    """Fallback when the log body shows no diagnostic: read the step NAME.

    Some failures produce almost no log text — a self-hosted runner that dies
    during "Set up Python" leaves only post-job cleanup in the archive. The
    GitHub API still knows which step failed, so the step name is the only
    surviving evidence. Recorded as such rather than guessed from the silence.
    """
    for s in steps or []:
        name = (s.get("step") or "").strip()
        low = name.lower()
        if not name:
            continue
        if low.startswith("set up python") or "setup-python" in low:
            return "setup_python_failed", f"step: {name}"
        if low.startswith("set up node") or "setup-node" in low:
            return "setup_node_failed", f"step: {name}"
        if "playwright" in low or "install browser" in low:
            return "browser_install_failed", f"step: {name}"
        if low.startswith("install deps") or low.startswith("install dependencies"):
            return "dependency_install_failed", f"step: {name}"
        if low.startswith("checkout"):
            return "checkout_failed", f"step: {name}"
        if low.startswith("upload") or "upload-artifact" in low:
            return "artifact_upload_failed", f"step: {name}"
        if low.startswith("set up job") or "complete job" in low:
            return "job_setup_or_cleanup_failed", f"step: {name}"
        return "step_failed_no_diagnostic", f"step: {name}"
    return "unclassified", ""


def classify_jobs(jobs: list[tuple[str, str]]) -> tuple[str, str, str]:
    """Classify a run from its per-job logs. Returns (label, evidence, job_file).

    Rule: a concrete error in ANY job beats a "runner never started" tail in
    another, because the run's real reason for being red is the error. Only if
    no job shows an error do we accept the queued-never-ran explanation.
    """
    queued: tuple[str, str, str] | None = None
    for fname, text in jobs:
        label, ev = classify(text)
        if label == "runner_never_started":
            queued = queued or (label, ev, fname)
            continue
        if label != "unclassified":
            return label, ev, fname
    if queued:
        return queued
    # Nothing matched anywhere: surface the largest job log's tail as evidence so
    # "unclassified" is still auditable rather than a dead end.
    if jobs:
        fname, text = max(jobs, key=lambda j: len(j[1]))
        tail = [l for l in text.splitlines() if l.strip()][-1:]
        return "unclassified", (tail[0].strip()[:300] if tail else ""), fname
    return "unclassified", "", ""


def classify(text: str) -> tuple[str, str]:
    """Return (label, evidence_line) for the first specific signature matched.

    Order: (1) tail check, (2) diagnostics-looking lines, (3) everything. The
    tail pass comes first because "waiting for a runner" is printed by healthy
    runs too — only a log that ENDS there means the job never executed.
    """
    lines = [l for l in text.splitlines() if l.strip()]
    tail = "\n".join(lines[-4:]) if lines else ""
    for rx, label, _nature in TAIL_COMPILED:
        m = rx.search(tail)
        if m:
            return label, m.group(0)[:300]

    labelled, _nature, ev = _scan([l for l in lines if LOOKS_LIKE_ERROR.search(l)])
    if labelled:
        return labelled, ev
    labelled, _nature, ev = _scan(lines)
    if labelled:
        return labelled, ev
    return "unclassified", ""


def run(cmd: list[str], timeout: int = 120) -> tuple[int, str]:
    try:
        p = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            errors="replace",
        )
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"
    except FileNotFoundError:
        return 127, "gh CLI not found"


def run_shell(cmd: list[str], binary_out: str, timeout: int = 240) -> tuple[int, str]:
    """Run a command whose stdout is a binary blob, writing it to binary_out.

    `gh api .../logs` returns a ZIP; capturing it through text mode corrupts it,
    so the raw file descriptor is handed straight to the target path.
    """
    try:
        with open(binary_out, "wb") as fh:
            p = subprocess.run(cmd, stdout=fh, stderr=subprocess.PIPE,
                               timeout=timeout)
        return p.returncode, (p.stderr or b"").decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"
    except FileNotFoundError:
        return 127, "gh CLI not found"


def most_recent_failed_run(path: str) -> str | None:
    base = path.rsplit("/", 1)[-1]
    rc, out = run([
        "gh", "run", "list", "--repo", REPO, "--workflow", base,
        "--status", "failure", "--limit", "1", "--json", "databaseId",
    ])
    if rc != 0 or not out.strip():
        return None
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return None
    return str(data[0]["databaseId"]) if data else None


def failed_log(run_id: str) -> tuple[int, list[tuple[str, str]]]:
    """Fetch a run's log archive and return [(job_log_filename, text), ...].

    `gh run view --log` returns ZERO bytes against this repo (verified against
    run 47241386186, which has a failed step and readable logs). The REST
    `/actions/runs/{id}/logs` endpoint returns a ZIP and works fine, so we go
    through that instead of trusting gh's convenience wrapper.

    Logs are returned PER JOB rather than concatenated. Concatenating them and
    then looking at the tail is wrong: the archive is ordered by filename, not
    chronologically, so the last lines can belong to a job that never started
    while a different job in the same run carried the real error.
    """
    tmpdir = tempfile.mkdtemp(prefix="ghalog")
    zpath = os.path.join(tmpdir, "run.zip")
    try:
        rc, out = run_shell([
            "gh", "api", f"repos/{REPO}/actions/runs/{run_id}/logs",
        ], binary_out=zpath)
        if rc != 0 or not os.path.exists(zpath) or os.path.getsize(zpath) == 0:
            return rc or 1, []
        try:
            jobs: list[tuple[str, str]] = []
            with zipfile.ZipFile(zpath) as zf:
                for info in zf.infolist():
                    if not info.filename.endswith(".txt"):
                        continue
                    with zf.open(info) as fh:
                        jobs.append((info.filename,
                                     fh.read().decode("utf-8", "replace")))
            return 0, jobs
        except zipfile.BadZipFile:
            return 1, []
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/gha_failed_log_triage.json")
    ap.add_argument("--max", type=int, default=200)
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()

    if not LEDGER_ROWS.is_file():
        print(f"missing ledger rows: {LEDGER_ROWS}", file=sys.stderr)
        print("run: python3 tools/gha_workflow_coverage_audit.py --fetch",
              file=sys.stderr)
        return 2

    rows = [json.loads(l) for l in LEDGER_ROWS.read_text().splitlines() if l.strip()]
    targets = [r for r in rows if r.get("failed_steps")][: args.max]

    out_path = Path(args.out)
    done: dict[str, dict] = {}
    if out_path.is_file() and not args.refresh:
        for row in json.loads(out_path.read_text()).get("workflows", []):
            done[row["path"]] = row

    todo = [t for t in targets if t["path"] not in done]
    print(f"targets with failed steps: {len(targets)}  "
          f"already triaged: {len(done)}  to fetch: {len(todo)}", file=sys.stderr)

    for i, t in enumerate(todo, 1):
        rid = most_recent_failed_run(t["path"])
        if not rid:
            done[t["path"]] = {
                "path": t["path"], "name": t.get("name"), "run_id": None,
                "label": "no_failed_run_retrievable", "nature": "unknown",
                "evidence": "", "log_bytes": 0,
            }
            print(f"[{i}/{len(todo)}] {t['path']}: no failed run retrievable",
                  file=sys.stderr)
            continue
        rc, jobs = failed_log(rid)
        log_bytes = sum(len(t) for _f, t in jobs)
        if rc != 0 and not jobs:
            label, ev, jfile = "log_fetch_failed", f"rc={rc}", ""
        else:
            label, ev, jfile = classify_jobs(jobs)
        if label in ("unclassified", "runner_never_started"):
            # Log body was silent or only showed queueing; the failed step name
            # is the last remaining evidence, so use it rather than leaving the
            # row unexplained.
            s_label, s_ev = classify_step_name(t.get("failed_steps", []))
            if s_label != "unclassified":
                label, ev = s_label, s_ev
        nature = NATURE.get(label, "unknown")
        done[t["path"]] = {
            "path": t["path"], "name": t.get("name"), "run_id": rid,
            "label": label, "nature": nature, "evidence": ev,
            "job_log": jfile,
            "log_bytes": log_bytes,
            "job_logs": len(jobs),
            "declared_failed_steps": t.get("failed_steps", []),
        }
        print(f"[{i}/{len(todo)}] {t['path']}: {label}  ({log_bytes}B, {len(jobs)} job logs)",
              file=sys.stderr)

        # checkpoint every 10 so a rate-limit stall resumes instead of restarts
        if i % 10 == 0:
            _write(out_path, done, targets)

    _write(out_path, done, targets)
    return 0


def _write(out_path: Path, done: dict[str, dict], targets: list[dict]) -> None:
    rows = list(done.values())
    labels = Counter(r["label"] for r in rows)
    natures = Counter(r.get("nature", "unknown") for r in rows)
    by_label: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_label[r["label"]].append(r["path"].rsplit("/", 1)[-1])

    payload = {
        "repo": REPO,
        "method": (
            "For each ledger workflow with a non-empty failed_steps list, pull "
            "the most recent failure's --log-failed body and match an ordered, "
            "narrow signature table. Generic 'Process completed with exit code' "
            "lines are excluded so they cannot mask a specific cause."
        ),
        "targets": len(targets),
        "triaged": len(rows),
        "coverage_pct": round(100.0 * len(rows) / len(targets), 1) if targets else 0.0,
        "by_nature": dict(natures.most_common()),
        "by_label": dict(labels.most_common()),
        "by_label_examples": {k: v[:12] for k, v in by_label.items()},
        "workflows": rows,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2))
    print(f"wrote {out_path}  triaged={len(rows)}/{len(targets)}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())