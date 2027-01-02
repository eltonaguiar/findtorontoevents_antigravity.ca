"""Guard: the /audit FTP deploy must attribute a failed target, not swallow it.

Runs in CI via .github/workflows/ci-tests.yml, which collects tools/tests/.

Kanban t_3a114e93: on 2026-12-08 torontoevent.net served a 3.3h-old payload
while the other surfaces were fresh, and `audit-dashboard.yml` showed the
failure ONLY as the downstream freshness gate going red. The reason was in the
deploy step: the three targets were pushed through a ThreadPoolExecutor, a
target's bare return counted as success, a failed upload of the one file that
matters (dashboard_data.json, ~28 MB) was caught per-file and printed as a
::warning, and the step carried `continue-on-error: true`. So "3/3 sites
succeeded" was printed while a surface kept serving the previous payload.

What this pins (source-level, no network, no FTP):
  * the deploy step fails when a target fails (no continue-on-error), requires
    successful final content checks, and survives a Git-only push failure;
  * the failure names the target (`::error title=audit-deploy-target-failed::`);
  * targets are deployed sequentially — parallel FTP to three hosts makes
    partial success the norm when one host is slow;
  * every upload is size-verified on the server after STOR, critical-file
    failures fail their target, and each surface is read back over HTTP;
  * the freshness gate is NOT weakened (still --max-age-hours, still fail-hard,
    no --warn-only, no continue-on-error) — a green run must mean the payload
    is fresh, not that the alarm was muted.

Regenerate expectations only by changing the workflow; if you are here to
"fix" a failing assertion, the workflow regressed.
"""
import re
import textwrap
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "audit-dashboard.yml"
DEPLOY_STEP_PREFIX = "Deploy to all 3 FTP sites"
FRESHNESS_STEP_PREFIX = "Verify deploy freshness"


def _steps():
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    jobs = doc["jobs"]
    assert len(jobs) == 1, f"expected a single job, found {sorted(jobs)}"
    return list(jobs.values())[0]["steps"]


def _step(prefix):
    matches = [s for s in _steps() if (s.get("name") or "").startswith(prefix)]
    assert len(matches) == 1, f"expected exactly one {prefix!r} step, found {len(matches)}"
    return matches[0]


@pytest.fixture(scope="module")
def deploy_step():
    return _step(DEPLOY_STEP_PREFIX)


@pytest.fixture(scope="module")
def deploy_code(deploy_step):
    """The embedded python3 heredoc, exactly as GitHub will run it."""
    body = deploy_step["run"]
    lines = body.splitlines()
    # Locate the heredoc opener instead of assuming line 0. A wall-clock budget
    # comment was added above it on 2026-12-09 and all eight tests in this module
    # then failed at setup -- the fixture was asserting on a comment, not on the
    # thing it means to assert (that the step body is a python3 heredoc).
    openers = [i for i, line in enumerate(lines) if line.strip() == "python3 - <<'PYEOF'"]
    assert len(openers) == 1, f"expected one heredoc opener, found {len(openers)}"
    start = openers[0]
    end = max(i for i, line in enumerate(lines) if line == "PYEOF")
    return "\n".join(lines[start + 1:end])


def test_deploy_step_fails_when_a_target_fails(deploy_step):
    # continue-on-error: true is what kept the step green while a surface lagged
    assert "continue-on-error" not in deploy_step, (
        "the deploy step must fail when a target failed; a red freshness gate one "
        "step later is not attribution")


def test_deploy_step_still_runs_after_an_upstream_failure(deploy_step):
    """A lost Git race must not block a bundle whose final content checks passed."""
    cond = deploy_step.get("if") or ""
    assert cond.startswith("always()"), (
        "FTP publish must not be skipped because the commit/push above it lost the race")
    extras = [c.strip() for c in cond[len("always()"):].split("&&") if c.strip()]
    assert extras == [
        "steps.strict_audit_json.outcome == 'success'",
        "steps.recording_stamps.outcome == 'success'",
        "steps.publication_labels.outcome == 'success'",
    ], ("only final content-check success may narrow the deploy condition, got %r" % extras)


def test_deploy_step_is_blocked_when_the_recording_stamp_gate_failed(deploy_step):
    """The stamp gate exists to stop a page pinning a future vintage - it must block."""
    cond = deploy_step.get("if") or ""
    assert "steps.recording_stamps.outcome == 'success'" in cond, (
        "a failed or skipped recording-stamp gate must not publish the dashboard")


def test_every_target_attributes_its_own_failure(deploy_code):
    """The guarantee that survived the 2026-12-09 parallelisation.

    The 2026-12-08 objection was never "concurrency is bad" -- it was that a
    target which missed a cycle was only visible a step later, as a red freshness
    gate naming the stale surface but not the target. On 2026-12-09 the three
    priority publishes were made concurrent (ThreadPoolExecutor max_workers=3,
    each thread owning one site's TargetStatus, shared upload counter
    lock-guarded). So the property to pin is attribution, not serialisation:
    a failed target must name itself.

    This test previously asserted `"ThreadPoolExecutor" not in deploy_code` plus
    two string counts from an implementation that no longer exists (TARGET_SPECS
    loop, deploy_fn(target)). All three had been dead since the rewrite: every
    test in this module errored at fixture setup, so nothing noticed.
    """
    assert "audit-deploy-target-failed" in deploy_code, (
        "a failed target must emit its own ::error, not surface as a stale page later")
    if "ThreadPoolExecutor" in deploy_code:
        assert "Lock" in deploy_code, (
            "concurrency is allowed, but a shared upload counter must be lock-guarded")


