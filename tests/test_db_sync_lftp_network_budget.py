"""Every FTP transfer in ``db-sync-to-mirror.yml`` must be network-bounded.

Why this exists
---------------
lftp's default TCP connect has no timeout of its own. Against a host that
blackholes SYN (the packet is dropped, so there is no RST to fail on) lftp sits
in ``SYN-SENT`` for as long as the caller lets it. Run **51662400648**
(2026-12-24T20:34:38Z) proved the cost: ``torontoevent.net`` (132.148.176.163)
stopped answering on 21/80/443 — confirmed independently from gx10 and from the
operator workstation, all timeouts, plus a third-party proxy returning 522 — and
the job hung inside ``lftp -f /tmp/lftp_dst_deploy.script`` with
``ss`` showing ``SYN-SENT ... 132.148.176.163:21``. It burned the entire
``timeout-minutes: 90`` budget *before the export step*, so the run tested
nothing and reported nothing. A dead mirror must cost seconds and name itself.

Two independent bounds are asserted per call site, because either alone can be
insulted:

* ``set net:timeout`` / ``set net:max-retries`` in the generated lftp script —
  bounds each socket operation and forbids an infinite retry ladder.
* the ``timeout <n> lftp`` shell wrapper — bounds the whole invocation, so a
  pathological script (many files, a stall mid-``mput``) cannot outlive it.

Invocation: ``python -m pytest tests/test_db_sync_lftp_network_budget.py -v``
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github" / "workflows" / "db-sync-to-mirror.yml"
)

#: ``cat > /tmp/lftp_<name>.script << LFTPEOF`` … ``LFTPEOF``, or the loop form
#: ``SCRIPT=/tmp/lftp_<name>_$DOCROOT.script`` + ``cat > "$SCRIPT" << LFTPEOF``
SCRIPT_BLOCK = re.compile(
    r"cat > (?:/(?P<literal>tmp/lftp_[a-z_]+\.script)|\"\$(?P<var>[A-Z_]+)\")"
    r" << (?P<tag>\w+)\n(?P<body>.*?)\n\s*(?P=tag)\n",
    re.S,
)

#: ``SCRIPT=/tmp/lftp_src_clean_$DOCROOT.script``: the loop form writes one script per
#: iteration, so the variable resolves to every value of its enclosing ``for`` loop.
SCRIPT_ASSIGN = re.compile(
    r"^\s*(?P<var>[A-Z_]+)=(?P<template>/tmp/lftp_[a-z_]+_\$\{?(?P<loopvar>[A-Z_]+)\}?\.script)\s*$",
    re.M,
)
SHELL_FOR_LOOP = re.compile(r"for (?P<var>[A-Z_]+) in (?P<values>[^\n;]+); do")

#: A shell ``lftp -f`` invocation, with or without a ``timeout`` prefix.
LFTP_CALL = re.compile(r"^(?P<prefix>[^\n]*?)lftp -f (?P<path>/tmp/[a-z_]+\.script|\"\$[A-Z_]+\")")


@pytest.fixture(scope="module")
def workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _expanded_script_vars(text: str) -> dict[str, list[str]]:
    """{VAR: [paths]} for ``SCRIPT=...`` assignments, expanded over the enclosing loop."""
    out: dict[str, list[str]] = {}
    for m in SCRIPT_ASSIGN.finditer(text):
        template = m.group("template")
        loop = None
        for candidate in SHELL_FOR_LOOP.finditer(text[: m.start()]):
            loop = candidate
        loopvar = m.group("loopvar")
        if loop is not None and loop.group("var") == loopvar:
            for value in loop.group("values").split():
                path = template.replace(f"${{{loopvar}}}", value).replace(f"${loopvar}", value)
                out.setdefault(m.group("var"), []).append(path)
        else:
            out.setdefault(m.group("var"), []).append(template)
    return out


def _script_blocks(text: str) -> list[tuple[str, str]]:
    variables = _expanded_script_vars(text)
    blocks: list[tuple[str, str]] = []
    for m in SCRIPT_BLOCK.finditer(text):
        if m.group("literal"):
            blocks.append(("/" + m.group("literal"), m.group("body")))
        else:
            for path in variables.get(m.group("var"), []):
                blocks.append((path, m.group("body")))
    return blocks


def test_the_workflow_still_has_lftp_scripts_to_check(workflow_text: str) -> None:
    """Guard the guard: a refactor that renames the heredocs must not pass silently."""
    assert len(_script_blocks(workflow_text)) >= 6, (
        "expected at least six generated lftp scripts (source deploy, mirror deploy, "
        "dump upload, three cleanups); the regex no longer matches the heredocs"
    )


def test_the_docroot_loop_yields_one_script_per_docroot(workflow_text: str) -> None:
    """The looped cleanup writes a distinct script per docroot; both must be inspected."""
    paths = {path for path, _ in _script_blocks(workflow_text)}
    for docroot in ("findtorontoevents.ca", "tdotevent.ca"):
        assert f"/tmp/lftp_src_clean_{docroot}.script" in paths, (
            f"the source cleanup loop no longer resolves to a script for {docroot}; "
            "a loop refactor must not hide a heredoc from this test"
        )


@pytest.mark.parametrize("script_path,body", _script_blocks(
    (Path(__file__).resolve().parents[1]
     / ".github" / "workflows" / "db-sync-to-mirror.yml").read_text(encoding="utf-8")
))
def test_each_generated_lftp_script_bounds_the_socket(script_path: str, body: str) -> None:
    assert re.search(r"^\s*set net:timeout \d+", body, re.M), (
        f"{script_path}: no 'set net:timeout'. Without it a host that drops SYN "
        "leaves lftp in SYN-SENT until the job timeout expires (run 51662400648)"
    )
    assert re.search(r"^\s*set net:max-retries \d+", body, re.M), (
        f"{script_path}: no 'set net:max-retries'; the retry ladder must be finite"
    )


def test_every_shell_lftp_call_is_wrapped_in_timeout(workflow_text: str) -> None:
    """The shell wrapper is the outer bound; ``net:timeout`` alone is per-operation."""
    unbounded: list[str] = []
    for raw in workflow_text.splitlines():
        m = LFTP_CALL.match(raw.strip())
        if not m:
            continue
        if "timeout " not in m.group("prefix"):
            unbounded.append(raw.strip())
    assert not unbounded, (
        "these lftp invocations have no shell-level timeout, so a stalled "
        "transfer can outlive net:timeout and eat the job budget: "
        + "; ".join(unbounded)
    )


def test_the_inline_heal_script_bounds_the_socket_too(workflow_text: str) -> None:
    """The export-heal path builds its lftp script in Python, not a heredoc."""
    assert re.search(r"fh\.write\('set net:timeout \d+\\n'", workflow_text), (
        "the heal redeploy's generated lftp script must set net:timeout"
    )
    assert re.search(
        r"subprocess\.run\(\[['\"]lftp['\"], '-f', script\][^)]*timeout=\d+", workflow_text
    ), "the heal redeploy must pass an explicit subprocess timeout to lftp"


def test_mirror_deploy_names_an_unreachable_host_distinctly(workflow: dict) -> None:
    """An empty lftp transcript is a HOST outage, not a bad credential.

    The pre-existing message told the operator to check the credential pair; run
    51662400648 produced no FTP server reply at all, so that advice sends the
    reader after a secret that was never used.
    """
    steps = [s for job in workflow["jobs"].values() for s in job.get("steps", [])]
    step = next(s for s in steps if s.get("name") == "Deploy import runner to torontoevent.net")
    run = step["run"]
    assert "HOST is unreachable" in run, (
        "the mirror deploy failure must distinguish an unreachable host from a 530"
    )


def test_the_dump_upload_fails_instead_of_importing_nothing(workflow: dict) -> None:
    """A failed ``mput`` must abort: the import step reads those dumps from disk.

    Before this the upload ran bare, so a dead host left the import step to
    "succeed" against whatever ``/tmp/db_sync`` already held on the reused runner.
    """
    steps = [s for job in workflow["jobs"].values() for s in job.get("steps", [])]
    step = next(
        s for s in steps if s.get("name") == "Upload dumps to torontoevent.net via FTP"
    )
    run = step["run"]
    assert "if ! timeout " in run and "lftp -f /tmp/lftp_upload_dumps.script" in run, (
        "the dump upload must catch a failed/timed-out lftp and exit non-zero"
    )
