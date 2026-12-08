"""Tests for the stale-queue reaper in tools/gha_queue_audit.py.

Why these tests exist: a run that enters a `cancel-in-progress: false` group and
never starts is never expired by GitHub. Run 36580338652 sat in `queued` from
2026-09-29T14:07:55Z until an explicit cancel at 2026-10-04T04:55:26Z (4.6 days)
and starved the `github-pages` group. The reaper is the only automatic remedy,
so these tests pin its two load-bearing properties:

1. It finds the zombie from a *status-filtered* query (not a recency window), so
   a run older than any page of recent runs is still seen.
2. It only writes when asked: `--dry-run` posts nothing, and a live reap
   force-cancels exactly the stale run and records id/workflow/queued-age in the
   report's `cancelled` section.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tools import gha_queue_audit as reaper

FIXTURE = Path(__file__).with_name("fixtures") / "gha_run_36580338652.json"
# The 11-hour-old, zero-job `queued` phantom the recency scan could not see.
ORPHAN_FIXTURE = Path(__file__).with_name("fixtures") / "gha_queued_orphan_11h.json"
REPO = "eltonaguiar/findtorontoevents_antigravity.ca"
ZOMBIE_ID = 36580338652
RUN_RE = re.compile(r"^/repos/[^/]+/[^/]+/actions/runs/(\d+)$")
JOBS_RE = re.compile(r"^/repos/[^/]+/[^/]+/actions/runs/(\d+)/jobs$")
CANCEL_RE = re.compile(r"^/repos/[^/]+/[^/]+/actions/runs/(\d+)/force-cancel$")


def _fixture_payload():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def zombie_run(**overrides):
    """The real run as it looked while queued: never started, never expired."""
    data = _fixture_payload()
    data.pop("_provenance", None)
    data["status"] = "queued"
    data["conclusion"] = None
    data.update(overrides)
    return data


def orphan_11h(**overrides):
    """The 11 h zero-job phantom (state as recorded on 2026-12-08)."""
    data = json.loads(ORPHAN_FIXTURE.read_text(encoding="utf-8"))
    data.pop("_provenance", None)
    data.update(overrides)
    return data


def _dt(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class FakeResponse:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text else json.dumps(payload or {})

    def json(self):
        return self._payload


class FakeGitHub:
    """Routes the reaper's calls to an in-memory queue."""

    def __init__(self, runs, live_status=None, deny_write=False, orphan_ids=()):
        self.runs = list(runs)
        self.live_status = dict(live_status or {})
        self.deny_write = deny_write
        self.orphan_ids = set(orphan_ids)
        self.calls = []

    def __call__(self, method, path, token, **kwargs):
        params = kwargs.get("params") or {}
        self.calls.append((method, path, params))
        if method == "GET" and path.endswith("/actions/runs"):
            status = params.get("status")
            chunk = [r for r in self.runs if status is None or r["status"] == status]
            return FakeResponse(200, {"total_count": len(chunk), "workflow_runs": chunk})
        m = JOBS_RE.match(path)
        if method == "GET" and m:
            rid = int(m.group(1))
            count = 0 if rid in self.orphan_ids else 1
            return FakeResponse(200, {"total_count": count, "jobs": []})
        m = RUN_RE.match(path)
        if method == "GET" and m:
            rid = int(m.group(1))
            run = next((r for r in self.runs if r["id"] == rid), None)
            if run is None:
                return FakeResponse(404, {"message": "Not Found"})
            return FakeResponse(200, {**run, "status": self.live_status.get(rid, run["status"])})
        m = CANCEL_RE.match(path)
        if method == "POST" and m:
            if self.deny_write:
                return FakeResponse(403, {"message": "Resource not accessible by integration"})
            rid = int(m.group(1))
            if rid in self.orphan_ids:
                return FakeResponse(409, {"message": "Cannot cancel a workflow run that has not been queued yet."})
            if self.live_status.get(rid) == "completed" or rid not in {r["id"] for r in self.runs}:
                return FakeResponse(409, {"message": "Cannot cancel a workflow run that is completed."})
            return FakeResponse(202, None, text="")
        return FakeResponse(500, {"message": f"unexpected {method} {path}"})

    def posted(self):
        return [c for c in self.calls if c[0] == "POST"]


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    # main() must not fall back to the real recent-runs scan in tests.
    monkeypatch.setattr(reaper, "load_runs", lambda *a, **k: [])
    return monkeypatch


