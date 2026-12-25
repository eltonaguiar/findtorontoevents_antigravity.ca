"""Contract tests for ``scripts/db_import_runner.php``'s authentication surface.

The runner is deployed into the torontoevent.net web root, so its reply to an
unauthenticated request is a statement about a public path. Two properties, both of
which were wrong before 2026-12-24 and are pinned here:

1. **A nonce mismatch answers 404 with an empty body.** The old reply was
   ``403 {"error":"Forbidden"}`` - 21 bytes that prove a PHP file exists at that path,
   which is how the mirrored exposure was confirmed from outside. The nonce travels in
   the ``X-DB-Nonce`` request header, never in the query string, because a URL token
   lands in the host's access log and in every proxy log on the way.

2. **No database credential is ever written into the deployed file.** The deploy step
   used to substitute ``IMPORT_DB_USER_PLACEHOLDER``/``IMPORT_DB_PASS_PLACEHOLDER``, so a
   live MySQL password sat in a world-readable webroot for the whole run. The login now
   arrives in the POST body; the only thing substituted is the nonce.

These are source-level assertions on purpose: the runner is PHP 5.2 on a shared host and
there is no PHP interpreter in this test environment, so a behavioural test would have to
simulate the interpreter. The deploy step's own substitution is exercised separately by
``test_db_sync_import_failfast.py``.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts/db_import_runner.php"
WORKFLOW = ROOT / ".github/workflows/db-sync-to-mirror.yml"


def _source() -> str:
    return RUNNER.read_text(encoding="utf-8")


def _auth_block() -> str:
    """The authentication section with ``//`` comments removed.

    The comments explain what the old 403/token behaviour was, so they legitimately
    contain both words; only executable lines may be judged.
    """
    src = _source()
    start = src.index("// -- Authentication --")
    block = src[start:src.index("// -- Config --")]
    return "\n".join(line for line in block.splitlines()
                     if not line.lstrip().startswith("//"))


def test_the_deployed_file_carries_no_database_credential():
    """The real defect was a password in the docroot; the nonce only hides it."""
    src = _source()
    assert "IMPORT_DB_USER_PLACEHOLDER" not in src
    assert "IMPORT_DB_PASS_PLACEHOLDER" not in src
    # No assignment of a literal credential either - both come from the request body.
    assert re.search(r"\$db_user\s*=\s*isset\(\$input\['user'\]\)", src)
    assert re.search(r"\$db_pass\s*=\s*isset\(\$input\['pass'\]\)", src)


def test_the_login_comes_from_the_post_body_and_is_required():
    src = _source()
    assert "$raw   = file_get_contents('php://input');" in src
    assert "json_decode($raw, true)" in src
    # Empty login must be rejected, but only after the nonce check, or it would answer
    # differently to a valid request and to an invalid one - itself an oracle.
    auth = _auth_block()
    assert "Missing database credentials" not in auth
    assert "Missing database credentials" in src


def test_the_nonce_is_read_from_the_header_only():
    auth = _auth_block()
    assert "'HTTP_X_DB_NONCE'" in auth
    assert "$_GET" not in auth and "$_REQUEST" not in auth
    assert "token" not in auth.lower()


def test_a_nonce_mismatch_is_an_empty_404():
    auth = _auth_block()
    assert "HTTP/1.1 404 Not Found" in auth
    assert "Content-Length: 0" in auth
    # No body, no JSON, and above all no distinguishable 403.
    assert "Forbidden" not in auth
    assert "403" not in auth
    assert "echo" not in auth.lower()


def test_the_placeholder_itself_never_authenticates():
    """A file uploaded before substitution must not be usable by anyone."""
    auth = _auth_block()
    assert "substr($expected_nonce, 0, 7) === 'IMPORT_'" in auth
    assert "IMPORT_NONCE_PLACEHOLDER" in auth


def test_the_comparison_is_a_full_byte_xor_not_an_early_exit_loop():
    src = _source()
    assert "function _safe_str_equals" in src
    body = src[src.index("function _safe_str_equals"):]
    body = body[:body.index("\n}\n")]
    assert "ord($a[$i]) ^ ord($b[$i])" in body
    assert "return false;" in body  # length/emptiness guard comes first


def test_the_deploy_substitutes_only_the_nonce():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "content.replace('IMPORT_NONCE_PLACEHOLDER', token)" in text
    assert "IMPORT_DB_USER_PLACEHOLDER', db_user" not in text
    assert "IMPORT_DB_PASS_PLACEHOLDER', db_pass" not in text
    # And it refuses to upload a file that still knows the placeholder: such a file
    # answers 404 to the workflow's own nonce, which would read as a host fault.
    assert "refusing to upload" in text


def test_the_workflow_never_puts_the_nonce_back_in_a_url():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "token=" not in text
    assert text.count("X-DB-Nonce") >= 3  # preflight, diag, per-database import
