"""The Low-Score Winner Tracker must not commit through the default non-index push path.

Run 51791237877 (schedule, 2026-12-25T13:18:49Z, main 81f5708e) failed in the
`Commit tracking data` step after ~8 minutes:

    ##[warning]blobless fetch of origin/main failed after 120s (cap 120s): trying rebase pull
    ##[warning]rebase pull failed rc=124 after 75s (cap 75s): trying merge strategy
    ##[warning]merge pull failed rc=124 after 75s (cap 75s): no integrate strategy left
    ##[error]Commit/push budget 360s exhausted before backoff; aborting

The same failure hit the workflow on 2026-12-24 (51593260612) and 2026-12-22
(51032468048). The step called `.github/scripts/safe_commit_push.sh` with no
overrides, so it used the non-index flow: a blobless fetch, then a rebase pull,
then a merge pull, all against a ~6 GB tree while main takes a commit every few
seconds. Each strategy hit its cap and the default 360 s budget was spent before
a push was attempted.

These assertions pin the fix: the commit step runs the helper in index-only mode
(blobless fetch of the tip + commit built on it, no rebase/merge of the working
tree) with an explicit, short budget, and the step itself is capped well below
the job timeout so a hang fails the step by name instead of the job by cancel.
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
WORKFLOW = ROOT / ".github" / "workflows" / "low-score-tracker.yml"
STEP_NAME = "Commit tracking data"


def _load():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job(doc):
    return doc["jobs"]["track"]


def _commit_step(doc):
    for step in _job(doc)["steps"]:
        if step.get("name") == STEP_NAME:
            return step
    raise AssertionError(f"low-score-tracker.yml has no step named {STEP_NAME!r}")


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
        "the commit step must use index-only mode: the non-index flow rebases/merges "
        "the working tree and exhausted the default 360 s budget on runs 51791237877, "
        "51593260612 and 51032468048"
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


def test_helper_call_still_names_the_tracker_outputs():
    step = _commit_step(_load())
    run = step["run"]
    assert "alpha_engine/data/low_score_tracking.json" in run
    assert "docs/CHATWITHIT.md" in run
    assert "[skip ci]" in run


TRACKING = "alpha_engine/data/low_score_tracking.json"
CHATWITHIT = "docs/CHATWITHIT.md"


def _git(repo, *args):
    return subprocess.run(
        [GIT, "-C", str(repo), *args],
        check=True, text=True, capture_output=True, timeout=30,
    ).stdout.strip()


def test_workflow_commit_step_lands_in_index_only_mode_against_a_local_remote(tmp_path, monkeypatch):
    """Run the real `Commit tracking data` script/env against a disposable bare remote.

    Index-only mode must land the tracker's two files on top of the remote tip with no
    `git pull`, `git rebase` or `git merge`, even when main moved after checkout.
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
    (seed / "alpha_engine" / "data").mkdir(parents=True)
    (seed / "docs").mkdir(parents=True)
    (seed / ".github" / "scripts").mkdir(parents=True)
    (seed / TRACKING).write_text('{"snapshots": []}\n', encoding="utf-8")
    (seed / CHATWITHIT).write_text("# chat\n", encoding="utf-8")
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

    # This run's tracker output.
    (worker / TRACKING).write_text('{"snapshots": [{"timestamp": "2026-12-25T13:18:00Z"}]}\n', encoding="utf-8")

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
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("REAL_GIT", GIT)
    monkeypatch.setenv("GIT_CALL_LOG", str(call_log))

    step = _commit_step(_load())
    env = {k: v for k, v in os.environ.items()}
    for k, v in (step.get("env") or {}).items():
        env[k] = str(v)
    env["GH_PAT"] = ""
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]],
        cwd=str(worker), env=env, capture_output=True, text=True, timeout=120,
    )
    out = result.stdout + result.stderr
    assert result.returncode == 0, out

    calls = [line.split() for line in call_log.read_text(encoding="utf-8").splitlines() if line.strip()]
    verbs = [c[0] for c in calls]
    # The old non-index flow ran stash -> fetch -> rebase --autostash -> stash pop
    # -> reset (the shape whose rebase timed out on the real repo).
    assert "push" in verbs, calls
    assert "fetch" in verbs, calls
    assert "rebase" not in verbs and "pull" not in verbs and "merge" not in verbs and "stash" not in verbs, calls
    assert "reset" not in verbs, calls

    # The remote tip now contains our tracker output, on top of the newer remote commit.
    _git(seed, "fetch", "origin")
    assert json.loads(_git(seed, "show", "origin/main:" + TRACKING))["snapshots"], "tracker output not published"
    assert (seed / "other_producer.txt").exists()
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
