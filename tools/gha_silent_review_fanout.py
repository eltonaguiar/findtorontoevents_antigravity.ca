#!/usr/bin/env python3
"""Fan out silent-finding triage across the local Ollama fleet.

Why
---
`reports/gha_tracker/gha_job_tracker.sqlite3` holds 862 findings, 834 of them on
runs GitHub called `success`. A finding is a log line the miner thought worth
flagging; deciding whether it is a real defect, expected third-party noise, or a
missing-input artifact is the actual work, and it is per-job. 68 jobs carry at
least one finding and all 68 have their log on disk, so it parallelises.

This sends each job's finding samples (plus surrounding log context) to a local
model and asks for a structured verdict. It writes one JSON document; it never
edits the database, the logs, or any repo file.

Usage
-----
    python3 tools/gha_silent_review_fanout.py                    # all 68 jobs
    python3 tools/gha_silent_review_fanout.py --limit 8           # first 8 by findings
    python3 tools/gha_silent_review_fanout.py --out /tmp/r.json --workers 4
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DB = REPO_ROOT / "reports" / "gha_tracker" / "gha_job_tracker.sqlite3"

# One model, deliberately. Running two 30B models at once made Ollama evict
# them mid-batch and the batch wedged at 10/68 with every worker waiting on a
# reload. Throughput is better with a single resident model and more workers.
MODELS = ["qwen3-coder:30b"]
OLLAMA = "http://127.0.0.1:11434/api/chat"

MAX_SAMPLES = 40          # distinct finding lines sent per job
CONTEXT_LINES = 2         # log lines either side of a matched sample
LOG_TAIL_SCAN = 400_000   # bytes of decompressed log to scan for context


def load_jobs(limit: int | None) -> list[dict]:
    conn = sqlite3.connect("file:%s?mode=ro" % DB.as_posix(), uri=True)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT r.path AS workflow, j.name AS job, j.log_path, j.log_bytes,
               COUNT(f.id) AS n_findings
          FROM findings f
          JOIN run_jobs j ON f.job_id = j.job_id
          JOIN runs r ON f.run_id = r.run_id
         GROUP BY r.path, j.name
         ORDER BY n_findings DESC
        """
    ).fetchall()
    jobs = []
    for r in rows:
        f = conn.execute(
            """
            SELECT f.category, f.sample, f.run_conclusion
              FROM findings f
              JOIN run_jobs j ON f.job_id = j.job_id
              JOIN runs r ON f.run_id = r.run_id
             WHERE r.path = ? AND j.name = ?
             GROUP BY f.sample
             LIMIT ?
            """,
            (r["workflow"], r["job"], MAX_SAMPLES),
        ).fetchall()
        by_cat = {}
        for x in conn.execute(
            """
            SELECT f.category, COUNT(*) c
              FROM findings f
              JOIN run_jobs j ON f.job_id = j.job_id
              JOIN runs r ON f.run_id = r.run_id
             WHERE r.path = ? AND j.name = ?
             GROUP BY f.category ORDER BY c DESC
            """,
            (r["workflow"], r["job"]),
        ):
            by_cat[x["category"]] = x["c"]
        jobs.append({
            "workflow": r["workflow"],
            "job": r["job"],
            "log_path": r["log_path"],
            "log_bytes": r["log_bytes"],
            "n_findings": r["n_findings"],
            "categories": by_cat,
            "samples": [x["sample"] for x in f],
            "run_conclusion": f[0]["run_conclusion"] if f else None,
        })
    conn.close()
    return jobs[:limit] if limit else jobs


