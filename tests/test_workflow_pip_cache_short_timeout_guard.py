"""Guard: no short-timeout job may use setup-python's shared `cache: pip`.

Issue #2877. `actions/setup-python` with `cache: 'pip'` restores a pip cache
shared by every workflow on the same Python version. On 2026-12-29 that cache
was 4.88 GB. A cold restore took 9-11 minutes and ate the whole timeout of
short jobs (run 52445728854, 52406477402). Two workflows were fixed one at a
time (#2872, #2876); this test closes the class of defect.

Rule: a job that sets `timeout-minutes <= 15` must not call
`actions/setup-python` with `cache: pip` (any quoting). Fix by removing the
setup-python cache input (installs in these jobs take seconds) or by moving to
a narrow per-workflow `actions/cache` step.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"
MAX_EXPOSED_TIMEOUT_MINUTES = 15

# Floors so a broken glob or parser cannot shrink the scan to nothing and pass.
# The tree had 443 workflow files and 89 `cache: pip` jobs when this guard landed.
MIN_WORKFLOW_FILES = 300
MIN_CACHE_PIP_JOBS = 50


def _is_pip_cache(value: object) -> bool:
    return str(value or "").strip().lower() == "pip"


def scan_workflows(workflow_dir: Path) -> dict:
    """Return the exposed jobs and scan totals for a workflow directory."""
    exposed: list[str] = []
    parse_errors: list[str] = []
    files_scanned = 0
    cache_pip_jobs = 0

    for path in sorted(list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml"))):
        files_scanned += 1
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:  # pragma: no cover - reported by the test
            parse_errors.append(f"{path.name}: {exc}")
            continue
        if not isinstance(doc, dict):
            continue
        jobs = doc.get("jobs")
        if not isinstance(jobs, dict):
            continue
        for job_name, job in jobs.items():
            if not isinstance(job, dict):
                continue
            timeout = job.get("timeout-minutes")
            try:
                timeout_min = int(timeout) if timeout is not None else None
            except (TypeError, ValueError):
                timeout_min = None
            for step in job.get("steps") or []:
                if not isinstance(step, dict):
                    continue
                uses = str(step.get("uses") or "")
                if not uses.startswith("actions/setup-python"):
                    continue
                with_block = step.get("with") or {}
                if not isinstance(with_block, dict):
                    continue
                if not _is_pip_cache(with_block.get("cache")):
                    continue
                cache_pip_jobs += 1
                if timeout_min is not None and timeout_min <= MAX_EXPOSED_TIMEOUT_MINUTES:
                    exposed.append(f"{path.name}:{job_name} (timeout {timeout_min}m)")

    return {
        "exposed": sorted(exposed),
        "parse_errors": parse_errors,
        "files_scanned": files_scanned,
        "cache_pip_jobs": cache_pip_jobs,
    }


def _write(root: Path, name: str, body: str) -> None:
    workflows = root / ".github" / "workflows"
    workflows.mkdir(parents=True, exist_ok=True)
    (workflows / name).write_text(textwrap.dedent(body), encoding="utf-8")


def test_no_short_timeout_job_uses_shared_setup_python_pip_cache():
    result = scan_workflows(WORKFLOW_DIR)
    assert not result["parse_errors"], result["parse_errors"]
    assert result["exposed"] == [], (
        "Jobs with timeout-minutes <= %d must not use setup-python cache: pip "
        "(shared multi-GB cache; see issue #2877): %s"
        % (MAX_EXPOSED_TIMEOUT_MINUTES, ", ".join(result["exposed"]))
    )


def test_scan_covers_the_workflow_tree():
    result = scan_workflows(WORKFLOW_DIR)
    assert result["files_scanned"] >= MIN_WORKFLOW_FILES
    assert result["cache_pip_jobs"] >= MIN_CACHE_PIP_JOBS


def test_detector_catches_every_quoting_style_and_spares_safe_jobs(tmp_path: Path):
    _write(
        tmp_path,
        "exposed.yml",
        """
        name: exposed
        on: push
        jobs:
          single:
            timeout-minutes: 10
            steps:
              - uses: actions/setup-python@v7
                with:
                  python-version: '3.11'
                  cache: 'pip'
          double:
            timeout-minutes: 15
            steps:
              - uses: actions/setup-python@v7
                with:
                  python-version: '3.11'
                  cache: "pip"
          bare:
            timeout-minutes: 5
            steps:
              - uses: actions/setup-python@v7
                with:
                  python-version: '3.11'
                  cache: pip
        """,
    )
    _write(
        tmp_path,
        "safe.yml",
        """
        name: safe
        on: push
        jobs:
          long-job:
            timeout-minutes: 30
            steps:
              - uses: actions/setup-python@v7
                with:
                  python-version: '3.11'
                  cache: 'pip'
          uncached:
            timeout-minutes: 5
            steps:
              - uses: actions/setup-python@v7
                with:
                  python-version: '3.11'
        """,
    )

    result = scan_workflows(tmp_path / ".github" / "workflows")
    assert result["exposed"] == [
        "exposed.yml:bare (timeout 5m)",
        "exposed.yml:double (timeout 15m)",
        "exposed.yml:single (timeout 10m)",
    ]
    assert result["cache_pip_jobs"] == 4
