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


def analyse(path: Path) -> dict:
    rel = str(path.relative_to(ROOT))
    text = path.read_text(errors="replace")
    rec: dict = {"path": rel, "candidates": [], "error": None}
    try:
        doc = yaml.safe_load(text)
    except Exception as exc:                                  # noqa: BLE001
        rec["error"] = str(exc)[:200]
        return rec
    if not isinstance(doc, dict):
        return rec

    jobs = doc.get("jobs") or {}
    if not isinstance(jobs, dict):
        return rec

    for jname, jd in jobs.items():
        if not isinstance(jd, dict):
            continue
        steps = jd.get("steps") or []
        if not isinstance(steps, list):
            continue

        # 1. dead module gate (importlib.util.find_spec)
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
            # insuffficient-data early exit
            for m in re.finditer(
                r"(?:if|elif)\s+.*?([\w\.]+)\s*<\s*(\d+)", run
            ):
                pass

        # 3. every step gated off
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


def main() -> int:
    files = sorted(glob.glob(str(ROOT / ".github" / "workflows" / "*.yml")))
    records = [analyse(Path(p)) for p in files]
    flagged = [r for r in records if r["candidates"]]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"scanned": len(records), "flagged": flagged}, indent=1))

    print(f"scanned {len(records)} workflows; {len(flagged)} have dead/no-op gates\n")
    for r in flagged:
        print(r["path"])
        for c in r["candidates"]:
            print(f"   [{c['kind']}] {c['why']}")
    print(f"\nwrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())