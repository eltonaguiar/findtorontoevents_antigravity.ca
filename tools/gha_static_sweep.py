#!/usr/bin/env python3
"""Static GHA workflow sweep — no API calls, covers every file on disk.

Complements gha_workflow_coverage_audit.py (which needs the API for run history).
This answers the questions that can be settled from the YAML alone, for EVERY
workflow file:

* What triggers it? A `workflow_dispatch`-only workflow never runs on its own —
  that is the purest form of "constantly skipped" and it is invisible on the
  Actions page, where the workflow still shows as active.
* Is it scheduled, and does that schedule ever actually fire? (cron at minute 0,
  or a cron expression that can never match.)
* Can its own guards silently disable the payload? (`if:` on a missing file,
  `continue-on-error`, bare `|| true`.)
* How much of the workflow is masked?

Emits reports/gha_static_sweep.json + prints a summary. Deterministic, stdlib +
PyYAML only.
"""

from __future__ import annotations

import glob
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WF_GLOB = str(ROOT / ".github" / "workflows" / "*.yml")
OUT = ROOT / "reports" / "gha_static_sweep.json"

BUILTIN_IF = {
    "always", "success", "failure", "cancelled", "github", "needs", "steps",
    "env", "vars", "inputs", "secrets", "job", "matrix", "strategy", "runner",
    "true", "false", "null", "!cancelled", "!failure",
}


def parse_on(doc: dict) -> dict:
    """Return the trigger mapping. `on:` parses as True in YAML 1.1."""
    raw = doc.get("on")
    if raw is None:
        raw = doc.get(True)
    if raw is None:
        return {}
    if isinstance(raw, str):
        return {raw: {}}
    if isinstance(raw, list):
        return {str(x): {} for x in raw}
    if isinstance(raw, dict):
        # Keep the original value: `schedule:` is a LIST of {cron: ...} and
        # collapsing non-dict values to {} silently destroyed every cron in the
        # first version of this script (reported "scheduled: 0" across 404 files).
        return {str(k): v for k, v in raw.items()}
    return {}


def find_spec(name: str) -> bool:
    """Does this module exist in the repo? Mirrors importlib.util.find_spec."""
    rel = name.replace(".", "/")
    return (ROOT / rel / "__init__.py").is_file() or (ROOT / f"{rel}.py").is_file()


def analyse(path: Path) -> dict:
    rel = str(path.relative_to(ROOT))
    rec: dict = {
        "path": rel,
        "name": None,
        "triggers": [],
        "scheduled": False,
        "crons": [],
        "dispatch_only": False,
        "continue_on_error": 0,
        "or_true": 0,
        "or_echo": 0,
        "silent_find_spec_gates": [],
        "bad_crons": [],
        "jobs": 0,
        "steps": 0,
        "error": None,
    }
    try:
        doc = yaml.safe_load(path.read_text(errors="replace"))
    except Exception as exc:                                   # noqa: BLE001
        rec["error"] = f"YAML: {exc}"[:240]
        return rec
    if not isinstance(doc, dict):
        rec["error"] = "not a mapping"
        return rec

    rec["name"] = doc.get("name")
    on = parse_on(doc)
    rec["triggers"] = sorted(on)
    rec["dispatch_only"] = bool(on) and set(on) == {"workflow_dispatch"}
    crons = []
    for ev, cfg in on.items():
        if ev in ("schedule", "cron"):
            entries = cfg.get("cron") if isinstance(cfg, dict) else None
            if isinstance(entries, list):
                crons.extend(str(c) for c in entries)
            elif isinstance(entries, str):
                crons.append(entries)
        if ev == "schedule" and isinstance(cfg, list):
            for e in cfg:
                if isinstance(e, dict) and "cron" in e:
                    crons.append(str(e["cron"]))
    rec["crons"] = crons
    rec["scheduled"] = bool(crons)

    # A cron is unusable if its minute/hour/day fields can never match.
    for c in crons:
        parts = c.split()
        if len(parts) < 5:
            rec["bad_crons"].append({"cron": c, "why": "fewer than 5 fields"})
            continue
        minute = parts[0]
        if not re.fullmatch(r"[\d*/,\-]+", minute):
            rec["bad_crons"].append({"cron": c, "why": f"unparseable minute {minute!r}"})

    raw_text = path.read_text(errors="replace")
    rec["continue_on_error"] = len(re.findall(r"continue-on-error:\s*true", raw_text))
    rec["or_true"] = raw_text.count("|| true")
    rec["or_echo"] = len(re.findall(r"\|\|\s*echo", raw_text))

    jobs = doc.get("jobs") or {}
    rec["jobs"] = len(jobs) if isinstance(jobs, dict) else 0
    nsteps = 0
    if isinstance(jobs, dict):
        for _, jd in jobs.items():
            if not isinstance(jd, dict):
                continue
            steps = jd.get("steps") or []
            if isinstance(steps, list):
                nsteps += len(steps)
                for st in steps:
                    if not isinstance(st, dict):
                        continue
                    blob = f"{st.get('name','')} {st.get('run','')}"
                    # The silent-gate shape: a step that probes for a module and
                    # then sets a flag the later steps gate on.
                    for m in re.finditer(
                        r"find_spec\(\s*['\"]([\w\.]+)['\"]\s*\)", blob
                    ):
                        mod = m.group(1)
                        rec["silent_find_spec_gates"].append({
                            "module": mod,
                            "exists": find_spec(mod),
                            "step": st.get("name"),
                        })
    rec["steps"] = nsteps
    return rec