def log_context(log_path: str | None, samples: list[str]) -> str:
    """Return the log lines around each matched sample, bounded."""
    if not log_path or not os.path.isfile(log_path):
        return ""
    try:
        opener = gzip.open if log_path.endswith(".gz") else open
        with opener(log_path, "rt", errors="replace") as fh:
            text = fh.read(LOG_TAIL_SCAN)
    except OSError:
        return ""
    lines = text.splitlines()
    # Trim the timestamp prefix GitHub adds so a sample matches its log line.
    def norm(s: str) -> str:
        return s.strip()[:120]

    wanted = {norm(s) for s in samples}
    out, seen_blocks = [], set()
    for i, line in enumerate(lines):
        if norm(line) and any(n and n in line for n in wanted):
            lo, hi = max(0, i - CONTEXT_LINES), min(len(lines), i + CONTEXT_LINES + 1)
            if lo in seen_blocks:
                continue
            seen_blocks.add(lo)
            out.extend(lines[lo:hi])
            out.append("---")
            if len(out) > 200:
                break
    return "\n".join(out[:220])


PROMPT = """You are triaging GitHub Actions log findings. A finding is a log line the miner flagged.

STRICT RULES:
- Judge only from the evidence given. If it is insufficient, say so in "confidence" and keep "cause" short.
- Do NOT invent a file path or line number that is not in the evidence.
- A 404 for a delisted ticker, or a 401/403 from a third-party API, is usually EXPECTED noise, not a defect.
- "actionable" must be one of: no, partial, yes.

Workflow: {workflow}
Job: {job}
Run conclusion as reported by GitHub: {conclusion}
Findings: {n} total. By category: {cats}

Flagged log lines and surrounding context:
```
{evidence}
```

Reply with ONLY this JSON object, no prose:
{{"cause": "<one sentence, max 25 words>",
  "actionable": "no|partial|yes",
  "severity": "low|medium|high",
  "owner": "<which subsystem owns this, or unknown>",
  "fix": "<one sentence, or empty>",
  "confidence": <0.0-1.0>}}"""


def ask(model: str, prompt: str, timeout: int = 150) -> dict:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "format": "json",
        "keep_alive": "30m",
        "options": {"num_predict": 200, "temperature": 0.1},
    }).encode()
    req = urllib.request.Request(
        OLLAMA, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = json.loads(r.read().decode())
        content = (payload.get("message") or {}).get("content") or ""
        return json.loads(content)
    except Exception as exc:
        return {"error": "%s: %s" % (type(exc).__name__, str(exc)[:200])}


def review(job: dict, model: str) -> dict:
    evidence = log_context(job["log_path"], job["samples"])
    if not evidence:
        evidence = "\n".join(s for s in job["samples"][:MAX_SAMPLES])
    prompt = PROMPT.format(
        workflow=job["workflow"], job=job["job"],
        conclusion=job["run_conclusion"], n=job["n_findings"],
        cats=json.dumps(job["categories"]), evidence=evidence[:3000])
    verdict = ask(model, prompt)
    return {**job, "model": model, "verdict": verdict}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/gha_tracker/silent_review_%s.json"
                    % datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)

    if not DB.exists():
        print("missing %s" % DB, file=sys.stderr)
        return 2

    jobs = load_jobs(args.limit)
    print("jobs to review: %d  workers: %d  models: %s"
          % (len(jobs), args.workers, ", ".join(MODELS)), flush=True)

    results, done = [], 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {
            pool.submit(review, j, MODELS[i % len(MODELS)]): j
            for i, j in enumerate(jobs)
        }
        for fut in as_completed(futs):
            try:
                results.append(fut.result())
            except Exception as exc:
                j = futs[fut]
                results.append({**j, "model": None,
                                "verdict": {"error": str(exc)[:200]}})
            done += 1
            if done % 5 == 0 or done == len(jobs):
                print("  %d/%d done" % (done, len(jobs)), flush=True)

    results.sort(key=lambda r: -r["n_findings"])
    out = Path(args.out)
    if not out.is_absolute():
        out = REPO_ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "models": MODELS,
        "jobs": len(results),
        "results": results,
    }, indent=2) + "\n")

    ok = sum(1 for r in results if "error" not in (r["verdict"] or {}))
    print("wrote %s  (%d/%d answered)" % (out, ok, len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
