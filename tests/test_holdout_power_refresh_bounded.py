"""The scheduled holdout-power refresh must commit through the bounded index-only path.

`.github/workflows/holdout-power-refresh.yml` is the daily producer for
`docs/review_2026-12-08/holdout_power_gate.{json,md}` (issue #2765). Its first
version called `.github/scripts/safe_commit_push.sh` with no overrides, which is
the helper's default NON-index flow: stash, blobless fetch, rebase pull, merge pull
(-X ours), stash pop, commit, push. That shape is what exhausted the 360 s budget on
the low-score tracker three days running
(runs 51791237877, 51593260612, 51032468048 - see
updates/2026-12-25-low-score-tracker-push-budget.md) and what lets a stale checkout
win a `-X ours` merge (updates/2026-12-22-safe-push-shallow-baseline-revert.md).

Index-only mode never rebases or merges the working tree: it fetches origin's tip
blobless, builds a commit whose parent is that tip and whose tree is origin's tree
with only the listed files replaced, and pushes. A lost race costs one cheap fetch.
The target branch is the helper's: SAFE_PUSH_BRANCH, else GITHUB_REF_NAME on a
workflow_dispatch (so a branch dispatch commits to that branch), else main.
"""
from pathlib import Path
import json
import os
import shutil
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
GIT = shutil.which("git") or "git"
WORKFLOW = ROOT / ".github" / "workflows" / "holdout-power-refresh.yml"
STEP_NAME = "Commit the refreshed artifact"
JSON_ARTIFACT = "docs/review_2026-12-08/holdout_power_gate.json"
MD_ARTIFACT = "docs/review_2026-12-08/holdout_power_gate.md"


def _load():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job(doc):
    return doc["jobs"]["refresh"]


def _commit_step(doc):
    for step in _job(doc)["steps"]:
        if step.get("name") == STEP_NAME:
            return step
    raise AssertionError(f"holdout-power-refresh.yml has no step named {STEP_NAME!r}")


def _direct_transport_calls(script: str) -> list[str]:
    """Lines that call git transport directly instead of going through the helper."""
    offending = []
    for line in script.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.replace("if ", "").replace("!", "").split()
        if len(parts) > 1 and parts[0] == "git" and parts[1] in (
            "pull", "push", "fetch", "rebase", "merge", "stash",
        ):
            offending.append(stripped)
    return offending


def test_commit_step_is_index_only_and_capped():
    doc = _load()
    step = _commit_step(doc)
    env = step.get("env", {})

    assert env.get("SAFE_COMMIT_INDEX_ONLY") == "1", (
        "the commit step must use index-only mode: the default flow rebases/merges "
        "the working tree and can exhaust the push budget or revert other work"
    )
    assert "MAX_TOTAL_SECONDS" in env, (
        "the step must set its own push budget, not rely on the helper's 360 s default"
    )
    assert int(env["MAX_TOTAL_SECONDS"]) <= 180, (
        "the push budget must leave room inside the step/job timeout"
    )
    assert "GIT_NET_TIMEOUT" in env, "each network git call needs an explicit cap"
    assert env.get("SAFE_COMMIT_MAX_RETRIES") == "4"
    assert env.get("SAFE_COMMIT_INITIAL_JITTER_MAX") == "0"
    assert "safe_commit_push.sh" in step["run"]
    # The push token must be passed via env, never interpolated into the script text.
    assert "secrets.GH_PAT" in env.get("TOKEN_FOR_PUSH", "")


def test_commit_step_timeout_is_below_job_timeout():
    doc = _load()
    step = _commit_step(doc)
    job_cap = _job(doc)["timeout-minutes"]
    step_cap = step.get("timeout-minutes")

    assert step_cap, (
        "the commit step has no timeout-minutes: a stall would hit the job cap and be "
        "reported as `cancelled` instead of failing the step"
    )
    assert step_cap <= 5, "a hung commit step should fail in a few minutes, not eat the job"
    assert step_cap < job_cap, (
        f"step timeout {step_cap} min must stay below the job timeout {job_cap} min"
    )


def test_commit_step_has_no_direct_git_transport_call():
    step = _commit_step(_load())
    offending = _direct_transport_calls(step["run"])
    assert not offending, (
        f"commit step calls git transport directly instead of safe_commit_push.sh: {offending}"
    )


def test_workflow_runs_the_generator_and_commits_both_artifacts():
    doc = _load()
    runs = [step.get("run", "") for step in _job(doc)["steps"]]
    assert any("tools/holdout_power_report.py --check" in run for run in runs), (
        "the workflow must prove the regenerated artifact is self-consistent"
    )
    assert any(
        "tools/holdout_power_report.py" in run and "--check" not in run for run in runs
    ), "the workflow must run the generator before committing"
    step = _commit_step(doc)
    assert JSON_ARTIFACT in step["run"]
    assert MD_ARTIFACT in step["run"]
    assert "[skip ci]" in step["run"]
    assert "permissions" in doc and doc["permissions"] == {"contents": "write"}
    on = doc.get("on", doc.get(True))
    assert "schedule" in on and "workflow_dispatch" in on


