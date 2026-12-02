"""Guards against the two silent-green workflow defects fixed on 2026-12-02.

1. `.github/workflows/torontoevent-deploy-live-monitor.yml` uploaded every file
   with `curl ... --silent || echo "  WARNING: failed ..."`. The `|| echo` throws
   away curl's exit status, so the latest run reported SUCCESS with 36 failed
   uploads (each dying at `--max-time 30`). The fix routes every upload through
   `.github/scripts/ftp_upload_with_report.sh` (records file + exit code + curl's
   error, keeps going) and ends each step with `assert_ftp_uploads.sh` (exits 1).

2. `.github/workflows/stock-picks-writer.yml` gated its only write on
   `vars.STOCK_PICKS_WRITER_ENABLED == 'true'`. That repository variable does not
   exist, so the write step was skipped on every scheduled run and `stock_picks`
   stayed frozen while the workflow reported success.

These tests are static (YAML/text) plus behavioural (the two shell helpers are
executed against a fake curl), so they need no network, no MySQL and no runner.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
WF_DIR = REPO_ROOT / ".github" / "workflows"
SCRIPTS = REPO_ROOT / ".github" / "scripts"
DEPLOY_WF = WF_DIR / "torontoevent-deploy-live-monitor.yml"
WRITER_WF = WF_DIR / "stock-picks-writer.yml"
UPLOAD_HELPER = SCRIPTS / "ftp_upload_with_report.sh"
ASSERT_HELPER = SCRIPTS / "assert_ftp_uploads.sh"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _run_blocks(workflow: dict):
    """Yield (job_id, step_name, run_script) for every `run:` in the workflow."""
    for job_id, job in (workflow.get("jobs") or {}).items():
        for step in job.get("steps") or []:
            if step.get("run"):
                yield job_id, step.get("name") or step.get("uses"), step["run"]


def _bash() -> str:
    """Path to a real bash. Git's bash is preferred over a WSL bash on Windows."""
    candidates = []
    if os.environ.get("GIT_BASH"):
        candidates.append(os.environ["GIT_BASH"])
    if os.name == "nt":
        candidates += [
            r"C:\Program Files\Git\usr\bin\bash.exe",
            r"C:\Program Files\Git\bin\bash.exe",
        ]
    found = shutil.which("bash")
    if found:
        candidates.append(found)
    for cand in candidates:
        if cand and Path(cand).exists():
            return cand
    pytest.skip("no bash available to exercise the FTP upload helpers")


def _posix(path: Path) -> str:
    """Windows paths in forward-slash form: bash on Windows accepts these."""
    return path.as_posix()


def _fake_curl(tmp_path: Path, exit_code: int, stderr_text: str) -> Path:
    body = "#!/usr/bin/env bash\n"
    if stderr_text:
        body += f'printf "%s\\n" {stderr_text!r} >&2\n'
    body += f"exit {exit_code}\n"
    path = tmp_path / "fake_curl"
    path.write_text(body, newline="\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def _helper_env(tmp_path: Path, curl: Path, with_creds: bool = True) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FTP_", "CURL_"))}
    env["FTP_UPLOAD_STATE_DIR"] = _posix(tmp_path / "state")
    env["CURL_BIN"] = _posix(curl)
    env["RUNNER_TEMP"] = _posix(tmp_path)
    if with_creds:
        env["FTP_USER"] = "user"
        env["FTP_PASS"] = "pass"
    return env


def _upload(tmp_path: Path, env: dict, local: str, remote: str, *args: str):
    (tmp_path / local).write_text("payload\n", encoding="utf-8")
    cmd = [_bash(), _posix(UPLOAD_HELPER), _posix(tmp_path / local), remote, *args]
    return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120)


def _assert_step(tmp_path: Path, env: dict, label: str = "test deploy"):
    cmd = [_bash(), _posix(ASSERT_HELPER), label]
    return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120)


# --------------------------------------------------------------------------
# 1. live-monitor deploy: no silent masking, failures fail the step
# --------------------------------------------------------------------------
def test_deploy_workflow_parses():
    wf = _load(DEPLOY_WF)
    assert "deploy" in wf["jobs"]


