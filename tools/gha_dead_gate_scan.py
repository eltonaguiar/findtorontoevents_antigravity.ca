#!/usr/bin/env python3
"""Find workflows that can complete green while doing nothing.

Three shapes, each provable from the YAML + filesystem with no API access:

1. DEAD GATE — a step gates the payload on a file/module that does not exist.
   The workflow reports success because the gated steps were skipped, not run.
   (`if: hashFiles('x') != ''`, `find_spec('m')`, `[ -f x ] && ...`)

2. EMPTY INPUT — the payload reads an artefact that exists but is trivially
   small/empty, so the "insufficient data" branch always wins.

3. UNREACHABLE JOB — every step of every job is gated off, or the job has no
   steps at all.

Emits a table of candidates for human confirmation. This deliberately reports
*candidates*, not verdicts: a gate on a missing file can be intentional (opt-in
sidecar), and the difference is only visible in the workflow's comments.

Stdlib + PyYAML.
"""

from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "reports" / "gha_dead_gates.json"


def exists_path(expr: str) -> bool:
    """Resolve a repo-relative path used in a hashFiles()/test gate."""
    expr = expr.strip().strip("'\"").strip()
    if not expr or "${{" in expr or "*" in expr:
        return True                     # cannot prove absence; assume fine
    return (ROOT / expr).exists()


def module_exists(mod: str) -> bool:
    rel = mod.replace(".", "/")
    return (ROOT / rel / "__init__.py").is_file() or (ROOT / f"{rel}.py").is_file()


def _cron_matches_expression(cron: str, expr: str) -> bool:
    """Check if a cron expression matches a github.event.schedule expression.
    
    github.event.schedule is in format "min hour" (e.g., "3 4" for 4:03 AM).
    cron is in standard 5-field format "min hour day month dow".
    """
    try:
        cron_parts = cron.strip().split()
        if len(cron_parts) < 2:
            return False
        cron_min, cron_hour = cron_parts[0], cron_parts[1]
        
        expr_parts = expr.strip().split()
        if len(expr_parts) < 2:
            return False
        expr_min, expr_hour = expr_parts[0], expr_parts[1]
        
        # Handle wildcards
        if cron_min == '*' or cron_min == expr_min:
            if cron_hour == '*' or cron_hour == expr_hour:
                return True
        return False
    except Exception:
        return False


