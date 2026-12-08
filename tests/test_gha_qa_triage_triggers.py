#!/usr/bin/env python3
"""Regression test: `gha_qa.py triage` must build its workflow entries.

The workflow list was built as a dict literal that stored parse_triggers() under the key
"_trig" and then read `_trig` as a variable in its sibling entries. Every `triage`
invocation therefore died with `NameError: name '_trig' is not defined` before writing a
single workflow entry -- the entire workflow half of the triage (schedule coverage, cron
inventory, NEVER_RUN detection) was unreachable, and nothing noticed because the crash
looked like a tool error rather than a finding.

Run: python3 tests/test_gha_qa_triage_triggers.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import gha_qa  # noqa: E402

REPO = "example/repo"
WORKFLOW_PATH = ".github/workflows/gates.yml"
WORKFLOW_YAML = """name: gates
on:
  schedule:
    - cron: "5 * * * *"
  workflow_dispatch:
jobs:
  gates:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
"""


class FakeGh:
    """Just enough of Gh: one workflow, no probe answers, zeroed call counters."""

    calls_live = 0
    calls_cached = 0
    rate_limit_hits = 0
    rate_limit_reset = None
    dead = False
    errors = ()

    def paginate(self, *a, **k):
        return ([{"name": "gates", "id": 11, "path": WORKFLOW_PATH,
                  "state": "active", "html_url": "https://example.invalid/gates"}], [])

    def api(self, *a, **k):
        return gha_qa.GhResult(False, None, "not found", 1, "notfound")

    def rate_limit(self, *a, **k):
        return {}


def args(runs_path):
    return types.SimpleNamespace(
        repos=[REPO], stall_minutes=60, runs=runs_path, inventory=None,
        limit=30, e3_threshold=8, probe_budget=0, verbose=False,
        refresh=False, json=True, out=None,
    )


def main():
    with tempfile.TemporaryDirectory() as d:
        checkout = os.path.join(d, "checkout")
        os.makedirs(os.path.join(checkout, ".github", "workflows"))
        with open(os.path.join(checkout, WORKFLOW_PATH), "w", encoding="utf-8") as fh:
            fh.write(WORKFLOW_YAML)
        run = {"repo": REPO, "workflow": "gates", "workflow_id": 11, "run_id": 1,
               "run_number": 1, "run_attempt": 1, "event": "schedule",
               "status": "completed", "conclusion": "success", "branch": "main",
               "created_at": "2026-12-08T00:00:00Z",
               "updated_at": "2026-12-08T00:01:00Z",
               "run_started_at": "2026-12-08T00:00:00Z",
               "url": "https://example.invalid/1", "duration_s": 60}
        runs_payload = {"repos": [{"repo": REPO, "runs": [run], "errors": []}],
                        "generated_at": "2026-12-08T00:00:00Z"}
        runs_path = os.path.join(d, "runs.json")
        with open(runs_path, "w", encoding="utf-8") as fh:
            json.dump(runs_payload, fh)

        original = gha_qa.LOCAL_CHECKOUTS.get(REPO)
        gha_qa.LOCAL_CHECKOUTS[REPO] = gha_qa.Path(checkout)
        try:
            payload, _code = gha_qa.cmd_triage(args(runs_path), FakeGh())
        finally:
            if original is None:
                gha_qa.LOCAL_CHECKOUTS.pop(REPO, None)
            else:
                gha_qa.LOCAL_CHECKOUTS[REPO] = original

    wfs = (payload.get("repos") or [{}])[0].get("workflows") or []
    checks = [
        ("a workflow entry is produced at all", bool(wfs)),
        ("the schedule flag survives", bool(wfs) and wfs[0].get("has_schedule") is True),
        ("the cron survives", bool(wfs) and wfs[0].get("crons") == ["5 * * * *"]),
        ("the events survive", bool(wfs) and "schedule" in (wfs[0].get("events") or [])),
    ]
    bad = []
    for name, ok in checks:
        print("%-40s %s" % (name, "PASS" if ok else "FAIL"))
        if not ok:
            bad.append(name)
    if bad:
        print("\n%d of %d checks failed" % (len(bad), len(checks)))
        return 1
    print("\n%d/%d checks passed" % (len(checks), len(checks)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
