"""The favcreators admin login is gated by FC_ADMIN_BOOTSTRAP_PASSWORD, not a literal.

login.php used to answer an admin login for one hardcoded password that was
committed to this public repo, on a branch that runs before the database is even
opened (it has to, so the session exists for admin-only APIs). Anyone who read the
file could take that session. The password now comes from the process environment
(or from the request environment as $_SERVER, which is how a cPanel `SetEnv` line
arrives); unset or empty means the branch is inert and the request falls through to
the ordinary users-table check.

These execute the real endpoint rather than pattern-matching it: the whole
favcreators/docs/api tree is copied into a temp docroot, mysqli is stubbed in via
auto_prepend_file, and login.php is served by php's built-in server so php://input,
$_SERVER['REQUEST_METHOD'] and the session cookie behave as they do on the host.
The stub records every statement, which is what proves the inert cases reached the
users table instead of exiting early.

PHP CLI is missing locally on some machines and present on ubuntu-latest, so the
executable half skips without it; the source-level half always runs.
"""

import contextlib
import json
import os
import pathlib
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
API = REPO_ROOT / "favcreators" / "docs" / "api"
PHP = os.environ.get("PHP_BINARY") or shutil.which("php")
needs_php = pytest.mark.skipif(PHP is None, reason="php CLI is not available")

ENV_KEY = "FC_ADMIN_BOOTSTRAP_PASSWORD"

# Split on purpose: this tree must not carry a usable copy of the password it
# removes, and an intact literal here would be one (and would trip secret scanning).
PUBLISHED_PASSWORD = "admin" + "elton" + "2016"

# Shadows the real extension, which php -n does not load. num_rows 0 is "no such
# user", so any inert case legitimately answers "User not found".
MYSQLI_STUB = r"""<?php
define('MYSQLI_REPORT_OFF', 0);
function mysqli_report($flags) { return true; }
class mysqli_result_stub {
    public $num_rows = 0;
    public function fetch_assoc() { return null; }
}
class mysqli {
    public $connect_error = null;
    public $insert_id = 1;
    private $log;
    public function __construct($host = null, $user = null, $pass = null, $db = null) {
        $this->log = getenv('FC_TEST_SQL_LOG');
    }
    public function real_escape_string($s) { return str_replace("'", "''", (string) $s); }
    public function query($sql) {
        if ($this->log) { file_put_contents($this->log, $sql . "\n", FILE_APPEND); }
        return new mysqli_result_stub();
    }
    public function close() {}
}
"""


def _read(path):
    return path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")


def test_tree_carries_no_copy_of_the_published_password():
    offenders = []
    for path in API.rglob("*"):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if PUBLISHED_PASSWORD in text:
            offenders.append(path.relative_to(REPO_ROOT).as_posix())
    assert offenders == [], "the published admin password is still in the tree: %r" % (offenders,)

    assert ENV_KEY in _read(API / "login.php"), "login.php must read the bootstrap password from " + ENV_KEY


def _docroot(tmp_path, extra_files=None):
    docroot = tmp_path / "api"
    shutil.copytree(API, docroot)
    (docroot / "stub.php").write_text(MYSQLI_STUB, encoding="utf-8")
    for name, source in (extra_files or {}).items():
        (docroot / name).write_text(source, encoding="utf-8")
    return docroot


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_ready(proc, port, log_path, timeout=20.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise AssertionError("php server exited early:\n" + _read(log_path))
        try:
            with socket.create_connection(("127.0.0.1", port), 0.25):
                return
        except OSError:
            time.sleep(0.05)
    raise AssertionError("php server did not listen on %d:\n%s" % (port, _read(log_path)))


@contextlib.contextmanager
def _server(docroot, bootstrap=None):
    """Serve `docroot`, with FC_ADMIN_BOOTSTRAP_PASSWORD unset unless given."""
    root = docroot.parent
    port = _free_port()
    sessions = root / "sessions"
    sessions.mkdir(exist_ok=True)
    sql_log = root / "sql.log"
    sql_log.write_text("", encoding="utf-8")
    server_log = root / "server.log"

    env = {
        k: v
        for k, v in os.environ.items()
        if k != ENV_KEY and not k.startswith("MYSQL_") and not k.startswith("DB_")
    }
    env["FC_TEST_SQL_LOG"] = str(sql_log)
    if bootstrap is not None:
        env[ENV_KEY] = bootstrap

    cmd = [
        PHP, "-n",
        "-d", "auto_prepend_file=" + str(docroot / "stub.php"),
        "-d", "session.save_path=" + str(sessions),
        "-d", "display_errors=0",
        "-d", "error_reporting=0",
        "-S", "127.0.0.1:%d" % port,
        "-t", str(docroot),
    ]
    with server_log.open("wb") as out:
        proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, env=env)
    try:
        _wait_ready(proc, port, server_log)
        yield "http://127.0.0.1:%d" % port, sql_log
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)


