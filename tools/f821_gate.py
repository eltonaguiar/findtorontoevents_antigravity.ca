#!/usr/bin/env python3
"""Triage gate for undefined names (ruff F821) across the whole repository.

Why this gate exists
--------------------
F821 is the only static check in this repo that sees the defect class behind
issue #1551: a name that is *referenced but never bound*.  ``py_compile`` passes
(the file parses), and the pytest suite only imports the modules its tests touch,
so a NameError inside a function body -- worse, inside a
``try: ... except Exception: continue`` -- survives review and CI forever.

Two live examples from 2026-12-08:

* ``alpha_engine/enhanced_strategies.py`` called ``pd.isna``/``pd.DataFrame``
  without importing pandas.  Ten strategies were merged into the live
  ``CRYPTO_STRATEGIES`` registry and every call returned ``[]`` with no error anywhere.
* ``alpha_engine/scanner.py`` referenced a module-level ``logger`` that was never
  created, plus ``_HAS_STRATEGY_LEADERBOARD``/``_update_leaderboard`` that were
  never imported -- the latter as a bare ``if``, so ``main()`` aborted on it.

WHY A BASELINE, NOT ZERO TOLERANCE
----------------------------------
Ruff reports ~170 true positives across ~5,800 Python files.  Some are annotation/
scope artefacts (``quality_gates.py``), some are dead-but-unreached code in tools
nobody runs.  A gate that fails on day one gets disabled within a week, so this one
is honest instead: the current findings are pinned by (file, name) *count*, and any
NEW (file, name) or any INCREASE fails the job.  Removing findings prints a notice
telling you to refresh the baseline -- stale entries are not allowed to accumulate
silently either.

Usage
-----
    python3 tools/f821_gate.py --check             # CI: fail on new findings
    python3 tools/f821_gate.py --write-baseline    # after fixing findings
    python3 tools/f821_gate.py --check --json out.json

Exit codes: 0 clean against baseline, 1 new/increased findings, 2 the scan could
not be run (ruff missing, unparsable output) -- a gate that cannot measure must
not report success.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

DEFAULT_BASELINE = ".github/f821_baseline.json"
_NAME_RE = re.compile(r"Undefined name [`'\"]?(?P<name>[A-Za-z_][A-Za-z0-9_.]*)")

# Paths whose findings are "annotation / scope artefacts" are NOT special-cased:
# the baseline pins them like everything else, so the count is honest and a fix
# shows up as a removable entry rather than as invisible noise.


def find_ruff() -> str:
    for candidate in (shutil.which("ruff"), shutil.which("ruff.exe")):
        if candidate:
            return candidate
    # `python3 -m ruff` is how ci.yml installs it when the console script is absent.
    try:
        subprocess.run([sys.executable, "-m", "ruff", "--version"],
                       check=True, capture_output=True, timeout=60)
        return f"{sys.executable} -m ruff"
    except Exception:
        raise SystemExit("f821_gate: ruff is not installed (pip install ruff)")


def run_ruff(ruff: str, root: str) -> list[dict]:
    cmd = ruff.split() + ["check", "--select", "F821", "--output-format", "json",
                          "--no-cache", "."]
    proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=1800)
    if proc.returncode not in (0, 1):
        raise SystemExit(f"f821_gate: ruff failed (exit {proc.returncode}):\n{proc.stderr[-2000:]}")
    payload = proc.stdout.strip()
    if not payload:
        raise SystemExit("f821_gate: ruff produced no JSON; refusing to report a clean scan")
    try:
        return json.loads(payload)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"f821_gate: unparsable ruff output ({exc})")


def classify(findings: list[dict], root: str) -> dict[str, int]:
    """Group findings as ``relative/path.py::symbol -> count``.

    Counted per symbol, not per line: line numbers move with every edit, and a
    gate that churns on reordering is a gate people regenerate without reading.
    """
    counts: dict[str, int] = {}
    for finding in findings:
        path = os.path.relpath(finding.get("filename", ""), root).replace(os.sep, "/")
        match = _NAME_RE.search(finding.get("message", ""))
        symbol = match.group("name") if match else finding.get("message", "?")[:40]
        key = f"{path}::{symbol}"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def load_baseline(path: str) -> dict[str, int]:
    if not os.path.exists(path):
        raise SystemExit(f"f821_gate: baseline not found at {path} "
                         "(run --write-baseline once and commit the file)")
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    entries = data.get("entries", {})
    if not isinstance(entries, dict):
        raise SystemExit(f"f821_gate: {path} has no 'entries' mapping")
    return {str(k): int(v) for k, v in entries.items()}


def compare(current: dict[str, int], baseline: dict[str, int]) -> tuple[dict[str, int], dict[str, int], list[str]]:
    """Return (new, increased, stale) against the baseline."""
    new = {k: v for k, v in current.items() if k not in baseline}
    increased = {k: v - baseline[k] for k, v in current.items()
                 if k in baseline and v > baseline[k]}
    stale = sorted(k for k, v in baseline.items() if current.get(k, 0) < v)
    return new, increased, stale


def write_baseline(path: str, current: dict[str, int], root: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    payload = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Pinned ruff F821 findings. CI fails on any new (file, name) or any "
                "increase in count. Regenerate with: python3 tools/f821_gate.py "
                "--write-baseline",
        "total": sum(current.values()),
        "entries": current,
    }
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"f821_gate: wrote {path} with {payload['total']} finding(s) "
          f"across {len(current)} (file, name) pairs")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail on new/increased findings")
    parser.add_argument("--write-baseline", action="store_true", help="rewrite the pinned baseline")
    parser.add_argument("--baseline", default=DEFAULT_BASELINE)
    parser.add_argument("--root", default=".")
    parser.add_argument("--json", dest="json_out", help="write the grouped current findings here")
    args = parser.parse_args(argv)

    if not args.check and not args.write_baseline:
        parser.error("choose --check or --write-baseline")

    root = os.path.abspath(args.root)
    current = classify(run_ruff(find_ruff(), root), root)
    total = sum(current.values())

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"total": total, "entries": current}, fh, indent=2, sort_keys=True)

    if args.write_baseline:
        write_baseline(args.baseline, current, root)
        return 0

    baseline = load_baseline(args.baseline)
    new, increased, stale = compare(current, baseline)

    print(f"f821_gate: {total} finding(s) in {len(current)} (file, name) pairs; "
          f"baseline pins {sum(baseline.values())} across {len(baseline)} pairs")

    for key in stale:
        now = current.get(key, 0)
        print(f"  STALE  {key}: baseline {baseline[key]} -> now {now} "
              "(finding fixed or file removed; refresh the baseline)")

    failed = False
    for key, count in sorted(new.items()):
        print(f"  NEW    {key}: {count} occurrence(s) -- undefined name")
        failed = True
    for key, delta in sorted(increased.items()):
        print(f"  MORE   {key}: +{delta} (baseline {baseline[key]} -> {current[key]})")
        failed = True

    if failed:
        print("::error title=ruff F821::new undefined-name finding(s) -- bind the name "
              "or delete the dead code; do not add except NameError")
        return 1

    if stale:
        print(f"::notice title=ruff F821 baseline::{len(stale)} stale baseline entr(y/ies); "
              "run tools/f821_gate.py --write-baseline to shrink the pin")
    print("f821_gate: OK -- no new undefined names")
    return 0


if __name__ == "__main__":
    sys.exit(main())
