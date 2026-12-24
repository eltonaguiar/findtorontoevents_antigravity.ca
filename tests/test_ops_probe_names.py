"""Contract tests for the temporary PHP the two ops probe workflows put on the served docroot.

Why these exist. `.github/workflows/ops-ftp-names.yml` and
`.github/workflows/ops-ftp-php-test.yml` are dispatch-only diagnostics that upload
`<?php echo "ok"; ?>` stubs into `/findtorontoevents.ca` - the same docroot the db-sync
workflows serve their real runners from - and delete them afterwards. Two failure modes
made that unsafe (card Home-107):

  * A probe named `db_export_tmp.php` or `_db_export_tmp.php` shares its name with the file
    db-sync-to-mirror publishes (`EXPORT_SCRIPT_PATH`, `put ... -o $EXPORT_SCRIPT_PATH`).
    When cleanup does not run, the leftover stub shadows the production runner and answers
    HTTP 200 `ok`, which reads as a healthy export. A name a sync run also writes can never
    be evidence about the host, so it must not be probed at all; the same holds for any name
    deployed into `_sync_tmp/` (every `scripts/sync/*.php` basename).
  * Cleanup used to be the tail of the same `run:` block that did the upload, so any failure
    before it - the probe step's own `set +e` loop included - skipped it and left the stubs
    served indefinitely. Deletion therefore has to be its own step with `if: always()` in the
    same job.

Both checks read the YAML and inspect only what the steps *do*: `put ... -o <name>`
destinations, the `for <var> in <names>` lists that drive those puts, and `rm -f` argument
lists. Free text is ignored on purpose - these workflows document the collisions in comments,
so a substring scan over the file would be red on a correct file.

Nothing here parses shell in general: the two files are small, fixed, and the patterns are
the ones they actually use. A probe written in a shape these regexes do not see would pass
silently, which is why the probe-name rule is also asserted as a prefix on every name found.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

PROBE_WORKFLOWS = ("ops-ftp-names.yml", "ops-ftp-php-test.yml")

# Names a db-sync run writes to the live docroot. Not probed, ever.
FORBIDDEN_NAMES = frozenset({"db_export_tmp.php", "_db_export_tmp.php"})

# Every `scripts/sync/*.php` is mput into `_sync_tmp/` by db-sync-bidirectional, so any of
# those basenames is a served production name too. Read from the tree rather than hardcoded.
SYNC_SCRIPT_DIR = REPO_ROOT / "scripts" / "sync"

# The only safe shape for a stub on a served docroot: a prefix nothing else uses.
PROBE_PREFIX = "_opsprobe_"

_PUT_RE = re.compile(r"^\s*put\s+(\S+)\s+-o\s+(\S+)\s*$", re.MULTILINE)
_FOR_IN_RE = re.compile(r"^\s*for\s+\w+\s+in\s+(.+?)\s*;?\s*do\s*$", re.MULTILINE)
_RM_RE = re.compile(r"^\s*rm\s+(?:-[A-Za-z]+\s+)*(.+)$", re.MULTILINE)


def _steps(workflow: dict):
    """(job_id, step) for every step in a workflow document."""
    for job_id, job in (workflow.get("jobs") or {}).items():
        for step in job.get("steps") or []:
            yield job_id, step


def _upload_names(run: str) -> set[str]:
    """Docroot names this run block creates.

    `put <src> -o <name>` is the actual upload destination; the `for <var> in <list>` line is
    how the files those puts read are created, so its bare-name tokens are uploads as well
    (URLs are skipped - one workflow loops over fetch URLs the same way).
    """
    names = {dst for _src, dst in _PUT_RE.findall(run)}
    for token_list in _FOR_IN_RE.findall(run):
        names.update(
            token
            for token in token_list.split()
            if "://" not in token and not token.isdigit()
        )
    return {name.strip("'\"") for name in names}


def _deleted_names(run: str) -> set[str]:
    names: set[str] = set()
    for arg_list in _RM_RE.findall(run):
        names.update(token for token in arg_list.split() if not token.startswith("-"))
    return {name.strip("'\"") for name in names}


def _load(files):
    for name in files:
        path = WORKFLOW_DIR / name
        assert path.is_file(), f"missing workflow: {path}"
        yield name, yaml.safe_load(path.read_text(encoding="utf-8"))


def _probe_uploads():
    """(workflow name, job id, step index, step, upload names) for every probing step."""
    for workflow_name, doc in _load(PROBE_WORKFLOWS):
        for job_id, job in (doc.get("jobs") or {}).items():
            for index, step in enumerate(job.get("steps") or []):
                run = step.get("run") or ""
                if not _PUT_RE.search(run):
                    continue
                yield workflow_name, job_id, index, step, _upload_names(run)


def test_no_probe_uploads_a_name_a_sync_run_owns():
    forbidden = set(FORBIDDEN_NAMES)
    if SYNC_SCRIPT_DIR.is_dir():
        forbidden.update(path.name for path in SYNC_SCRIPT_DIR.glob("*.php"))

    offenders = []
    seen_any = False
    for workflow_name, job_id, _index, _step, uploads in _probe_uploads():
        seen_any = True
        offenders.extend(
            f"{workflow_name} job {job_id} uploads {name!r}"
            for name in sorted(uploads & forbidden)
        )

    assert seen_any, (
        "no probed upload found in any of "
        f"{', '.join(PROBE_WORKFLOWS)} - the parse stopped matching the files, "
        "so this test is no longer checking anything"
    )
    assert not offenders, (
        "these probe uploads reuse a name a db-sync run writes to the same docroot, so a "
        "leftover stub shadows the production runner and answers 200 ok: "
        + "; ".join(offenders)
    )


def test_every_probe_name_carries_the_non_colliding_prefix():
    offenders = []
    for workflow_name, job_id, _index, _step, uploads in _probe_uploads():
        offenders.extend(
            f"{workflow_name} job {job_id} uploads {name!r}"
            for name in sorted(uploads)
            if not name.startswith(PROBE_PREFIX)
        )

    assert not offenders, (
        f"probe names on the served docroot must start with {PROBE_PREFIX!r}: "
        + "; ".join(offenders)
    )


def test_deletion_is_a_separate_step_that_always_runs():
    """Cleanup must be its own step, `if: always()`, in the job that did the upload."""
    problems = []
    checked = 0
    for workflow_name, doc in _load(PROBE_WORKFLOWS):
        for job_id, job in (doc.get("jobs") or {}).items():
            steps = job.get("steps") or []
            uploads: set[str] = set()
            upload_indices = []
            for index, step in enumerate(steps):
                run = step.get("run") or ""
                if _PUT_RE.search(run):
                    uploads |= _upload_names(run)
                    upload_indices.append(index)
            if not upload_indices:
                continue
            checked += 1

            delete_steps = [
                (index, step)
                for index, step in enumerate(steps)
                if _deleted_names(step.get("run") or "") & uploads
            ]
            if not delete_steps:
                problems.append(
                    f"{workflow_name} job {job_id}: no step deletes the uploads "
                    f"{sorted(uploads)}"
                )
                continue

            for index, step in delete_steps:
                condition = str(step.get("if") or "").strip()
                normalised = condition.replace("$" + "{{", "").replace("}}", "").strip()
                if normalised != "always()":
                    problems.append(
                        f"{workflow_name} job {job_id} step {index} "
                        f"({step.get('name')!r}) deletes the probes but its condition is "
                        f"{condition or '<none>'}, not always()"
                    )
                if index < max(upload_indices):
                    problems.append(
                        f"{workflow_name} job {job_id} step {index} "
                        f"({step.get('name')!r}) deletes the probes before every upload step"
                    )

            if not any(_deleted_names(step.get("run") or "") >= uploads
                       for _index, step in delete_steps):
                problems.append(
                    f"{workflow_name} job {job_id}: no single delete step removes all of "
                    f"{sorted(uploads)}, so a failure between steps leaves residue"
                )

    assert checked == len(PROBE_WORKFLOWS), (
        f"expected an upload step in each of {', '.join(PROBE_WORKFLOWS)}, "
        f"found one in {checked}"
    )
    assert not problems, "probe cleanup is not fail-safe: " + "; ".join(problems)
