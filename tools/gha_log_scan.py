#!/usr/bin/env python3
"""Read one run's logs and report what the run hides, not what it concluded.

Why this exists
---------------
`gha_log_sweep.py` calls `gh run view --log`, which returns **0 bytes** on this repo
(cli/cli#5011). It then reports `LOG_UNAVAILABLE`, which reads like "logs expired" and
actually means "my extractor is broken". Measured 2026-12-02: run 46646282232 gave 0 bytes
through `gh run view` and a 17,851-byte zip through the API, containing
`execute-challenge/system.txt`.

It also has a precedence defect: `classify()` only consults the log when there are **no**
skipped steps, so a run with one skipped step can never surface a traceback.

This tool reads the archive and reports evidence:

  usage: gha_log_scan.py RUN_ID [RUN_ID ...] [--json]

Exit codes: 0 clean, 1 evidence found, 2 the archive could not be read (never "clean").
"""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import zipfile

REPO = "eltonaguiar/findtorontoevents_antigravity.ca"

PATTERNS = {
    "errors": re.compile(r"##\[error\]|^Error: ", re.M),
    "warnings": re.compile(r"##\[warning\]"),
    "exit_codes": re.compile(r"Process completed with exit code ([1-9]\d*)"),
    "tracebacks": re.compile(r"Traceback \(most recent call last\)"),
    "exceptions": re.compile(r"^\w*(Error|Exception): ", re.M),
    "deprecated": re.compile(r"deprecated|set-output|save-state", re.I),
    "noop_commit": re.compile(r"nothing to commit|Everything up-to-date", re.I),
    "zero_output": re.compile(r"\b0 (rows|events|records|signals|picks|markets)\b|no data (found|available)", re.I),
    "cache_cold": re.compile(r"Cache not found for input keys"),
    "missing_artifact": re.compile(r"No files were found with the provided path"),
    "authz": re.compile(r"Bad credentials|Resource not accessible by integration|403 Forbidden", re.I),
}


def fetch(run_id: str) -> tuple[bytes, str]:
    """One API call for every job's log. Returns (zip_bytes, error)."""
    try:
        p = subprocess.run(
            ["gh", "api", f"repos/{REPO}/actions/runs/{run_id}/logs"],
            capture_output=True, timeout=240,
        )
    except subprocess.TimeoutExpired:
        return b"", "timeout"
    if p.returncode != 0:
        return b"", p.stderr.decode("utf-8", "replace").strip()[:200]
    return p.stdout, ""


def scan(run_id: str) -> dict:
    raw, err = fetch(run_id)
    if err:
        return {"run_id": run_id, "status": "UNREADABLE", "error": err}
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except Exception as exc:
        return {"run_id": run_id, "status": "NOT_A_ZIP",
                "error": f"{len(raw)} bytes: {exc}"}

    names = [n for n in zf.namelist() if not n.endswith("/")]
    text = {}
    for name in names:
        try:
            text[name] = zf.read(name).decode("utf-8", "replace")
        except Exception:
            continue

    joined = "\n".join(text.values())
    findings = {k: len(v.findall(joined)) for k, v in PATTERNS.items()}

    # system.txt records job-level if: evaluation only. A skipped *step* never appears
    # here, so its absence must not be read as "nothing was skipped".
    system = {name: body for name, body in text.items() if name.endswith("system.txt")}
    results = []
    for name, body in system.items():
        for line in body.splitlines():
            if "Result:" in line or "Evaluating " in line:
                results.append(line.split("Z ", 1)[-1].strip())

    evidence = {k: v for k, v in findings.items() if v}
    return {
        "run_id": run_id,
        "status": "READ",
        "archive_bytes": len(raw),
        "entries": names[:6],
        "n_entries": len(names),
        "has_system_txt": bool(system),
        "job_conditions": results[:6],
        "evidence": evidence,
        "verdict": "EVIDENCE" if evidence else "CLEAN",
    }


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    as_json = "--json" in argv
    if not args:
        print(__doc__)
        return 2
    clean = 0
    unreadable = 0
    evidence = 0
    for run_id in args:
        row = scan(run_id)
        if as_json:
            print(json.dumps(row))
        else:
            print(f"run {run_id}: {row['status']} -> {row.get('verdict')}")
            if row.get("error"):
                print(f"  error: {row['error']}")
            if row.get("entries"):
                print(f"  archive: {row['archive_bytes']} bytes, "
                      f"{row['n_entries']} entries, system.txt={row['has_system_txt']}")
                print(f"  entries: {row['entries']}")
            if row.get("job_conditions"):
                print(f"  job conditions: {row['job_conditions']}")
            if row.get("evidence"):
                print(f"  evidence: {row['evidence']}")
        if row["status"] != "READ":
            unreadable += 1
        elif row["verdict"] == "EVIDENCE":
            evidence += 1
        else:
            clean += 1
    print(f"\nsummary: evidence={evidence} clean={clean} unreadable={unreadable}")
    if unreadable:
        return 2
    return 1 if evidence else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
