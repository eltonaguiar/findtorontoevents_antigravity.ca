#!/usr/bin/env python3
"""Find verification steps that cannot fail.

The defect class found in deploy-riseoftheclaw.yml: a step whose NAME promises
verification ("Verify deployment", "Check health", "Validate", "Smoke test")
while its implementation makes failure impossible:

  * `continue-on-error: true` on the step
  * `|| true` / `|| echo` in the run body
  * an if/else that echoes a failure message but never exits non-zero

Such a step is worse than no step: it occupies the name of a gate, reports
success, and silently converts a broken deploy into a green run. This scan finds
every instance so each can be judged individually.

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
OUT = ROOT / "reports" / "gha_unfailable_verification.json"

# A step name that promises a gate.
GATE_NAME = re.compile(
    r"\b(verify|verification|validate|validation|check|health|smoke|assert|"
    r"gate|guard|ensure|confirm|audit)\b",
    re.I,
)
# Names that are informational even though they contain a gate word.
INFO_NAME = re.compile(r"\b(summary|report|log|status|metrics|digest|notify|comment)\b", re.I)

# Body shapes that swallow a non-zero exit.
MASKERS = [
    (re.compile(r"\|\|\s*true"), "|| true"),
    (re.compile(r"\|\|\s*echo"), "|| echo"),
    (re.compile(r"\|\|\s*exit\s+0"), "|| exit 0"),
    (re.compile(r"2>/dev/null"), "2>/dev/null"),
    (re.compile(r"\bset\s+\+e\b"), "set +e"),
]

# Body shapes that prove the step CAN fail.
PROOF_OF_FAILURE = [
    (re.compile(r"\bexit\s+[1-9]"), "exit <n>"),
    (re.compile(r"::error"), "::error"),
    (re.compile(r"\bdie\b|\bfail\("), "die/fail"),
]

# A step that re-derives a verdict and owns pass/fail (compensating gate).
VERDICT_STEP = re.compile(r"\b(verdict|strict|gate|fail|assert|decide)\b", re.I)


def analyse(path: Path) -> dict:
    rel = str(path.relative_to(ROOT))
    try:
        doc = yaml.safe_load(path.read_text(errors="replace"))
    except Exception as exc:                                  # noqa: BLE001
        return {"path": rel, "error": str(exc)[:200], "steps": []}
    if not isinstance(doc, dict):
        return {"path": rel, "error": None, "steps": []}

    findings = []
    jobs = doc.get("jobs") or {}
    if not isinstance(jobs, dict):
        return {"path": rel, "error": None, "steps": []}

    for jname, jd in jobs.items():
        if not isinstance(jd, dict):
            continue
        steps = [s for s in (jd.get("steps") or []) if isinstance(s, dict)]

        # Does this job contain a compensating gate — a later step that re-derives
        # the verdict and CAN fail? db-freshness-guardian.yml is the canonical
        # example: the check step keeps continue-on-error so the report is always
        # written, and a "Freshness verdict ... --strict" step owns pass/fail.
        # Without this check the scanner reports 57 workflows as fully blind when
        # some of them are correctly engineered. Found by hand-verifying the
        # most severe-looking rows instead of trusting the count.
        compensating = [
            s for s in steps
            if VERDICT_STEP.search(str(s.get("name") or ""))
            and any(rx.search(str(s.get("run") or "")) for rx, _ in PROOF_OF_FAILURE)
            and str(s.get("continue-on-error")).strip().lower() != "true"
        ]

        for i, st in enumerate(steps):
            name = str(st.get("name") or "")
            run = str(st.get("run") or st.get("uses") or "")
            if not GATE_NAME.search(name) or INFO_NAME.search(name):
                continue

            cooe = str(st.get("continue-on-error")).strip().lower() == "true"
            maskers = [label for rx, label in MASKERS if rx.search(run)]
            proofs = [label for rx, label in PROOF_OF_FAILURE if rx.search(run)]

            # Cannot fail if: continue-on-error, or masked and no explicit exit.
            unfailable = cooe or (bool(maskers) and not proofs)
            if not unfailable:
                continue

            findings.append({
                "job": jname,
                "step": name,
                "continue_on_error": cooe,
                "maskers": maskers,
                "proof_of_failure": proofs,
                "body_len": len(run),
                # If the same job contains a compensating gate, this step is a
                # data-collection step whose failure is adjudicated elsewhere.
                "compensated_by": [s.get("name") for s in compensating],
            })
    return {"path": rel, "error": None, "steps": findings}


def main() -> int:
    files = sorted(glob.glob(str(ROOT / ".github" / "workflows" / "*.yml")))
    recs = [analyse(Path(p)) for p in files]
    flagged = [r for r in recs if r["steps"]]

    total = sum(len(r["steps"]) for r in flagged)
    uncomp = sum(1 for r in flagged for s in r["steps"] if not s["compensated_by"])
    comp = total - uncomp
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(
        {"scanned": len(recs), "flagged_workflows": len(flagged),
         "flagged_steps": total, "uncompensated_steps": uncomp,
         "compensated_steps": comp, "results": flagged}, indent=1))

    print(f"scanned {len(recs)} workflows")
    print(f"{len(flagged)} workflows have {total} verification-named steps that cannot fail")
    print(f"  of which {uncomp} have NO compensating gate in the same job  <- the real defects")
    print(f"  and {comp} are adjudicated by a verdict step elsewhere in the job\n")
    for r in sorted(flagged, key=lambda x: -len(x["steps"])):
        live = [s for s in r["steps"] if not s["compensated_by"]]
        if not live:
            continue
        tag = "ALL-BLIND" if len(live) == len(r["steps"]) else f"{len(live)}/{len(r['steps'])}"
        print(f"{r['path']}  [{tag}]")
        for s in live:
            via = []
            if s["continue_on_error"]:
                via.append("continue-on-error")
            if s["maskers"]:
                via.append("+".join(s["maskers"]))
            print(f"    [{','.join(via)}] {s['job']} › {s['step']}")
    print(f"\nwrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())