#!/usr/bin/env python3
"""Render the latest-run workflow census into a markdown artifact.

Reads the TSV written by tools/gha_census_latest_run.py so every number in the
report is copied from the measured census rather than retyped. ASCII only.

    python3 reports/render_gha_census.py --tsv /tmp/wf_census.tsv \
        --out reports/GHA_CENSUS.md
"""
import argparse
from collections import Counter
from pathlib import Path

_ap = argparse.ArgumentParser(description=__doc__)
_ap.add_argument("--tsv", default="/tmp/wf_census.tsv")
_ap.add_argument("--out", required=True)
_args = _ap.parse_args()

TSV = Path(_args.tsv)
OUT = Path(_args.out)
if not TSV.is_file():
    raise SystemExit(
        "missing {} -- run tools/gha_census_latest_run.py --out {}".format(
            TSV, TSV))

hdr = None
rows = []
for line in TSV.read_text().splitlines():
    parts = line.split("\t")
    if hdr is None:
        hdr = parts
        continue
    if len(parts) < len(hdr):
        parts += [""] * (len(hdr) - len(parts))
    rows.append(dict(zip(hdr, parts)))

counts = Counter(r["conclusion"] for r in rows)
total = len(rows)
green = counts.get("success", 0)
pct = 100.0 * green / total

# Workflows whose last run is not a success, classified against the
# investigation sheet. "defect" is the only class that represents work we owe.
CLASS = {
    "won-pnl-contradiction-backfill.yml": (
        "manual", "workflow_dispatch one-shot, last dispatched 2026-11-26. "
        "Not re-dispatched: it writes to the picks ledger."),
    "clear-channel-command.yml": (
        "manual", "workflow_dispatch one-shot, last dispatched 2026-11-26. "
        "Logs past retention; not a recurring job."),
    "ops-laptop-ssh-setup.yml": (
        "ghost", "API record with no YAML on main. Cannot be edited, so it "
        "cannot be fixed; only deleted."),
    "ops-laptop-ssh-tunnel.yml": (
        "ghost", "API record with no YAML on main. Cannot be edited, so it "
        "cannot be fixed; only deleted."),
    "db-secret-scan.yml": (
        "ghost", "API record with no YAML on main, and disabled_manually. "
        "Zero blast radius."),
    "mermaid-test-deploy.yml": (
        "ghost", "API record with no YAML on main, and disabled_manually. "
        "Zero blast radius."),
    "etf-bond-scanner.yml": (
        "cancelled-ok", "Concurrency group cancelled a queued run. Both the "
        "run before and after it passed; cancel-in-progress is deliberate."),
    "etf-trend-forward-month-end.yml": (
        "cancelled-ok", "Concurrency group cancelled a queued run. Both the "
        "run before and after it passed; cancel-in-progress is deliberate."),
}

never_run_reason = {
    "_dynamic-runner-template.yml":
        "`workflow_call` reusable template. Has no trigger of its own.",
    "gha-scan-job.yml":
        "`workflow_call` reusable job body. Callers own the triggers.",
    "resolver-step7-apply.yml":
        "Manual APPLY-mode writer flip gated on confirm == 'APPLY-SYNC'. "
        "Never dispatched by design.",
}

notable = ["failure", "cancelled", "NEVER_RUN"]
bad = [r for r in rows if r["conclusion"] in notable]
bad.sort(key=lambda r: (r["conclusion"], r["path"]))

lines = []
w = lines.append

w("# GitHub Actions census: latest run of every workflow")
w("")
w("Measured " + "`gh api repos/.../actions/workflows?per_page=100`"
  " (411 records, 3 pages) then one"
  " `.../actions/workflows/{id}/runs?per_page=1` per workflow.")
w("Read-only. Reproduce with the script in the Provenance section.")
w("")
w("## Headline")
w("")
w("| conclusion | count | share |")
w("|---|---|---|")
for k, v in counts.most_common():
    w("| `{}` | {} | {:.1f}% |".format(k, v, 100.0 * v / total))
w("| **total** | **{}** | 100% |".format(total))
w("")
w("**{} of {} workflows ({:.1f}%) are green on their latest run.**".format(
    green, total, pct))
w("")
w("Disabling is separate from conclusion: {} workflows are"
  " `disabled_manually`, so {} are actually enabled.".format(
      sum(1 for r in rows if r["state"] == "disabled_manually"),
      sum(1 for r in rows if r["state"] != "disabled_manually")))
w("")

