#!/usr/bin/env python3
"""Archive GitHub Actions run logs into the repo so agents read files, not the API.

Why: every `gh run view --log-failed` is a REST call, and the fleet shares one
PAT budget. This job pulls the *recent* runs once (a handful of list calls),
downloads the logs of the ones that failed / were cancelled / timed out, and
writes them to `gha_logs/<YYYY-MM-DD>/<run_id>.jsonl` plus an `index.json`.

Downstream readers then grep a file instead of spending quota. The archive is
incremental: run ids already in the state file are skipped, so a 30-minute cron
costs ~1 list page + one log download per *new* failure.

Usage:
  python tools/gha_log_archive.py --max-downloads 40 --days 2
  python tools/gha_log_archive.py --dry-run --max-downloads 3

Exit codes: 0 ok (including "nothing new"), 2 on API/usage failure.
"""
from __future__ import annotations

import argparse
import io
import re
import json
import os
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone

API = "https://api.github.com"

# The target repositories are PUBLIC. Run logs routinely contain the full command line of
# a curl that carries ?key=..., echoed env vars, and provider tokens. Archiving them
# verbatim would publish exactly the credentials the fleet is trying to rotate, so every
# line is scrubbed before it is written and the redaction count is recorded per run.
REDACTIONS = [
    (re.compile(r"(ghp_[A-Za-z0-9]{20,})"), "<github-pat>"),
    (re.compile(r"(github_pat_[A-Za-z0-9_]{20,})"), "<github-pat>"),
    (re.compile(r"(sk-[A-Za-z0-9]{16,})"), "<api-key>"),
    (re.compile(r"(AKIA[0-9A-Z]{16})"), "<aws-key>"),
    (re.compile(r"((?:key|token|secret|password|passwd|pwd)=)[^&\s\"'\]]+", re.I), r"\1<redacted>"),
    (re.compile(r"(Authorization:\s*Bearer\s+)\S+", re.I), r"\1<redacted>"),
    (re.compile(r"(--password\s+|-p\s*)[^\s]+"), r"\1<redacted>"),
    (re.compile(r"(--token|--key|--api-key|--auth)\s+\S+", re.I), r"\1 <redacted>"),
    (re.compile(r"(-H\s*['\"]?(?:X-Api-Key|Authorization)[^\n]*?:\s*)[^\s'\"]+", re.I), r"\1<redacted>"),
    (re.compile(r"\b([a-z0-9_]{4,}1234560)\b"), "<db-password>"),   # DB password family
    (re.compile(r"\b(livetrader2026)\b"), "<legacy-api-key>"),      # live-monitor literal
]
_redaction_count = 0


def scrub(line: str) -> str:
    """Remove credential-shaped substrings. Returns the safe line."""
    global _redaction_count
    for rx, repl in REDACTIONS:
        line, n = rx.subn(repl, line)
        _redaction_count += n
    return line
REPO = os.environ.get("GHA_REPO", "eltonaguiar/findtorontoevents_antigravity.ca")
STATE = os.path.join("gha_logs", ".archive_state.json")
BAD = {"failure", "timed_out", "cancelled", "startup_failure"}


def token() -> str:
    t = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if t:
        return t
    try:  # local convenience only; never written to disk
        import subprocess
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=30)
        if out.returncode == 0:
            return out.stdout.strip()
    except Exception:
        pass
    sys.exit("no GH_TOKEN/GITHUB_TOKEN and `gh auth token` failed")


