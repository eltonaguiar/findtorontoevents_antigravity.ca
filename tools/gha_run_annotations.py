#!/usr/bin/env python3
"""Extract failure ANNOTATIONS from GitHub Actions run pages -- zero API quota.

WHY THIS EXISTS
---------------
The shared GitHub REST quota (5,000/h for the whole account) is routinely
drained by several agents polling at once, and `tools/gha_raw_logs.py` needs
`gh api /repos/{r}/actions/jobs/{id}/logs`, which is REST. When quota is gone
you are blind exactly when you most need to read a failure.

GitHub server-renders the failure annotation *text* into the run page HTML:

    <annotation-message ... data-target="annotation-message.annotationContainer">
        <span class="text-small text-mono annotation--contracted">
            Sign-flip count regressed: 1 &gt; 0 baseline. ...
        </span>
    </annotation-message>

Fetching `https://github.com/{owner}/{repo}/actions/runs/{id}` costs no API
quota (it is a normal web page) and carries the same `::error::` / `::warning::`
annotation bodies the UI shows. That is usually the whole root cause: the failing
step's own message.

This tool is deliberately narrow: given run IDs it prints the annotations and the
job IDs, nothing else. Use `gha_web_census.py` to *find* the failing runs and
this to *read* them.

USAGE
    python3 tools/gha_run_annotations.py --repo o/r 46578166289 46578596596
    python3 tools/gha_run_annotations.py --repo o/r --from-census .scratch/gha/census_main.json
    python3 tools/gha_run_annotations.py --repo o/r --from-census x.json --json out.json

Exit codes: 0 = all runs read, 1 = at least one run page could not be fetched.
"""

from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import subprocess
import sys
from pathlib import Path

RUN_URL = "https://github.com/{repo}/actions/runs/{run_id}"

# One annotation = one <annotation-message> element. Inside it:
#   <div><svg class="octicon octicon-x-circle-fill"...></div>      <- severity
#   <div class="ml-1 overflow-hidden">
#     <a href="...#step:6:33"><strong>scan</strong></a>            <- step name
#     <div data-target="annotation-message.annotationContainer" ...>
#       <div>Sign-flip count regressed: 1 &gt; 0 baseline.</div>   <- message
#     </div>
#   </div>
_ANNOT_RE = re.compile(r'<annotation-message[^>]*>(.*?)</annotation-message>', re.S)
_MSG_RE = re.compile(
    r'annotation-message\.annotationContainer[^>]*>\s*<div>(.*?)</div>', re.S
)
_STEP_RE = re.compile(r'<strong>(.*?)</strong>', re.S)
_SEV_RE = re.compile(r'octicon-(x-circle-fill|stop|alert|info|check)', re.S)

_SEVERITY = {
    "x-circle-fill": "ERROR",
    "stop": "ERROR",
    "alert": "WARNING",
    "info": "NOTICE",
    "check": "NOTICE",
}

_JOB_RE = re.compile(r'/actions/runs/\d+/job/(\d+)')
_TAG_RE = re.compile(r'<[^>]+>')


def fetch(url: str, timeout: int = 45) -> str | None:
    """Fetch a page with curl (no API, no token, follows redirects)."""
    try:
        p = subprocess.run(
            ["curl", "-sL", "--max-time", str(timeout), "-H", "Accept: text/html", url],
            capture_output=True,
            text=True,
            timeout=timeout + 15,
        )
    except Exception as e:  # noqa: BLE001 - curl missing / timeout
        print(f"  ! curl failed for {url}: {e}", file=sys.stderr)
        return None
    if p.returncode != 0 or not p.stdout:
        print(f"  ! curl rc={p.returncode} for {url}", file=sys.stderr)
        return None
    return p.stdout


def clean(text: str) -> str:
    """Strip tags, unescape entities, collapse whitespace, drop UI chrome."""
    text = _TAG_RE.sub(" ", text)
    text = htmllib.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    for junk in ("Show more", "Show less"):
        text = text.replace(junk, "").strip()
    return text


def annotations_from_html(page: str) -> list[dict]:
    """Return [{severity, step, message}] for every annotation rendered on the page."""
    out: list[dict] = []
    for block in _ANNOT_RE.findall(page):
        msg_m = _MSG_RE.search(block)
        if not msg_m:
            continue
        msg = clean(msg_m.group(1))
        if not msg:
            continue
        step_m = _STEP_RE.search(block)
        sev_m = _SEV_RE.search(block)
        item = {
            "severity": _SEVERITY.get(sev_m.group(1), "UNKNOWN") if sev_m else "UNKNOWN",
            "step": clean(step_m.group(1)) if step_m else "",
            "message": msg,
        }
        if item not in out:
            out.append(item)
    return out


def read_run(repo: str, run_id: str) -> dict:
    """Return {run_id, url, job_ids, annotations, error} for one run."""
    url = RUN_URL.format(repo=repo, run_id=run_id)
    page = fetch(url)
    if page is None:
        return {"run_id": run_id, "url": url, "job_ids": [], "annotations": [],
                "error": "fetch failed"}
    return {
        "run_id": run_id,
        "url": url,
        "job_ids": sorted(set(_JOB_RE.findall(page))),
        "annotations": annotations_from_html(page),
        "error": None,
    }


def runs_from_census(path: str | Path) -> list[tuple[str, str]]:
    """Read (run_id, workflow_name) pairs out of gha_web_census --json output."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    pairs: list[tuple[str, str]] = []
    for r in d.get("unrecovered") or []:
        pairs.append((str(r.get("run_id")), r.get("name") or ""))
    for r in d.get("failure_runs") or []:
        pairs.append((str(r.get("id")), r.get("name") or ""))
    seen: set[str] = set()
    uniq: list[tuple[str, str]] = []
    for rid, name in pairs:
        if rid and rid != "None" and rid not in seen:
            seen.add(rid)
            uniq.append((rid, name))
    return uniq


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_ids", nargs="*", help="run IDs (or full run URLs)")
    ap.add_argument("--repo", default="eltonaguiar/findtorontoevents_antigravity.ca")
    ap.add_argument("--from-census", help="read failing run IDs from a gha_web_census --json file")
    ap.add_argument("--json", help="write structured results here")
    args = ap.parse_args()

    targets: list[tuple[str, str]] = []
    for rid in args.run_ids:
        m = re.search(r"/actions/runs/(\d+)", rid)
        targets.append((m.group(1) if m else rid, ""))
    if args.from_census:
        targets.extend(runs_from_census(args.from_census))

    # de-dup, keep order
    seen: set[str] = set()
    ordered = []
    for rid, name in targets:
        if rid not in seen:
            seen.add(rid)
            ordered.append((rid, name))
    if not ordered:
        ap.error("no run IDs given (pass IDs or --from-census)")

    results = []
    bad = 0
    for rid, name in ordered:
        label = f"{name} " if name else ""
        print(f"===== {label}run {rid} =====")
        r = read_run(args.repo, rid)
        results.append(r)
        if r["error"]:
            bad += 1
            print(f"  ERROR: {r['error']}")
            continue
        if r["job_ids"]:
            print(f"  job_ids: {', '.join(r['job_ids'])}")
        if not r["annotations"]:
            print("  (no annotations rendered on the run page)")
        for a in r["annotations"]:
            step = f"[{a['step']}] " if a["step"] else ""
            print(f"  {a['severity']:<7} {step}{a['message']}")
        print()

    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"repo": args.repo, "results": results}, indent=2),
                       encoding="utf-8")
        print(f"written: {out}")

    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
