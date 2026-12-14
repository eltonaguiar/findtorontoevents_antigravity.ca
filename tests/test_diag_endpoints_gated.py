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
