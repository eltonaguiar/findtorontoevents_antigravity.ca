#!/usr/bin/env python3
"""Audit every workflow by STEP conclusion, not by job verdict.

WHY
---
On 2026-12-01 I classified `deploy-riseoftheclaw.yml` as structurally broken from
its job verdict plus a plausible story about `build_type: legacy`. The workflow
was in fact green — the deploy step succeeded and the site served HTTP 200. A
job-level `conclusion` hides two things that matter:

1. **A green job whose real work never ran.** A step guarded by
   `if: secrets.X != ''` is `skipped` when the secret is missing; the job still
   reports success. The workflow is then a no-op that looks healthy.
2. **A green job that tolerated a failure.** `continue-on-error: true` turns a
   failing step into a passing job. The step conclusion says `failure`; the job
   says `success`.

So this reads `gh run view <id> --json jobs` and classifies each workflow on what
its steps actually did:

  RED_NOW              latest run failed
  DISABLED             workflow is disabled in the repo, so its last runs are history
  GREEN_BUT_SKIPPED    latest run succeeded, NO substantive step ran, and nothing in the
                       run acknowledges that (no "Skip" / "nothing to do" step). A no-op
                       that nobody designed. Treat as broken.
  GREEN_NO_WORK_OK     same, but the run took an explicit no-work path (e.g.
                       `needs_training=false` -> "Skip notification"). Correct behaviour.
  GREEN_PARTIAL        some substantive steps ran, some were skipped by a condition
  GREEN_BUT_TOLERATED  latest run succeeded, but a step failed and was tolerated
  NO_RUNS              workflow has never run
  DEAD                 no run in the staleness window
  GREEN_CLEAN          succeeded with every substantive step executed

"Substantive" is a name heuristic — deploy/publish/upload/ingest/sync/scan/
commit/push/refresh/update/post/send. A skipped `Checkout` or an `if: always()`
summary is not interesting; a skipped `Deploy` is.

Usage
    python3 tools/gha_step_audit.py --repo eltonaguiar/findtorontoevents_antigravity.ca \
        --out reports/gha_step_audit_2026-12-01.json \
        --md research/GHA_STEP_AUDIT_2026-12-01.md
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

SUBSTANTIVE = ("deploy", "publish", "upload", "ingest", "sync", "scan",
               "commit", "push", "refresh", "update", "post", "send",
               "generate", "build", "run", "execute", "settle", "resolve")
BENIGN_SKIP = ("checkout", "setup", "cache", "summary", "artifact", "notify",
               "upload log", "print", "echo")
# A step that exists to say "there was nothing to do" proves the skip was designed.
NO_WORK = ("skip notification", "nothing to do", "no changes", "no new data",
           "skip ", "already up to date", "noop", "no-op")


class RateLimited(RuntimeError):
    """The GitHub API quota is spent.

    This must NOT degrade into "no data". A rate-limited run returns an empty
    run list for every workflow, which the classifier would happily report as
    NO_RUNS -- i.e. the audit would claim 383 workflows had never run when in
    fact the auditor could not see. That is exactly the failure mode this tool
    exists to catch, so it aborts instead of writing a report.
    """


def gh_json(args: list[str]) -> object | None:
    try:
        p = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=120)
    except Exception:
        return None
    if p.returncode != 0:
        err = (p.stderr or "").lower()
        if "rate limit" in err or "403" in err:
            raise RateLimited((p.stderr or "").strip().splitlines()[0][:160])
        return None
    return json.loads(p.stdout) if p.stdout.strip() else None


def list_workflows(repo: str) -> list[dict]:
    out, page = [], 1
    while True:
        batch = gh_json(["api", f"repos/{repo}/actions/workflows?per_page=100&page={page}"])
        if not batch or not batch.get("workflows"):
            break
        out.extend(batch["workflows"])
        if len(batch["workflows"]) < 100:
            break
        page += 1
    return out


def recent_runs(repo: str, wf: dict, limit: int = 8) -> list[dict]:
    """Runs for one workflow.

    Resolve by FILENAME, not by numeric id. An empty or unmatched --workflow
    value makes `gh run list` fall back to the repo-wide run list, so a bad
    lookup silently returns other workflows' runs and the audit reports a
    failure that belongs to something else. `secret-scan.yml` vs
    `db-secret-scan.yml` also collide on a naive suffix match, so the basename
    is taken from the exact path the API returned.
    """
    base = wf["path"].rsplit("/", 1)[-1]
    r = gh_json(["run", "list", "--repo", repo, f"--workflow={base}", f"--limit={limit}",
                 "--json", "conclusion,status,databaseId,createdAt,event,headBranch"])
    if not isinstance(r, list):
        return []
    # Guard the fallback: if gh ignored the filter we get the repo-wide list,
    # which is far longer than `limit`. Refuse rather than misattribute.
    return r if len(r) <= limit else []


def run_steps(repo: str, rid: int) -> list[dict]:
    d = gh_json(["run", "view", str(rid), "--repo", repo, "--json", "jobs"])
    steps: list[dict] = []
    for job in (d or {}).get("jobs", []):
        for s in job.get("steps", []) or []:
            steps.append({"job": job.get("name"), "name": s.get("name"),
                          "conclusion": s.get("conclusion")})
    return steps


def is_substantive(name: str) -> bool:
    n = (name or "").lower()
    if any(b in n for b in BENIGN_SKIP) and not any(k in n for k in ("deploy", "publish", "ingest")):
        return False
    return any(k in n for k in SUBSTANTIVE)


def classify(wf: dict, runs: list[dict], repo: str, stale_days: int) -> dict:
    rec = {"id": wf.get("id"), "name": wf.get("name"), "path": wf.get("path"),
           "state": wf.get("state")}
    # A disabled workflow's last runs are history, not a live failure. Reporting
    # it as RED_NOW is a false positive: nothing is going to run it.
    if wf.get("state") and wf["state"] != "active":
        rec["class"] = "DISABLED"
        rec["latest_conclusion"] = runs[0].get("conclusion") if runs else None
        rec["latest_created"] = runs[0].get("createdAt") if runs else None
        return rec
    if not runs:
        rec["class"] = "NO_RUNS"
        return rec

    latest = runs[0]
    rec["latest_conclusion"] = latest.get("conclusion")
    rec["latest_status"] = latest.get("status")
    rec["latest_run_id"] = latest.get("databaseId")
    rec["latest_created"] = latest.get("createdAt")

    try:
        created = datetime.fromisoformat(latest["createdAt"].replace("Z", "+00:00"))
        rec["age_days"] = round((datetime.now(timezone.utc) - created).total_seconds() / 86400, 2)
    except Exception:
        rec["age_days"] = None

    if latest.get("status") != "completed":
        rec["class"] = "IN_PROGRESS"
        return rec

    concl = latest.get("conclusion")
    if concl != "success":
        rec["class"] = "RED_NOW"
        rec["recovered_since"] = None
        return rec

    # Green — now look at the steps, which is the whole point.
    steps = run_steps(repo, latest["databaseId"])
    cls, detail = classify_green(steps, rec.get("age_days"), stale_days)
    rec["class"] = cls
    rec.update(detail)
    return rec


def classify_green(steps: list[dict], age_days: float | None,
                   stale_days: int) -> tuple[str, dict]:
    """Classify a run whose job verdict was `success`, using its steps.

    Pure, so it can be tested without the network.

    The naive rule -- "a substantive step was skipped, therefore broken" --
    produces 30 false positives in this repo, because mode-dispatch workflows
    skip their unused branches by design. `alpha-engine-live` writes
    `mode=full-cycle` on cron, so `Generate new picks` (gated on
    `generate-only`) skips correctly while 17 other steps run. Likewise
    `validation-gates` only runs its informational gate on non-push events.

    Two conditions must BOTH hold for a real defect:
      1. not one substantive step succeeded, and
      2. the run contains no explicit no-work acknowledgement.
    """
    skipped = [s["name"] for s in steps
               if s.get("conclusion") == "skipped" and is_substantive(s.get("name") or "")]
    ran = [s["name"] for s in steps
           if s.get("conclusion") == "success" and is_substantive(s.get("name") or "")]
    tolerated = [s["name"] for s in steps if s.get("conclusion") == "failure"]
    no_work = [s["name"] for s in steps
               if s.get("conclusion") == "success"
               and any(k in (s.get("name") or "").lower() for k in NO_WORK)]
    detail = {"n_steps": len(steps), "skipped_substantive": skipped,
              "substantive_ran": len(ran), "failed_but_tolerated": tolerated,
              "explicit_no_work_step": no_work}

    if skipped and not ran:
        # `ml-model-autotraining` checks `needs_training`, finds false, skips
        # every training step and runs "Skip notification". Designed, not broken.
        return ("GREEN_NO_WORK_OK" if no_work else "GREEN_BUT_SKIPPED"), detail
    if skipped:
        return "GREEN_PARTIAL", detail
    if tolerated:
        return "GREEN_BUT_TOLERATED", detail
    if age_days is not None and age_days > stale_days:
        return "DEAD", detail
    return "GREEN_CLEAN", detail


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default="eltonaguiar/findtorontoevents_antigravity.ca")
    ap.add_argument("--out", default="reports/gha_step_audit_2026-12-01.json")
    ap.add_argument("--md", default="research/GHA_STEP_AUDIT_2026-12-01.md")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--stale-days", type=int, default=14)
    args = ap.parse_args()

    print(f"listing workflows for {args.repo} ...", flush=True)
    try:
        wfs = list_workflows(args.repo)
    except RateLimited as e:
        print(f"\nABORT: GitHub API rate limit exhausted: {e}", file=sys.stderr)
        print("No report written. Re-run after the quota resets "
              "(`gh api rate_limit --jq '.rate.reset'`).", file=sys.stderr)
        return 2
    print(f"  {len(wfs)} workflows", flush=True)

    def one(wf):
        runs = recent_runs(args.repo, wf)
        return classify(wf, runs, args.repo, args.stale_days)

    rows: list[dict] = []
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            for i, rec in enumerate(ex.map(one, wfs), 1):
                rows.append(rec)
                if i % 50 == 0:
                    print(f"  {i}/{len(wfs)}", flush=True)
    except RateLimited as e:
        print(f"\nABORT: GitHub API rate limit exhausted: {e}", file=sys.stderr)
        print("No report written. A rate-limited run reports every workflow as NO_RUNS, "
              "which would be a false audit. Re-run after the quota resets "
              "(`gh api rate_limit --jq '.rate.reset'`).", file=sys.stderr)
        return 2

    counts: dict[str, int] = {}
    for r in rows:
        counts[r["class"]] = counts.get(r["class"], 0) + 1

    result = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": args.repo,
        "n_workflows": len(wfs),
        "counts": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
        "stale_days": args.stale_days,
        "rows": sorted(rows, key=lambda r: (r["class"], r.get("name") or "")),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=1))
    Path(args.md).parent.mkdir(parents=True, exist_ok=True)
    Path(args.md).write_text(render(result))
    print(json.dumps(result["counts"], indent=1))
    print(f"wrote {args.out} and {args.md}")
    return 0


def render(r: dict) -> str:
    c = r["counts"]
    md = [
        "# GitHub Actions audit by step conclusion", "",
        f"Generated {r['generated_utc']} · `{r['repo']}` · {r['n_workflows']} workflows", "",
        "## Why this exists", "",
        "I classified `deploy-riseoftheclaw.yml` as structurally broken from its job verdict. "
        "It was green. A job-level `conclusion` hides two failures that matter, and this "
        "audit looks for both:", "",
        "1. **A green job whose real work never ran** — a step guarded by "
        "`if: secrets.X != ''` is `skipped` when the secret is missing, and the job still "
        "passes. The workflow is a no-op that looks healthy.",
        "2. **A green job that tolerated a failure** — `continue-on-error: true` turns a "
        "failing step into a passing job.", "",
        "## Counts", "", "| class | workflows |", "|---|---|",
    ]
    for k, v in c.items():
        md.append(f"| `{k}` | {v} |")
    md.append("")

    def section(cls: str, title: str, note: str) -> list[str]:
        rows = [x for x in r["rows"] if x["class"] == cls]
        if not rows:
            return []
        out = [f"## {title} ({len(rows)})", "", note, ""]
        if cls == "RED_NOW":
            out += ["| workflow | age (d) | latest run |", "|---|---|---|"]
            for x in rows:
                out.append(f"| `{x['path']}` | {x.get('age_days')} | {x.get('latest_run_id')} |")
        elif cls == "GREEN_BUT_SKIPPED":
            out += ["| workflow | steps skipped | nothing ran |", "|---|---|---|"]
            for x in rows:
                out.append(f"| `{x['path']}` | {', '.join(x.get('skipped_substantive') or [])[:110]} | yes |")
        elif cls == "GREEN_NO_WORK_OK":
            out += ["| workflow | skipped | acknowledgement step |", "|---|---|---|"]
            for x in rows:
                out.append(f"| `{x['path']}` | {', '.join(x.get('skipped_substantive') or [])[:90]} | "
                           f"{', '.join(x.get('explicit_no_work_step') or [])[:40]} |")
        elif cls == "GREEN_PARTIAL":
            out += ["| workflow | ran | skipped (conditional) |", "|---|---|---|"]
            for x in rows:
                out.append(f"| `{x['path']}` | {x.get('substantive_ran')} step(s) | "
                           f"{', '.join(x.get('skipped_substantive') or [])[:100]} |")
        elif cls == "GREEN_BUT_TOLERATED":
            out += ["| workflow | step that failed but the job passed |", "|---|---|"]
            for x in rows:
                out.append(f"| `{x['path']}` | {', '.join(x.get('failed_but_tolerated') or [])[:120]} |")
        elif cls == "DEAD":
            out += ["| workflow | last run (days ago) |", "|---|---|"]
            for x in rows:
                out.append(f"| `{x['path']}` | {x.get('age_days')} |")
        elif cls == "NO_RUNS":
            out += [f"- `{x['path']}`" for x in rows]
        return out + [""]

    md += section("RED_NOW", "Red now", "Latest run failed. These are the ones that need work.")
    md += section("DISABLED", "Disabled in the repo",
                  "`state: disabled_manually`. Their old failures are history, not live bugs — "
                  "check whether an active workflow covers the same job before re-enabling.")
    md += section("GREEN_BUT_SKIPPED", "Green silent no-op: nothing ran and nothing said so",
                  "The job passed because the work never ran, and the run contains no step "
                  "acknowledging that. Treat as broken.")
    md += section("GREEN_NO_WORK_OK", "Green, explicit no-work path",
                  "Nothing substantive ran, but the run took a designed no-work branch "
                  "(e.g. `needs_training=false` -> \"Skip notification\"). Correct behaviour; "
                  "listed so the audit cannot be accused of hiding it.")
    md += section("GREEN_PARTIAL", "Green, some steps skipped by a condition",
                  "Informational. Mode-dispatch workflows skip branches on purpose — "
                  "`alpha-engine-live` sets `mode=full-cycle` on cron, so its "
                  "`generate-only` step skips correctly. Not a bug unless the step "
                  "that SHOULD have run is in this list.")
    md += section("GREEN_BUT_TOLERATED", "Green but a step failed and was tolerated",
                  "`continue-on-error` masked a real failure. Check whether that is intended.")
    md += section("DEAD", f"No run in {r['stale_days']} days",
                  "Scheduled but not firing, or the schedule was removed.")
    md += section("NO_RUNS", "Never run", "Declared but never executed.")
    return "\n".join(md)


if __name__ == "__main__":
    raise SystemExit(main())
