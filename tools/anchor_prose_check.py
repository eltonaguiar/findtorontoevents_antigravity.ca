#!/usr/bin/env python3
"""Fail when markdown prose asserts an anchor stamp the canon no longer holds.

The canon lives in exactly one place: ``tools/ci_anchor_gate.py`` (``CANONICAL``,
``AUTHORITY_CHANGED``).  Prose drifts independently — ``progress_strategy_review.md``
went on calling ``PC-09 11.9`` and ``BOND_TLT_TREND 8.7`` "canonical" for two days
after the gate moved to ``10.7`` / ``-0.1``, because nothing compared the two.  A
reader or agent that trusts the prose then reports a correct hub as wrong, or
"repairs" the anchor back to a retired value and turns the gate red for the wrong
reason.

Rules
-----
* An **anchor assertion** is a markdown line that names an anchor id, prints a
  number beside it, and talks about the benchmark (LAGS / BEATS / canonical /
  canon / anchor).  A table cell that merely lists a row id next to a trade count
  is not an assertion and is ignored.
* Outside ``docs/strategy_hub/updates/`` every assertion must equal the canon.
* Inside ``docs/strategy_hub/updates/`` historical values are allowed — those
  entries are a true log of what each regen saw — but the file must carry the
  superseded notice, so a reader knows the values age.  The notice is the only
  thing standing between "historical record" and "current claim".

Usage
-----
    python tools/anchor_prose_check.py            # whole repo
    python tools/anchor_prose_check.py --root DIR # a scratch copy (used by tests)
    python tools/anchor_prose_check.py --quiet

Exit 0 clean, 1 on violations, 2 when the canon cannot be imported.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

try:  # the canon; never re-declare the values here or there are two canons again
    from tools import ci_anchor_gate as gate
except Exception as exc:  # pragma: no cover - import failure is a hard stop
    print("cannot import the anchor canon from tools/ci_anchor_gate.py: %s" % exc,
          file=sys.stderr)
    raise SystemExit(2)

HISTORICAL_DIR = "docs/strategy_hub/updates/"

# Directories that hold no authored prose (or a second checkout of the repo).
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "site-packages",
             ".worktrees", "build", "dist", ".mypy_cache", ".pytest_cache",
             ".kb", ".kilo", "repo1"}

# Two independent fragments, so a reworded notice still counts but an unrelated
# mention of the gate does not.
NOTICE_MARKERS = ("SPY-fallback era", "only authority")
NOTICE_HEADER_LINES = 25  # the notice belongs at the top, before the history

ANCHOR_IDS = tuple(gate.CANONICAL)

_ID = "|".join(re.escape(i) for i in ANCHOR_IDS)
VALUE_RE = re.compile(r"\b(?P<id>" + _ID + r")\b\s*[:=]?\s*(?P<val>-?\d+(?:\.\d+)?)\s*%?")
BENCH_WORD_RE = re.compile(r"\b(LAGS|BEATS|canonical|canon|anchor)\b", re.IGNORECASE)


def superseded_notice(date=None):
    """The one line every historical log carries above its entries."""
    return ("> **Superseded:** Anchor values recorded before %s reflect the SPY-fallback "
            "era. `tools/ci_anchor_gate.py` is the only authority."
            % (date or gate.AUTHORITY_CHANGED))


def _num(text):
    return float(text.replace("\u2212", "-").replace("\u2013", "-"))


def carries_notice(text):
    head = "\n".join(text.splitlines()[:NOTICE_HEADER_LINES])
    return all(marker in head for marker in NOTICE_MARKERS)


def is_historical(rel):
    return rel.replace(os.sep, "/").startswith(HISTORICAL_DIR)


def anchor_assertions(text):
    """Yield (line_no, anchor_id, printed_value, line) for every assertion line."""
    for line_no, line in enumerate(text.splitlines(), 1):
        if not BENCH_WORD_RE.search(line):
            continue
        for m in VALUE_RE.finditer(line):
            yield line_no, m.group("id"), m.group("val"), line.strip()


def check(root):
    """Return (violations, files_scanned); an empty violation list means clean."""
    root = os.path.abspath(root)
    violations = []
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if not name.lower().endswith((".md", ".markdown")):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            scanned += 1
            historical = is_historical(rel)
            if historical and not carries_notice(text):
                violations.append({
                    "kind": "missing_notice",
                    "path": rel,
                    "line": 1,
                    "anchor": "",
                    "value": "",
                    "canon": "",
                    "detail": "historical anchor log has no superseded notice",
                })
            for line_no, anchor, value, line in anchor_assertions(text):
                want = gate.CANONICAL[anchor]["bench"]
                try:
                    if abs(_num(value) - float(want)) <= 1e-9:
                        continue
                except ValueError:  # pragma: no cover - the regex only matches numbers
                    continue
                if historical:
                    continue  # a true log; the notice above marks it as superseded
                violations.append({
                    "kind": "mismatch",
                    "path": rel,
                    "line": line_no,
                    "anchor": anchor,
                    "value": value,
                    "canon": str(want),
                    "detail": line[:200],
                })
    return violations, scanned


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=REPO_ROOT, help="repo root to scan (default: this repo)")
    ap.add_argument("--quiet", action="store_true", help="only print violations")
    args = ap.parse_args(argv)

    violations, scanned = check(args.root)
    mismatches = [v for v in violations if v["kind"] == "mismatch"]
    missing = [v for v in violations if v["kind"] == "missing_notice"]

    if not args.quiet:
        print(gate.canon_banner())
        print("prose-vs-canon check: %d markdown file(s) under %s"
              % (scanned, os.path.abspath(args.root)))
    for v in mismatches:
        print("MISMATCH %s:%d  %s %s  (canon %s)  <- %s"
              % (v["path"], v["line"], v["anchor"], v["value"], v["canon"], v["detail"]))
    for v in missing:
        print("NO-NOTICE %s  %s" % (v["path"], v["detail"]))

    if violations:
        print("PROSE DISAGREES WITH THE CANON on %d assertion(s) and %d notice gap(s); "
              "authority is tools/ci_anchor_gate.py (changed %s)"
              % (len(mismatches), len(missing), gate.AUTHORITY_CHANGED))
        return 1
    if not args.quiet:
        print("prose-vs-canon check: OK (every current anchor assertion matches the gate)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
