#!/usr/bin/env python3
"""Replay the Protected Path Guard's merge-base sha validation.

Why this exists
---------------
`gh api ... --jq .merge_base_commit.sha` prints the JSON error body when the
request fails and --jq has nothing to filter. GitHub's compare API answers 422
"Sorry, this diff is taking too long to generate" for a range cut from a very
deep branch. The guard step then took that prose as the range start and exited
at its hex check ("range endpoints are not hex shas", exit 2) -- a red job on a
PR that deleted nothing under a protected root (run 48196836908, PR #1572).

The fix is a 40-hex-sha gate around the value. This test extracts the shipped
block between its sentinel comments and runs it, so a later edit cannot quietly
drop the gate or move it after the assignment it is meant to protect.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "protected-path-guard.yml")

BEGIN = "# BEGIN fork-sha-validation"
END = "# END fork-sha-validation"

BASE_SHA = "9caafcf5c5e90e73de5d5bc1c9b822bce63facb6"
HEAD_SHA = "2c0badd822dad893eb1ea035c26dc046cbe98093"

ERROR_422 = (
    '{"message":"Server Error: Sorry, this diff is taking too long to generate.",'
    '"errors":[{"resource":"Comparison","field":"diff","code":"not_available"}],'
    '"status":"422"}'
)


def workflow_text():
    with open(WORKFLOW, "r", encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


def extract_block(text):
    start = text.index(BEGIN)
    stop = text.index(END, start)
    lines = text[start:stop].splitlines()[1:]  # drop the BEGIN comment
    # workflow bodies are indented by 12 spaces under `run: |`
    body = [ln[12:] if ln.startswith(" " * 12) else ln for ln in lines]
    return "\n".join(body).strip("\n") + "\n"


def find_bash():
    """First shell that actually runs POSIX sh - Windows has WSL/quirk shells.

    A silently-wrong interpreter would turn this test into a false alarm, so
    the shell is probed and the replay is skipped (not failed) when none works.
    """
    candidates = [
        os.environ.get("TEST_BASH"),
        shutil.which("bash"),
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\cygwin64\bin\bash.exe",
        "/bin/bash",
        "/usr/bin/bash",
    ]
    seen = []
    for cand in candidates:
        if not cand or cand in seen or not os.path.exists(cand):
            continue
        seen.append(cand)
        try:
            proc = subprocess.run(
                [cand, "-c", "echo ok"], capture_output=True, text=True, timeout=20
            )
        except Exception:
            continue
        if proc.returncode == 0 and "ok" in proc.stdout:
            return cand
    return None


def replay(block, fork, bash):
    script = (
        "set -euo pipefail\n"
        "event_base=$EB\n"
        "head=$HD\n"
        "fork=$FORK\n"
        + block
        + 'printf "fork=[%s]\\n" "$fork"\n'
    )
    env = dict(os.environ, EB=BASE_SHA, HD=HEAD_SHA, FORK=fork)
    return subprocess.run(
        [bash, "-c", script], capture_output=True, text=True, timeout=60, env=env
    )


def main():
    text = workflow_text()
    failures = []

    # 1. Static: the compare API call and the sha gate must both exist, in that
    #    order, and the gate must sit above `base="$fork"`.
    jq = text.find(".merge_base_commit.sha")
    gate = text.find("'^[0-9a-f]{40}$'")
    assign = text.find('base="$fork"')
    if jq < 0:
        failures.append("workflow no longer queries merge_base_commit.sha")
    if gate < 0:
        failures.append("workflow has no 40-hex merge-base sha gate")
    if jq >= 0 and gate >= 0 and not jq < gate < assign:
        failures.append(
            "sha gate is not between the compare call and base=$fork "
            "(jq=%d gate=%d assign=%d)" % (jq, gate, assign)
        )

    # 2. Runtime: replay the shipped block.
    bash = find_bash()
    if bash is None:
        print("SKIP replay: no working POSIX bash on this host (static check only)")
        print("")
        if failures:
            for f in failures:
                print("FAIL: " + f)
            return 1
        print("OK: 1 static check")
        return 0

    block = extract_block(text)
    cases = [
        ("422 error body", ERROR_422, ""),
        ("whitespace-only", "  \n", ""),
        ("short sha", "9caafcf", ""),
        ("uppercase sha", BASE_SHA.upper(), ""),
        ("valid sha", BASE_SHA, BASE_SHA),
        ("valid sha + trailing space", BASE_SHA + " ", ""),
    ]
    print("bash: %s" % bash)
    for name, value, expected in cases:
        proc = replay(block, value, bash)
        got = re.search(r"^fork=\[(.*)\]$", proc.stdout, re.M)
        got = got.group(1) if got else "<missing>"
        ok = proc.returncode == 0 and got == expected
        if expected == "" and ERROR_422 in value:
            ok = ok and "::warning::compare API returned no merge-base sha" in proc.stdout
        print("%-24s rc=%d fork=[%s] %s" % (name, proc.returncode, got[:40], "PASS" if ok else "FAIL"))
        if not ok:
            failures.append("%s: expected fork=[%s], got [%s], rc=%d, stderr=%s"
                            % (name, expected, got[:80], proc.returncode, proc.stderr.strip()[:200]))

    print("")
    if failures:
        for f in failures:
            print("FAIL: " + f)
        return 1
    print("OK: %d replay cases + 1 static check" % len(cases))
    return 0


if __name__ == "__main__":
    sys.exit(main())
