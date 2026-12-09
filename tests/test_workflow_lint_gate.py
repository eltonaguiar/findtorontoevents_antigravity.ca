"""Contract tests for the Workflow lint gate (.github/workflows/workflow-lint.yml).

Why these exist. On 2026-12-08 the gate ran twice over what looked like one tree
and gave two answers: a hard red at 07:01 (run 48007045545, commit 7ccda8b1) and
a silent green at 12:13 (run 48057337907, commit ebf63a8e). The green was real --
.github/actionlint.yaml had gained a scoped `queue` exemption at 07:21, 20
minutes after the red run started -- but the passing log was EMPTY, so it read as
"the same input produced a different verdict". Nothing in a log that prints
nothing can distinguish "checked 420 files, clean" from "matched no files and
linted empty stdin", and that ambiguity is the actual defect: a green lint that
cannot say what it inspected is not evidence that the workflows parse.

These tests pin the properties that make the verdict readable, and keep the one
exemption narrow:

  * the lint step reports the actionlint version, the matched file count and a
    sentinel line, so a green run states its own coverage;
  * it fails below a floor of files, so an empty or renamed glob cannot pass;
  * the step is not `continue-on-error` and has no `|| true` escape hatch;
  * the exemption is per file in .github/actionlint.yaml -- not a global
    `-ignore` flag -- and that per-file set equals the set of workflows that
    actually use `concurrency.queue`, so a stale entry and an unlisted new user
    both fail here instead of in a red-or-silent CI run.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "workflow-lint.yml"
CONFIG = REPO_ROOT / ".github" / "actionlint.yaml"
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

QUEUE_MESSAGE = 'unexpected key "queue" for "concurrency" section'


@pytest.fixture(scope="module")
def lint_step() -> dict:
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = doc["jobs"]["actionlint"]
    for step in job["steps"]:
        if step.get("name", "").startswith("actionlint (structural"):
            return step
    raise AssertionError("the actionlint step is gone from workflow-lint.yml")


@pytest.fixture(scope="module")
def lint_run(lint_step) -> str:
    run = lint_step.get("run")
    assert isinstance(run, str) and run.strip(), "the lint step must be a `run:` step"
    return run


@pytest.fixture(scope="module")
def config() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}


def _workflow_files() -> list[Path]:
    return sorted(WORKFLOW_DIR.glob("*.yml"))


def _blocks_with_queue(doc: dict) -> bool:
    """True when `queue` appears in ANY `concurrency:` block in the document.

    actionlint validates both the workflow-level block and every job-level
    block, so the exemption set has to cover both. deploy-fte-events-json.yml
    and deploy-fte-integrations.yml set `queue` on a job, not at the top level:
    scanning only `doc["concurrency"]` would call their per-file exemption
    "unused" and fail here while CI was legitimately green.
    """
    top = doc.get("concurrency")
    if isinstance(top, dict) and "queue" in top:
        return True
    jobs = doc.get("jobs")
    if isinstance(jobs, dict):
        for job in jobs.values():
            concurrency = (job or {}).get("concurrency") if isinstance(job, dict) else None
            if isinstance(concurrency, dict) and "queue" in concurrency:
                return True
    return False


def _queue_users() -> set[str]:
    """Workflows whose workflow- or job-level `concurrency:` sets `queue`."""
    users: set[str] = set()
    for path in _workflow_files():
        doc = yaml.safe_load(path.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(doc, dict):
            continue
        if _blocks_with_queue(doc):
            users.add(f".github/workflows/{path.name}")
    return users


# --- the gate states what it inspected ------------------------------------- #


def test_the_step_reports_the_binary_version(lint_run):
    assert "./actionlint --version" in lint_run, (
        "a green run must name the binary it ran; a different actionlint build "
        "with the same pin is one of the ways two verdicts get explained"
    )


def test_the_step_prints_the_file_count(lint_run):
    assert "workflow files matched" in lint_run
    assert re.search(r"\$\{\#files\[@\]\}|\$\{count\}", lint_run), (
        "the count line must interpolate the matched-file count, not a constant"
    )


def test_the_step_ends_with_a_sentinel_line(lint_run):
    assert "actionlint OK on" in lint_run, (
        "the sentinel is what lets a reader of the log tell a clean sweep from "
        "a skipped or empty one"
    )
    # It has to come AFTER the lint command, or it reports on nothing.
    assert lint_run.index("actionlint OK on") > lint_run.index("./actionlint -no-color")


def test_the_step_lints_the_matched_files_not_a_literal_glob(lint_run):
    # Passing "${files[@]}" means the shell expanded the glob into an array that
    # the count guard already validated. A bare .github/workflows/*.yml is the
    # shape that lints empty stdin when the glob matches nothing.
    assert '"${files[@]}"' in lint_run
    assert not re.search(r"^\s*\./actionlint[^\n]*\s\.github/workflows/\*\.yml\s*$", lint_run, re.M)


# --- it cannot be green over (almost) nothing ------------------------------ #


def test_the_step_fails_below_a_file_floor(lint_run):
    m = re.search(r"^\s*MIN_FILES=(\d+)\s*$", lint_run, re.M)
    assert m, "the lint step must declare MIN_FILES"
    assert int(m.group(1)) >= 300, "the floor must be high enough to catch a broken glob"
    assert re.search(r"if \(\( count < MIN_FILES \)\); then", lint_run), (
        "the floor must actually gate the step"
    )
    assert "exit 1" in lint_run


def test_the_repo_actually_has_more_files_than_the_floor(lint_run):
    """Mirror of test_workflow_dir_is_actually_scanned for this gate.

    If the floor ever exceeds the real workflow count, the gate goes red for
    every commit; if the count collapses, the gate is about to lint nothing.
    """
    floor = int(re.search(r"^\s*MIN_FILES=(\d+)\s*$", lint_run, re.M).group(1))
    files = _workflow_files()
    assert len(files) > floor, (
        f"only {len(files)} workflow files on disk but the gate requires {floor}"
    )


# --- it is a gate, not a masker -------------------------------------------- #


def test_the_step_is_not_continue_on_error(lint_step):
    assert "continue-on-error" not in lint_step
    assert lint_step.get("continue-on-error") is not True


def test_the_step_has_no_swallow_escape_hatch(lint_run):
    for bad in ("|| true", "|| :", "|| exit 0", "set +e"):
        assert bad not in lint_run, f"{bad!r} would turn a red lint into a green one"


# --- one exemption, scoped to its files ------------------------------------ #


def test_there_is_no_global_ignore_flag(lint_run):
    assert "-ignore" not in lint_run, (
        "the `queue` exemption belongs in .github/actionlint.yaml per file; a "
        "global -ignore would also swallow the same message in a workflow that "
        "really did get concurrency wrong"
    )


def test_the_exemption_set_equals_the_set_of_queue_users(config):
    exempted = set((config.get("paths") or {}).keys())
    assert exempted == _queue_users(), (
        "the `queue` exemption must name exactly the workflows that use the key.\n"
        f"  exempted but unused: {sorted(exempted - _queue_users())}\n"
        f"  uses queue, not exempted: {sorted(_queue_users() - exempted)}"
    )


def test_the_exemption_matches_actionslint_message(config):
    for path, rules in (config.get("paths") or {}).items():
        ignores = (rules or {}).get("ignore") or []
        assert QUEUE_MESSAGE in ignores, f"{path} is exempted from something else"


def test_the_self_hosted_label_is_still_declared(config):
    # The other half of the config: without `gx10` declared, eight ops-ftp
    # workflows fail as [runner-label] and the gate is red for the wrong reason.
    labels = ((config.get("self-hosted-runner") or {}).get("labels") or [])
    assert "gx10" in labels
<<<<<<< HEAD
=======


def test_the_config_has_no_duplicate_mapping_keys():
    """A duplicate key is invisible to PyYAML and fatal to actionlint.

    Measured 2026-12-09: `.github/actionlint.yaml` carried the same two `queue`
    exemptions twice - once inline, once appended with a comment - and the
    workflow lint died on EVERY run before linting a single file::

        could not parse config file ".github/actionlint.yaml":
        yaml: unmarshal errors:
          line 127: mapping key ".github/workflows/deploy-battleground-ftp.yml"
                    already defined at line 78
          line 130: mapping key ".github/workflows/deploy-findcryptopairs-ftp.yml"
                    already defined at line 81

    exit 3, 37 failed runs in 4.5 hours, zero workflows checked. `yaml.safe_load`
    keeps the last duplicate silently, so every other test in this file passed
    while the gate was dead.

    The duplicate existed on neither side alone: the PR head had 126 lines and no
    duplicates, main had 22 unique entries, and only the pull_request MERGE TREE
    carried both copies. That is why this check has to read the file text rather
    than a parsed dict - a dict cannot remember that a key appeared twice.
    """
    raw = CONFIG.read_text(encoding="utf-8", errors="replace")

    class _Strict(yaml.SafeLoader):
        pass

    def _reject_duplicates(loader, node, deep=False):
        seen = {}
        for key_node, _value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in seen:
                raise AssertionError(
                    "duplicate mapping key %r at line %d (first defined at line %d): "
                    "PyYAML accepts this silently and actionlint exits 3 on it, so the "
                    "whole lint gate never runs"
                    % (key, key_node.start_mark.line + 1, seen[key])
                )
            seen[key] = key_node.start_mark.line + 1
        return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)

    _Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _reject_duplicates)
    parsed = yaml.load(raw, Loader=_Strict)
    assert isinstance(parsed, dict) and parsed, "actionlint.yaml did not parse to a mapping"
>>>>>>> origin/main
