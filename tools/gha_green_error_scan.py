#!/usr/bin/env python3
"""Report failure-level annotations inside GREEN workflow runs.

The failure digest can only see conclusion=failure. A run can conclude success
while a step emitted ##[error] -- the step still exits 0 -- so no digest lists
it. Measured instances: alpha-engine-fast green while logging "27 of 452
strategies failed"; the live-monitor deploy green while its API endpoints
returned 500. Issue #1843 calls this the digest-invisible class.

Signal: every ##[error] in a job log creates a check-run annotation with
annotation_level=failure. Cheap API GETs, no raw-log downloads.

Reporter, not a gate: always exits 0 even when it finds hits.
"""
from __future__ import annotations

import argparse, json, os, subprocess, sys
from datetime import datetime, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "eltonaguiar/findtorontoevents_antigravity.ca")


def sh(args):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=120)
    except Exception:
        return 1, ""
    return p.returncode, p.stdout


def gh_json(args):
    rc, out = sh(["gh", "api", *args])
    if rc != 0 or not out.strip():
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def default_branch():
    rc, out = sh(["gh", "repo", "view", REPO, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"])
    return out.strip() or "main"


def disabled_ids():
    rc, out = sh(["gh", "workflow", "list", "--state", "disabled", "--limit", "200", "--json", "databaseId"])
    if rc != 0:
        return set()
    try:
        return {str(w["databaseId"]) for w in json.loads(out)}
    except Exception:
        return set()


def latest_green_runs(limit, include_pr):
    rc, out = sh(["gh", "run", "list", "--repo", REPO, "--limit", str(limit), "--status", "completed",
                  "--json", "databaseId,workflowDatabaseId,workflowName,headBranch,event,conclusion,createdAt,url"])
    if rc != 0:
        return []
    try:
        runs = json.loads(out)
    except json.JSONDecodeError:
        return []
    disabled, branch = disabled_ids(), default_branch()
    latest = {}
    for r in runs:
        if r.get("conclusion") != "success":
            continue
        wid = str(r.get("workflowDatabaseId") or "")
        if not wid or wid in disabled:
            continue
        if not include_pr:
            if r.get("event") == "pull_request":
                continue
            if r.get("headBranch") not in (branch, None):
                continue
        prev = latest.get(wid)
        if prev is None or (r.get("createdAt") or "") > (prev.get("createdAt") or ""):
            latest[wid] = r
    return sorted(latest.values(), key=lambda r: r.get("createdAt") or "", reverse=True)


def failure_annotations(run_id):
    data = gh_json([f"/repos/{REPO}/actions/runs/{run_id}/jobs?per_page=100"])
    if not isinstance(data, dict):
        return []
    hits, seen = [], set()
    for job in data.get("jobs") or []:
        name = job.get("name") or "?"
        cru = job.get("check_run_url") or ""
        try:
            crid = cru.rstrip("/").rsplit("/", 1)[-1]
        except IndexError:
            continue
        anns = gh_json([f"/repos/{REPO}/check-runs/{crid}/annotations"])
        if not isinstance(anns, list):
            continue
        for a in anns:
            if a.get("annotation_level") != "failure":
                continue
            msg = (a.get("message") or "").strip().replace("\n", " ")[:300]
            key = (name, msg)
            if key in seen:
                continue
            seen.add(key)
            hits.append({"job": name, "message": msg, "path": a.get("path"), "line": a.get("start_line")})
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1000)
    ap.add_argument("--max-runs", type=int, default=300)
    ap.add_argument("--main-only", action="store_true", help="skip pull_request runs (default: include them, grouped)")
    ap.add_argument("--out", default="reports/gha_green_errors_latest")
    a = ap.parse_args()

    runs = latest_green_runs(a.limit, include_pr=not a.main_only)[: a.max_runs]
    hits, api_errors = [], 0
    for r in runs:
        try:
            anns = failure_annotations(str(r["databaseId"]))
        except Exception:
            api_errors += 1
            continue
        if anns:
            hits.append({"workflow": r.get("workflowName"), "run_id": r.get("databaseId"), "url": r.get("url"),
                         "created_at": r.get("createdAt"), "branch": r.get("headBranch"), "event": r.get("event"),
                         "annotations": anns})
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    md = ["<!-- green-errors:start -->",
          "## Green runs that reported an error (digest-invisible class)",
          "_Latest `conclusion=success` runs carrying `annotation_level=failure` annotations. A `conclusion=failure` digest structurally cannot see these (see #1843)._",
          f"_{len(runs)} green run(s) scanned · {len(hits)} with failure annotations · api_errors {api_errors} · {now}_", ""]
    if not hits:
        md.append("_None found in this window._")
    for grp in ("main", "pull-request / other branches"):
        sel = [h for h in hits if (grp == "main") == (h.get("branch") == "main" or h.get("event") != "pull_request")]
        if not sel:
            continue
        md.append(f"### {grp}")
        for h in sel:
            md.append(f"- **{h['workflow']}** · run `{h['run_id']}` · `{h['branch']}` · {h['created_at']} · [run]({h['url']})")
            for x in h["annotations"]:
                loc = f" `{x['path']}:{x['line']}`" if x.get("path") else ""
                md.append(f"  - job `{x['job']}`{loc}: {x['message']}")
        md.append("")
    md.append("<!-- green-errors:end -->")
    open(a.out + ".md", "w").write("\n".join(md) + "\n")
    json.dump({"generated_at": now, "scanned": len(runs), "api_errors": api_errors, "hits": hits}, open(a.out + ".json", "w"), indent=2)
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