def _request(url, body=None, session_id=None):
    headers = {"Content-Type": "application/json", "Connection": "close"}
    # php sets the cookie Secure (the host is https-only), so a plain-http client
    # would refuse to send it back; resend the value explicitly to inspect what the
    # server actually stored.
    if session_id:
        headers["Cookie"] = "PHPSESSID=" + session_id
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.headers, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read().decode("utf-8", "replace")


def _session_id(headers):
    for value in headers.get_all("Set-Cookie") or []:
        for part in value.split(";"):
            name, _, val = part.partition("=")
            if name.strip() == "PHPSESSID":
                return val.strip()
    return None


def _login(base, password, email="admin", path="/login.php"):
    status, headers, body = _request(base + path, {"email": email, "password": password})
    assert status == 200, "login.php answered HTTP %d: %s" % (status, body)
    return headers, json.loads(body)


INERT_BODY = {"error": "User not found"}
NO_SESSION = {"user_id": 0, "is_admin": False, "logged_in": False}


@needs_php
def test_unset_env_leaves_the_published_password_inert(tmp_path):
    with _server(_docroot(tmp_path)) as (base, sql_log):
        headers, body = _login(base, PUBLISHED_PASSWORD)
        assert body == INERT_BODY, "the published password still logs in as admin: %r" % (body,)
        assert _session_id(headers) is None, "no session may be created for a refused login"
        assert "FROM users WHERE email" in sql_log.read_text(encoding="utf-8"), (
            "the request must fall through to the users-table check"
        )
        _, _, check = _request(base + "/session_check.php")
        assert json.loads(check) == NO_SESSION


@needs_php
def test_wrong_env_value_matches_nothing(tmp_path):
    with _server(_docroot(tmp_path), bootstrap=PUBLISHED_PASSWORD + "-moved") as (base, _):
        headers, body = _login(base, PUBLISHED_PASSWORD)
        assert body == INERT_BODY
        assert _session_id(headers) is None


@needs_php
def test_empty_env_value_does_not_match_an_empty_password(tmp_path):
    with _server(_docroot(tmp_path), bootstrap="") as (base, _):
        headers, body = _login(base, "")
        assert body == INERT_BODY, "an empty env value must not turn an empty password into admin"
        assert _session_id(headers) is None


@needs_php
def test_matching_env_value_still_opens_the_admin_session(tmp_path):
    right = "fc-bootstrap-regression-value"
    with _server(_docroot(tmp_path), bootstrap=right) as (base, _):
        headers, body = _login(base, right)
        assert body == {
            "user": {
                "id": 0,
                "email": "admin",
                "role": "admin",
                "provider": "admin",
                "display_name": "Admin",
            }
        }
        session_id = _session_id(headers)
        assert session_id, "the admin branch must still start a session"
        _, _, check = _request(base + "/session_check.php", session_id=session_id)
        assert json.loads(check) == {"user_id": 0, "is_admin": True, "logged_in": False}

        # A near miss must not authenticate through the same branch.
        _, body = _login(base, right + "x")
        assert body == INERT_BODY


@needs_php
def test_server_variable_is_accepted_when_the_environment_is_empty(tmp_path):
    """cPanel SetEnv populates $_SERVER without always reaching getenv()."""
    value = "fc-server-env-value"
    wrapper = (
        "<?php\n"
        "$_SERVER['" + ENV_KEY + "'] = '" + value + "';\n"
        "require dirname(__FILE__) . '/login.php';\n"
    )
    docroot = _docroot(tmp_path, {"via_server_env.php": wrapper})
    with _server(docroot) as (base, _):
        _, body = _login(base, value, path="/via_server_env.php")
        assert body["user"]["role"] == "admin"
        _, body = _login(base, PUBLISHED_PASSWORD, path="/via_server_env.php")
        assert body == INERT_BODY
