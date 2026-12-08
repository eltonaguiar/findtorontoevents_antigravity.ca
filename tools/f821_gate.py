#!/usr/bin/env python3
"""Undefined-name gate (ruff F821) over every tracked Python file.

WHY THIS EXISTS
---------------
`py_compile` / the compile step in ci.yml cannot see a name that is referenced
but never bound: the file parses, the name only fails at call time. The pytest
suites import a fraction of the ~6,200 tracked modules, and the style gate only
lints the files a push touched. So a `NameError` waiting on a code path can sit
on main indefinitely -- that is how `bx_picks` in copy_trader_intel/main.py and
the missing `import pandas as pd` in alpha_engine/enhanced_strategies.py both
reached production.

WHAT IT SCANS
-------------
`git ls-files -s -z -- '*.py'`:
  * mode 120000 entries are skipped -- their blob is a link target, not source;
  * the reference-fragment tree is skipped -- those files are non-runnable
    excerpts ("relevant sections only"), already excluded by ci.yml's compile
    step and by ruff.toml.

WHY THE CHECK MUST BE AST-BASED
-------------------------------
A naive `for Y in` regex misses tuple targets (`for a, Y in ...`), which bind Y
just the same. ruff parses the file, so it is not fooled. Do not replace this
gate with a regex; tests/test_copy_trader_retired_extend.py pins that pitfall.

USAGE / EXIT CODES
------------------
    python3 tools/f821_gate.py [--root .]
    0  no undefined names
    1  at least one F821 finding
    2  the scan could not be run (git/ruff missing, unparsable output) -- a gate
       that cannot measure must never report success
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

EXCLUDED_PREFIXES = (
    # Reference fragments, not modules: their own headers say they show
    # "relevant sections only" of a patch and are "NOT meant to be run directly".
    "reports/continual_research/6gate_validation/pending_fresh_backtest/",
)

CHUNK = 400


def find_ruff() -> list[str]:
    for candidate in (shutil.which("ruff"), shutil.which("ruff.exe")):
        if candidate:
            return [candidate]
    try:
        subprocess.run([sys.executable, "-m", "ruff", "--version"],
                       check=True, capture_output=True, timeout=60)
        return [sys.executable, "-m", "ruff"]
    except Exception:
        raise SystemExit("f821_gate: ruff is not installed (pip install ruff)")


def tracked_python(root: str) -> tuple[list[str], int, int]:
    proc = subprocess.run(["git", "ls-files", "-s", "-z", "--", "*.py"],
                          cwd=root, capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("f821_gate: git ls-files failed; refusing to report a clean scan\n"
                         + proc.stderr.decode("utf-8", "replace")[-1000:])
    files: list[str] = []
    symlinks = excluded = 0
    for record in proc.stdout.decode("utf-8", "surrogateescape").split("\0"):
        if not record:
            continue
        meta, path = record.split("\t", 1)
        mode = meta.split()[0]
        if mode == "120000":
            symlinks += 1
        elif path.startswith(EXCLUDED_PREFIXES):
            excluded += 1
        else:
            files.append(path)
    return files, symlinks, excluded


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fail on any undefined name (ruff F821).")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)

    if not shutil.which("git"):
        raise SystemExit("f821_gate: git is not installed")

    files, symlinks, excluded = tracked_python(root)
    if not files:
        raise SystemExit("f821_gate: git returned no Python files; refusing to report success")

    ruff = find_ruff()
    findings = 0
    failed_chunks = 0
    for start in range(0, len(files), CHUNK):
        chunk = files[start:start + CHUNK]
        proc = subprocess.run(
            ruff + ["check", "--select", "F821", "--no-cache",
                    "--output-format", "concise", *chunk],
            cwd=root, capture_output=True, text=True, timeout=1800,
        )
        if proc.returncode not in (0, 1):
            print(f"f821_gate: ruff failed (exit {proc.returncode}) on files "
                  f"{start}-{start + len(chunk) - 1}:\n{proc.stderr[-2000:]}",
                  file=sys.stderr)
            return 2
        if proc.returncode == 1:
            failed_chunks += 1
            for line in proc.stdout.splitlines():
                if ": F821 " in line or "Undefined name" in line:
                    findings += 1
                    print(line)

    print(f"f821_gate: scanned {len(files)} tracked Python files "
          f"({symlinks} git symlink(s), {excluded} reference fragment(s) skipped)")
    if findings:
        print(f"::error title=ruff F821::{findings} undefined name(s) in "
              f"{failed_chunks} chunk(s). Bind the name, delete the dead code, or -- "
              f"if the site is genuinely unreachable -- add `# noqa: F821` with a reason.")
        return 1
    print("f821_gate: OK -- no undefined names")
    return 0


if __name__ == "__main__":
    sys.exit(main())
