#!/usr/bin/env python3
"""Tests for scripts/concurrency_queue_lint.py.

Run with:  python3 -m pytest tests/test_concurrency_queue_lint.py -q
(or)       python3 -m unittest discover -s tests -p 'test_concurrency_queue_lint.py'

Each case builds a throwaway tree, so the assertions do not depend on the state
of the real workflow estate. The first two cases are the ones that must bite:
the lint is worthless if a shared constant group without queue: max can pass.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import concurrency_queue_lint as lint  # noqa: E402


def write(root: str, rel: str, text: str) -> None:
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def wf(group: str, *, queue: str | None = None, cancel: str = "false", cron: str | None = "0 * * * *") -> str:
    body = ["name: t", "'on':"]
    body.append(f"  schedule:\n    - cron: '{cron}'" if cron else "  workflow_dispatch:")
    body.append("\nconcurrency:")
    body.append(f"  group: {group}")
    body.append(f"  cancel-in-progress: {cancel}")
    if queue:
        body.append(f"  queue: {queue}")
    body.append("\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n      - run: 'true'\n")
    return "\n".join(body) + "\n"


class LintTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.durations = os.path.join(self.root, "durations.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def audit(self) -> dict:
        return lint.audit(self.root, self.durations)

    def test_shared_constant_group_without_queue_max_is_an_error(self) -> None:
        write(self.root, ".github/workflows/a.yml", wf("shared-ftp"))
        write(self.root, ".github/workflows/b.yml", wf("shared-ftp", queue="max"))
        report = self.audit()
        self.assertEqual(len(report["errors"]), 1)
        err = report["errors"][0]
        self.assertEqual(err["workflow"], ".github/workflows/a.yml")
        self.assertIn("shared-ftp", err["reason"])
        self.assertIn("queue: max", err["reason"])

    def test_shared_constant_group_all_queue_max_is_clean(self) -> None:
        write(self.root, ".github/workflows/a.yml", wf("shared-ftp", queue="max"))
        write(self.root, ".github/workflows/b.yml", wf("shared-ftp", queue="max"))
        report = self.audit()
        self.assertEqual(report["errors"], [])

    def test_queue_max_with_cancel_in_progress_is_an_error(self) -> None:
        write(self.root, ".github/workflows/a.yml", wf("solo", queue="max", cancel="true"))
        report = self.audit()
        reasons = " ".join(e["reason"] for e in report["errors"])
        self.assertIn("validation error", reasons)

    def test_templated_groups_are_not_treated_as_shared(self) -> None:
        expr = "${{ github.workflow }}-${{ github.ref }}"
        write(self.root, ".github/workflows/a.yml", wf(expr))
        write(self.root, ".github/workflows/b.yml", wf(expr))
        self.assertEqual(self.audit()["errors"], [])

    def test_warns_when_median_exceeds_trigger_interval(self) -> None:
        write(self.root, ".github/workflows/slow.yml", wf("solo-slow", cron="0 * * * *"))
        write(self.root, "durations.json", json.dumps(
            {"workflows": {".github/workflows/slow.yml": {"median_minutes": 74.0,
                                                          "shortest_interval_minutes": 60.0,
                                                          "runs_considered": 12}}}))
        report = self.audit()
        self.assertEqual(len(report["warnings"]), 1)
        w = report["warnings"][0]
        self.assertEqual(w["median_minutes"], 74.0)
        self.assertEqual(w["shortest_interval_minutes"], 60.0)

    def test_no_warning_when_run_is_shorter_than_interval(self) -> None:
        write(self.root, ".github/workflows/fast.yml", wf("solo-fast", cron="0 * * * *"))
        write(self.root, "durations.json", json.dumps(
            {"workflows": {".github/workflows/fast.yml": {"median_minutes": 2.0,
                                                          "shortest_interval_minutes": 60.0,
                                                          "runs_considered": 12}}}))
        self.assertEqual(self.audit()["warnings"], [])

    def test_warning_is_suppressed_when_cancel_in_progress_blocks_queue_max(self) -> None:
        write(self.root, ".github/workflows/c.yml", wf("solo-cancel", cancel="true", cron="0 * * * *"))
        write(self.root, "durations.json", json.dumps(
            {"workflows": {".github/workflows/c.yml": {"median_minutes": 90.0,
                                                       "shortest_interval_minutes": 60.0,
                                                       "runs_considered": 5}}}))
        report = self.audit()
        self.assertEqual(report["warnings"], [])
        self.assertEqual(len(report["suppressed_warnings"]), 1)

    def test_job_level_groups_are_scanned(self) -> None:
        text = (
            "name: t\n'on':\n  workflow_dispatch:\njobs:\n  deploy:\n    runs-on: ubuntu-latest\n"
            "    concurrency:\n      group: shared-job-group\n      cancel-in-progress: false\n"
            "    steps:\n      - run: 'true'\n"
        )
        write(self.root, ".github/workflows/j1.yml", text)
        write(self.root, ".github/workflows/j2.yml", text)
        report = self.audit()
        self.assertEqual(len(report["errors"]), 2)
        self.assertEqual({e["scope"] for e in report["errors"]}, {"job:deploy"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
