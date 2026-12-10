#!/usr/bin/env python3
"""php52_lint.py - find syntax that cannot run on the PHP 5.2 host.

The 50webs host runs PHP 5.2.17. Several API directories are deployed there, so a
single PHP 5.3+/5.4+ construct is a whole-file parse error at runtime - the endpoint
returns an empty 500 body and looks "down" rather than "broken" (see issue #2083).

Comment and string aware on purpose: a naive grep for "?:" matches every non-capturing
regex group `(?:...)` and every `https?:` inside a pattern. That over-reporting is what
buried the four real short ternaries under 21 false positives.

Usage:
    python tools/php52_lint.py [paths...]        # default: the deployed API surface
    python tools/php52_lint.py --list-rules
Exit codes: 0 clean, 1 findings, 2 usage/IO error.
"""
from __future__ import annotations

import os
import re
import sys

DEPLOYED_PATHS = [
    "favcreators/docs/api",
    "live-monitor/api",
    "TORONTOEVENTS_ANTIGRAVITY",
    "api",
]

RULES = [
    ("short-ternary", re.compile(r"\?(?!\?)\s*:"), "PHP 5.3+  '?:' - use an explicit ternary"),
    ("null-coalesce", re.compile(r"\?\?"), "PHP 7.0+  '??' - use isset() checks"),
    ("short-array", re.compile(r"(?:=|\breturn|\(|,)\s*\["), "PHP 5.4+  '[]' array literal - use array()"),
    ("closure-use", re.compile(r"function\s*\([^)]*\)\s*use\s*\("), "PHP 5.3+  closure with use()"),
    ("class-constant", re.compile(r"::class\b"), "PHP 5.5+  '::class'"),
    ("finally", re.compile(r"\bfinally\s*\{"), "PHP 5.5+  'finally'"),
    ("http-response-code", re.compile(r"\bhttp_response_code\s*\("), "PHP 5.4+  http_response_code() - use header()"),
    ("dir-magic", re.compile(r"__DIR__"), "PHP 5.3+  '__DIR__' - use dirname(__FILE__)"),
    ("goto", re.compile(r"\bgoto\b"), "PHP 5.3+  'goto'"),
    ("namespaces", re.compile(r"^\s*namespace\s+\w+", re.M), "PHP 5.3+  namespaces"),
    ("traits", re.compile(r"^\s*trait\s+\w+", re.M), "PHP 5.4+  traits"),
]

HEREDOC = re.compile(r"<<<\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def strip_php(src: str) -> str:
    """Blank out comments and string bodies, preserving line structure and offsets."""
    out = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "*":
            j = src.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append(re.sub(r"[^\n]", " ", src[i:j]))
            i = j
        elif c == "/" and nxt == "/" or c == "#":
            j = src.find("\n", i)
            j = n if j == -1 else j
            out.append(" " * (j - i))
            i = j
        elif c in "'\"":
            quote, j = c, i + 1
            while j < n:
                if src[j] == "\\":
                    j += 2
                    continue
                if src[j] == quote:
                    j += 1
                    break
                j += 1
            body = re.sub(r"[^\n]", " ", src[i + 1:j - 1]) if j - i >= 2 else ""
            out.append(quote + body + quote)
            i = j
        elif c == "<" and src[i:i + 3] == "<<<":
            m = HEREDOC.match(src, i)
            if m:
                marker = m.group(2)
                end = src.find("\n" + marker, m.end())
                end = n if end == -1 else end + len(marker) + 1
                out.append(re.sub(r"[^\n]", " ", src[i:end]))
                i = end
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def lint_file(path: str):
    try:
        src = open(path, encoding="utf-8", errors="replace").read()
    except OSError as exc:
        return [("IO", 0, str(exc))]
    code = strip_php(src)
    findings = []
    for name, pattern, why in RULES:
        for m in pattern.finditer(code):
            line = code.count("\n", 0, m.start()) + 1
            findings.append((name, line, why))
    findings.sort(key=lambda f: f[1])
    return findings


def iter_php(paths):
    for p in paths:
        if os.path.isfile(p) and p.endswith(".php"):
            yield p
        elif os.path.isdir(p):
            for root, _dirs, files in os.walk(p):
                for f in sorted(files):
                    if f.endswith(".php"):
                        yield os.path.join(root, f)


def main(argv):
    if "--list-rules" in argv:
        for name, _p, why in RULES:
            print(f"{name:22s} {why}")
        return 0
    paths = [a for a in argv[1:] if not a.startswith("-")] or DEPLOYED_PATHS
    paths = [p for p in paths if os.path.exists(p)]
    if not paths:
        print("no paths to scan", file=sys.stderr)
        return 2
    total = 0
    for path in iter_php(paths):
        findings = lint_file(path)
        if not findings:
            continue
        total += len(findings)
        print(path)
        for name, line, why in findings:
            print(f"  {line:5d}  {name:22s} {why}")
    print(f"\n{total} finding(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