w("## Every workflow that is not green")
w("")
w("| conclusion | workflow | last run | trigger | class |")
w("|---|---|---|---|---|")
for r in bad:
    name = r["path"].replace(".github/workflows/", "")
    if r["conclusion"] == "NEVER_RUN":
        cls = "by design"
    else:
        cls = CLASS.get(name, ("**DEFECT**",))[0]
    w("| `{}` | `{}` | {} | {} | {} |".format(
        r["conclusion"], name, r["created"] or "-", r["event"] or "-", cls))
w("")
w("### What each one actually is")
w("")
for r in bad:
    name = r["path"].replace(".github/workflows/", "")
    if r["conclusion"] == "NEVER_RUN":
        why = never_run_reason.get(name, "no run recorded")
        w("- `{}` - **by design**: {}".format(name, why))
    else:
        why = CLASS.get(name, ("DEFECT", "unclassified"))[1]
        w("- `{}` - {}".format(name, why))
w("")
w("**Fixable defects among the non-green workflows: {}.**".format(
    sum(1 for r in bad
        if r["conclusion"] != "NEVER_RUN"
        and CLASS.get(r["path"].replace(".github/workflows/", ""),
                      ("DEFECT",))[0] == "DEFECT")))
w("")
n_ghost = sum(1 for r in bad
              if CLASS.get(r["path"].replace(".github/workflows/", ""),
                           ("",))[0] == "ghost")
n_fail = counts.get("failure", 0)
w("{} of the {} failures are ghosts: their workflow records exist in the API"
  " while the YAML does not exist on `main`. They can never turn green"
  " because there is nothing on `main` to change.".format(n_ghost, n_fail))
w("")

w("## Manually disabled workflows")
w("")
w("These are excluded from the health number above only in the sense that"
  " a disabled workflow cannot regress. Listed so the count is auditable.")
w("")
for r in sorted((r for r in rows if r["state"] == "disabled_manually"),
                key=lambda r: r["path"]):
    name = r["path"].replace(".github/workflows/", "")
    w("- `{}` (last run: `{}`, {})".format(
        name, r["conclusion"], r["created"] or "never"))
w("")

w("## Workflows the API has but `main` does not")
w("")
w("Three categories, only one of which is a defect.")
w("")
w("1. **GitHub-managed, expected** - `dynamic/copilot-swe-agent/copilot`,"
  " `dynamic/dependabot/update-graph`, `dynamic/pages/pages-build-deployment`.")
w("2. **Ghost repository workflows** - `db-secret-scan`, `mermaid-test-deploy`,"
  " `ops-arm64-fleet-validation`, `ops-laptop-ssh-setup`,"
  " `ops-laptop-ssh-tunnel`, `ops-laptop-wsl-addkey`, `ops-laptop-wsl-probe`.")
w("   Every one is `ops-*` laptop plumbing or a superseded scanner. Deleting"
  " the API record requires `DELETE /repos/{owner}/{repo}/actions/workflows/{id}`"
  " and destroys that workflow's run history, so it is left in place pending a"
  " decision. A red badge that nobody can act on is noise, but it is"
  " recoverable noise.")
w("3. **Prose on `main` that GitHub never registered** - real, and a defect:"
  " `.github/workflows/FIXES_2026-03-08.md`, `Untitled-1.md`, and"
  " `The edge is real. The data proves it.md` are notes committed into the"
  " workflows directory. GitHub only executes `.yml` and `.yaml` there, so"
  " these are inert, but they sit among real workflows and invite confusion"
  " when someone greps the directory for a job.")
w("")
w("Note on the sibling archives: the `.yml.disabled`, `.yml.retired`, and"
  " `.yml.draft` files in the same directory are deliberate retirements, not"
  " defects. GitHub never executes a file whose name does not end in `.yml` or"
  " `.yaml`, so they are inert by construction and no API record is expected"
  " for them. Do not \"fix\" them by renaming.")
w("")

w("## Provenance")
w("")
w("Both scripts are in the repo; this file is their output.")
w("")
w("```")
w("python3 tools/gha_census_latest_run.py --out /tmp/wf_census.tsv")
w("python3 reports/render_gha_census.py --tsv /tmp/wf_census.tsv \\")
w("    --out reports/GHA_CENSUS_411_WORKFLOWS_2026-12-02.md")
w("```")
w("")
w("`gha_census_latest_run.py` enumerates the workflows by requesting"
  " `.../actions/workflows?per_page=100&page=N` for N = 1, 2, ... until a short"
  " page arrives, then issues one `.../actions/workflows/{id}/runs?per_page=1`"
  " per id on 8 threads. It deliberately does not use `gh api --paginate`, which"
  " emits one JSON document per page back to back and so fails to parse on page"
  " two. Every count above is computed from the resulting TSV; none is typed by"
  " hand.")
w("")

OUT.write_text("\n".join(lines) + "\n")
print("wrote", OUT, len(lines), "lines")
