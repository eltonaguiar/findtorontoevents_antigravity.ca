#!/usr/bin/env python3
"""Guard: repo-package imports from `python path/to/script.py` workflow steps.

Why this exists
---------------
When GitHub Actions runs ``python pkg/script.py``, the interpreter puts the
*script's own directory* on ``sys.path[0]`` -- not the repository root.  Any
top-level package of this repo (``alpha_engine``, ``tools``, ``shared``,
``audit_trail``, ...) is therefore invisible, and the usual
``except ImportError: print("... skipped (non-fatal)")`` keeps the job green
while the capability is silently off.  Several workflows shipped that bug
(``signal_aggregator`` in master-picks-health, ``incubator`` in
baby-strat-forward-paper, ``ml_gatekeeper`` in audit-dashboard, ...).

The rule
--------
For every ``python [3[.x]] <path>/<script>.py`` invocation found in
``.github/workflows/*.yml``:

1. parse the script and collect its top-level imports;
2. keep the ones that name a module/package living at the *repo root* and not
   resolvable from the script's own directory (i.e. genuinely broken);
3. if any remain, the step must either
     a. carry ``PYTHONPATH`` containing ``${{ github.workspace }}`` at step,
        job or workflow scope (or inline as ``PYTHONPATH=... python``), or
     b. the script itself must put an ancestor directory on ``sys.path``
        (``sys.path.insert(0, str(Path(__file__).resolve().parent.parent))``
        or the ``REPO_ROOT = ...`` / ``sys.path.insert(0, str(REPO_ROOT))``
        spelling).

Anything else is a violation: the step will print "No module named '<pkg>'"
and skip work.

``python -m pkg.module`` is exempt by construction: ``-m`` puts the working
directory (the checkout root) on ``sys.path``.

Usage
-----
    python tools/check_workflow_pythonpath.py            # exit 1 on violations
    python tools/check_workflow_pythonpath.py --json     # machine-readable
    python tools/check_workflow_pythonpath.py --repo DIR
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys

SKIP_DIRS = {"node_modules", "venv", ".venv", ".git", "__pycache__", "backups"}

# python  python3  python3.11  /usr/bin/python3.11 -- but never -m / -c / --version
PY_INVOKE = re.compile(
    r"(?:^|[|;&(\s])(?:[A-Za-z]:)?[^\s|;&()]*?python(?:3(?:\.\d+)?)?\s+"
    r"(?!-m\b|-c\b|-V\b|--version\b|-u\s+-c\b)([^\s|;&<>'\"]+\.py)\b"
)


# --------------------------------------------------------------------------
# repo / script analysis
# --------------------------------------------------------------------------
def repo_root_modules(repo: str) -> dict[str, str]:
    """Top-level importable names that live at the repo root."""
    out: dict[str, str] = {}
    for entry in sorted(os.listdir(repo)):
        if entry.startswith(".") or entry in SKIP_DIRS:
            continue
        full = os.path.join(repo, entry)
        if os.path.isdir(full) and os.path.isfile(os.path.join(full, "__init__.py")):
            out[entry] = full
        elif os.path.isfile(full) and entry.endswith(".py") and entry != "__init__.py":
            out[entry[:-3]] = full
    return out


def _bootstrap_levels(text: str) -> int:
    """Best-effort: how far up from the file any sys.path bootstrap reaches.

    Recognises the spellings this repo actually uses:
        Path(__file__).resolve().parent.parent
        Path(__file__).resolve().parents[2]
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        REPO = __file__ ; for _ in range(2): REPO = os.path.dirname(REPO)
        sys.path.insert(0, '.')            # cwd-relative (Actions runs at the workspace root)
    """
    if not re.search(r"sys\.path\.(insert|append)\s*\(", text):
        return -1  # never touches sys.path
    best = 0
    for m in re.finditer(r"(?:\.parent)+", text):
        best = max(best, m.group(0).count(".parent"))
    for m in re.finditer(r"parents\[(\d+)\]", text):
        best = max(best, int(m.group(1)) + 1)  # parents[0] is the file's own directory
    if re.search(r"\.parents\b(?!\[)", text):
        best = max(best, 1)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "dirname(" in line:
            window = " ".join(lines[max(0, i - 2): i + 1])
            levels = window.count("dirname(")
            for m in re.finditer(r"range\((\d+)\)", window):
                levels += int(m.group(1))
            best = max(best, levels)
    if re.search(r"sys\.path\.(insert|append)\(\s*0\s*,\s*['\"]\.['\"]", text):
        return 10 ** 6  # cwd-relative insert: workflow steps run from the workspace root
    if "pardir" in text or "'..'" in text or '".."' in text:
        best = max(best, 1)
    return best


def script_self_guards(path: str, depth: int) -> str | None:
    """True (returns evidence) when the script puts the repo root on sys.path itself."""
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
        ast.parse(text, filename=path)  # syntax check; the analysis is textual on purpose
    except (OSError, SyntaxError):
        return None
    levels = _bootstrap_levels(text)
    if levels < 0:
        return None
    # a script in <sub>/x.py needs depth+1 levels up to reach the checkout root
    if levels >= depth + 1:
        return "sys.path bootstrap climbs %d level(s) up" % levels
    return None


def script_imports(path: str) -> set[str]:
    try:
        tree = ast.parse(open(path, encoding="utf-8", errors="replace").read(), filename=path)
    except (OSError, SyntaxError):
        return set()
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                roots.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


# --------------------------------------------------------------------------
# workflow analysis
# --------------------------------------------------------------------------
def _has_workspace_pythonpath(env_maps) -> bool:
    for env in env_maps:
        if not isinstance(env, dict):
            continue
        for k, v in env.items():
            if str(k).upper() == "PYTHONPATH" and v:
                s = str(v)
                if "github.workspace" in s or "GITHUB_WORKSPACE" in s:
                    return True
    return False


def _inline_pythonpath(line: str) -> bool:
    idx = PY_INVOKE.search(line)
    head = line[: idx.start() + 1] if idx else line
    return re.search(r"PYTHONPATH=\S*(\$?\{?\{?\s*github\.workspace|\$GITHUB_WORKSPACE|\.(:|$|\s))", head) is not None


def scan(repo: str) -> dict:
    try:
        import yaml
    except ImportError:  # pragma: no cover
        sys.exit("PyYAML is required: python -m pip install pyyaml")

    wf_dir = os.path.join(repo, ".github", "workflows")
    root_mods = repo_root_modules(repo)
    violations: list[dict] = []
    checked = 0
    skipped_missing = 0

    for fn in sorted(os.listdir(wf_dir)):
        if not fn.endswith((".yml", ".yaml")):
            continue
        try:
            wf = yaml.safe_load(open(os.path.join(wf_dir, fn), encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if not isinstance(wf, dict):
            continue
        wf_env = wf.get("env")
        for job_id, job in (wf.get("jobs") or {}).items():
            if not isinstance(job, dict):
                continue
            for step_idx, step in enumerate(job.get("steps") or []):
                if not isinstance(step, dict):
                    continue
                run = step.get("run")
                if not isinstance(run, str):
                    continue
                for line in run.splitlines():
                    for m in PY_INVOKE.finditer(line):
                        rel = m.group(1).strip("\"'")
                        if rel.startswith(("${{", "/opt/", "/usr/")):
                            continue
                        rel = rel.replace("${{ github.workspace }}/", "").lstrip("./")
                        abs_script = os.path.join(repo, rel)
                        if not os.path.isfile(abs_script):
                            skipped_missing += 1
                            continue
                        checked += 1
                        script_dir = os.path.dirname(rel) or "."
                        depth = 0 if script_dir in ("", ".") else len(script_dir.replace(os.sep, "/").split("/"))
                        unresolved = []
                        for name in sorted(script_imports(abs_script) & set(root_mods)):
                            if os.path.isfile(os.path.join(script_dir, name + ".py")):
                                continue
                            if os.path.isdir(os.path.join(script_dir, name)):
                                continue
                            unresolved.append(name)
                        if not unresolved:
                            continue
                        if _has_workspace_pythonpath((step.get("env"), job.get("env"), wf_env)):
                            continue
                        if _inline_pythonpath(line):
                            continue
                        guard = script_self_guards(abs_script, depth)
                        if guard:
                            continue
                        violations.append({
                            "workflow": fn,
                            "job": job_id,
                            "step_index": step_idx,
                            "step_name": step.get("name", ""),
                            "script": rel,
                            "missing_root_packages": unresolved,
                            "command": line.strip()[:200],
                        })

    return {
        "repo": repo,
        "repo_root_packages": len(root_mods),
        "python_invocations_checked": checked,
        "invocations_with_missing_script": skipped_missing,
        "violations": violations,
    }


def main(argv=None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    default_repo = os.path.dirname(here) if os.path.basename(here) == "tools" else os.getcwd()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=default_repo)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    result = scan(os.path.abspath(args.repo))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        v = result["violations"]
        print(
            "repo-package-as-script guard: %d invocation(s) checked, %d violation(s)"
            % (result["python_invocations_checked"], len(v))
        )
        for item in v:
            print(
                "\n  %s [job %s step %d%s]\n    script : %s\n    missing: %s\n    cmd    : %s"
                % (
                    item["workflow"],
                    item["job"],
                    item["step_index"],
                    (" " + item["step_name"]) if item["step_name"] else "",
                    item["script"],
                    ", ".join(item["missing_root_packages"]),
                    item["command"],
                )
            )
        if v:
            print(
                "\nFix: add `PYTHONPATH: ${{ github.workspace }}` to the step/job/workflow env,"
                "\n     or run the module with `python -m package.module`,"
                "\n     or put the repo root on sys.path inside the script."
            )
    return 1 if result["violations"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
