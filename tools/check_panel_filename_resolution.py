#!/usr/bin/env python3
"""Fail CI when a tool constructs a panel filename instead of resolving it.

`data/cache/hub_scan/` holds two spellings of the same instrument:

    EURUSD=X_1d.csv   5,971 rows  2003-12-01..   <- the data cron writes this
    EURUSD_X_1d.csv   1,300 rows  2021-12-06..   <- tools that sanitised "=" to "_"

Any code that builds `"%s_1d.csv" % sym.replace("=", "_")` reads the short file,
which silently removed FOREX's in-sample period (see
updates/2026-12-04-fx-long-history-is-oos.md). `panel_paths.panel_file()` resolves
by row count instead. This gate exists so the pattern cannot come back.

A line is a violation when it both sanitises a symbol (`replace("=", "_")`) and
builds a `*_1d.csv` path. Two ways to be exempt, both requiring a written reason:

  * an inline marker -- `# panel-filename-ok: <why>` on the line, or within the
    few lines the statement spans;
  * a file entry -- `tools/panel_filename_allowlist.txt`, one
    `<relative/path>  <why>` per line.

Exit codes: 0 clean, 1 violations found, 2 usage error.

Usage:
    python3 tools/check_panel_filename_resolution.py            # check
    python3 tools/check_panel_filename_resolution.py --list     # show allowlist
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ROOTS = ("tools", "alpha_engine", "audit_trail", "audit_dashboard")
ALLOWLIST = os.path.join(ROOT, "tools", "panel_filename_allowlist.txt")

#: `replace("=", "_")` in any quoting style, including `replace('=', '_')`.
SANITISE = re.compile(r"""replace\(\s*(['"])\s*=\s*\1\s*,\s*(['"])_\2\s*\)""")
#: A daily-panel filename being assembled.
PANEL_NAME = re.compile(r"""_1d\.csv""")
MARKER = re.compile(r"""#\s*panel-filename-ok:\s*(\S.*)""")
#: How many lines a single statement may span before the marker stops counting.
WINDOW = 4


def allowlist() -> dict[str, str]:
    """{relative path: reason} from the allowlist file."""
    out: dict[str, str] = {}
    if not os.path.isfile(ALLOWLIST):
        return out
    for raw in open(ALLOWLIST, encoding="utf-8"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = re.split(r"\s{2,}|\t+", line, maxsplit=1)
        path = parts[0].strip()
        why = parts[1].strip() if len(parts) > 1 else ""
        out[path] = why
    return out


def code_part(line: str) -> str:
    """The line with any trailing comment removed (quote-aware, so `"#"` survives)."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return line[:i]
    return line


def blank_docstrings(lines: list[str]) -> list[str]:
    """Lines with module/class/function docstrings replaced by empty strings.

    A docstring is prose, not code: this module's own docstring quotes the banned
    pattern, and so do the comments that explain the FX fix. Only real code may
    trip the gate.
    """
    try:
        tree = ast.parse("\n".join(lines))
    except SyntaxError:
        return list(lines)
    out = list(lines)
    holders = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if not isinstance(node, holders) or not node.body:
            continue
        first = node.body[0]
        if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant) \
                and isinstance(first.value.value, str):
            for ln in range(first.lineno - 1, min(first.end_lineno, len(out))):
                out[ln] = ""
    return out


def scan_file(path: str) -> list[tuple[int, str, str]]:
    """[(lineno, line, indicated reason)] for lines that BUILD a panel name.

    The filename must appear in *code* on the reported line, and the sanitising
    call may be up to WINDOW lines earlier or later (multi-line expressions).
    Comments are ignored on both sides so that a comment explaining this very
    bug - "`EURUSD_X_1d.csv` is the short one" - is not itself a violation.
    """
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return []
    # A hit needs PANEL_NAME to match, so a file that never mentions the literal
    # cannot hold one. Checking the raw text first skips ast.parse for the ~99% of
    # files that never build a panel name (2,597 of 2,633 here): 6.2s -> 0.3s.
    if "_1d.csv" not in text:
        return []
    lines = text.splitlines()
    code = [code_part(l) for l in blank_docstrings(lines)]
    hits = []
    for i, line in enumerate(code):
        if not PANEL_NAME.search(line):
            continue
        lo, hi = max(0, i - WINDOW), min(len(code), i + WINDOW + 1)
        if not SANITISE.search("\n".join(code[lo:hi])):
            continue
        # The marker may sit on the line, above it (multi-line expression) or
        # below it (statement continued past the filename).
        m = MARKER.search("\n".join(lines[lo:hi]))
        hits.append((i + 1, lines[i].strip(), m.group(1).strip() if m else ""))
    return hits


def py_files(roots) -> list[str]:
    out = []
    for root in roots:
        base = root if os.path.isabs(root) else os.path.join(ROOT, root)
        for dirpath, dirnames, names in os.walk(base):
            dirnames[:] = [d for d in dirnames
                           if d not in (".git", "__pycache__", "node_modules", ".venv")]
            for n in names:
                if n.endswith(".py"):
                    out.append(os.path.join(dirpath, n))
    return sorted(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roots", nargs="*", default=list(DEFAULT_ROOTS))
    ap.add_argument("--list", action="store_true", help="print the allowlist and exit")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    allow = allowlist()
    if a.list:
        for p, why in sorted(allow.items()):
            print("%-52s %s" % (p, why))
        return 0

    violations, exempt = [], []
    for path in py_files(a.roots):
        rel = os.path.relpath(path, ROOT)
        for lineno, line, reason in scan_file(path):
            if reason:
                exempt.append((rel, lineno, "inline: " + reason))
            elif rel in allow:
                exempt.append((rel, lineno, "file: " + (allow[rel] or "no reason given")))
            else:
                violations.append((rel, lineno, line))

    for rel, lineno, why in exempt:
        if not a.quiet:
            print("exempt  %s:%d  (%s)" % (rel, lineno, why))
    if violations:
        print("\n%d line(s) build a panel filename instead of resolving it:\n" % len(violations))
        for rel, lineno, line in violations:
            print("  %s:%d\n    %s" % (rel, lineno, line[:160]))
        print("\nUse panel_paths.panel_file(sym[, cache_dir]) to pick the file with the most\n"
              "history, or add `# panel-filename-ok: <why>` / an allowlist entry when\n"
              "writing the name (not reading) is the intent.")
        return 1
    print("\nOK: no tool builds a sanitised panel filename outside the allowlist.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
