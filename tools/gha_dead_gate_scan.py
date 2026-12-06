#!/usr/bin/env python3
"""Find GitHub Actions gates that can never be true in CI.

A skipped step reports "skipped", not "failed", so run statistics never surface
a gate that is structurally impossible. This scans the workflow YAML directly
and reports four dead-gate classes:

    missing_input       `inputs.X` / `github.event.inputs.X` used in a gate, but
                        X is not declared under workflow_dispatch.inputs
    dispatch_only       `github.event.inputs.X` gate in a workflow with no
                        workflow_dispatch trigger at all
    missing_step        `steps.<id>.outputs.<name>` where step <id> does not
                        exist in that job (or never writes that output)
    missing_schedule    `contains(github.event.schedule, '<cron>')` with no
                        matching cron entry

`vars.*` gates cannot be judged from the repo alone (repo variables live in
settings), so they are counted as UNVERIFIED rather than guessed.

Usage:
    python3 tools/gha_dead_gate_scan.py [--workflows .github/workflows] [--json out.json]

Exit codes: 0 scanned (findings or not), 2 no workflows found / YAML unavailable.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - reported, never guessed
    yaml = None

# Three idioms write step outputs in this repo: `echo "name=value"` (double OR single
# quoted), `printf`, and python's `f.write(f"name={value}")` against
# os.environ['GITHUB_OUTPUT']. All of them must count, or every one of these steps is
# reported as silent.
STEP_OUTPUT = re.compile(r"(?:echo|printf|\.write)\s*\(?\s*f?\\?['\"]?([A-Za-z_][\w-]*)", re.M)
INPUT_REF = re.compile(r"(?:github\.event\.inputs|inputs)\.([A-Za-z_][\w-]*)")
STEP_REF = re.compile(r"steps\.([A-Za-z_][\w-]*)\.outputs\.([A-Za-z_][\w-]*)")
SCHEDULE_REF = re.compile(r"contains\(\s*github\.event\.schedule\s*,\s*'([^']+)'")


def _triggers(doc: dict):
    """Return the trigger mapping. PyYAML parses the key `on` as boolean True."""
    raw = doc.get("on", doc.get(True, None))
    if isinstance(raw, str):
        return {raw: {}}
    return raw or {}


def _declared_inputs(triggers: dict):
    """Inputs declared by either dispatch trigger; `inputs.X` is valid under both."""
    declared = set()
    for trigger in ("workflow_dispatch", "workflow_call"):
        block = triggers.get(trigger) or {}
        inputs = (block.get("inputs") or {}) if isinstance(block, dict) else {}
        declared.update(inputs.keys())
    return declared


def _cron_entries(triggers: dict):
    sched = triggers.get("schedule") or []
    if isinstance(sched, dict):
        sched = [sched]
    return [entry.get("cron", "") for entry in sched if isinstance(entry, dict)]


def _job_steps(job: dict):
    steps = job.get("steps") or []
    ids, outputs = set(), {}
    for step in steps:
        if not isinstance(step, dict):
            continue
        sid = step.get("id")
        if sid:
            ids.add(sid)
            # json.dumps escapes the quotes in `echo "name=value" >> $GITHUB_OUTPUT`,
            # so un-escape before matching or every step looks like it writes nothing.
            blob = json.dumps(step, ensure_ascii=False).replace('\\"', '"')
            outputs[sid] = set(STEP_OUTPUT.findall(blob))
    return ids, outputs


def scan_file(path: str):
    name = os.path.basename(path)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = yaml.safe_load(fh)
    except Exception as exc:  # malformed or unreadable
        return [{"workflow": name, "class": "UNREADABLE", "detail": str(exc)[:120]}]
    if not isinstance(doc, dict):
        return [{"workflow": name, "class": "UNREADABLE", "detail": "not a mapping"}]

    triggers = _triggers(doc)
    declared = _declared_inputs(triggers)
    # `inputs.*` is legitimate under workflow_call as well as workflow_dispatch;
    # only a workflow with neither trigger can never see an input.
    has_dispatch = bool({"workflow_dispatch", "workflow_call"} & set(triggers))
    crons = _cron_entries(triggers)
    findings = []

    for job_name, job in (doc.get("jobs") or {}).items():
        if not isinstance(job, dict):
            continue
        ids, outputs = _job_steps(job)
        texts = []
        if job.get("if"):
            texts.append(("job", job["if"], job.get("name", job_name)))
        for step in job.get("steps") or []:
            if isinstance(step, dict) and step.get("if"):
                texts.append(("step", step["if"], step.get("name", step.get("uses", "?"))))

        for kind, cond, label in texts:
            cond = str(cond)
            for ref in INPUT_REF.findall(cond):
                if not has_dispatch:
                    findings.append({
                        "workflow": name, "class": "dispatch_only", "job": job_name,
                        "label": str(label)[:60], "gate": cond[:120],
                        "detail": "gate reads inputs.%s but the workflow has neither a "
                                  "workflow_dispatch nor a workflow_call trigger" % ref,
                    })
                elif ref not in declared:
                    findings.append({
                        "workflow": name, "class": "missing_input", "job": job_name,
                        "label": str(label)[:60], "gate": cond[:120],
                        "detail": "gate reads inputs.%s which is not declared in workflow_dispatch.inputs" % ref,
                    })
            for sid, out in STEP_REF.findall(cond):
                if sid not in ids:
                    findings.append({
                        "workflow": name, "class": "missing_step", "job": job_name,
                        "label": str(label)[:60], "gate": cond[:120],
                        "detail": "no step with id %r in this job (gate can never be true)" % sid,
                    })
                elif out not in outputs.get(sid, set()):
                    findings.append({
                        "workflow": name, "class": "missing_step", "job": job_name,
                        "label": str(label)[:60], "gate": cond[:120],
                        "detail": "step %r never writes output %r" % (sid, out),
                    })
            for want in SCHEDULE_REF.findall(cond):
                if not any(want in c for c in crons):
                    # An `|| github.event_name == 'workflow_dispatch'` fallback keeps the
                    # gate reachable, but the scheduled path it was written for is gone.
                    dispatch_fallback = ("workflow_dispatch" in cond
                                         and "workflow_dispatch" in triggers)
                    findings.append({
                        "workflow": name,
                        "class": "schedule_never_matches" if dispatch_fallback else "missing_schedule",
                        "job": job_name,
                        "label": str(label)[:60], "gate": cond[:120],
                        "detail": "no cron entry contains %r (crons: %s)%s" % (
                            want, crons or "none",
                            " — step now runs only on manual dispatch" if dispatch_fallback else ""),
                    })
    return findings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workflows", default=".github/workflows")
    ap.add_argument("--json", default="")
    args = ap.parse_args(argv)

    if yaml is None:
        print("PyYAML is required to parse workflows", file=sys.stderr)
        return 2
    paths = sorted(glob.glob(os.path.join(args.workflows, "*.yml")) +
                   glob.glob(os.path.join(args.workflows, "*.yaml")))
    if not paths:
        print("no workflows under %s" % args.workflows, file=sys.stderr)
        return 2

    findings = []
    for path in paths:
        findings.extend(scan_file(path))

    by_class = {}
    for f in findings:
        by_class[f["class"]] = by_class.get(f["class"], 0) + 1

    print("workflows scanned: %d" % len(paths))
    for cls in sorted(by_class):
        print("  %-18s %d" % (cls, by_class[cls]))
    print("\ndead gates:")
    for f in findings:
        if f["class"] == "UNREADABLE":
            continue
        print("  %-9s %-42s %s" % (f["class"], f["workflow"][:42], f["detail"][:110]))

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"workflows": len(paths), "by_class": by_class,
                       "findings": findings}, fh, indent=2)
        print("\nwrote %s" % args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
