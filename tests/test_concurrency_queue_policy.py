"""Contract tests for the concurrency `queue` policy (2026-12-08).

Why these exist. `queue` defaults to `single`: a concurrency group holds exactly
one pending run and a newer trigger CANCELS AND REPLACES it. The replaced run
never creates a job, so nothing reports a failure -- the classic symptom is
"my scheduled run silently skipped" with zero failed runs. `cancel-in-progress:
false` protects only the RUNNING run; it says nothing about the pending slot.

The 2026-12-08 estate audit (docs/review_2026-12-08/queue_estate_decisions.md)
raised the ceiling to `queue: max` where a dropped run is lost work. These tests
pin the two properties that keep that decision from silently regressing:

  * a literal (non-expression) concurrency group shared by more than one
    workflow has `queue: max` in EVERY member -- otherwise one workflow can
    replace another's pending run, and raising the ceiling in only one member
    leaves the shared group at one pending slot;
  * `queue` is never combined with `cancel-in-progress: true`, which GitHub
    rejects as a workflow validation error (the file would not run at all).

Expression groups (`${{ github.workflow }}-${{ github.ref }}` and friends) are
deliberately out of scope: they cannot be checked statically.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"


def _concurrency_by_file(workflow_catalog) -> dict[str, object]:
    """Workflow-level `concurrency:` per file, from the shared process-wide parse.

    This used to glob and `yaml.safe_load` every workflow itself (~1 s), memoised
    per module with lru_cache. The catalogue gives the same one-parse-per-process
    result without module-global state: a test that edits a workflow builds a
    fresh catalogue (workflow_catalog.fresh()) instead of calling cache_clear()
    and hoping no other test is mid-assertion.
    """
    return {
        name: doc.get("concurrency")
        for name, doc in workflow_catalog.mappings().items()
    }


def test_shared_literal_groups_raise_the_pending_ceiling(workflow_catalog):
    by_file = _concurrency_by_file(workflow_catalog)
    groups: dict[str, list[str]] = defaultdict(list)
    for name, concurrency in by_file.items():
        if isinstance(concurrency, dict):
            group = concurrency.get("group")
            if isinstance(group, str) and "$" + "{{" not in group:
                groups[group].append(name)

    offenders = []
    for group, members in groups.items():
        if len(members) < 2:
            continue
        for name in members:
            concurrency = by_file[name]
            if not isinstance(concurrency, dict) or concurrency.get("queue") != "max":
                offenders.append(f"{name} (group {group!r})")

    assert not offenders, (
        "these workflows share a literal concurrency group without `queue: max`, "
        "so a newer trigger still cancels the other member's pending run: "
        + ", ".join(sorted(offenders))
    )


def test_queue_is_never_combined_with_cancel_in_progress_true(workflow_catalog):
    offenders = []
    for name, concurrency in _concurrency_by_file(workflow_catalog).items():
        if not isinstance(concurrency, dict):
            continue
        if "queue" in concurrency and concurrency.get("cancel-in-progress") is True:
            offenders.append(name)
    assert not offenders, (
        "`queue` with `cancel-in-progress: true` is a workflow validation error: "
        + ", ".join(sorted(offenders))
    )