def _run_main(gh, tmp_path, argv):
    gh_module = reaper
    out = tmp_path / "gha_queue_audit.json"
    rc = gh_module.main(["--out", str(out)] + argv)
    return rc, json.loads(out.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# the recorded starvation
# ---------------------------------------------------------------------------

def test_reaper_would_have_caught_run_36580338652_five_days_queued():
    run = zombie_run()
    created = _dt(run["created_at"])
    picked = reaper.select_stale_queued([run], created + timedelta(days=5), 30)
    assert [p["run_id"] for p in picked] == [ZOMBIE_ID]
    assert picked[0]["queued_age_minutes"] == pytest.approx(5 * 24 * 60, abs=0.1)
    assert picked[0]["workflow"] == "Deploy Rise of the Claw Dashboard"
    assert picked[0]["status_before"] == "queued"


def test_recorded_run_proves_github_did_not_expire_it():
    """The payload shows a 4.6-day lifetime that ended as `cancelled`, not `stale`.

    GitHub has no queued-run TTL: the run sat until something cancelled it. That
    is the defect the reaper closes.
    """
    data = _fixture_payload()
    lifetime = _dt(data["updated_at"]) - _dt(data["created_at"])
    assert lifetime > timedelta(days=4, hours=14)
    assert data["conclusion"] == "cancelled"


def test_queue_scan_reports_when_the_listing_is_truncated(env):
    gh = FakeGitHub([zombie_run()])
    env.setattr(reaper, "gh_request", gh)
    meta = {}
    runs = reaper.load_queued_runs(REPO, "test-token", meta=meta)
    assert len(runs) == 1
    assert meta["api_reported_total"] == 1
    assert meta["listing_truncated"] is False


def test_queue_scan_is_status_filtered_not_recency_bounded(env):
    gh = FakeGitHub([zombie_run()])
    env.setattr(reaper, "gh_request", gh)
    runs = reaper.load_queued_runs(REPO, "test-token")
    assert [r["id"] for r in runs] == [ZOMBIE_ID]
    assert any((params or {}).get("status") == "queued" for _m, _p, params in gh.calls)


# ---------------------------------------------------------------------------
# selection rules
# ---------------------------------------------------------------------------

def test_fresh_queued_run_is_not_selected():
    run = zombie_run()
    created = _dt(run["created_at"])
    assert reaper.select_stale_queued([run], created + timedelta(minutes=29), 30) == []


def test_waiting_status_is_reaped_too():
    run = zombie_run(status="waiting")
    created = _dt(run["created_at"])
    picked = reaper.select_stale_queued([run], created + timedelta(hours=2), 30)
    assert picked and picked[0]["status_before"] == "waiting"


def test_run_without_created_at_is_never_cancelled_blind():
    run = zombie_run(created_at=None)
    assert reaper.select_stale_queued([run], datetime.now(timezone.utc), 0) == []


def test_long_serialized_workflow_is_not_reaped_before_its_own_timeout(tmp_path):
    """discord-bot.yml runs 355 min with cancel-in-progress: false.

    A newer trigger sitting `pending` behind it is by design. The reaper must
    wait for job timeout + margin before calling that a zombie, otherwise it
    would kill legitimate serialized runs every cycle.
    """
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    (wf_dir / "bot.yml").write_text("jobs:\n  bot:\n    timeout-minutes: 355\n", encoding="utf-8")
    run = zombie_run(path=".github/workflows/bot.yml")
    created = _dt(run["created_at"])

    early = reaper.select_stale_queued(
        [run], created + timedelta(minutes=300), 30, repo_root=tmp_path
    )
    assert early == []

    late = reaper.select_stale_queued(
        [run], created + timedelta(minutes=371), 30, repo_root=tmp_path
    )
    assert [p["run_id"] for p in late] == [ZOMBIE_ID]
    assert late[0]["effective_threshold_minutes"] == 370.0


def test_deploy_workflow_floor_reflects_its_declared_timeout():
    floor = reaper.workflow_queue_floor(
        ".github/workflows/deploy-riseoftheclaw.yml", reaper.REPO_ROOT
    )
    # The deploy job declares timeout-minutes: 45; margin is 15.
    assert floor >= 60.0


def test_reaper_own_run_and_workflow_are_excluded():
    own = zombie_run(id=1, workflow_id=2, path=".github/workflows/gha-queue-audit.yml")
    self_run = zombie_run(id=2, workflow_id=3, path=".github/workflows/ci.yml")
    now = _dt(own["created_at"]) + timedelta(hours=5)
    picked = reaper.select_stale_queued(
        [own, self_run],
        now,
        30,
        exclude_workflow_paths=[".github/workflows/gha-queue-audit.yml"],
        exclude_run_ids=["2"],
    )
    assert picked == []


def test_only_workflow_restricts_reaping(env, tmp_path):
    target = zombie_run(id=11, workflow_id=12, path=".github/workflows/bot.yml")
    other = zombie_run(id=13, workflow_id=14, path=".github/workflows/other.yml")
    gh = FakeGitHub([target, other])
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(
        gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "0", "--only-workflow", ".github/workflows/bot.yml"]
    )
    assert rc == 0
    assert [c["run_id"] for c in report["cancelled"]] == [11]
    assert [(m, p) for m, p, _ in gh.posted()] == [
        ("POST", f"/repos/{REPO}/actions/runs/11/force-cancel")
    ]