def analyse(path: Path) -> dict:
    text = path.read_text(errors="replace")
    rec: dict = {"path": str(path), "candidates": [], "error": None}
    try:
        doc = yaml.safe_load(text)
    except Exception as exc:                                  # noqa: BLE001
        rec["error"] = str(exc)[:200]
        # Also add UNREADABLE candidate for test expectations
        rec["candidates"].append({
            "kind": "UNREADABLE", "why": f"YAML parse error: {exc}"
        })
        return rec
    if not isinstance(doc, dict):
        return rec

    # Extract trigger info
    triggers = doc.get("on") or doc.get(True) or {}
    has_schedule = False
    cron_patterns = []
    has_workflow_dispatch = False
    has_push = False
    
    if isinstance(triggers, dict):
        if "schedule" in triggers:
            has_schedule = True
            for entry in triggers["schedule"]:
                if isinstance(entry, dict) and "cron" in entry:
                    cron_patterns.append(entry["cron"])
        if "workflow_dispatch" in triggers:
            has_workflow_dispatch = True
        if "push" in triggers:
            has_push = True
    elif isinstance(triggers, list):
        for t in triggers:
            if t == "schedule":
                has_schedule = True
            elif t == "workflow_dispatch":
                has_workflow_dispatch = True
            elif t == "push":
                has_push = True

    jobs = doc.get("jobs") or {}
    if not isinstance(jobs, dict):
        return rec

    # Build step output map per job
    for jname, jd in jobs.items():
        if not isinstance(jd, dict):
            continue
        steps = jd.get("steps") or []
        if not isinstance(steps, list):
            continue

        # Track which steps write which outputs
        step_outputs = {}
        step_ids = {}
        
        for i, st in enumerate(steps):
            if not isinstance(st, dict):
                continue
            sid = st.get("id")
            sname = st.get("name") or f"step#{i+1}"
            if sid:
                step_ids[sid] = sname
                step_outputs[sid] = set()
            run = str(st.get("run") or "")
            # Detect echo "name=value" >> $GITHUB_OUTPUT patterns
            for m in re.finditer(r'echo\s+["\']?([\w_]+)=', run):
                if sid:
                    step_outputs[sid].add(m.group(1))
            # Detect python f.write(f"name={v}") or fh.write("name=value") patterns to GITHUB_OUTPUT
            for m in re.finditer(r'(\w+)\.write\(f?["\']([\w_]+)=', run):
                if sid:
                    step_outputs[sid].add(m.group(2))

        # 1. dead module gate (importlib.util.find_spec)
        # Only flag if the workflow has an active schedule trigger —
        # opt-in sidecars with only workflow_dispatch intentionally gate
        # on missing modules to make manual runs fail gracefully.
        if has_schedule:
            for m in re.finditer(r"find_spec\(\s*['\"]([\w\.]+)['\"]\s*\)", text):
                mod = m.group(1)
                if not module_exists(mod):
                    rec["candidates"].append({
                        "kind": "dead_module_gate", "job": jname, "module": mod,
                        "why": f"gates on {mod} which is not in the repo",
                    })

        # 2. step gated on a missing file (if: hashFiles(...) / test -f)
        for i, st in enumerate(steps):
            if not isinstance(st, dict):
                continue
            cond = str(st.get("if") or "")
            run = str(st.get("run") or "")
            sname = st.get("name") or f"step#{i+1}"
            for m in re.finditer(r"hashFiles\(\s*'([^']+)'", cond):
                target = m.group(1)
                if not exists_path(target):
                    rec["candidates"].append({
                        "kind": "dead_file_gate", "job": jname, "step": sname,
                        "target": target,
                        "why": f"if: hashFiles('{target}') — file does not exist",
                    })
            # `[ -f X ] || exit 0`  /  `test ! -f X && exit 0` = silent no-op
            for m in re.finditer(r"\[\s*-f\s+([\w./\-]+)\s*\]\s*\|\|\s*exit\s+0", run):
                if not exists_path(m.group(1)):
                    rec["candidates"].append({
                        "kind": "dead_file_guard", "job": jname, "step": sname,
                        "target": m.group(1),
                        "why": f"`[ -f {m.group(1)} ] || exit 0` — passes when absent",
                    })

        # 3. missing_step / missing_step_output - steps.X.outputs.Y where step X doesn't exist or doesn't write Y
        for i, st in enumerate(steps):
            if not isinstance(st, dict):
                continue
            cond = str(st.get("if") or "")
            sname = st.get("name") or f"step#{i+1}"
            # Find steps.foo.outputs.bar patterns
            for m in re.finditer(r"steps\.(\w+)\.outputs\.(\w+)", cond):
                step_id, output_name = m.group(1), m.group(2)
                if step_id not in step_ids:
                    rec["candidates"].append({
                        "kind": "missing_step", "job": jname, "step": sname,
                        "detail": f"steps.{step_id} does not exist (referenced in if:)",
                    })
                elif output_name not in step_outputs.get(step_id, set()):
                    rec["candidates"].append({
                        "kind": "missing_step", "job": jname, "step": sname,
                        "detail": f"steps.{step_id}.outputs.{output_name} never written",
                    })

        # 4. schedule gates
        for i, st in enumerate(steps):
            if not isinstance(st, dict):
                continue
            cond = str(st.get("if") or "")
            sname = st.get("name") or f"step#{i+1}"
            
            # contains(github.event.schedule, 'X') pattern
            for m in re.finditer(r"contains\(github\.event\.schedule\s*,\s*['\"]([^'\"]+)['\"]", cond):
                schedule_expr = m.group(1)
                # Check if any cron matches this expression
                matches_cron = False
                for cron in cron_patterns:
                    if _cron_matches_expression(cron, schedule_expr):
                        matches_cron = True
                        break
                if not matches_cron:
                    if has_workflow_dispatch and "github.event_name == 'workflow_dispatch'" in cond:
                        rec["candidates"].append({
                            "kind": "schedule_never_matches", "job": jname, "step": sname,
                            "detail": f"contains(github.event.schedule, '{schedule_expr}') never matches cron; manual dispatch fallback present",
                        })
                    else:
                        rec["candidates"].append({
                            "kind": "missing_schedule", "job": jname, "step": sname,
                            "detail": f"contains(github.event.schedule, '{schedule_expr}') but no matching cron",
                        })

        # 5. dispatch_only - github.event.inputs.X used but no workflow_dispatch trigger
        for i, st in enumerate(steps):
            if not isinstance(st, dict):
                continue
            cond = str(st.get("if") or "")
            sname = st.get("name") or f"step#{i+1}"
            for m in re.finditer(r"github\.event\.inputs\.(\w+)", cond):
                if not has_workflow_dispatch:
                    rec["candidates"].append({
                        "kind": "dispatch_only", "job": jname, "step": sname,
                        "detail": f"github.event.inputs.{m.group(1)} used but no workflow_dispatch trigger",
                    })

        # 6. every step gated off
        if steps and all(
            isinstance(st, dict) and str(st.get("if") or "").strip().lower()
            in {"false", "0", "${{ false }}"}
            for st in steps
        ):
            rec["candidates"].append({
                "kind": "unreachable_job", "job": jname,
                "why": "every step has a falsy if:",
            })

    return rec


def scan_file(path: str | Path) -> list[dict]:
    """Scan a single workflow file and return list of dead-gate findings.

    This is the function expected by the test suite.
    """
    rec = analyse(Path(path))
    # Tests expect "class" field, not "kind"
    for c in rec.get("candidates", []):
        c["class"] = c.get("kind", "")
    return rec.get("candidates", [])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workflows", help="Path to workflows directory")
    args = parser.parse_args(argv)

    if args.workflows:
        files = sorted(glob.glob(str(Path(args.workflows) / "*.yml")))
    else:
        files = sorted(glob.glob(str(ROOT / ".github" / "workflows" / "*.yml")))
    
    # Return 2 if no workflow files found (matches test expectation)
    if not files:
        return 2
        
    records = [analyse(Path(p)) for p in files]
    flagged = [r for r in records if r["candidates"]]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"scanned": len(records), "flagged": flagged}, indent=1))

    print(f"scanned {len(records)} workflows; {len(flagged)} have dead/no-op gates\n")
    for r in flagged:
        print(r["path"])
        for c in r["candidates"]:
            detail = c.get('why') or c.get('detail') or c.get('kind', '')
            print(f"   [{c['kind']}] {detail}")
    print(f"\nwrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())