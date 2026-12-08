"""Forced-race tests for .github/scripts/push_with_cadence_backoff.sh.

The helper exists because audit-dashboard's inline retry loop waited 6 s and
10 s against a repository whose bot writers commit every 15-20 s. It lost the
ref-lock race three times (run 47819508641) and 41 downstream steps were
skipped. These tests execute the real helper against disposable local bare
remotes and force the race with a `pre-push` hook in the pipeline clone:

  * the hook makes a competitor clone commit and push to the same ref *before*
    the helper's own push goes out, so attempt 1 is rejected deterministically;
  * the helper must re-fetch/re-merge and win on a later attempt;
  * when the race never stops, it must exit non-zero and name the competing
    sha/commit instead of reporting a green publish.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / ".github" / "scripts" / "push_with_cadence_backoff.sh"
GIT = shutil.which("git")
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(
    not (GIT and BASH and HELPER.exists()),
    reason="git bash and the push helper are required",
)


def git_run(cwd, *args, env=None, check=True, timeout=60):
    result = subprocess.run(
        [GIT, *args],
        cwd=str(cwd),
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    if check and result.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({result.returncode})\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def rev(repo, ref="HEAD", env=None):
    return git_run(repo, "rev-parse", ref, env=env).stdout.strip()


@pytest.fixture()
def race_env(tmp_path):
    """Bare remote + pipeline clone + competitor clone, races via pre-push."""
    empty_config = tmp_path / "gitconfig-empty"
    empty_config.write_text("", encoding="utf-8")
    env = {
        **os.environ,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": str(empty_config),
        "GIT_CONFIG_COUNT": "0",
        "GIT_TERMINAL_PROMPT": "0",
    }
    # Scrub every variable the helper reads a branch or a seed from. On a
    # pull_request run GITHUB_REF_NAME is "<pr>/merge", so an unscrubbed CI
    # environment made the helper pull/push a ref the throwaway remote does not
    # have -- the fixture's `main` race then never happened and the test failed
    # with "could not merge origin/1614/merge after 4 attempts" (run 48004553020).
    for key in (
        "TOKEN_FOR_PUSH",
        "GH_PAT",
        "GITHUB_RUN_ID",
        "PUSH_BRANCH",
        "SAFE_PUSH_BRANCH",
        "GITHUB_REF_NAME",
        "GITHUB_REF",
        "GITHUB_HEAD_REF",
        "GITHUB_BASE_REF",
    ):
        env.pop(key, None)

    remote = tmp_path / "remote.git"
    git_run(tmp_path, "init", "--bare", "--initial-branch=main", str(remote), env=env)

    seed = tmp_path / "seed"
    git_run(tmp_path, "clone", str(remote), str(seed), env=env)
    git_run(seed, "config", "user.name", "Seed", env=env)
    git_run(seed, "config", "user.email", "seed@example.invalid", env=env)
    (seed / "base.txt").write_text("base\n", encoding="utf-8")
    git_run(seed, "add", "base.txt", env=env)
    git_run(seed, "commit", "-m", "base", env=env)
    git_run(seed, "push", "origin", "main", env=env)

    worker = tmp_path / "worker"
    competitor = tmp_path / "competitor"
    for clone in (worker, competitor):
        git_run(tmp_path, "clone", str(remote), str(clone), env=env)
        git_run(clone, "config", "user.name", "Pipeline Bot", env=env)
        git_run(clone, "config", "user.email", "pipeline@example.invalid", env=env)

    # The pipeline's generated payload, committed but not yet pushed.
    (worker / "pipeline.txt").write_text("fresh payload\n", encoding="utf-8")
    git_run(worker, "add", "pipeline.txt", env=env)
    git_run(worker, "commit", "-m", "pipeline payload [skip ci]", env=env)

    count_file = tmp_path / "race-count"
    race_file = competitor / "race.txt"
    race_file.write_text("", encoding="utf-8")

    hook = worker / ".git" / "hooks" / "pre-push"
    hook.write_text(
        """#!/bin/sh