# ---------------------------------------------------------------------------
# dry-run vs live
# ---------------------------------------------------------------------------

def test_dry_run_posts_nothing_and_reports_would_cancel(env, tmp_path):
    gh = FakeGitHub([zombie_run()])
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "30", "--dry-run"])
    assert rc == 0
    assert gh.posted() == []
    assert report["cancelled"] == []
    assert [e["run_id"] for e in report["would_cancel"]] == [ZOMBIE_ID]
    assert report["reaper"]["enabled"] is True
    assert report["reaper"]["dry_run"] is True


def test_live_reap_force_cancels_and_records_run_workflow_queued_age(env, tmp_path):
    gh = FakeGitHub([zombie_run()])
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "30"])
    assert rc == 0
    posts = gh.posted()
    assert [(m, p) for m, p, _params in posts] == [
        ("POST", f"/repos/{REPO}/actions/runs/{ZOMBIE_ID}/force-cancel")
    ]
    cancelled = report["cancelled"]
    assert len(cancelled) == 1
    record = cancelled[0]
    assert record["run_id"] == ZOMBIE_ID
    assert record["workflow"] == "Deploy Rise of the Claw Dashboard"
    assert record["queued_age_minutes"] > 30
    assert record["mode"] == "force-cancel"
    assert record["http_status"] == 202
    assert record["ok"] is True
    assert report["reaper"]["cancelled_count"] == 1


def test_live_reap_skips_a_run_that_started_while_scanning(env, tmp_path):
    gh = FakeGitHub([zombie_run()], live_status={ZOMBIE_ID: "in_progress"})
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "30"])
    assert rc == 0
    assert gh.posted() == []
    assert report["cancelled"] == []
    assert report["reaper"]["skipped_started_since_scan"] == 1


def test_max_cancels_is_a_hard_cap(env, tmp_path):
    runs = [zombie_run(id=100 + i, workflow_id=900 + i, name=f"wf-{i}") for i in range(3)]
    gh = FakeGitHub(runs)
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-cancels", "1"])
    assert rc == 0
    assert len(gh.posted()) == 1
    assert report["reaper"]["cancelled_count"] == 1
    assert report["reaper"]["skipped_max_cancels"] == 2


def test_orphaned_queued_run_is_recorded_not_counted_as_failure(env, tmp_path):
    """GitHub's phantom variant: record says queued, never entered the queue.

    Both cancel and force-cancel answer 409 "has not been queued yet", and the
    only other documented remedy (delete) is refused while queued. Such a run
    cannot starve a concurrency group, so the reaper records it with the proof
    instead of crying failure every four hours.
    """
    gh = FakeGitHub([zombie_run()], orphan_ids={ZOMBIE_ID})
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "30"])
    assert rc == 0
    assert report["cancelled"] == []
    assert report["cancel_failures"] == []
    assert report["reaper"]["orphaned_count"] == 1
    assert report["reaper"]["failed_count"] == 0
    orphan = report["orphaned"][0]
    assert orphan["run_id"] == ZOMBIE_ID
    assert orphan["workflow"] == "Deploy Rise of the Claw Dashboard"
    assert orphan["queued_age_minutes"] > 30
    assert orphan["jobs"] == 0
    assert orphan["http_status"] == 409


def test_orphan_is_marked_non_blocking_when_a_newer_run_completed(env, tmp_path):
    newer = zombie_run(id=9, status="completed", conclusion="success", created_at="2026-12-08T01:00:00Z")
    gh = FakeGitHub([zombie_run()], orphan_ids={ZOMBIE_ID})
    env.setattr(reaper, "gh_request", gh)
    env.setattr(reaper, "load_runs", lambda *a, **k: [newer])
    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "30"])
    assert rc == 0
    orphan = report["orphaned"][0]
    assert orphan["non_blocking"] is True
    assert orphan["newer_run_completed_after"] == "2026-12-08T01:00:00Z"


def test_permission_denied_is_reported_not_swallowed(env, tmp_path):
    gh = FakeGitHub([zombie_run()], deny_write=True)
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "30"])
    assert rc == 0
    assert report["cancelled"] == []
    failure = report["cancel_failures"][0]
    assert failure["http_status"] == 403
    assert failure["ok"] is False


# ---------------------------------------------------------------------------
# write-permission probe
# ---------------------------------------------------------------------------

