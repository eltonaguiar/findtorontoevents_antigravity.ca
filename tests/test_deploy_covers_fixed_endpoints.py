"""The FC deploy must ship the endpoints a fix touches, or the fix never lands.

PR #2699 fixed six FriendTracker endpoints and merged with 13 green checks, but
`deploy-fc-api-hotfix.yml` ships a hand-written `(local, remote)` list and none of
the six was in it. Five minutes after the merge, the live host still answered
`/fc/api/ft_test_db.php` with an empty 200 - the pre-fix file. `ensure_tables.php`
was in the list, and it is why `login.php` looked fixed transitively, which made
the gap easy to miss.

So this pins two things:

  1. the six endpoints #2699 repaired are in every deploy list for every served
     docroot, so a redeploy can actually repair them; and
  2. the workflow's verify step asserts `ft_test_db.php` answers a non-empty
     connected body - otherwise "deployed" is again only a claim about the local
     tree.

No PHP runtime on the CI host, so these are static source assertions, the same
approach as tests/test_diag_endpoints_gated.py.
"""

import pathlib
import re

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "deploy-fc-api-hotfix.yml"

# The endpoints #2699 fixed. Every one of them is served to the SPA; a redeploy
# that cannot ship them cannot repair them.
FIXED_ENDPOINTS = (
    "login.php",
    "login_email.php",
    "ft_register.php",
    "ft_test_db.php",
    "ft_get_events.php",
    "ft_get_friends.php",
)

# (docroot, api directory) pairs the workflow deploys into. Every one of them
# serves db_test.php, so the workflow's verify step probes ft_test_db.php in each;
# a target omitted here is a docroot the probe would 404 on.
SERVED_TARGETS = (
    ("findtorontoevents.ca", "fc/api"),
    ("findtorontoevents.ca", "favcreators/api"),
    ("tdotevent.ca", "fc/api"),
    ("tdotevent.ca", "favcreators/api"),
    ("fc/api",),  # GoDaddy, relative to its own site root
    ("favcreators/api",),  # GoDaddy
)


def _workflow_text():
    return WORKFLOW.read_text(encoding="utf-8").replace("\r\n", "\n")


def _python_blocks():
    """The python heredocs the workflow runs, so a list is only read from code."""
    text = _workflow_text()
    return re.findall(r"^          (.*?)$", text, re.M)


def deployed_pairs():
    """Every (local, remote) tuple literal in the workflow's three file lists."""
    pairs = set()
    for m in re.finditer(r'\("([^"]+)",\s*"([^"]+)"\)', _workflow_text()):
        local, remote = m.group(1), m.group(2)
        if local.startswith("favcreators/docs/api/"):
            pairs.add((local, remote))
    return pairs


def test_every_fixed_endpoint_is_deployed_to_every_served_docroot():
    pairs = deployed_pairs()
    remote_paths = {remote for _, remote in pairs}
    missing = []
    for target in SERVED_TARGETS:
        for name in FIXED_ENDPOINTS:
            want = "/".join(target + (name,))
            if want not in remote_paths:
                missing.append(want)
    assert not missing, (
        "these endpoints are served but no deploy list ships them, so a fix to them "
        "can merge and never reach the host: %s" % sorted(missing)
    )


def test_every_deployed_local_file_exists():
    """A tuple naming a file that is not in the repo deploys as a silent SKIP."""
    api = REPO_ROOT / "favcreators" / "docs" / "api"
    absent = sorted(
        {local for local, _ in deployed_pairs() if not (REPO_ROOT / local).exists()}
    )
    # .env / .env.events are generated into the tree by the step before the deploy
    # list runs, so they legitimately do not exist in a fresh checkout.
    absent = [p for p in absent if not p.endswith((".env", ".env.events"))]
    assert not absent, "deploy list names files that do not exist: %s" % absent
    assert api.is_dir()


def test_verify_step_asserts_ft_test_db_answers_a_body():
    """The staleness probe: a 200 with an empty body is the PRE-fix file."""
    text = _workflow_text()
    verify_at = text.index("- name: Verify endpoints")
    block = text[verify_at:]

    assert "ft_test_db.php" in block, (
        "the verify step must probe ft_test_db.php; it is the endpoint whose stale "
        "copy silently answered an empty 200 after #2699 merged"
    )
    # It must fail on an empty body, not just a non-200: the pre-#2699 file fatals
    # to an empty 200 under error_reporting(0) on PHP 5.2, so status alone is blind.
    assert re.search(r"not body\.strip\(\)", block), (
        "the probe must treat an empty 200 body as a failure; that is exactly what "
        "the stale file returns"
    )
    assert "database" in block and "connected" in block, (
        "the probe must assert the endpoint reports a connected database"
    )


def test_workflow_still_parses():
    yaml.safe_load(_workflow_text())
