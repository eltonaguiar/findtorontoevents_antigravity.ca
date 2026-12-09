#!/usr/bin/env python3
"""Static guard: no `run:` block may expand a shell variable before assigning it.

Why this exists
---------------
`protected-path-guard.yml` runs every step under `set -euo pipefail`. PR #1549
carried a half-merged copy of the "Resolve the range" step in which the old
block stayed above the new one, so the block read

    if [ -z "${base//0/}" ] || [ -z "${head//0/}" ]; then   # <- base not yet set
    ...
    base="$event_base"                                        # assigned later

`set -u` aborts on the first expansion: `line 10: base: unbound variable`,
exit 1 -- the guard fails without ever judging a range. The workflow on main is
fine; the bug arrives through merges that keep an old body next to a new one.
Text-parsing the YAML keeps this dependency-free (the workflow itself installs
nothing), and it runs in the same job as the tool's unit tests.

Run:  python3 tests/test_guard_no_unbound_expansion.py [workflow.yml ...]
Exit: 0 all blocks safe, 1 at least one expansion precedes its assignment.
"""

from __future__ import annotations

import os
import re
import sys

# Uppercase names are CI-provided environment (GITHUB_OUTPUT, GH_TOKEN, ...),
# not shell assignments this file can see.
ASSIGN = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=")
FOR = re.compile(r"^\s*for\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\b")
USE_BRACE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)")
USE_BARE = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")


def run_blocks(text):
    """[(first_line_number, [lines])] for every `run: |` scalar in the file."""
    lines = text.replace("\r\n", "\n").split("\n")
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if re.match(r"^\s*(?:- )?(?:run:\s*\||run:\s*>|run:\s*$)", line):
            indent = len(line) - len(line.lstrip())
            body = []
            j = i + 1
            while j < len(lines):
                cur = lines[j]
                if cur.strip() == "":
                    body.append("")
                    j += 1
                    continue
                cur_indent = len(cur) - len(cur.lstrip())
                if cur_indent <= indent:
                    break
                body.append(cur)
                j += 1
            if body:
                cut = min(len(b) - len(b.lstrip()) for b in body if b.strip())
                blocks.append((i + 2, [b[cut:] if b.strip() else "" for b in body]))
            i = j
            continue
        i += 1
    return blocks


def check_block(lines):
    """[(line_offset, name)] for expansions that precede a visible assignment."""
    assigned = set()
    violations = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        for rx in (ASSIGN, FOR):
            m = rx.match(line)
            if m:
                assigned.add(m.group(1))
        for rx in (USE_BRACE, USE_BARE):
            for m in rx.finditer(line):
                name = m.group(1)
                if name.isupper() or name in assigned:
                    continue
                # $nameabc is a longer name than $name; regex already takes the
                # longest run, so no adjustment is needed here.
                violations.append((idx + 1, name))
    return violations


def check_file(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    problems = []
    for first_line, body in run_blocks(text):
        for offset, name in check_block(body):
            problems.append("%s:%d: $%s expanded before assignment"
                            % (os.path.basename(path), first_line + offset - 1, name))
    return problems


def main(argv):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    targets = argv[1:] or [os.path.join(root, ".github", "workflows",
                                        "protected-path-guard.yml")]
    failures = 0
    for path in targets:
        problems = check_file(path)
        for p in problems:
            print("FAIL " + p)
            failures += 1
        if not problems:
            print("ok   %s (%d run block(s), expand-before-assign: 0)"
                  % (os.path.basename(path), len(run_blocks(open(path, encoding="utf-8", errors="replace").read()))))
    print("%d file(s) checked, %d violation(s)" % (len(targets), failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
