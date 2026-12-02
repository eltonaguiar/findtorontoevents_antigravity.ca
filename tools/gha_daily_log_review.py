#!/usr/bin/env python3
"""Daily GHA log review: latest completed run per workflow, error/warning scan.

Why: a green conclusion does not mean the log is clean (skipped core steps,
swallowed exceptions, warnings). This scans the latest completed run for each
workflow updated within N hours and reports hard errors plus warnings.

Usage:
  python3 tools/gha_daily_log_review.py --repo eltonaguiar/findtorontoevents_antigravity.ca
  python3 tools/gha_daily_log_review.py --hours 24 --max-runs 100 --fail-on-error
"""
from __future__ import annotations

import argparse, datetime, json, re, subprocess, sys
from pathlib import Path

HARD = re.compile(r"##\[error\]|Traceback \(most recent call last\)|pymysql\.err\.|CRITICAL|FATAL|ERROR:|npm ERR!|Permission denied|Access denied|No such file or directory", re.I)
SOFT = re.compile(r"::warning|WARNING|WARN\b|deprecated|timeout", re.I)
BENIGN = re.compile(r"0 failed|no errors?|0 errors?|0 warnings?|expected|skipp(ed|ing)|dry.run|on failure|allow.failure|continue-on-error|non-fatal|echo [\"']|print\(|cat <<|heredoc|# matching", re.I)
SECRET = re.compile(r"(token|password|passwd|secret|api[_-]?key)\s*[=:]\s*\S+", re.I)
REQUIRED = re.compile(r"\b(run|scan|train|backtest|validate|deploy|import|optimize|resolve|write|export|fetch|pipeline|engine|screener|tracker|generator)\b", re.I)
ALLOW_SKIP = re.compile(r"on failure|notify|alert|upload|optional|dry.run|if changed|manual|informational|weekly|post setup|skip notification|deliberate failure|no test files|other arm|report final state|install chromium|surface failure|compute last-known-good|open failure issue|job health|backup email|failure summary|re-resolve corrected rows|closure breakdown|pick count summary|post combo findings|push results", re.I)


def redact(s: str) -> str:
    return SECRET.sub(r"\1=***", s)


def gh(*args: str) -> str:
    return subprocess.check_output(["gh", *args], text=True, stderr=subprocess.STDOUT)


def latest_completed(repo: str, hours: int) -> list[dict]:
    runs = json.loads(gh("run", "list", "-R", repo, "--limit", "1000",
                         "--json", "databaseId,workflowName,status,conclusion,createdAt,updatedAt"))
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours)
    latest: dict[str, dict] = {}
    for r in runs:
        latest.setdefault(r["workflowName"], r)
    out = []
    for r in latest.values():
        if r.get("status") != "completed":
            continue
        try:
            t = datetime.datetime.fromisoformat(r["updatedAt"].replace("Z", "+00:00"))
        except Exception:
            continue
        if t >= cutoff:
            out.append(r)
    return out


def scan(repo: str, run: dict, max_lines: int = 3) -> dict:
    try:
        log = gh("run", "view", str(run["databaseId"]), "-R", repo, "--log")
    except subprocess.CalledProcessError as exc:
        return {"workflow": run["workflowName"], "run": run["databaseId"],
                "error": f"log fetch failed: {str(exc.output)[:120]}"}
    hard, soft, skipped_required = [], [], []
    try:
        jobs = json.loads(gh("api", f"repos/{repo}/actions/runs/{run['databaseId']}/jobs?per_page=100"))
        for job in jobs.get("jobs", []):
            for step in job.get("steps") or []:
                if step.get("conclusion") != "skipped":
                    continue
                name = step.get("name") or ""
                if REQUIRED.search(name) and not ALLOW_SKIP.search(name):
                    skipped_required.append(f"{job.get('name')} :: {name}")
    except Exception:
        pass
    for line in log.splitlines():
        clean = redact(line)
        if BENIGN.search(clean):
            continue
        if HARD.search(clean):
            hard.append(clean[-300:])
        elif SOFT.search(clean):
            soft.append(clean[-300:])
        if len(hard) >= max_lines and len(soft) >= max_lines:
            break
    return {"workflow": run["workflowName"], "run": run["databaseId"],
            "conclusion": run.get("conclusion"), "updatedAt": run.get("updatedAt"),
            "hard": hard[:max_lines], "soft": soft[:max_lines],
            "skipped_required": skipped_required[:max_lines]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="eltonaguiar/findtorontoevents_antigravity.ca")
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--max-runs", type=int, default=100)
    ap.add_argument("--out", default="reports/gha_daily_log_review")
    ap.add_argument("--fail-on-error", action="store_true")
    a = ap.parse_args()

    runs = latest_completed(a.repo, a.hours)[: a.max_runs]
    results = [scan(a.repo, r) for r in runs]
    hard_n = sum(1 for r in results if r.get("hard"))
    soft_n = sum(1 for r in results if r.get("soft") and not r.get("hard"))
    skip_n = sum(1 for r in results if r.get("skipped_required"))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps({"repo": a.repo, "hours": a.hours,
        "scanned": len(results), "hard_workflows": hard_n, "soft_workflows": soft_n,
        "skipped_required_workflows": skip_n, "results": results}, indent=1))
    md = [f"# GHA daily log review — {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%dT%H:%MZ}",
          "", f"Repo: `{a.repo}` · window {a.hours}h · scanned {len(results)} latest completed runs",
          "", f"- Hard-error workflows: **{hard_n}**", f"- Warning-only workflows: **{soft_n}**", ""]
    for r in results:
        if not r.get("hard") and not r.get("soft") and not r.get("skipped_required") and not r.get("error"):
            continue
        md.append(f"## {r['workflow']} ({r.get('run')}, {r.get('conclusion')})")
        if r.get("error"):
            md.append(f"- {r['error']}")
        for x in r.get("hard", []):
            md.append(f"- ERROR `{x}`")
        for x in r.get("soft", []):
            md.append(f"- WARN `{x}`")
        for x in r.get("skipped_required", []):
            md.append(f"- SKIPPED REQUIRED `{x}`")
        md.append("")
    out.with_suffix(".md").write_text("\n".join(md) + "\n")
    print(json.dumps({"scanned": len(results), "hard_workflows": hard_n,
                      "soft_workflows": soft_n, "skipped_required_workflows": skip_n,
                      "out": str(out)}))
    return 1 if a.fail_on_error and (hard_n or skip_n) else 0


if __name__ == "__main__":
    sys.exit(main())
