"""Contract tests for .github/workflows/db-password-leak-guard.yml (2026-12-29).

The guard is the forward-fence for the legacy 50webs DB password family. Two
properties are easy to lose silently and both are pinned here:

1. **Prose is scanned.** The credential family had been published in handoffs,
   db profiles and transcripts (141 lines in 31 files on main), not just in
   code. A guard that only diffs ``*.py``/``*.sh``/``*.yml`` would let a PR that
   pastes the password into a ``.md`` through green.
2. **The scan still works.** The step's own ``run:`` body is executed against
   throwaway git repos -- one clean, one whose added line carries a planted
   fake credential in a ``.md`` file -- so a broken diff/grep pipeline cannot
   pass by matching nothing. The planted value is ``<service>`` + the shared
   weak suffix, assembled at runtime, and the secret is never real.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-password-leak-guard.yml"


def _bash() -> str:
    """A bash that can see Windows paths.

    On Windows a bare ``bash`` resolves to the WSL launcher in System32, whose
    ``git`` runs in a different filesystem view; Git Bash drives the same
    Windows git the test repos are built with. On the Linux runner this is just
    ``/bin/bash``.
    """
    if os.name == "nt":
        git_bash = (
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "Git"
            / "bin"
            / "bash.exe"
        )
        if git_bash.exists():
            return str(git_bash)
    return shutil.which("bash") or "bash"


# Assembled so this test file does not itself trip a leak scanner.
WEAK_SUFFIX = "1234560"
PLANTED_PASSWORD = "testservice" + WEAK_SUFFIX

CODE_EXTS = ("*.py", "*.sh", "*.yml", "*.yaml")
PROSE_EXTS = ("*.md", "*.MD", "*.txt", "*.html")


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _run_script(workflow: dict) -> str:
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            if "run" in step and "git diff" in step["run"]:
                return step["run"]
    raise AssertionError("db-password-leak-guard: no step runs a git diff scan")


def _git_repo(tmp_path: Path, added_files: dict[str, str]) -> tuple[str, str]:
    """Init a repo, commit a baseline, add `added_files`, return (base, head)."""
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=repo, check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "guard@example.test")
    git("config", "user.name", "guard test")
    (repo / "README.md").write_text("baseline\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "baseline")
    base = git("rev-parse", "HEAD")
    for name, content in added_files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "change")
    return base, git("rev-parse", "HEAD")


def _git_repo_moved_base(
    tmp_path: Path, added_files: dict[str, str]
) -> tuple[str, str]:
    """A PR branched before a base-branch edit: base is no longer an ancestor of head.

    Mirrors 2026-12-29: main redacted a legacy password literal in ``old.md`` (#2884)
    after the PR branched from the pre-redaction commit. A two-dot ``base..head`` diff
    reports that base-branch edit inverted (the literal reads as *added* by the PR),
    while the three-dot diff from the merge base sees only ``added_files``.
    """
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=repo, check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "guard@example.test")
    git("config", "user.name", "guard test")
    (repo / "old.md").write_text(f"legacy: {PLANTED_PASSWORD}\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "fork point (legacy literal present)")
    fork = git("rev-parse", "HEAD")

    git("checkout", "-q", "-b", "feature")
    for name, content in added_files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "pr change")
    head = git("rev-parse", "HEAD")

    git("checkout", "-q", "-b", "main-moved", fork)
    (repo / "old.md").write_text("legacy: <REDACTED>\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "redact the legacy literal on main")
    base = git("rev-parse", "HEAD")
    return base, head


def _execute(script: str, repo: Path, base: str, head: str) -> subprocess.CompletedProcess:
    # The workflow body interpolates `${{ ... }}`; substitute the two SHAs.
    body = script.replace("${{ github.event.pull_request.base.sha }}", base)
    body = body.replace("${{ github.event.pull_request.head.sha }}", head)
    env = {k: v for k, v in os.environ.items() if k != "DB_PASSWORDS_JSON"}
    # Run from a file, not `bash -c`: Windows re-quotes argv when it spawns
    # bash.exe, which turns the body's inner double quotes into literal `\"`
    # and breaks parsing. A file is byte-exact on every platform.
    script_file = repo / "guard_step.sh"
    script_file.write_text(body, encoding="utf-8", newline="\n")
    try:
        return subprocess.run(
            [_bash(), str(script_file)],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )
    finally:
        script_file.unlink()


# ── static contract ─────────────────────────────────────────────────────────


def test_diff_scan_covers_prose_extensions(workflow: dict) -> None:
    script = _run_script(workflow)
    diff_lines = [ln for ln in script.splitlines() if "git diff" in ln and "'*.py'" in ln]
    assert diff_lines, "no git diff invocation covering the code extensions"
    for ext in CODE_EXTS + PROSE_EXTS:
        assert f"'{ext}'" in diff_lines[0], f"{ext} missing from the PR diff scan"


@pytest.mark.parametrize("ext", PROSE_EXTS)
def test_pr_paths_trigger_on_prose(workflow: dict, ext: str) -> None:
    paths = workflow[True]["pull_request"]["paths"]  # `on:` parses as boolean True
    assert f"**{ext[1:]}" in paths


def test_weak_suffix_fallback_unchanged(workflow: dict) -> None:
    script = _run_script(workflow)
    assert "DB_PASSWORDS_JSON" in script
    assert "[A-Za-z_][A-Za-z0-9_]*" + WEAK_SUFFIX in script


# ── executed verdict logic ─────────────────────────────────────────────────


def test_clean_pr_passes(workflow: dict, tmp_path: Path) -> None:
    base, head = _git_repo(tmp_path, {"notes/clean.md": "no credentials here\n"})
    result = _execute(_run_script(workflow), tmp_path / "repo", base, head)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "name", ["notes/leak.md", "notes/leak.MD", "notes/leak.txt", "notes/leak.html"]
)
def test_planted_credential_in_prose_fails(
    workflow: dict, tmp_path: Path, name: str
) -> None:
    base, head = _git_repo(
        tmp_path, {name: f"connection password: {PLANTED_PASSWORD}\n"}
    )
    result = _execute(_run_script(workflow), tmp_path / "repo", base, head)
    assert result.returncode != 0, "a planted credential in prose was not caught"
    assert "introduces hardcoded DB password literal" in result.stdout
    # The guard redacts the weak suffix before echoing the offending line.
    assert PLANTED_PASSWORD not in result.stdout


def test_planted_credential_in_code_fails(workflow: dict, tmp_path: Path) -> None:
    base, head = _git_repo(
        tmp_path, {"tools/leak.py": f"PW = '{PLANTED_PASSWORD}'\n"}
    )
    result = _execute(_run_script(workflow), tmp_path / "repo", base, head)
    assert result.returncode != 0


def test_preexisting_leak_does_not_trip_the_gate(
    workflow: dict, tmp_path: Path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=repo, check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "guard@example.test")
    git("config", "user.name", "guard test")
    (repo / "old.md").write_text(f"legacy: {PLANTED_PASSWORD}\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "baseline with leak")
    base = git("rev-parse", "HEAD")
    (repo / "new.md").write_text("unrelated\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "change")
    result = _execute(_run_script(workflow), repo, base, git("rev-parse", "HEAD"))
    assert result.returncode == 0, result.stdout + result.stderr


# ── merge-base regression (2026-12-29: PR #2888 false fail) ─────────────────


def test_moved_base_does_not_report_main_redaction_as_pr_leak(
    workflow: dict, tmp_path: Path
) -> None:
    """A PR branched before main redacted a literal must pass (three-dot diff)."""
    base, head = _git_repo_moved_base(tmp_path, {"notes/clean.md": "no credentials here\n"})
    assert subprocess.run(
        ["git", "merge-base", "--is-ancestor", base, head], cwd=tmp_path / "repo"
    ).returncode != 0, "fixture must have a base that is not an ancestor of head"
    result = _execute(_run_script(workflow), tmp_path / "repo", base, head)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK - no new hardcoded DB password literals." in result.stdout


def test_moved_base_still_catches_a_leak_added_by_the_pr(
    workflow: dict, tmp_path: Path
) -> None:
    """The three-dot diff must still flag a literal the PR itself adds."""
    base, head = _git_repo_moved_base(
        tmp_path, {"notes/leak.md": f"connection password: {PLANTED_PASSWORD}\n"}
    )
    result = _execute(_run_script(workflow), tmp_path / "repo", base, head)
    assert result.returncode != 0, result.stdout + result.stderr
    assert "introduces hardcoded DB password literal" in result.stdout
    assert PLANTED_PASSWORD not in result.stdout
