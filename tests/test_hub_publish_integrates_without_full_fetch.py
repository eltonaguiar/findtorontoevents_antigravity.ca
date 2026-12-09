"""Regression guard: a long-running hub writer must publish WITHOUT a full fetch.

Why this exists. strategy-exploration runs the regen for 20-40 minutes and then
commits the hub. Main takes a commit every ~10-14 s, so by commit time the gap
the helper has to integrate is large. `git pull` performs a FULL fetch, and on
this repo that gap exceeds any sane per-op cap: run 48286478196 (2026-12-09,
head cb8a58da) shows 4/4 integrations dying at exactly 75 s
(GIT_PULL_TIMEOUT) -- the rebase pull, its merge fallback, then the pre-push
rebase and its merge fallback -- so HEAD was never integrated, both pushes were
rejected "! [rejected] HEAD -> main (fetch first)", the 480 s budget was spent
on fetch timeouts, and the published hub froze at generated_at
2026-12-09T10:32:28Z while every gate upstream was green.

Two independent fixes make that shape impossible:

1. The workflow opts into SAFE_COMMIT_INDEX_ONLY, which builds the commit on the
   fetched tip in a private index (blobless fetch ~1.8 MB / ~0.5 s measured in
   this very helper) instead of rebasing the whole working tree.
2. safe_commit_push.sh's non-index path no longer degrades into a second full
   pull: after the two pull strategies fail it fetches BLOBLESS and rebases
   LOCALLY (bounded by GIT_LOCAL_TIMEOUT), reporting rc + elapsed per strategy
   so a timeout is never mistaken for a lost race.

The behavioural test below proves the fallback strategy itself lands.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "strategy-exploration.yml"
SCRIPT = REPO_ROOT / ".github" / "scripts" / "safe_commit_push.sh"

def _git_binary() -> str:
    """Prefer a real system git: on this Windows host shutil.which resolves to a
    bundled git.EXE that raises PermissionError (WinError 5) when spawned."""
    if sys.platform == "win32":
        for cand in (r"C:\\Program Files\\Git\\cmd\\git.exe", r"C:\\Program Files\\Git\\bin\\git.exe"):
            if Path(cand).exists():
                return cand
    return shutil.which("git") or "git"


GIT = _git_binary()


def _commit_step() -> dict:
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(doc, dict), "workflow is not a mapping"
    for job in doc.get("jobs", {}).values():
        for step in job.get("steps", []) or []:
            if step.get("name") == "Commit updates":
                return step
    raise AssertionError("strategy-exploration.yml has no 'Commit updates' step")


def test_exploration_publish_is_index_only():
    step = _commit_step()
    env = step.get("env") or {}
    assert str(env.get("SAFE_COMMIT_INDEX_ONLY")) == "1", (
        "the hub publish path must opt into index-only mode; a working-tree rebase of "
        "this ~53k-file, ~110 MB-per-run tree cannot integrate inside a per-op cap"
    )
    assert int(env.get("GIT_NET_TIMEOUT", 0)) >= 120, (
        "index-only still pushes ~110 MB (hub + flat ledger), so the network cap "
        "must leave room for it"
    )
    assert int(env.get("MAX_TOTAL_SECONDS", 0)) >= 480
    # The run-level verdict must keep running after the commit step.
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    names = [s.get("name") for job in doc["jobs"].values() for s in job.get("steps", []) or []]
    assert names.index("Commit updates") < names.index("Run-level verdict (panel freshness, benchmark window, hub regenerated)")


def test_script_falls_back_to_blobless_fetch_and_local_rebase():
    src = SCRIPT.read_text(encoding="utf-8", errors="replace")
    assert "_integrate_remote()" in src, "helper missing"
    assert src.count("_integrate_remote || true") == 2, (
        "both integration sites (retry loop and pre-push) must use the bounded helper"
    )
    # The one-shot full-pull fallback that could never finish must be gone.
    assert re.search(r"git pull --no-rebase[^\n]*\|\| true", src) is None, (
        "a second unguarded full pull is exactly the 75 s timeout shape being fixed"
    )
    helper = src.split("_integrate_remote()", 1)[1].split("\n}", 1)[0]
    assert "--filter=blob:none" in helper
    assert "git rebase --autostash FETCH_HEAD" in helper
    assert "GIT_LOCAL_TIMEOUT" in helper, "the local rebase must be capped"
    assert "took" in helper, "each strategy must report its elapsed time"


def _run(args, cwd):
    return subprocess.run([GIT, *args], cwd=str(cwd), capture_output=True, text=True)


def test_blobless_fetch_then_local_rebase_lands(tmp_path):
    """The fallback strategy works: fetch the tip cheaply, rebase locally, push FF."""
    origin = tmp_path / "origin.git"
    assert _run(["init", "--bare", "-q", str(origin)], tmp_path).returncode == 0

    seed = tmp_path / "seed"
    assert _run(["clone", "-q", str(origin), str(seed)], tmp_path).returncode == 0
    (seed / "base.txt").write_text("base\n", encoding="utf-8")
    _run(["-c", "user.email=t@t", "-c", "user.name=t", "add", "."], seed)
    assert _run(["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base"], seed).returncode == 0
    branch = _run(["rev-parse", "--abbrev-ref", "HEAD"], seed).stdout.strip()
    assert _run(["push", "-q", "origin", branch], seed).returncode == 0

    # Our worker clones, then the remote moves ahead while it "works".
    worker = tmp_path / "worker"
    assert _run(["clone", "-q", str(origin), str(worker)], tmp_path).returncode == 0
    (seed / "remote.txt").write_text("remote\n", encoding="utf-8")
    _run(["-c", "user.email=t@t", "-c", "user.name=t", "add", "."], seed)
    assert _run(["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "remote"], seed).returncode == 0
    assert _run(["push", "-q", "origin", branch], seed).returncode == 0

    (worker / "worker.txt").write_text("worker\n", encoding="utf-8")
    _run(["-c", "user.email=t@t", "-c", "user.name=t", "add", "."], worker)
    assert _run(["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "worker"], worker).returncode == 0

    # The fallback: blobless fetch, then a LOCAL rebase onto the fetched tip.
    assert _run(["fetch", "--quiet", "--filter=blob:none", "origin", branch], worker).returncode == 0
    reb = _run(["-c", "user.email=t@t", "-c", "user.name=t", "rebase", "--autostash", "FETCH_HEAD"], worker)
    assert reb.returncode == 0, reb.stderr
    assert (worker / "remote.txt").exists(), "remote commit must be integrated"
    assert (worker / "worker.txt").exists(), "local commit must survive the rebase"
    push = _run(["push", "-q", "origin", f"HEAD:{branch}"], worker)
    assert push.returncode == 0, push.stderr
