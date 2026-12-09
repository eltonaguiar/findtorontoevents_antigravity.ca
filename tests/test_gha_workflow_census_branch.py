"""Tests for the branch scope of tools/gha_workflow_census.py.

The census answers "is this workflow currently red", and "currently" has to
mean on the branch that deploys it. Until 2026-12-08 the latest-run query had no
branch filter, so the newest run on ANY branch - typically a failed push run on
an open pull-request branch - was reported as an ACTIVE red for a scheduled
workflow whose every run on main was green. Four workflows
(automated-reporting, smart-money-tracker, worldclass-intelligence,
worldclass-pipeline) were reported red that way on 2026-12-08.

Stdlib-only (unittest) like the rest of the guard suites: pytest collects it too.
"""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gha_workflow_census as census  # noqa: E402

NOW = datetime(2026, 12, 8, 20, 50, tzinfo=timezone.utc)

# The real shape of the incident: a push run on the pull-request branch failed
# at startup (invalid workflow file there), while the scheduled run on main
# succeeded the same morning.
GREEN_MAIN = {
    "id": 48022467452,
    "event": "schedule",
    "head_branch": "main",
    "conclusion": "success",
    "created_at": "2026-12-08T08:44:31Z",
}
RED_PR_BRANCH = {
    "id": 48102292752,
    "event": "push",
    "head_branch": "fix/gha-scheduled-failures-20261208",
    "conclusion": "failure",
    "created_at": "2026-12-08T16:09:00Z",
}


class FakeGh:
    """Serves the two answers a real GitHub gives for the same workflow."""

    def __init__(self):
        self.paths = []
        self.calls = 0
        self.remaining = 1000

    def get(self, path):
        self.paths.append(path)
        if "/actions/workflows?" in path:
            return {"workflows": WORKFLOWS}, {}
        if "branch=main" in path:
            runs = [GREEN_MAIN]
        else:
            runs = [RED_PR_BRANCH, GREEN_MAIN]
        return {"workflow_runs": runs}, {}


WORKFLOWS = [{"id": 1, "name": "Automated Reporting", "path": ".github/workflows/automated-reporting.yml", "state": "active"}]


class LatestRunScopeTests(unittest.TestCase):
    def test_branch_is_sent_to_the_api(self):
        gh = FakeGh()
        run = census.latest_run(gh, "o/r", 1, "main")
        self.assertEqual(run["id"], GREEN_MAIN["id"])
        self.assertIn("branch=main", gh.paths[0])
        # the PR ref has a slash - it must be url-encoded, not sent raw
        gh2 = FakeGh()
        census.latest_run(gh2, "o/r", 1, "fix/gha")
        self.assertIn("branch=fix%2Fgha", gh2.paths[0])

    def test_no_branch_keeps_the_any_branch_behaviour(self):
        gh = FakeGh()
        run = census.latest_run(gh, "o/r", 1, None)
        self.assertEqual(run["id"], RED_PR_BRANCH["id"])
        self.assertNotIn("branch=", gh.paths[0])

    def test_fetch_census_scopes_every_workflow_query(self):
        gh = FakeGh()
        original = census.Gh
        census.Gh = lambda token, timeout=30: gh  # type: ignore[assignment]
        try:
            raw = census.fetch_census("o/r", "token", workers=1, min_quota=0)
        finally:
            census.Gh = original
        self.assertEqual(raw["scope_branch"], "main")
        self.assertTrue(gh.paths, "no API calls recorded")
        for path in gh.paths:
            if "/actions/workflows/" in path and "/runs?" in path:
                self.assertIn("branch=main", path, path)

    def test_report_does_not_call_a_green_workflow_red(self):
        gh = FakeGh()
        original = census.Gh
        census.Gh = lambda token, timeout=30: gh  # type: ignore[assignment]
        try:
            raw = census.fetch_census("o/r", "token", workers=1, min_quota=0)
        finally:
            census.Gh = original
        report = census.build_report(raw, NOW, stale_days=14.0)
        self.assertEqual(report["scope_branch"], "main")
        self.assertEqual(report["red_active"], [])
        row = report["workflows"][0]
        self.assertEqual(row["conclusion"], "success")
        self.assertEqual(row["event"], "schedule")
        self.assertEqual(row["head_branch"], "main")


if __name__ == "__main__":
    unittest.main()