def _git(repo, *args):
    return subprocess.run(
        [GIT, "-C", str(repo), *args],
        check=True, text=True, capture_output=True, timeout=30,
    ).stdout.strip()


def test_workflow_commit_step_lands_in_index_only_mode_against_a_local_remote(tmp_path, monkeypatch):
    """Run the real commit-step script/env against a disposable bare remote.

    The remote moves on after checkout. Index-only mode must land the refreshed
    artifact on top of the newer remote tip with no `git pull`, `git rebase`,
    `git merge`, `git stash` or `git reset`, and keep the unrelated remote commit.
    """
    monkeypatch.setenv("GIT_CONFIG_COUNT", "0")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for key in ("TOKEN_FOR_PUSH", "GH_PAT", "GITHUB_REPOSITORY", "GITHUB_REF_NAME",
                "GITHUB_EVENT_NAME", "GITHUB_REF", "SAFE_PUSH_BRANCH"):
        monkeypatch.delenv(key, raising=False)

    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    subprocess.run([GIT, "init", "-q", "--bare", "--initial-branch=main", str(remote)], check=True)
    subprocess.run([GIT, "clone", "-q", remote.as_uri(), str(seed)], check=True)
    _git(seed, "config", "user.name", "Test")
    _git(seed, "config", "user.email", "test@example.invalid")
    (seed / "docs" / "review_2026-12-08").mkdir(parents=True)
    (seed / ".github" / "scripts").mkdir(parents=True)
    (seed / JSON_ARTIFACT).write_text(
        json.dumps({"schema": "holdout-power-gate/v1", "generated_utc": "2026-12-01T00:00:00Z"}) + "\n",
        encoding="utf-8",
    )
    (seed / MD_ARTIFACT).write_text("# old\n", encoding="utf-8")
    shutil.copy(
        ROOT / ".github" / "scripts" / "safe_commit_push.sh",
        seed / ".github" / "scripts" / "safe_commit_push.sh",
    )
    _git(seed, "add", ".")
    _git(seed, "commit", "-qm", "base")
    _git(seed, "push", "-q", "origin", "main")

    worker = tmp_path / "worker"
    subprocess.run([GIT, "clone", "-q", "--depth=1", remote.as_uri(), str(worker)], check=True)

    # main moves on after checkout: another producer adds an unrelated file.
    (seed / "other_producer.txt").write_text("from remote\n", encoding="utf-8")
    _git(seed, "add", "other_producer.txt")
    _git(seed, "commit", "-qm", "remote moved")
    _git(seed, "push", "-q", "origin", "main")

    # This run's regenerated artifact.
    (worker / JSON_ARTIFACT).write_text(
        json.dumps({"schema": "holdout-power-gate/v1", "generated_utc": "2026-12-25T05:16:00Z"}) + "\n",
        encoding="utf-8",
    )
    (worker / MD_ARTIFACT).write_text("# refreshed\n", encoding="utf-8")

    call_log = tmp_path / "git_calls.log"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    wrapper = bin_dir / "git"
    wrapper.write_text(
        "#!/bin/bash\n"
        "printf '%s\\n' \"$*\" >> \"$GIT_CALL_LOG\"\n"
        "exec \"$REAL_GIT\" \"$@\"\n",
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    sleep = bin_dir / "sleep"
    sleep.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep.chmod(0o755)
    monkeypatch.setenv("PATH", bin_dir.as_posix() + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("REAL_GIT", GIT)
    monkeypatch.setenv("GIT_CALL_LOG", call_log.as_posix())

    step = _commit_step(_load())
    env = {k: v for k, v in os.environ.items()}
    for k, v in (step.get("env") or {}).items():
        env[k] = str(v)
    env["GH_PAT"] = ""
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]],
        cwd=worker.as_posix(), env=env, capture_output=True, text=True, timeout=120,
    )
    out = result.stdout + result.stderr
    assert result.returncode == 0, out

    calls = [line.split() for line in call_log.read_text(encoding="utf-8").splitlines() if line.strip()]
    verbs = [c[0] for c in calls]
    assert "push" in verbs, calls
    assert "fetch" in verbs, calls
    assert "rebase" not in verbs and "pull" not in verbs and "merge" not in verbs and "stash" not in verbs, calls
    assert "reset" not in verbs, calls

    # The remote tip now contains our refreshed artifact, on top of the newer remote commit.
    _git(seed, "fetch", "origin")
    assert json.loads(_git(seed, "show", "origin/main:" + JSON_ARTIFACT))["generated_utc"] == "2026-12-25T05:16:00Z"
    assert _git(seed, "show", "origin/main:" + MD_ARTIFACT) == "# refreshed"
    assert "other_producer.txt" in _git(seed, "ls-tree", "--name-only", "origin/main")


@pytest.mark.parametrize(
    "line",
    [
        "git pull --rebase --autostash origin main",
        "git push origin HEAD:main",
        "if git fetch origin main; then echo ok; fi",
    ],
)
def test_detector_flags_direct_transport(line):
    assert _direct_transport_calls(line), f"detector missed: {line}"