def test_no_upload_is_masked_with_or_echo():
    """A failed UPLOAD must never be turned into a successful exit status.

    The endpoint probe at the end of the job may still use `|| echo "000"` — it
    is a diagnostic, not a deploy — so only curl *transfers* are checked.
    """
    wf = _load(DEPLOY_WF)
    offenders = []
    for job, name, script in _run_blocks(wf):
        for line in script.splitlines():
            if "curl" not in line and "failed to upload" not in line:
                continue
            if "||" in line and ("upload" in line.lower() or "-T" in line):
                offenders.append((job, name, line.strip()))
    assert offenders == [], f"upload failure still masked by `||`: {offenders}"


def test_no_continue_on_error_left_in_deploy_workflow():
    raw = DEPLOY_WF.read_text(encoding="utf-8")
    assert re.search(r"^\s*continue-on-error:", raw, re.M) is None


def test_every_upload_goes_through_the_reporting_helper():
    wf = _load(DEPLOY_WF)
    call_re = re.compile(r"^\s*bash \.github/scripts/ftp_upload_with_report\.sh", re.M)
    upload_calls = 0
    for job, name, script in _run_blocks(wf):
        assert "curl -T" not in script, f"raw curl -T left in step {name!r}"
        upload_calls += len(call_re.findall(script))
    # api/*.php (godaddy), *.html+*.js (godaddy), api/*.php (50webs),
    # the two PHP-5.2 stubs, *.html+*.js (50webs)
    assert upload_calls == 5, upload_calls


def test_ftp_host_guards_are_intact():
    raw = DEPLOY_WF.read_text(encoding="utf-8")
    assert 'assert_ftp_host.sh "$FTP_SERVER" reject 50webs' in raw
    assert 'assert_ftp_host.sh "$FTP_SERVER" reject ejaguiar' in raw


def test_each_uploading_step_ends_with_the_fail_loud_assert():
    wf = _load(DEPLOY_WF)
    checked = 0
    for step in wf["jobs"]["deploy"]["steps"]:
        script = step.get("run") or ""
        if "ftp_upload_with_report.sh" not in script:
            continue
        checked += 1
        assert "assert_ftp_uploads.sh" in script, f"step {step['name']!r} never asserts"
        tail = [ln.strip() for ln in script.strip().splitlines() if ln.strip()]
        assert "assert_ftp_uploads.sh" in " ".join(tail[-14:]), (
            f"assert_ftp_uploads.sh is not at the end of step {step['name']!r}"
        )
    assert checked == 2


def test_missing_credentials_fail_instead_of_reporting_green():
    wf = _load(DEPLOY_WF)
    for step in wf["jobs"]["deploy"]["steps"]:
        script = step.get("run") or ""
        if "FTP credentials not configured" in script or "50webs FTP credentials" in script:
            assert "exit 1" in script, step["name"]
            assert "::warning::" not in script.split("credentials")[0], step["name"]


def test_summary_runs_even_when_the_deploy_fails():
    wf = _load(DEPLOY_WF)
    summary = [s for s in wf["jobs"]["deploy"]["steps"] if s.get("name") == "Summary"][0]
    assert summary.get("if") == "always()"


# --------------------------------------------------------------------------
# 2. stock_picks writer: on by default, opt-out is explicit and loud
# --------------------------------------------------------------------------
def test_writer_workflow_parses():
    wf = _load(WRITER_WF)
    names = [s.get("name") or s.get("uses") for s in wf["jobs"]["write"]["steps"]]
    assert "Dry run (always)" in names


def test_dead_enabled_gate_is_gone():
    """`vars.STOCK_PICKS_WRITER_ENABLED` may only survive as historical comment."""
    raw = WRITER_WF.read_text(encoding="utf-8")
    mentions = [ln for ln in raw.splitlines() if "STOCK_PICKS_WRITER_ENABLED" in ln]
    assert len(mentions) == 1, mentions
    assert mentions[0].lstrip().startswith("#"), mentions[0]


def test_opt_out_variable_replaces_it():
    raw = WRITER_WF.read_text(encoding="utf-8")
    assert "vars.STOCK_PICKS_WRITER_DISABLED" in raw
    assert "::warning::" in raw


