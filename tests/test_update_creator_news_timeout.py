"""Update Creator News: the trigger's curl cap must outlast the endpoint's real work time.

Evidence (2026-12-27)
---------------------
`.github/workflows/update-creator-news.yml` calls
`https://findtorontoevents.ca/fc/api/aggregate_creator_news.php` with `curl --max-time 30`.
The PHP walks every creator with >= 50K followers and calls Google News RSS one by one
(`set_time_limit(300)`), so a healthy answer is slow. Measured from gx10 on 2026-12-27
11:01Z: **HTTP 200 in 75.96 s**, `{"success":true,"creators_processed":142,...}`.

30 s could therefore never succeed. The workflow's logs for every run back to
2026-12-25 02:37Z (12 runs checked) show `Curl failed on attempt 1 (exit 28)` /
`News aggregation skipped: server unreachable`, and the old Check Result exited 0
anyway (fixed in PR #2834; the red since then is the real 30 s cap).

What this module enforces
-------------------------
1. The Trigger step's `--max-time` is at least the measured response time with headroom.
2. The Check Result step still fails loudly on a curl failure (so the timeout cannot
   silently go back to green).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "update-creator-news.yml"
MEASURED_SECONDS = 76


@pytest.fixture(scope="module")
def workflow() -> dict:
    assert WORKFLOW.exists(), f"missing {WORKFLOW}"
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job(workflow: dict) -> dict:
    jobs = workflow["jobs"]
    assert len(jobs) == 1, f"expected the single update-news job, found {sorted(jobs)}"
    return next(iter(jobs.values()))


def _step(workflow: dict, name: str) -> dict:
    for step in _job(workflow).get("steps") or []:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from {WORKFLOW.name}")


def _max_time_seconds(step: dict) -> int:
    run = step["run"]
    env = step.get("env") or {}
    m = re.search(r"--max-time\s+(\S+)", run)
    assert m, "the trigger step runs curl without --max-time"
    raw = m.group(1).strip("\"'")
    v = re.fullmatch(r"\$\{?(\w+)\}?", raw)
    if v:
        assert v.group(1) in env, f"{raw} is not defined in the step env"
        raw = env[v.group(1)]
    return int(str(raw).strip("\"'"))


def test_curl_max_time_outlasts_the_measured_endpoint_time(workflow: dict) -> None:
    step = _step(workflow, "Trigger News Aggregation")
    cap = _max_time_seconds(step)
    assert cap >= MEASURED_SECONDS + 60, (
        f"curl --max-time is {cap}s but the endpoint answered in {MEASURED_SECONDS}s on "
        "2026-12-27 11:01Z (HTTP 200, 142 creators) - a cap of 30 could never succeed"
    )


def test_check_result_still_fails_on_curl_failure(workflow: dict) -> None:
    run = _step(workflow, "Check Result")["run"]
    assert '"error":"curl failed' in run
    assert "exit 1" in run