# Test-only competing writer: land a commit on main before the pipeline's own
# push reaches the remote, so that push is rejected by the ref-lock race.
count_file="$RACE_COUNT_FILE"
n=0
if [ -f "$count_file" ]; then n=$(cat "$count_file"); fi
n=$((n + 1))
printf '%s' "$n" > "$count_file"
if [ "$n" -le "${RACE_EVERY_PUSH_FOR:-1}" ]; then
  printf 'competing writer race %s\n' "$n" >> "$RACE_COMPETITOR_FILE"
  "$RACE_GIT" -C "$RACE_COMPETITOR_REPO" add race.txt >/dev/null 2>&1
  "$RACE_GIT" -C "$RACE_COMPETITOR_REPO" \
    -c user.name='Competing Writer Bot' \
    -c user.email='competing@example.invalid' \
    commit -q -m "competing bot workflow: race $n [skip ci]" >/dev/null 2>&1
  "$RACE_GIT" -C "$RACE_COMPETITOR_REPO" push -q origin main >/dev/null 2>&1
fi
exit 0
""",
        encoding="utf-8",
    )
    hook.chmod(0o755)

    helper_env = {
        **env,
        "RACE_COUNT_FILE": str(count_file),
        "RACE_COMPETITOR_FILE": str(race_file),
        "RACE_COMPETITOR_REPO": str(competitor),
        "RACE_GIT": GIT,
    }
    return {
        "env": env,
        "helper_env": helper_env,
        "remote": remote,
        "worker": worker,
        "competitor": competitor,
        "count_file": count_file,
    }


def run_helper(ctx, args=(), **overrides):
    env = {
        **ctx["helper_env"],
        "PUSH_BACKOFF_SCHEDULE": "1 2 3",
        "PUSH_JITTER_PCT": "0",
        "GIT_PULL_TIMEOUT": "30",
        "GIT_NET_TIMEOUT": "30",
        **overrides,
    }
    return subprocess.run(
        [BASH, HELPER.as_posix(), *args],
        cwd=str(ctx["worker"]),
        env=env,
        text=True,
        capture_output=True,
        timeout=120,
    )


def test_forced_race_retries_with_new_policy_and_wins(race_env):
    result = run_helper(race_env)
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "Push attempt 1 failed, retrying in 1s" in output, output
    assert "Pushed successfully on attempt 2" in output, output
    assert race_env["count_file"].read_text().strip() == "2"

    # The retry re-fetched and re-merged: both writers' files are on main and
    # the pipeline's commit is the remote tip.
    remote = race_env["remote"]
    assert git_run(remote, "show", "main:pipeline.txt").stdout == "fresh payload\n"
    assert "competing writer race 1" in git_run(remote, "show", "main:race.txt").stdout
    assert rev(remote, "main") == rev(race_env["worker"])
    # The competitor commit is the merge's second parent, so it is one of the
    # two subjects at the tip rather than the merge subject itself.
    subjects = git_run(remote, "log", "-5", "--format=%s").stdout
    assert "competing bot workflow: race 1" in subjects, subjects
    assert git_run(remote, "log", "--merges", "--format=%s").stdout.strip(), \
        "expected a merge commit from the attempt-2 re-merge"


def test_unpublishable_ref_reports_competing_sha_and_fails(race_env):
    result = run_helper(race_env, RACE_EVERY_PUSH_FOR="99")
    output = result.stdout + result.stderr

    assert result.returncode != 0, output
    assert "cannot lock ref 'refs/heads/main'" in output, output
    assert "push failed after 4 attempts" in output, output
    assert "competing ref tip:" in output, output
    assert "competing commit:" in output, output
    assert "Competing Writer Bot" in output, output
    assert "competing bot workflow" in output, output

    # The named ref really is the competitor's tip, and nothing of ours landed.
    competitor_tip = rev(race_env["competitor"])
    assert competitor_tip in output
    assert rev(race_env["remote"], "main") == competitor_tip
    assert rev(race_env["remote"], "main") != rev(race_env["worker"])
    assert race_env["count_file"].read_text().strip() == "4"


CADENCE_FLOOR_S = 20
JITTER_CEILING_PCT = 30
"""Every retry wait must clear this many seconds.