def test_write_step_is_gated_on_the_resolved_decision():
    wf = _load(WRITER_WF)
    steps = wf["jobs"]["write"]["steps"]
    decide = [s for s in steps if s.get("name") == "Decide write mode"]
    write = [s for s in steps if s.get("name") == "Write to stock_picks"]
    assert decide and decide[0].get("id") == "mode"
    assert write and write[0]["if"] == "${{ steps.mode.outputs.write == 'true' }}"
    assert "--commit" in write[0]["run"]


def test_dry_run_still_precedes_the_write():
    wf = _load(WRITER_WF)
    names = [s.get("name") or s.get("uses") for s in wf["jobs"]["write"]["steps"]]
    assert names.index("Unit tests") < names.index("Dry run (always)")
    assert names.index("Dry run (always)") < names.index("Decide write mode")
    assert names.index("Decide write mode") < names.index("Write to stock_picks")


def test_writer_fails_loudly_when_it_writes_nothing():
    wf = _load(WRITER_WF)
    write = [s for s in wf["jobs"]["write"]["steps"] if s.get("name") == "Write to stock_picks"][0]
    assert "candidate picks: 0" in write["run"]
    assert "PIPESTATUS" in write["run"]
    assert "::error::" in write["run"]


# --------------------------------------------------------------------------
# 3. behaviour: the helpers themselves
# --------------------------------------------------------------------------
def test_upload_helper_records_failure_and_keeps_the_batch_going(tmp_path):
    curl = _fake_curl(tmp_path, 28, "curl: (28) Operation timed out after 30001 milliseconds")
    env = _helper_env(tmp_path, curl)

    first = _upload(tmp_path, env, "a.php", "ftp://host/live-monitor/api/a.php", "--max-time", "30")
    second = _upload(tmp_path, env, "b.php", "ftp://host/live-monitor/api/b.php", "--max-time", "30")

    # The helper must never abort the batch; the step-level assert decides.
    assert first.returncode == 0
    assert second.returncode == 0
    assert "::error::FTP upload FAILED: a.php" in first.stdout
    assert "curl exit 28" in first.stdout
    assert "Operation timed out" in first.stdout

    failures = (tmp_path / "state" / "upload_failures.log").read_text(encoding="utf-8")
    assert failures.count("\n") == 2
    assert "a.php" in failures and "b.php" in failures
    assert "rc=28" in failures


def test_assert_helper_fails_the_step_on_any_failure(tmp_path):
    curl = _fake_curl(tmp_path, 28, "curl: (28) timed out")
    env = _helper_env(tmp_path, curl)
    _upload(tmp_path, env, "a.php", "ftp://host/a.php")
    _upload(tmp_path, env, "b.php", "ftp://host/b.php")

    result = _assert_step(tmp_path, env, "50webs live-monitor")
    assert result.returncode == 1
    assert "2 of 2 upload(s) FAILED" in result.stdout
    assert "a.php" in result.stdout and "b.php" in result.stdout


def test_assert_helper_passes_when_every_upload_succeeded(tmp_path):
    curl = _fake_curl(tmp_path, 0, "")
    env = _helper_env(tmp_path, curl)
    _upload(tmp_path, env, "a.php", "ftp://host/a.php")

    result = _assert_step(tmp_path, env, "godaddy live-monitor")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "uploaded OK" in result.stdout


def test_assert_helper_refuses_to_pass_with_no_attempts(tmp_path):
    curl = _fake_curl(tmp_path, 0, "")
    env = _helper_env(tmp_path, curl)
    env["FTP_UPLOAD_STATE_DIR"] = _posix(tmp_path / "empty-state")

    result = _assert_step(tmp_path, env, "empty deploy")
    assert result.returncode == 1
    assert "no FTP upload was attempted" in result.stdout


def test_upload_helper_requires_credentials(tmp_path):
    curl = _fake_curl(tmp_path, 0, "")
    env = _helper_env(tmp_path, curl, with_creds=False)
    env["FTP_USER"] = "user"
    (tmp_path / "a.php").write_text("x\n", encoding="utf-8")

    result = subprocess.run(
        [_bash(), _posix(UPLOAD_HELPER), _posix(tmp_path / "a.php"), "ftp://host/a.php"],
        capture_output=True, text=True, env=env, timeout=60,
    )
    assert result.returncode == 2
    assert "FTP_PASS is not set" in result.stderr
