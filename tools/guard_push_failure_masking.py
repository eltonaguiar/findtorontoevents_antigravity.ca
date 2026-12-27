#!/usr/bin/env python3
"""Fail CI when workflow code can lose a push helper's failure.

Why this exists
---------------
`.github/scripts/safe_push.sh` / `safe_commit_push.sh` exit non-zero when the
push really fails. Many `run:` blocks call them in a retry loop

    for i in 1 2 3; do
      bash .github/scripts/safe_push.sh && break
      sleep 5
    done

(with no flag and no `exit 1` after the loop), or swallow the status outright

    bash .github/scripts/safe_push.sh || echo "Push failed (non-fatal)"

Both shapes leave the job GREEN while the commit the step just made never
reaches origin - the data file the dashboard reads stays stale, and the next
run starts from the same stale state. `alpha-engine-live`, `momentum-tracker`
and `refresh-top-movies` each lost whole cycles this way; the 2026-12-27
sweep found nine scheduled workflows still carrying the pattern.

What counts as a violation
--------------------------
  * SWALLOW      the push call's failure is discarded on the same line
                 (`|| true`, `|| echo ...`, `|| :`) with no `exit 1` in the
                 same command group.
  * SWALLOW_NEXT the same, written on a continuation line of a multi-line call.
  * LOOP_NOFAIL  `... && break` (or `|| break`) inside a retry loop whose body
                 never records the outcome: no `exit 1`, no failure flag
                 (`pushed=` / `push_ok=` / `ok=false` ...) between the call and
                 the loop's `done`.
  * CONTINUE_ON_ERROR  the enclosing step sets `continue-on-error: true` and
                 never emits a `::warning` naming what goes stale.

Allowed:
  * `if bash .github/scripts/safe_push.sh; then pushed=true; break; fi`
  * `bash .github/scripts/safe_push.sh || { echo "::error::..."; exit 1; }`
  * `bash .github/scripts/safe_push.sh || exit $?`
  * `bash .github/scripts/safe_push.sh || echo "::warning::... stale"` - the
    failure is surfaced (T2 in .github/masking_manifest.yaml)
  * a step with `continue-on-error: true` that also prints a `::warning`.

Escape hatch: put `# guard-push-failure-masking: allow <reason>` on the
offending line or the line immediately above it, and say why.

Usage:
    python3 tools/guard_push_failure_masking.py                # scan the repo
    python3 tools/guard_push_failure_masking.py --root <dir>   # scan elsewhere
    python3 tools/guard_push_failure_masking.py --json         # machine-readable

Exit codes: 0 clean, 1 violations found, 2 usage/path error.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

WORKFLOW_GLOBS = (".github/workflows/*.yml", ".github/workflows/*.yaml")
ALLOW_MARKER = "guard-push-failure-masking: allow"

_PUSH_CALL = re.compile(r"\bsafe_(?:commit_)?push\.sh\b")
# Everything after the call on the same line, so `2>/dev/null`, arguments and
# `TOKEN=... bash ...` prefixes do not confuse the checks below.
_SWALLOW_TAIL = re.compile(r"\|\|\s*(?:true|:|echo\b[^;|&]*)")
# `|| echo "::warning::..."` surfaces the failure (T2 in masking_manifest.yaml),
# so it is not a silent mask.
_SURFACED = re.compile(r"\|\|\s*echo\s+[\"']?::warning")
_GUARD_TAIL = re.compile(r'''\b(?:exit|return)\s+(?:1|\$\?|"\$\{?[\w:]+"?|[1-9]\d*)\b''')
_FAILURE_FLAG = re.compile(
    r"\b(?:pushed|push_ok|push_failed|push_success|ok|success|failed)\s*=\s*"
    r"(?:true|false|0|1|\$\?)\b|\b(?:exit|return)\s+[1-9$]",
)
_STEP_START = re.compile(r"^(\s*)- (?:name|run|uses|id|env|with|if|shell|working-directory)\b")
_LOOP_END = re.compile(r"^\s*done\b")


def _allowed(lines: list[str], idx: int) -> bool:
    """True when this line (or the one above it) carries the allow marker."""
    if ALLOW_MARKER in lines[idx]:
        return True
    return idx > 0 and ALLOW_MARKER in lines[idx - 1]


def _is_label_line(text: str) -> bool:
    return bool(re.match(r"^\s*-?\s*name:\s", text))


def _enclosing_step(lines: list[str], idx: int) -> tuple[int, int]:
    """Return the (start, end) line range of the step that contains idx."""
    indent = len(lines[idx]) - len(lines[idx].lstrip())
    start = idx
    while start > 0:
        m = _STEP_START.match(lines[start - 1])
        if m and len(m.group(1)) < indent:
            start -= 1
            break
        start -= 1
    end = idx
    while end + 1 < len(lines):
        m = _STEP_START.match(lines[end + 1])
        if m and len(m.group(1)) < indent:
            break
        end += 1
    return start, end


def scan_text(text: str, name: str = "<text>") -> list[dict]:
    """Return violations found in one workflow body."""
    violations: list[dict] = []
    lines = text.splitlines()

    def add(idx: int, kind: str, reason: str) -> None:
        if _allowed(lines, idx):
            return
        violations.append(
            {"file": name, "line": idx + 1, "kind": kind,
             "text": lines[idx].strip(), "reason": reason}
        )

    for idx, raw in enumerate(lines):
        code = raw.split(" #", 1)[0]
        if raw.lstrip().startswith("#") or _is_label_line(raw):
            continue
        m = _PUSH_CALL.search(code)
        if not m:
            continue
        tail = code[m.end():]

        # R1 - same-line swallow.
        if _SWALLOW_TAIL.search(tail) and not _SURFACED.search(tail) and not _GUARD_TAIL.search(tail):
            add(idx, "SWALLOW", "push failure discarded by `|| ...` - the step stays green with nothing published")
            continue

        # R2 - swallow written on a continuation line of the same command.
        j = idx + 1
        swallowed = False
        while j < len(lines) and j <= idx + 6:
            nxt = lines[j].split(" #", 1)[0]
            if not nxt.strip():
                j += 1
                continue
            if nxt.rstrip().endswith("\\") or nxt.lstrip().startswith(("||", "&&", "|")):
                if (_SWALLOW_TAIL.search(nxt) and not _SURFACED.search(nxt)
                        and not _GUARD_TAIL.search(nxt)):
                    swallowed = True
                    break
                j += 1
                continue
            break
        if swallowed:
            add(idx, "SWALLOW_NEXT", "push failure discarded by `|| ...` on the next line of the same command")
            continue

        # R3 - retry loop that can exhaust without failing the step.
        if re.search(r"&&\s*break\b", tail) or re.search(r"\|\|\s*break\b", tail):
            body = []
            k = idx + 1
            while k < len(lines) and k <= idx + 40:
                body.append(lines[k])
                if _LOOP_END.match(lines[k]):
                    break
                k += 1
            if not any(_FAILURE_FLAG.search(b.split(" #", 1)[0]) for b in body):
                add(idx, "LOOP_NOFAIL", "retry loop can exhaust with no `exit 1` and no failure flag - output silently dropped")

        # R4 - continue-on-error on the enclosing step without a ::warning.
        start, end = _enclosing_step(lines, idx)
        step = lines[start:end + 1]
        if any(re.search(r"continue-on-error:\s*true", s) for s in step):
            if not any("::warning" in s for s in step):
                add(idx, "CONTINUE_ON_ERROR", "step is continue-on-error with no ::warning - a failed push stays green and the data goes stale silently")

    return violations


def scan_repo(root: Path) -> list[dict]:
    root = Path(root)
    violations: list[dict] = []
    for pattern in WORKFLOW_GLOBS:
        for path in sorted(root.glob(pattern)):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            rel = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
            violations.extend(scan_text(text, rel))
    return violations


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent),
                    help="Repo root to scan (default: parent of tools/)")
    ap.add_argument("--json", action="store_true", help="Emit JSON instead of a table")
    args = ap.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print(f"ERROR: {root} is not a directory", file=sys.stderr)
        return 2

    violations = scan_repo(root)
    if args.json:
        print(json.dumps({"violations": violations, "count": len(violations)}, indent=2))
    elif violations:
        print("FAIL: workflow code can lose a push helper's failure (green step, nothing published).\n")
        for v in violations:
            print(f"  {v['file']}:{v['line']}  [{v['kind']}]  {v['text']}")
            print(f"      {v['reason']}")
        print(
            "\nFix: record the outcome and fail the step, e.g.\n"
            "  pushed=false\n"
            "  for i in 1 2 3; do\n"
            "    if bash .github/scripts/safe_push.sh; then pushed=true; break; fi\n"
            "  done\n"
            "  if [ \"$pushed\" = false ]; then echo \"::error::push failed\"; exit 1; fi\n"
            f"Or, for a documented non-fatal push, mark the line with `# {ALLOW_MARKER} <reason>`."
        )
    else:
        print("OK: every push-helper call surfaces its failure.")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
