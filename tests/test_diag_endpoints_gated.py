"""Static guards for the public diagnostic endpoints in favcreators/docs/api (#2269).

These endpoints disclosed DB user/db/password length and first 3 password chars
to unauthenticated callers. No PHP runtime is available on the CI host, so these
tests assert the source-level contract: the public response shape stays minimal
and the detailed fields / debug paths sit behind an X-Diag-Token check that can
never match an empty token.
"""

import pathlib

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
API = REPO_ROOT / "favcreators" / "docs" / "api"


def _read(name):
    return (API / name).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")


def test_db_test_public_response_only_ok_and_php():
    src = _read("db_test.php")
    start = src.index("$out = array(")
    end = src.index(");", start)
    block = src[start:end]
    keys = {line.split("=>")[0].strip().strip("'\"") for line in block.splitlines()[1:] if "=>" in line}
    assert keys == {"ok", "php"}


def test_db_test_sensitive_fields_only_after_auth_check():
    src = _read("db_test.php")
    auth_at = src.index("if (fc_diag_authorized()) {")
    for field in ("$out['pass_first3']", "$out['pass_len']", "$out['connect_err']", "$out['user']", "$out['db']"):
        assert src.index(field) > auth_at, "%s must only be emitted inside the authorized block" % field


def test_db_test_never_authorizes_empty_token():
    src = _read("db_test.php")
    assert "if ($expected === '') return false;" in src
    assert "HTTP_X_DIAG_TOKEN" in src


def test_debug_paths_is_404_without_token():
    src = _read("debug_paths.php")
    guard = src.index("if (!fc_diag_authorized()) {")
    body = src.index("$paths = array(")
    assert guard < body
    gate = src[guard:body]
    assert "404 Not Found" in gate and "exit;" in gate
    assert "if ($expected === '') return false;" in src


def test_debug_paths_token_lookup_supports_env_and_dotenv():
    for name in ("db_test.php", "debug_paths.php"):
        src = _read(name)
        assert "FC_DIAG_TOKEN" in src
        assert "getenv('FC_DIAG_TOKEN')" in src


# ── deploy reachability ───────────────────────────────────────────────────────
# The gate above is worthless if the gated file never reaches the host that serves
# the ungated copy. deploy-fc-api-hotfix.yml uploads an explicit filename list per
# remote directory; a diag file absent from that list keeps its live, pre-gate
# version forever, silently. Measured 2026-12-24: torontoevent.net/fc/api/db_test.php
# returned pass_len/pass_first3/host/user to an unauthenticated caller while the
# gated source sat on main, because these three names were in no list.

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "deploy-fc-api-hotfix.yml"
DIAG_FILES = ("db_test.php", "debug_paths.php", "diag_list_state.php")


def _remote_dirs():
    import re

    src = WORKFLOW.read_text(encoding="utf-8")
    return sorted(
        {
            m.group(1)
            for m in re.finditer(
                r'\("favcreators/docs/api/[A-Za-z0-9_.-]+", "([^"]+)/[A-Za-z0-9_.-]+"\)', src
            )
        }
    )


def test_every_diag_endpoint_is_deployed_to_every_served_api_dir():
    src = WORKFLOW.read_text(encoding="utf-8")
    dirs = _remote_dirs()
    assert len(dirs) == 6, "expected 6 served api dirs, got %r" % (dirs,)
    absent = [
        "%s/%s" % (d, f) for d in dirs for f in DIAG_FILES if '"%s/%s"' % (d, f) not in src
    ]
    assert not absent, "gated diag endpoints never uploaded: %r" % (absent,)


def test_diag_list_state_is_gated_before_any_db_work():
    src = _read("diag_list_state.php")
    guard = src.index("if (!fc_diag_authorized()) {")
    assert guard < src.index("new mysqli("), "auth check must precede the connection"
    gate = src[guard : src.index("new mysqli(")]
    assert "403 Forbidden" in gate and "exit;" in gate
    assert "if ($expected === '') return false;" in src
    assert "getenv('FC_DIAG_TOKEN')" in src


def test_diag_list_state_reports_a_count_and_a_version():
    src = _read("diag_list_state.php")
    for field in ("creator_count", "sync_version", "creators_bytes"):
        assert "$out['%s']" % field in src, "%s must be reported" % field
    # email/site are attached inside the initial array literal, so they are keys,
    # not assignments.
    assert "'email'" in src and "'site'" in src
    # A bad blob must not read as "0 creators": that is a real, different answer.
    assert "'parse_error' => ($count === null)" in src or "$out['parse_error']" in src
