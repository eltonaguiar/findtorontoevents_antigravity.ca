#!/usr/bin/env python3
"""Reject bare NaN / Infinity tokens in committed JSON.

Why this exists
---------------
Python's `json` emits `NaN`, `Infinity` and `-Infinity` by default. `json.loads`
reads them back happily, so the defect is invisible in Python and only appears
in a strict parser — a browser's `JSON.parse`, or CI's `parse_constant` hook.
A single bare `NaN` makes `JSON.parse` reject the WHOLE document, so a panel
renders "no data" on an HTTP-200 file with a healthy byte count.

On 2026-12-01 `ci.yml` failed four times with:

    audit_dashboard/data/feature_signals_latest.json: not strict JSON (NaN)

`ci.yml` already gates `audit_dashboard/data/*.json`, and
`audit-dashboard.yml` gates the same directory before publishing. Both are
scoped to that one directory. A repo-wide scan finds **190** tracked JSON files
carrying bare tokens, including research artifacts and `data/` payloads that
never pass through either gate. This closes that gap and keeps the
`feature_signals` fix from regressing.

How it decides
--------------
1. `git grep` (fast, index-backed) prefilters tracked `*.json` for a bare
   token. No match ⇒ clean, and the file is never read by Python.
2. A match is confirmed with `json.loads(..., parse_constant=raise)`, so a
   `"NaN"` inside a *string* is not a false positive.
3. Anything confirmed and not listed in the baseline fails the check.

The baseline records pre-existing debt so the gate is green on day one and
fails only on NEW offenders. It is a list of exact paths, never a glob — a glob
would silently absorb every future file in that directory, which is how
baselines stop meaning anything.

Usage
-----
    python3 tools/check_json_strict.py                  # exit 1 on new offenders
    python3 tools/check_json_strict.py --list           # show everything found
    python3 tools/check_json_strict.py --update-baseline
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BASELINE = REPO / "tools" / "json_strict_baseline.json"

# A bare token in value position. Quoted occurrences ("NaN" as a label) are not
# matched, and are rejected by the strict parse anyway.
#
# POSIX ERE, not Python regex. Two traps, both of which produced a silent PASS
# while 173 tracked files were in fact offending:
#   * `\s` is not ERE — use [[:space:]].
#   * in `[,}]]` the bracket expression closes at the first `]`, so that pattern
#     means "comma-or-brace FOLLOWED BY a literal ]" and matches almost nothing.
# No trailing delimiter is needed: the strict parse below is what confirms.
# The delimiter set must include `,`: in `[1.0, Infinity]` the token follows a
# comma, not a bracket, and an earlier version of this pattern missed it.
PATTERN = r"(:|\[|,)[[:space:]]*(NaN|-?Infinity)"


def _reject(tok: str):
    raise ValueError(tok)


def offenders(repo: Path = REPO) -> list[str] | None:
    """Tracked JSON files with a confirmed bare non-finite token.

    Returns None when the scan itself could not run. A failed scan must never
    look like a clean tree: an earlier version of this file used `\\s`, which
    POSIX ERE cannot match, so `git grep` matched nothing and the gate reported
    a confident PASS over 186 real offenders.
    """
    try:
        p = subprocess.run(["git", "grep", "-l", "-I", "-E", PATTERN, "--", "*.json"],
                           cwd=repo, capture_output=True, text=True, timeout=300)
    except Exception as e:  # pragma: no cover
        print(f"check_json_strict: git grep failed: {e}", file=sys.stderr)
        return None
    # git grep exits 1 when nothing matched — that is a pass, not an error.
    if p.returncode not in (0, 1):
        print(f"check_json_strict: git grep error: {p.stderr.strip()[:300]}", file=sys.stderr)
        return None

    found: list[str] = []
    for rel in (p.stdout or "").splitlines():
        rel = rel.strip()
        if not rel:
            continue
        try:
            text = (repo / rel).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue  # not text JSON; not our business
        try:
            json.loads(text, parse_constant=_reject)
        except ValueError:
            found.append(rel)          # confirmed bare NaN/Infinity
        except json.JSONDecodeError:
            continue                   # unparseable for other reasons
    return sorted(found)


def baseline_path(repo: Path = REPO) -> Path:
    return repo / "tools" / "json_strict_baseline.json"


def load_baseline(repo: Path = REPO) -> dict[str, str]:
    p = baseline_path(repo)
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {k: v for k, v in data.get("baselined", {}).items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--update-baseline", action="store_true",
                    help="rewrite the baseline to match the current tree")
    ap.add_argument("--list", action="store_true", help="print every offender")
    ap.add_argument("--repo", default=str(REPO), help="repository root (default: this repo)")
    args = ap.parse_args()
    repo = Path(args.repo)

    found = offenders(repo)
    if found is None:
        print("check_json_strict: scan failed — refusing to report a result", file=sys.stderr)
        return 2
    base = load_baseline(repo)

    if args.update_baseline:
        entries = {rel: base.get(rel, "pre-existing") for rel in found}
        bp = baseline_path(repo)
        bp.parent.mkdir(parents=True, exist_ok=True)
        bp.write_text(json.dumps({
            "why": "Tracked JSON that already contained bare NaN/Infinity when this "
                   "gate was introduced. Exact paths only — never globs. Shrink this "
                   "list by fixing files; never grow it to silence a regression.",
            "count": len(entries),
            "baselined": entries,
        }, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"check_json_strict: baseline now lists {len(entries)} file(s)")
        return 0

    new = [rel for rel in found if rel not in base]
    stale = [rel for rel in base if rel not in found]

    if args.list:
        for rel in found:
            print(f"  {'NEW ' if rel in new else 'base'}  {rel}")

    print(f"check_json_strict: {len(found)} file(s) with bare NaN/Infinity "
          f"({len(new)} new, {len(found) - len(new)} baselined)")
    if stale:
        print(f"  note: {len(stale)} baseline entr(ies) no longer offend — "
              f"re-run --update-baseline to shrink the list")

    if new:
        print("\nFAIL — these files were added or changed to contain a bare "
              "NaN/Infinity token:", file=sys.stderr)
        for rel in new:
            print(f"  {rel}", file=sys.stderr)
        print("\nBrowser JSON.parse rejects the whole document on one such token. "
              "Replace non-finite floats with null before serialising, or use "
              "`json.dumps(..., allow_nan=False)` — which raises instead of emitting "
              "the token, so the bug surfaces at the producer.", file=sys.stderr)
        return 1

    print("PASS — no new bare NaN/Infinity in committed JSON")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