main takes a bot commit every 15-20 s (issue #1551), so a wait shorter than
that re-enters the same race it just lost. 20 s is the top of the measured
cadence band, which makes it a floor that cannot be argued down: the previous
schedule's 15 s base jittered down to 11 s, and 4 of its 9 possible first waits
(11, 12, 13, 14) were under the cadence entirely.
"""

SUB_CADENCE_SCHEDULE = "15 45 120"
"""The schedule this guard exists to reject, kept executable as a regression."""


def printed_schedule(overrides=None, draws=25):
    """Draw `draws` real `--print-schedule` outputs from the helper."""
    entries = []
    for _ in range(draws):
        # Unset GITHUB_RUN_ID: the helper seeds RANDOM from it in CI, which
        # would make every invocation inside one test draw the same delays.
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("GITHUB_RUN_ID", "PUSH_BACKOFF_SCHEDULE", "PUSH_JITTER_PCT")
        }
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env.update(overrides or {})
        result = subprocess.run(
            [BASH, HELPER.as_posix(), "--print-schedule"],
            env=env,
            text=True,
            capture_output=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        for line in result.stdout.splitlines():
            match = re.match(r"retry\[(\d+)\] base=(\d+)s delay=(\d+)s", line)
            if match:
                entries.append((int(match.group(2)), int(match.group(3))))
    assert entries, "helper printed no schedule entries"
    return entries


def assert_waits_clear_cadence(entries):
    """Fail when any scheduled wait is shorter than the commit cadence.

    Returns the observed floor per base so callers can assert the base *is*
    the floor (one-sided jitter) rather than merely above it.
    """
    floors = {}
    for base, delay in entries:
        assert delay >= CADENCE_FLOOR_S, (
            f"retry wait {delay}s (base {base}s) is below the {CADENCE_FLOOR_S}s "
            "commit-cadence floor: that retry re-enters the race it just lost"
        )
        floors[base] = min(floors.get(base, delay), delay)
    return floors


def test_default_schedule_floors_clear_the_commit_cadence():
    entries = printed_schedule()
    # Floor check first: this is the assertion the old 15/45/120 schedule
    # trips (11-14 s waits), so a revert fails on the cadence, not on a
    # cosmetic difference in the base numbers.
    floors = assert_waits_clear_cadence(entries)
    bases = sorted({base for base, _ in entries})
    assert bases == [20, 60, 150], entries
    for base in bases:
        delays = [delay for b, delay in entries if b == base]
        # One-sided: the jitter must never pull a wait below its base. This is
        # the exact invariant the old symmetric jitter broke (15 s -> 11 s), and
        # it is deterministic, so it cannot flake on a sample that happens not
        # to draw delta=0.
        assert min(delays) >= base, (base, delays)
        # ...and the wait cannot run away past the declared ceiling.
        ceiling = base + base * JITTER_CEILING_PCT // 100
        assert max(delays) <= ceiling, (base, delays, ceiling)
        # The jitter still varies, so concurrent runners do not wake together.
        assert len(set(delays)) > 1, (base, delays)

    # Four attempts = three waits. More attempts at a sub-cadence delay is
    # explicitly not the fix.
    assert len(bases) == 3


def test_the_15_45_120_schedule_is_rejected_by_the_cadence_guard():
    """The pre-fix schedule must not be able to pass the floor assertion.

    This is the RED half of the guard: it runs the real helper with the old
    schedule and proves the assertion fires, so a future edit that reverts the
    defaults to 15/45/120 fails `test_default_schedule_floors_clear_the_commit_cadence`
    instead of shipping silently.
    """
    entries = printed_schedule({"PUSH_BACKOFF_SCHEDULE": SUB_CADENCE_SCHEDULE})
    assert sorted({base for base, _ in entries}) == [15, 45, 120], entries
    with pytest.raises(AssertionError, match="below the 20s commit-cadence floor"):
        assert_waits_clear_cadence(entries)


def test_permanent_rejection_fails_fast_instead_of_burning_attempts(race_env):
    pre_receive = race_env["remote"] / "hooks" / "pre-receive"
    pre_receive.write_text(
        "#!/bin/sh\necho 'protected branch: push declined due to policy' >&2\nexit 1\n",
        encoding="utf-8",
    )
    pre_receive.chmod(0o755)

    result = run_helper(race_env)
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    assert "permanently rejected" in output, output
    # Hook counted one real push attempt: no pointless retries.
    assert race_env["count_file"].read_text().strip() == "1"


def test_post_merge_hook_runs_before_every_push(race_env):
    hook = race_env["worker"].parent / "post_merge_hook.sh"
    hook.write_text(
        "#!/bin/sh\nprintf '%s\\n' \"$1\" >> \"$POST_MERGE_LOG\"\nexit 0\n",
        encoding="utf-8",
    )
    hook.chmod(0o755)
    log = race_env["worker"].parent / "post-merge.log"
    result = run_helper(
        race_env,
        PUSH_POST_MERGE_HOOK=str(hook),
        POST_MERGE_LOG=str(log),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert log.read_text().split() == ["1", "2"]
