#!/usr/bin/env python3
"""Checker: does every paths-filtered workflow trigger on an edit to its own file?

GitHub evaluates `on.push.paths` / `on.pull_request.paths` with glob semantics
where `*` and `?` stop at `/` and `**` does not. A workflow that filters by
path but whose own file matches none of its patterns can never be triggered by
a change to itself -- which is exactly the class of bug in issue #2641
(the ci-tests.yml case fixed by #2637).

Usage:
  python3 tools/check_workflow_self_match.py            # human table, exit 1 on any mismatch
  python3 tools/check_workflow_self_match.py --json     # machine-readable
  python3 tools/check_workflow_self_match.py --list     # only the offending "workflow trigger" lines

Exit codes: 0 = every paths-filtered config matches its own file, 1 = at least
one does not, 2 = no paths-filtered configs found at all (a vacuous pass, so it
is reported as an error rather than a success).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TRIGGERS = ("push", "pull_request")
WORKFLOW_DIR = Path(".github/workflows")


def _on_section(doc: dict) -> dict:
    """Return the `on:` mapping. PyYAML (YAML 1.1) parses the bare key `on` as True."""
    for key in ("on", True, "true"):
        if key in doc:
            sec = doc[key]
            if isinstance(sec, dict):
                return sec
    return {}


def glob_to_regex(pattern: str) -> re.Pattern:
    """GitHub path-filter glob -> anchored regex.

    `**` matches across `/`; `*` and `?` do not. `[...]` is a character class.
    A leading `!` (negation) is handled by the caller.
    """
    i, out = 0, []
    n = len(pattern)
    while i < n:
        c = pattern[i]
        if c == "*":
            if pattern[i : i + 2] == "**":
                # `**/` also matches zero directories in GitHub's matcher
                if pattern[i + 2 : i + 3] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                    continue
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
            i += 1
            continue
        if c == "?":
            out.append("[^/]")
            i += 1
            continue
        if c == "[":
            j = i + 1
            if j < n and pattern[j] in "!^":
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            while j < n and pattern[j] != "]":
                j += 1
            if j >= n:  # unterminated class -> literal
                out.append(re.escape(c))
                i += 1
                continue
            body = pattern[i + 1 : j].replace("\\", "\\\\")
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append("[" + body + "]")
            i = j + 1
            continue
        out.append(re.escape(c))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def path_matches(path: str, patterns: list[str]) -> bool:
    """GitHub semantics: positives are OR'd; a later negative removes a match."""
    matched = False
    for raw in patterns:
        pat = str(raw).strip()
        if not pat:
            continue
        negated = pat.startswith("!")
        if negated:
            pat = pat[1:]
        if glob_to_regex(pat).match(path):
            matched = not negated
    return matched


def scan(root: Path) -> dict:
    wf_dir = root / WORKFLOW_DIR
    workflows = (
        sorted(p.relative_to(root) for p in wf_dir.iterdir() if p.suffix in (".yml", ".yaml"))
        if wf_dir.is_dir()
        else []
    )

    import yaml  # local import so --help works without PyYAML

    configs: list[dict] = []
    unparsable: list[dict] = []
    for rel in workflows:
        path = root / rel
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - report, never crash the count
            unparsable.append({"workflow": rel.name, "error": f"{type(exc).__name__}: {exc}"})
            continue
        if not isinstance(doc, dict):
            continue
        on = _on_section(doc)
        own = rel.as_posix()
        for trigger in TRIGGERS:
            block = on.get(trigger)
            if not isinstance(block, dict):
                continue
            patterns = block.get("paths")
            if not isinstance(patterns, list):
                continue  # no paths filter -> always runs on that event
            patterns = [str(x) for x in patterns]
            configs.append(
                {
                    "workflow": rel.name,
                    "path": own,
                    "trigger": trigger,
                    "self_matched": path_matches(own, patterns),
                    "patterns": patterns,
                }
            )

    failing = [c for c in configs if not c["self_matched"]]
    return {
        "workflow_files": len(workflows),
        "paths_filtered_configs": len(configs),
        "failing_configs": len(failing),
        "pull_request_gates_failing": sum(1 for c in failing if c["trigger"] == "pull_request"),
        "push_filters_failing": sum(1 for c in failing if c["trigger"] == "push"),
        "failing": failing,
        "unparsable": unparsable,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repository root (default: cwd)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    ap.add_argument("--list", action="store_true", help="print only 'workflow trigger' lines that fail")
    ap.add_argument(
        "--expect",
        type=int,
        default=None,
        help="fail unless the failing-config count equals this number",
    )
    args = ap.parse_args(argv)

    res = scan(Path(args.root))

    if args.json:
        print(json.dumps({k: v for k, v in res.items() if k != "failing"} | {
            "failing": [
                {"workflow": c["workflow"], "trigger": c["trigger"], "patterns": c["patterns"]}
                for c in res["failing"]
            ]
        }, indent=2, sort_keys=True))
    elif args.list:
        for c in res["failing"]:
            print(f"{c['workflow']}\t{c['trigger']}")
    else:
        print(f"workflow files scanned     : {res['workflow_files']}")
        print(f"paths-filtered configs     : {res['paths_filtered_configs']}")
        print(f"configs NOT self-matching  : {res['failing_configs']}")
        print(f"  of which pull_request    : {res['pull_request_gates_failing']}")
        print(f"  of which push            : {res['push_filters_failing']}")
        if res["unparsable"]:
            print(f"unparsable files           : {len(res['unparsable'])}")
            for u in res["unparsable"]:
                print(f"  ! {u['workflow']}: {u['error']}")
        if res["failing"]:
            print("\nworkflow\ttrigger")
            for c in res["failing"]:
                print(f"{c['workflow']}\t{c['trigger']}")

    if res["paths_filtered_configs"] == 0:
        print("ERROR: no paths-filtered configs found - this check would be vacuous", file=sys.stderr)
        return 2
    if args.expect is not None and res["failing_configs"] != args.expect:
        print(
            f"ERROR: expected {args.expect} failing configs, found {res['failing_configs']}",
            file=sys.stderr,
        )
        return 1
    return 1 if res["failing_configs"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