def test_permission_probe_treats_409_as_authorized(env, tmp_path):
    done = zombie_run(status="completed", conclusion="cancelled")
    gh = FakeGitHub([done], live_status={ZOMBIE_ID: "completed"})
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(gh, tmp_path, ["--verify-write-permission"])
    assert rc == 0
    assert report["permission_check"]["ok"] is True
    assert report["permission_check"]["http_status"] == 409


def test_permission_probe_fails_when_actions_write_missing(env, tmp_path):
    done = zombie_run(status="completed", conclusion="cancelled")
    gh = FakeGitHub([done], live_status={ZOMBIE_ID: "completed"}, deny_write=True)
    env.setattr(reaper, "gh_request", gh)
    rc, report = _run_main(gh, tmp_path, ["--verify-write-permission"])
    assert rc == 1
    assert report["permission_check"]["ok"] is False
    assert report["permission_check"]["http_status"] == 403

# ---------------------------------------------------------------------------
# report vs reaper: the same queue, one count
# ---------------------------------------------------------------------------

def test_audit_counts_an_11h_zero_job_queued_run_outside_the_recency_window(env, tmp_path):
    """Run 47995160750: "Queued stuck >30m: 0" next to "[REAP] stale>30m=2".

    `load_runs` models the 400-run recency scan, which cannot reach an 11-hour-old
    phantom while the repo produces hundreds of runs per hour. The audit path must
    still count it by querying status, and must publish the orphan split rather
    than a bare zero.
    """
    fresh = zombie_run(
        id=9001,
        status="completed",
        conclusion="success",
        created_at="2026-12-08T05:30:00Z",
    )
    env.setattr(reaper, "load_runs", lambda *a, **k: [fresh])
    phantom = orphan_11h()
    gh = FakeGitHub([phantom], orphan_ids={phantom["id"]})
    env.setattr(reaper, "gh_request", gh)

    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "30"])

    assert rc == 0
    stuck = report["queued_stuck"]
    assert [e["run_id"] for e in stuck] == [phantom["id"]]
    assert stuck[0]["age_minutes"] > 600
    # The report and the reaper must describe the same queue, in the same run.
    assert len(stuck) == report["reaper"]["stale_found"] == 1
    summary = report["queued_stuck_summary"]
    assert summary["total"] == 1
    assert summary["orphaned"] == 1
    assert summary["orphaned_run_ids"] == [phantom["id"]]
    assert summary["cancelled"] == 0
    assert summary["cancellable"] == 0
    assert summary["split_known"] is True
    assert report["reaper"]["orphaned_count"] == 1
    assert report["cancel_failures"] == []


def test_plain_audit_without_reaper_uses_the_status_loader_too(env, tmp_path):
    """`python tools/gha_queue_audit.py` must not report a clean queue either."""
    env.setattr(reaper, "load_runs", lambda *a, **k: [])
    phantom = orphan_11h()
    gh = FakeGitHub([phantom])
    env.setattr(reaper, "gh_request", gh)

    rc, report = _run_main(gh, tmp_path, [])

    assert rc == 0
    assert [e["run_id"] for e in report["queued_stuck"]] == [phantom["id"]]
    assert report["queue_scan"]["status_loader_ok"] is True
    assert report["queue_scan"]["runs_listed_by_status"] == 1
    assert report["reaper"]["enabled"] is False
    assert report["queued_stuck_summary"]["split_known"] is False
    assert report["queued_stuck_summary"]["total"] == 1


def test_cancellable_stale_run_count_matches_the_reaper(env, tmp_path):
    """The report/reaper equality is not an orphan special case."""
    env.setattr(reaper, "load_runs", lambda *a, **k: [])
    gh = FakeGitHub([zombie_run()])
    env.setattr(reaper, "gh_request", gh)

    rc, report = _run_main(gh, tmp_path, ["--cancel-stale-queued", "--max-queued-min", "30"])

    assert rc == 0
    assert len(report["queued_stuck"]) == report["reaper"]["stale_found"] == 1
    summary = report["queued_stuck_summary"]
    assert (summary["orphaned"], summary["cancellable"], summary["cancelled"]) == (0, 1, 1)


def test_status_listing_failure_is_not_published_as_a_clean_zero(env, tmp_path):
    """A loader that could not read status must not look like an empty queue."""
    env.setattr(reaper, "load_runs", lambda *a, **k: [])

    def boom(*_a, **_k):
        raise RuntimeError("500 Server Error listing status=queued")

    env.setattr(reaper, "gh_request", boom)

    rc, report = _run_main(None, tmp_path, [])

    assert rc == 1
    assert report["queue_scan"]["status_loader_ok"] is False
    assert "RuntimeError" in report["queue_scan"]["status_loader_error"]
    assert report["queued_stuck"] == []
    assert report["queued_stuck_summary"]["incomplete"] is True
