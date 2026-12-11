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
from functools import lru_cache
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"


@lru_cache(maxsize=1)
def _concurrency_by_file() -> dict[str, object]:
    """Parse every workflow once.

    Both tests in this module read this map, and the first one looks a member up
    again inside its own loop: uncached that is one full parse of the workflow
    directory per member, ~10x the whole suite's worth of YAML for a read-only
    contract check. Measured on main 2026-12-11: 430 files, 9.93s for the shared
    group test versus 0.99s for the single-pass test that follows it. The result
    is memoised for the process, which is safe because nothing in the suite
    writes .github/workflows; a test that edits a workflow must call
    `_concurrency_by_file.cache_clear()` first.
    """
    out: dict[str, object] = {}
    for path in sorted(WORKFLOW_DIR.glob("*.yml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(doc, dict):
            out[path.name] = doc.get("concurrency")
    return out


def test_shared_literal_groups_raise_the_pending_ceiling():
    by_file = _concurrency_by_file()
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


def test_queue_is_never_combined_with_cancel_in_progress_true():
    offenders = []
    for name, concurrency in _concurrency_by_file().items():
        if not isinstance(concurrency, dict):
            continue
        if "queue" in concurrency and concurrency.get("cancel-in-progress") is True:
            offenders.append(name)
    assert not offenders, (
        "`queue` with `cancel-in-progress: true` is a workflow validation error: "
        + ", ".join(sorted(offenders))
    )