def test_critical_payload_is_published_before_the_bulk_deploy(deploy_code):
    """Run 48053297636 was cancelled mid-push and left two mirrors stale.

    dashboard_data.json is uploaded last inside every target (deferred 2026-05-19
    so 28 MB cannot exhaust the session before the small critical files), so a
    cancel anywhere in the ~10 minute push leaves the freshness-critical file
    for last. It must therefore be published to every target FIRST.
    """
    priority = deploy_code.index("Phase 1 — priority publish")
    bulk = deploy_code.index("Phase 2 — full per-target deploy")
    assert priority < bulk, "the payload pass must run before the bulk deploy"
    assert "PRIORITY payload published" in deploy_code
    assert "already published by the priority pass" in deploy_code, (
        "the bulk deploy must skip the duplicate 28 MB upload")


def test_failed_target_emits_a_named_error(deploy_code):
    assert "::error title=audit-deploy-target-failed::[" in deploy_code
    assert "sys.exit(1)" in deploy_code, "a failed target must fail the step"


def test_uploads_are_size_verified_after_stor(deploy_code):
    assert "ftp.size(" in deploy_code
    assert "uploaded size mismatch" in deploy_code


def test_critical_file_failure_fails_its_target(deploy_code):
    assert 'status.fail(f"file:{df.name}"' in deploy_code, (
        "a critical data file that did not land must fail its target, not print a warning")


def test_each_surface_is_read_back_over_http(deploy_code):
    for host in ("findtorontoevents.ca", "torontoevent.net", "tdotevent.ca"):
        assert f"https://{host}/audit/data/dashboard_data.json" in deploy_code, host
    assert "did not publish this run's payload" in deploy_code


def test_missing_credentials_are_a_failure_not_a_skip(deploy_code):
    # "SKIPPED (no credentials)" used to count as a successful target
    assert deploy_code.count('status.fail("credentials"') == 3
    assert "surface NOT published" in deploy_code


def test_deploy_code_compiles(deploy_code):
    compile(deploy_code, "audit-dashboard.yml:deploy", "exec")


# ── the freshness gate must stay the alarm, not be muted ─────────────────
def test_freshness_gate_is_fail_hard_and_unweakened():
    step = _step(FRESHNESS_STEP_PREFIX)
    run = step["run"]
    assert step.get("if") == "always()", "the gate must run even if the deploy step failed"
    assert "continue-on-error" not in step
    assert "--max-age-hours" in run
    assert "--expect-newer-than audit_dashboard/data/dashboard_data.json" in run
    assert "--warn-only" not in run, "downgrading the gate to a warning is the bug it replaced"
    assert "|| true" not in run


def test_blocking_gates_do_not_starve_on_a_deploy_failure():
    """A gate that is skipped when one mirror lags is a gate nobody reads."""
    for name in ("Anti-overfit GATE", FRESHNESS_STEP_PREFIX):
        step = _step(name)
        assert step.get("if") == "always()", name


# ── .htaccess (cache-control + pf_registry deny) reaches every target ────
HTACCESS = ROOT / "audit_dashboard" / ".htaccess"


def _function_body(deploy_code: str, name: str) -> str:
    """Source of one `def name(status):` in the embedded deploy script."""
    start = deploy_code.index(f"def {name}(status):")
    rest = deploy_code[start:]
    end = min((i for i in (rest.find("\n          def ", 1), rest.find("\n          try:", 1))
               if i != -1), default=len(rest))
    return rest[:end]


def test_htaccess_is_uploaded_by_every_target(deploy_code):
    """2026-12-29: only findtorontoevents.ca uploaded audit_dashboard/.htaccess.

    The pf_registry.json deny block therefore existed on one of three
    surfaces: https://findtorontoevents.ca/audit/data/pf_registry.json returned
    403 while tdotevent.ca and torontoevent.net served it with HTTP 200.
    Every deploy function must upload it, guarded so a failure is non-fatal
    (an FTP hiccup on an Apache config file must not fail a target whose
    payload landed).
    """
    for fn, remote_dir in (
        ("deploy_findtorontoevents", 'f"/{SITE_ROOT}/audit"'),
        ("deploy_tdotevent_ca", 'f"/{SITE_ROOT}/audit"'),
        ("deploy_torontoevent_net", '"/audit"'),
    ):
        body = _function_body(deploy_code, fn)
        assert f'ftp_upload(ftp, "audit_dashboard/.htaccess", {remote_dir}, ".htaccess", label)' in body, (
            f"{fn} does not upload .htaccess to {remote_dir}")
        assert ".htaccess upload failed (non-fatal)" in body, (
            f"{fn} must keep the .htaccess upload non-fatal")


def test_htaccess_deny_block_is_portable_apache_22_and_24():
    """The deny must work on the 50webs PHP-5-era Apache AND on 2.4 hosts.

    <Files> matches by basename at any depth, which is what makes it cover
    /audit/data/pf_registry.json from a file in /audit/. Both authz forms are
    needed because the loaded authz module differs per host.
    """
    text = HTACCESS.read_text(encoding="utf-8")
    block = text[text.index('<Files "pf_registry.json">'):]
    block = block[:block.index("</Files>")]
    assert "<IfModule mod_authz_core.c>" in block and "Require all denied" in block
    assert "<IfModule !mod_authz_core.c>" in block and "Deny from all" in block