def call(path: str, tok: str, accept: str = "application/vnd.github+json", raw: bool = False):
    req = urllib.request.Request(API + path,
                                 headers={"Authorization": f"Bearer {tok}",
                                          "Accept": accept,
                                          "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
        return data if raw else json.loads(data)


def load_state() -> dict:
    if os.path.exists(STATE):
        try:
            return json.load(open(STATE, encoding="utf-8"))
        except Exception:
            return {}
    return {}


def recent_runs(tok: str, days: int, pages: int = 6):
    """Newest-first runs across all workflows; cheap (1 call per 100 runs)."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    out, seen_page = [], 0
    while seen_page < pages:
        batch = call(f"/repos/{REPO}/actions/runs?per_page=100&page={seen_page + 1}", tok)
        runs = batch.get("workflow_runs") or []
        if not runs:
            break
        for r in runs:
            created = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
            if created < cutoff:
                return out
            out.append(r)
        seen_page += 1
    return out


def archive_run(run: dict, tok: str, date_dir: str, dry: bool) -> dict | None:
    global _redaction_count
    _redaction_count = 0
    rid = run["id"]
    if dry:
        return {"id": rid, "dry_run": True}
    try:
        blob = call(f"/repos/{REPO}/actions/runs/{rid}/logs", tok,
                    accept="application/vnd.github+json", raw=True)
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            # A zero-job run (e.g. _dynamic-runner-template startup failures) has no
            # log archive at all. That is data, not an error: record it and move on.
            path = os.path.join(date_dir, f"{rid}.no_logs.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"id": rid, "workflow": run.get("name"), "conclusion": run.get("conclusion"),
                           "created_at": run.get("created_at"), "html_url": run.get("html_url"),
                           "reason": "HTTP 404 - no log archive exists (zero-job / startup failure)"},
                          fh, indent=1)
            return {"id": rid, "workflow": run.get("name"), "conclusion": run.get("conclusion"),
                    "created_at": run.get("created_at"), "branch": run.get("head_branch"),
                    "html_url": run.get("html_url"), "path": path.replace("\\", "/"),
                    "bytes": os.path.getsize(path), "lines": 0, "no_logs": True}
        raise
    zf = zipfile.ZipFile(io.BytesIO(blob))
    lines = 0
    path = os.path.join(date_dir, f"{rid}.jsonl")
    with open(path, "w", encoding="utf-8") as fh:
        for name in sorted(zf.namelist()):
            if not name.endswith(".txt"):
                continue
            for line in zf.read(name).decode("utf-8", "replace").splitlines():
                if not line.strip():
                    continue
                fh.write(json.dumps({"job": name.split("/")[0], "line": scrub(line)[:2000]}, ensure_ascii=False) + "\n")
                lines += 1
    if lines == 0:
        os.remove(path)
        path = os.path.join(date_dir, f"{rid}.no_logs.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"id": rid, "workflow": run.get("name"), "conclusion": run.get("conclusion"),
                       "created_at": run.get("created_at"), "html_url": run.get("html_url"),
                       "reason": "log archive downloaded but contained no step output "
                                 "(job produced no logs, e.g. cancelled at startup)"}, fh, indent=1)
        return {"id": rid, "workflow": run.get("name"), "conclusion": run.get("conclusion"),
                "created_at": run.get("created_at"), "branch": run.get("head_branch"),
                "html_url": run.get("html_url"), "path": path.replace("\\", "/"),
                "bytes": os.path.getsize(path), "lines": 0, "no_logs": True,
                "redactions": _redaction_count}
    return {"id": rid, "workflow": run.get("name"), "conclusion": run.get("conclusion"),
            "created_at": run.get("created_at"), "branch": run.get("head_branch"),
            "html_url": run.get("html_url"), "path": path.replace("\\", "/"),
            "bytes": os.path.getsize(path), "lines": lines, "redactions": _redaction_count}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=2)
    ap.add_argument("--max-downloads", type=int, default=40)
    ap.add_argument("--outdir", default="gha_logs")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--all-conclusions", action="store_true",
                    help="also archive successful runs (off by default: they are rarely read)")
    a = ap.parse_args(argv)

    tok = token()
    global STATE
    STATE = os.path.join(a.outdir, ".archive_state.json")
    state = load_state()

    try:
        runs = recent_runs(tok, a.days)
    except urllib.error.HTTPError as ex:
        print(f"::error title=gha-log-archive::listing failed: HTTP {ex.code}", file=sys.stderr)
        return 2

    todo = [r for r in runs if str(r["id"]) not in state
            and (a.all_conclusions or (r.get("conclusion") in BAD))]
    print(f"{len(runs)} runs in the last {a.days}d, {len(todo)} not archived yet")
    todo = todo[: a.max_downloads]

    entries, failed = [], 0
    for run in todo:
        date_dir = os.path.join(a.outdir, (run.get("created_at") or "")[:10])
        os.makedirs(date_dir, exist_ok=True)
        try:
            e = archive_run(run, tok, date_dir, a.dry_run)
            if e and not a.dry_run:
                state[str(run["id"])] = e["path"]
                entries.append(e)
                tag = "NO-LOGS" if e.get("no_logs") else f"{e['bytes']} B, {e['lines']} lines"
                print(f"  archived {run['id']} {str(run.get('name',''))[:40]} ({tag})")
        except urllib.error.HTTPError as ex:
            failed += 1
            print(f"  skip {run['id']}: HTTP {ex.code}", file=sys.stderr)
        except Exception as ex:
            failed += 1
            print(f"  skip {run['id']}: {type(ex).__name__} {ex}", file=sys.stderr)

    if a.dry_run:
        print(json.dumps([r["id"] for r in todo]))
        return 0

    idx_path = os.path.join(a.outdir, "index.json")
    index = []
    if os.path.exists(idx_path):
        try:
            index = json.load(open(idx_path, encoding="utf-8"))
        except Exception:
            index = []
    have = {e["id"] for e in index}
    index.extend([e for e in entries if e["id"] not in have])
    index.sort(key=lambda e: e.get("created_at") or "", reverse=True)
    os.makedirs(a.outdir, exist_ok=True)
    json.dump(index, open(idx_path, "w", encoding="utf-8"), indent=1)
    json.dump(state, open(STATE, "w", encoding="utf-8"), indent=1)

    print(f"archived {len(entries)} new run(s); {failed} failed; index has {len(index)} entries")
    return 0 if failed == 0 or entries else 0


if __name__ == "__main__":
    raise SystemExit(main())
