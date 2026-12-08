#!/usr/bin/env python3
"""Sort ruff F821 findings by whether anything in the repo actually runs the file.

Why
---
``tools/f821_gate.py`` answers "did this change add an undefined name?".  It does
not answer "which of these findings can hurt?", and on 2026-12-08 that was the
whole triage problem: 221 findings across ~5,900 Python files, and the ones that
matter are the ones inside modules a workflow can reach.  A finding in a
scratch directory nobody imports is not the same defect as ``np`` missing from a
script whose job is to publish picks.

Method
------
1. Read the workflows under ``.github/workflows`` and collect every Python file
   or module they name (``python foo/bar.py``, ``python -m pkg.mod``).  These are
   the *entrypoints* -- the only code GitHub Actions runs directly.
2. Build an import graph over the whole tree (``ast``, not grep: relative
   imports, ``from x import y`` and dotted names all resolve).
3. Walk two hops out from the entrypoints.  Two is deliberate: a module imported
   by an entrypoint is reachable, and so is a module that *that* module imports.
   Dynamic imports (``importlib``, ``__import__``, plugin registries) are
   invisible to static analysis, so "unreached" means *low confidence*, never
   "exonerated" -- it should not outrank a reachable finding, but it is not a
   claim of safety.
4. Group the ruff F821 findings by that verdict and print them sorted by
   reachability, then finding count, then path.

Usage
-----
    python3 tools/f821_reachability_report.py
    python3 tools/f821_reachability_report.py --json docs/review_2026-12-08/f821_reachability.json
    python3 tools/f821_reachability_report.py --quiet      # just the summary line

Exit codes: 0 report produced, 2 the scan could not run.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict, deque

SKIP_DIRS = {
    ".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "site-packages", "build", "dist", ".tox",
}
WORKFLOW_PY = re.compile(
    r"python[\d.]*\s+(?:-m\s+)?([A-Za-z0-9_./\\-]+\.py|[A-Za-z_][\w.]*)\b"
)


def find_ruff() -> str:
    for cand in ("ruff", "ruff.exe"):
        found = shutil.which(cand)
        if found:
            return found
    try:
        subprocess.run([sys.executable, "-m", "ruff", "--version"],
                       check=True, capture_output=True, timeout=60)
        return f"{sys.executable} -m ruff"
    except Exception:
        raise SystemExit("f821_reachability_report: ruff is not installed (pip install ruff)")


def run_ruff(root: str) -> list[dict]:
    cmd = find_ruff().split() + ["check", "--select", "F821", "--output-format", "json",
                                 "--no-cache", "."]
    proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=1800)
    if proc.returncode not in (0, 1):
        raise SystemExit(f"f821_reachability_report: ruff failed (exit {proc.returncode}): "
                         f"{proc.stderr[-2000:]}")
    payload = proc.stdout.strip()
    if not payload:
        raise SystemExit("f821_reachability_report: ruff produced no JSON; refusing to report")
    try:
        return json.loads(payload)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"f821_reachability_report: unparsable ruff output ({exc})")


def iter_python(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".git")]
        for name in filenames:
            if name.endswith(".py"):
                yield os.path.join(dirpath, name)


def workflow_entrypoints(root: str) -> tuple[set[str], set[str], int]:
    """Return (files, modules, n_workflows) named by the workflows."""
    files: set[str] = set()
    modules: set[str] = set()
    wf_dir = os.path.join(root, ".github", "workflows")
    n_workflows = 0
    if not os.path.isdir(wf_dir):
        return files, modules, 0
    for name in sorted(os.listdir(wf_dir)):
        if not name.endswith((".yml", ".yaml")):
            continue
        n_workflows += 1
        try:
            with open(os.path.join(wf_dir, name), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for match in WORKFLOW_PY.finditer(text):
            token = match.group(1).replace("\\", "/")
            if token.endswith(".py"):
                candidate = os.path.normpath(os.path.join(root, token))
                if os.path.isfile(candidate):
                    files.add(candidate)
            else:
                modules.add(token)
    return files, modules, n_workflows


def module_index(root: str) -> dict[str, set[str]]:
    """module name -> candidate files (bare basename and every package path)."""
    index: dict[str, set[str]] = defaultdict(set)
    for path in iter_python(root):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        parts = rel[:-3].split("/")
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        if not parts:
            continue
        for start in range(len(parts)):
            index[".".join(parts[start:])].add(path)
        index.setdefault(parts[-1], set()).add(path)
    return index


def imports_of(path: str, root: str) -> set[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError):
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative import: resolve against this file's package
                pkg = os.path.relpath(os.path.dirname(path), root).replace(os.sep, "/")
                base = pkg.split("/") if pkg != "." else []
                if node.level > 1:
                    base = base[: len(base) - (node.level - 1)]
                prefix = ".".join([*base, *(node.module.split(".") if node.module else [])])
                names.add(prefix)
                for alias in node.names:
                    names.add(f"{prefix}.{alias.name}" if prefix else alias.name)
            else:
                if node.module:
                    names.add(node.module)
                    for alias in node.names:
                        names.add(f"{node.module}.{alias.name}")
    return names


def reachable_modules(root: str, index: dict[str, set[str]], hops: int = 2) -> set[str]:
    entry_files, entry_mods, _ = workflow_entrypoints(root)
    seen_files: set[str] = set()
    frontier: deque[tuple[str, int]] = deque()

    for path in entry_files:
        frontier.append((path, 0))
    for mod in entry_mods:
        for path in index.get(mod, ()):
            frontier.append((path, 0))

    while frontier:
        path, depth = frontier.popleft()
        path = os.path.normpath(path)
        if path in seen_files or depth > hops:
            continue
        seen_files.add(path)
        if depth == hops:
            continue
        for name in imports_of(path, root):
            # Try the dotted name, then progressively shorter prefixes: `a.b.c`
            # may be a module `a/b/c.py` or a symbol in `a/b.py`.
            parts = name.split(".")
            for cut in range(len(parts), 0, -1):
                resolved = index.get(".".join(parts[:cut]))
                if resolved:
                    for target in resolved:
                        frontier.append((target, depth + 1))
                    break
    return seen_files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".")
    parser.add_argument("--json", dest="json_out",
                        help="write the reachability-sorted report here")
    parser.add_argument("--quiet", action="store_true", help="print the summary line only")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    findings = run_ruff(root)
    reachable_files = reachable_modules(root, module_index(root))
    _, entry_mods, n_workflows = workflow_entrypoints(root)

    name_re = re.compile(r"Undefined name [`'\"]?(?P<name>[A-Za-z_][\w.]*)")
    per_file: dict[str, dict] = {}
    for finding in findings:
        rel = os.path.relpath(finding.get("filename", ""), root).replace(os.sep, "/")
        match = name_re.search(finding.get("message", ""))
        name = match.group("name") if match else "?"
        entry = per_file.setdefault(rel, {"reachable": False, "findings": 0, "names": {}})
        entry["findings"] += 1
        entry["names"][name] = entry["names"].get(name, 0) + 1
        if os.path.normpath(finding.get("filename", "")) in reachable_files:
            entry["reachable"] = True

    total = sum(e["findings"] for e in per_file.values())
    reachable = sum(e["findings"] for e in per_file.values() if e["reachable"])
    unreached = total - reachable
    reachable_file_count = sum(1 for e in per_file.values() if e["reachable"])

    summary = (f"ruff F821: {total} finding(s) in {len(per_file)} file(s) -- "
               f"{reachable} REACHABLE (in {reachable_file_count} file(s)) / "
               f"{unreached} unreached; reachability from {n_workflows} workflow(s), "
               f"{len(entry_mods)} bare module entries, {len(reachable_files)} module(s) within 2 hops")
    print(summary)

    ordered = sorted(per_file.items(), key=lambda kv: (not kv[1]["reachable"], -kv[1]["findings"], kv[0]))
    if not args.quiet:
        for rel, entry in ordered:
            verdict = "REACHABLE" if entry["reachable"] else "unreached"
            names = ", ".join(f"{n} x{c}" for n, c in sorted(entry["names"].items(),
                                                             key=lambda kv: -kv[1]))
            print(f"  [{verdict:9s}] {entry['findings']:3d}  {rel}  ({names})")

    if args.json_out:
        payload = {
            "generated_from": "tools/f821_reachability_report.py",
            # Machine-independent: paths inside `files` are repo-relative.
            "root": ".",
            "workflows_scanned": n_workflows,
            "reachable_modules": len(reachable_files),
            "total_findings": total,
            "reachable_findings": reachable,
            "unreached_findings": unreached,
            "files": {
                rel: {"reachable": entry["reachable"], "findings": entry["findings"],
                      "names": entry["names"]}
                for rel, entry in ordered
            },
        }
        os.makedirs(os.path.dirname(args.json_out) or ".", exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, indent=2, sort_keys=False)
            fh.write("\n")
        print(f"f821_reachability_report: wrote {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
