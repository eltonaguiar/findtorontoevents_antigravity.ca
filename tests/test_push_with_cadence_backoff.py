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

import json
import os
import re
import shlex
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
    # The retry line must name the commit that beat us, on a *successful* retry
    # too — that is the evidence the pre-2026-12-08 helper discarded.
    assert re.search(
        r"Push attempt 1 failed against [0-9a-f]{7,40} by Competing Writer Bot: "
        r"competing bot workflow: race 1 \[skip ci\], retrying in 1s",
        output,
    ), output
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


# ---------------------------------------------------------------------------
# Evidence capture (kanban t_1ffd2b2c, 2026-12-08)
#
# Two production audit-dashboard runs "collided exactly once then won" and the
# logs could not say who they collided with, because the helper printed the
# competing commit only on exhaustion. Worse, both of those attempt-1 failures
# were partial-clone promisor fetch errors during the merge — never a push
# rejection — so the missing evidence made a diffuse race look like a periodic
# competitor. These tests pin both halves of the fix.
# ---------------------------------------------------------------------------

STATS_PREFIX = "PUSH_BACKOFF_STATS "


def parse_stats(output):
    """Return the PUSH_BACKOFF_STATS JSON object printed by the helper."""
    for line in output.splitlines():
        stripped = line.split("Z ", 1)[-1].strip()  # tolerate CI timestamps
        if stripped.startswith(STATS_PREFIX):
            return json.loads(stripped[len(STATS_PREFIX):])
    raise AssertionError(f"helper printed no {STATS_PREFIX}line:\n{output}")


def read_summary(path):
    return Path(path).read_text(encoding="utf-8")


def test_retry_names_competing_commit_before_it_retries(race_env, tmp_path):
    summary = tmp_path / "step-summary.md"
    result = run_helper(race_env, GITHUB_STEP_SUMMARY=str(summary))
    output = result.stdout + result.stderr
    assert result.returncode == 0, output

    competitor_tip = rev(race_env["competitor"])
    named = re.search(
        r"Push attempt 1 failed against ([0-9a-f]{7,40}) by (.+?): (.+?), retrying in \d+s",
        output,
    )
    assert named, output
    # The sha printed really is the tip that won the race, not our own commit.
    assert competitor_tip.startswith(named.group(1)), (competitor_tip, output)
    assert named.group(2) == "Competing Writer Bot", output
    assert named.group(3).startswith("competing bot workflow: race 1"), output
    # ...and it is printed BEFORE the retry attempt starts.
    assert output.index("Push attempt 1 failed against") < output.index("Push attempt 2/")