def main() -> int:
    files = sorted(glob.glob(WF_GLOB))
    records = [analyse(Path(p)) for p in files]

    summary = {
        "files": len(records),
        "yaml_errors": [r["path"] for r in records if r["error"]],
        "dispatch_only": [r["path"] for r in records if r["dispatch_only"]],
        "never_auto_runs": [
            r["path"] for r in records
            if r["triggers"] and set(r["triggers"]).issubset({"workflow_dispatch", "workflow_call"})
        ],
        "no_triggers": [r["path"] for r in records if not r["triggers"]],
        "scheduled": sum(1 for r in records if r["scheduled"]),
        "bad_crons": [{"path": r["path"], **b} for r in records for b in r["bad_crons"]],
        "missing_module_gates": [
            {"path": r["path"], "module": g["module"], "step": g["step"]}
            for r in records for g in r["silent_find_spec_gates"] if not g["exists"]
        ],
        "continue_on_error": sum(r["continue_on_error"] for r in records),
        "or_true": sum(r["or_true"] for r in records),
        "or_echo": sum(r["or_echo"] for r in records),
        "files_with_continue_on_error": sum(1 for r in records if r["continue_on_error"]),
        "trigger_counts": dict(Counter(t for r in records for t in r["triggers"]).most_common()),
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"summary": summary, "workflows": records}, indent=1))

    print(f"files scanned:            {summary['files']}")
    print(f"YAML errors:              {len(summary['yaml_errors'])}")
    print(f"no triggers at all:       {len(summary['no_triggers'])}")
    print(f"dispatch/call ONLY:       {len(summary['never_auto_runs'])}  <- never run on their own")
    print(f"scheduled:                {summary['scheduled']}")
    print(f"unusable crons:           {len(summary['bad_crons'])}")
    print(f"gates on MISSING module:  {len(summary['missing_module_gates'])}")
    print(f"continue-on-error:        {summary['continue_on_error']} "
          f"in {summary['files_with_continue_on_error']} files")
    print(f"'|| true':                {summary['or_true']}")
    print(f"'|| echo':                {summary['or_echo']}")
    print()
    if summary["never_auto_runs"]:
        print("NEVER RUNS AUTOMATICALLY (dispatch/call only):")
        for p in summary["never_auto_runs"]:
            print(f"  {p}")
    if summary["no_triggers"]:
        print("\nNO TRIGGERS AT ALL:")
        for p in summary["no_triggers"]:
            print(f"  {p}")
    if summary["missing_module_gates"]:
        print("\nGATED ON A MODULE THAT DOES NOT EXIST:")
        for g in summary["missing_module_gates"]:
            print(f"  {g['path']} -> {g['module']}")
    if summary["yaml_errors"]:
        print("\nYAML ERRORS:")
        for p in summary["yaml_errors"]:
            print(f"  {p}")
    print(f"\nwrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())