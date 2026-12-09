"""The nine remaining pull-then-push commit steps must stay bounded.

t_4b9cf0ae fixed the forward trackers after run 48168566690 blocked for 24
minutes inside `git pull --rebase --autostash origin main` in a `fetch-depth: 1`
clone and was recorded `cancelled` with no verdict. The same shape lived in nine
other workflows: a retry loop that pulls and pushes inside a step with no cap, so
the only bound was the job's `timeout-minutes`. On the daily main schedule the
pull is a fast-forward (57-62 s runs); on a PR-branch dispatch the clone is one
commit of a diverged branch and the pull has to deepen through main's blob
history (>5 GiB pack, ~2,500 commits/day) before it can find a merge base.

These assertions pin the replacement for all nine: the commit goes through
`safe_commit_push.sh` in index-only mode (blobless fetch, commit rebuilt on the
remote tip, no rebase of the working tree), every git call is capped by
`GIT_NET_TIMEOUT`, the whole step by `MAX_TOTAL_SECONDS` and the step itself by
`timeout-minutes <= 5`. The target branch is the helper's job: it resolves
SAFE_PUSH_BRANCH, else GITHUB_REF_NAME on a dispatch (that branch), else main.
"""

import re
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_DIR = ROOT / ".github" / "workflows"

# (workflow file, commit step name)
CONVERTED = [
    ("ai-tournament-price-tracker.yml", "Commit results"),
    ("strategy-perf-by-class-rebuild.yml", "Commit dashboard JSON"),
    ("macd-rsi-m048-shadow-daily.yml", "Commit shadow log + state"),
    ("audit3-evidence.yml", "Commit registry (data only, [skip ci])"),
    ("audit3-ledger.yml", "Commit ledger (data only, [skip ci])"),
    ("forward-observations-ingest.yml", "Commit ledger (data only, [skip ci])"),
    ("peer-claim-verification.yml", "Commit report + JSON ([skip ci])"),
    ("gha-health-audit.yml", "Commit report (only when content changed)"),
    ("pick-flow-snapshot-fast.yml", "Commit and push snapshot"),
]

_GIT_TRANSPORT = ("pull", "push", "fetch", "rebase", "merge")


def _commit_step(fname: str, step_name: str) -> dict:
    doc = yaml.safe_load((WORKFLOW_DIR / fname).read_text(encoding="utf-8"))
    for job in doc["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == step_name:
                return step
    raise AssertionError(f"{fname} has no step named {step_name!r}")


def _direct_transport_calls(run: str) -> list[str]:
    offenders = []
    for line in run.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for part in re.split(r"&&|\|\||;|\||\bdo\b|\bthen\b", stripped):
            words = part.split()
            while words and words[0] in ("if", "!", "then", "do", "else", "{"):
                words = words[1:]
            if "git" not in words:
                continue
            i = words.index("git") + 1
            # Skip git's own options: `git -c rebase.autoStash=true pull ...` is
            # still a direct pull. `timeout 75 git pull ...`, `x=$(git push ...)`
            # and `! git fetch ...` are likewise direct transport calls.
            while i < len(words) and words[i].startswith("-"):
                opt = words[i]
                i += 1
                if opt in ("-c", "-C", "--git-dir", "--work-tree") and i < len(words):
                    i += 1
            if i < len(words) and words[i] in _GIT_TRANSPORT:
                offenders.append(stripped)
                break
    return sorted(set(offenders))


@pytest.mark.parametrize("fname,step_name", CONVERTED, ids=[c[0] for c in CONVERTED])
def test_commit_step_is_index_only_and_capped(fname, step_name):
    step = _commit_step(fname, step_name)
    env = step.get("env", {})

    assert env.get("SAFE_COMMIT_INDEX_ONLY") == "1", (
        "the commit step must use index-only mode: a `git pull --rebase` in this "
        "fetch-depth:1 clone unshallows the whole blob history (run 48168566690)"
    )
    assert "GIT_NET_TIMEOUT" in env and "MAX_TOTAL_SECONDS" in env, (
        "each git call and the whole step need explicit caps"
    )
    assert int(env["MAX_TOTAL_SECONDS"]) <= 180
    assert int(env["GIT_NET_TIMEOUT"]) <= 60
    # A hang has to fail this step named, in ~2 minutes, not eat the job budget.
    assert step.get("timeout-minutes", 10**6) <= 5
    assert "safe_commit_push.sh" in step["run"]


@pytest.mark.parametrize("fname,step_name", CONVERTED, ids=[c[0] for c in CONVERTED])
def test_commit_step_has_no_direct_git_transport_call(fname, step_name):
    step = _commit_step(fname, step_name)
    offending = _direct_transport_calls(step["run"])
    assert not offending, (
        "commit step calls git transport directly instead of safe_commit_push.sh: "
        f"{offending}"
    )


def test_detector_flags_the_old_shapes():
    old = [
        "timeout -k 10 \"${GIT_PULL_TIMEOUT:-75}\" git pull --rebase origin main && git push && exit 0",
        "if git push origin HEAD:main; then echo pushed; fi",
        "git -c rebase.autoStash=true pull --rebase origin main || true",
        "for i in 1 2 3; do git pull --rebase origin main && git push origin main && break; done",
    ]
    for line in old:
        assert _direct_transport_calls(line), f"detector missed the defect: {line}"


def test_detector_accepts_the_helper_call():
    good = """
          set -euo pipefail
          bash .github/scripts/safe_commit_push.sh \\
            "chore: message [skip ci]" \\
            reports/pick_flow_snapshot.json
    """
    assert not _direct_transport_calls(good)