def test_run_summary_publishes_collision_counters(race_env, tmp_path):
    summary = tmp_path / "step-summary.md"
    stats_file = tmp_path / "push-stats.json"
    result = run_helper(
        race_env,
        GITHUB_STEP_SUMMARY=str(summary),
        PUSH_STATS_FILE=str(stats_file),
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output

    stats = parse_stats(output)
    assert stats["push_attempts"] == 2, stats
    assert stats["push_collisions"] == 1, stats
    assert stats["collisions_by_author"] == {"Competing Writer Bot": 1}, stats
    assert stats["merge_failures"] == 0, stats
    assert stats["outcome"] == "success", stats

    # Same facts land in the GitHub run summary, so two or three runs name the
    # competitor without anyone opening a 2 MB log.
    markdown = read_summary(summary)
    assert "| push_collisions | 1 |" in markdown, markdown
    assert "| collisions_by_author | Competing Writer Bot (1) |" in markdown, markdown
    assert "| push_attempts | 2/4 |" in markdown, markdown
    assert "Competing Writer Bot" in markdown

    assert json.loads(stats_file.read_text(encoding="utf-8"))["push_collisions"] == 1


def test_clean_run_reports_zero_collisions(race_env, tmp_path):
    summary = tmp_path / "step-summary.md"
    result = run_helper(
        race_env,
        RACE_EVERY_PUSH_FOR="0",  # no competing commit: first push wins
        GITHUB_STEP_SUMMARY=str(summary),
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "Pushed successfully on attempt 1" in output, output

    stats = parse_stats(output)
    assert stats["push_attempts"] == 1, stats
    assert stats["push_collisions"] == 0, stats
    assert stats["collisions_by_author"] == {}, stats
    markdown = read_summary(summary)
    assert "| push_collisions | 0 |" in markdown, markdown
    assert "| collisions_by_author | none |" in markdown, markdown


def test_merge_failure_is_classified_counted_and_not_called_a_collision(race_env, tmp_path):
    """A merge that never reaches `git push` is not a competing writer.

    This reproduces the production shape: attempt 1 dies inside `git pull`
    before any push is attempted. It must be reported as a merge failure with a
    cause, and it must NOT be counted as a push collision (that mislabel is what
    sent the original investigation hunting a cron to offset).
    """
    competitor = race_env["competitor"]
    (competitor / "race.txt").write_text("competing writer race 0\n", encoding="utf-8")
    git_run(competitor, "add", "race.txt")
    git_run(competitor, "commit", "-m", "competing bot workflow: race 0 [skip ci]")
    git_run(competitor, "push", "origin", "main")
    # Untracked file with the same path: `git pull` refuses to overwrite it.
    (race_env["worker"] / "race.txt").write_text("local scratch\n", encoding="utf-8")

    summary = tmp_path / "step-summary.md"
    result = run_helper(
        race_env,
        RACE_EVERY_PUSH_FOR="0",
        GITHUB_STEP_SUMMARY=str(summary),
    )
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    assert re.search(
        r"Push attempt 1 failed, merging origin/main \(local-changes: .*would be overwritten",
        output,
    ), output

    stats = parse_stats(output)
    assert stats["merge_failures"] == 4, stats
    assert stats["merge_failure_causes"]["local-changes"] == 4, stats
    assert stats["push_collisions"] == 0, stats
    assert stats["outcome"] == "failure", stats
    markdown = read_summary(summary)
    assert "| merge_failures | 4 (partial-clone-promisor: 0, local-changes: 4," in markdown, markdown


def test_production_partial_clone_failure_is_classified_apart():
    """Exact lines from audit-dashboard run 48002052899 (2026-12-08T08:13:47Z)."""
    production_output = (
        "From https://github.com/eltonaguiar/findtorontoevents_antigravity.ca\n"
        " * branch                    main       -> FETCH_HEAD\n"
        "   df9cacecd9d..95454e7a7e3  main       -> origin/main\n"
        "fatal: remote error: upload-pack: not our ref "
        "0cb296c904ae525f77779f39361612caf46806e1\n"
        "fatal: could not fetch b95ca51fd30b30bce00252ca65aeb554babce1d0 "
        "from promisor remote\n"
    )
    result = subprocess.run(
        [BASH, HELPER.as_posix(), "--classify-merge-error"],
        input=production_output,
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "partial-clone-promisor", result.stdout

    # A content conflict is a different class, so the counter cannot conflate
    # "main moved under us" with "our merge is broken".
    conflict = subprocess.run(
        [BASH, HELPER.as_posix(), "--classify-merge-error"],
        input="CONFLICT (content): Merge conflict in audit_dashboard/index.html\n",
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert conflict.stdout.strip() == "merge-conflict", conflict.stdout


# --- partial-clone promisor recovery ----------------------------------------
# Production lines from audit-dashboard run 48269989336 (2026-12-09T11:38:46Z),
# the run that failed "Commit updated data" after all four retries and skipped
# the FTP deploy. The object genuinely is gone from the remote, so re-fetching
# the same way can never succeed — the retry schedule was being spent on an
# impossible operation.
PRODUCTION_PROMISOR_LINES = (
    "From https://github.com/eltonaguiar/findtorontoevents_antigravity.ca\n"
    "   df9cacecd9d..95454e7a7e3  main       -> origin/main\n"
    "fatal: remote error: upload-pack: not our ref "
    "282cfd4e2a7a1eb556732364928cea0eea38299a\n"
    "fatal: could not fetch 3cc4e8cf77a78e1d04e30146eafe784e62c9518d "
    "from promisor remote\n"
)


def _install_pull_shim(tmp_path):
    """A `git` that fails only `pull`, with the production promisor lines."""
    bindir = tmp_path / "shim-bin"
    bindir.mkdir(exist_ok=True)
    shim = bindir / "git"
    shim.write_text(
        "#!/usr/bin/env bash\n"
        'if [ "$1" = "pull" ]; then\n'
        "  cat >/dev/null 2>&1 || true\n"
        "  printf '%s\\n' " + shlex.quote(PRODUCTION_PROMISOR_LINES) + "\n"
        "  exit 1\n"
        "fi\n"
        'exec ' + shlex.quote(GIT) + ' "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return bindir


def test_promisor_gap_recovers_instead_of_burning_every_retry(race_env, tmp_path):
    """A promisor gap must be merged around on attempt 1, not retried 4x.

    The fallback fetches depth 1 (no history walk, so no missing object) and
    merges FETCH_HEAD, which still records the live tip as the parent — the push
    stays a fast-forward and the payload is published.
    """
    # file:// makes the remote a smart-server target, so --depth is honoured.
    git_run(
        race_env["worker"],
        "remote",
        "set-url",
        "origin",
        "file://" + race_env["remote"].as_posix(),
        env=race_env["env"],
    )
    bindir = _install_pull_shim(tmp_path)
    summary = tmp_path / "step-summary.md"

    result = run_helper(
        race_env,
        RACE_EVERY_PUSH_FOR="0",
        GITHUB_STEP_SUMMARY=str(summary),
        PATH=str(bindir) + os.pathsep + os.environ.get("PATH", ""),
    )
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "Recovered from the promisor gap on attempt 1" in output, output
    assert "depth-1 fetch" in output, output

    # The recovery is not a merge failure: nothing was abandoned.
    stats = parse_stats(output)
    assert stats["merge_failures"] == 0, stats
    assert stats["merge_failure_causes"]["partial-clone-promisor"] == 0, stats
    assert stats["outcome"] == "success", stats

    # The payload actually reached the remote.
    assert rev(race_env["remote"], "main", env=race_env["env"]) == rev(
        race_env["worker"], env=race_env["env"]
    )


def test_unrelated_histories_fail_closed_instead_of_overwriting_main(race_env):
    """A checkout with no shared ancestor must NOT be merged with -X ours.

    Reproduces the 2026-12-22 set-back class (merge 2e2d7bb9913): a job's stale
    checkout with no merge base joined to main; without a base, git cannot see
    that only main changed a file, so the job's OLD copies win and newer fixes
    disappear. The helper must refuse, fail fast (one attempt, not four), and
    leave main untouched.
    """
    worker, competitor = race_env["worker"], race_env["competitor"]
    (competitor / "base.txt").write_text("newer on main\n", encoding="utf-8")
    git_run(competitor, "add", "base.txt")
    git_run(competitor, "commit", "-m", "newer main [skip ci]")
    git_run(competitor, "push", "origin", "main")
    # The worker becomes an unrelated lineage that still holds the OLD base.txt.
    git_run(worker, "checkout", "--orphan", "unrelated")
    git_run(worker, "add", "-A")
    git_run(worker, "commit", "-m", "unrelated payload [skip ci]")

    result = run_helper(race_env, RACE_EVERY_PUSH_FOR="0")
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    assert "refusing to merge unrelated histories" in output, output
    assert "title=unrelated-histories" in output, output

    stats = parse_stats(output)
    assert stats["merge_failures"] == 1, stats  # fail fast: a retry cannot create a merge base
    assert stats["merge_failure_causes"]["unrelated-histories"] == 1, stats
    assert stats["outcome"] == "failure", stats

    remote_base = git_run(race_env["remote"], "show", "main:base.txt").stdout
    assert remote_base == "newer on main\n", remote_base  # main was not overwritten


def test_promisor_gap_behind_a_shallow_boundary_deepens_to_find_the_base(race_env, tmp_path):
    """The 2026-12-24 audit-dashboard failure (run 51544217504, 08:19Z).

    A depth-1 fetch writes a shallow boundary at the live tip, so `git merge-base
    HEAD FETCH_HEAD` searches inside that one commit and finds nothing even
    though HEAD's own history is complete — the log said "depth-1 fallback: no
    common ancestor found", the next attempt re-classified it as
    unrelated-histories and failed fast, and the payload was never published.
    The fallback must deepen until a real merge base appears. Fail-closed stays:
    a genuinely unrelated checkout is still refused (the test below).
    """
    worker = race_env["worker"]
    git_run(
        worker,
        "remote",
        "set-url",
        "origin",
        "file://" + race_env["remote"].as_posix(),
        env=race_env["env"],
    )
    # Two more commits land on main after the worker's checkout, then the worker
    # rewinds to an older main commit — the shape of a job that checked out
    # before the competing writers landed.
    competitor = race_env["competitor"]
    for n in (1, 2):
        (competitor / f"main{n}.txt").write_text(f"main {n}\n", encoding="utf-8")
        git_run(competitor, "add", f"main{n}.txt", env=race_env["env"])
        git_run(competitor, "commit", "-m", f"main commit {n} [skip ci]", env=race_env["env"])
    git_run(competitor, "push", "origin", "main", env=race_env["env"])

    worker_head_old = git_run(worker, "rev-parse", "HEAD~1", env=race_env["env"]).stdout.strip()
    git_run(worker, "reset", "--hard", worker_head_old, env=race_env["env"])
    git_run(worker, "checkout", "-B", "main", env=race_env["env"])
    (worker / "pipeline.txt").write_text("rewound payload\n", encoding="utf-8")
    git_run(worker, "add", "pipeline.txt", env=race_env["env"])
    git_run(worker, "commit", "-m", "rewound payload [skip ci]", env=race_env["env"])

    bindir = _install_pull_shim(tmp_path)
    result = run_helper(
        race_env,
        RACE_EVERY_PUSH_FOR="0",
        PATH=str(bindir) + os.pathsep + os.environ.get("PATH", ""),
    )
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "Recovered from the promisor gap on attempt 1" in output, output
    assert "merge base found after deepening" in output, output
    stats = parse_stats(output)
    assert stats["outcome"] == "success", stats
    # The payload landed and main kept its newer commits.
    assert git_run(race_env["remote"], "show", "main:pipeline.txt").stdout == "rewound payload\n"
    assert git_run(race_env["remote"], "show", "main:main2.txt").stdout == "main 2\n"
