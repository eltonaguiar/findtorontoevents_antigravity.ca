"""Guards for the favcreators API's shared include and PHP 5.2 compatibility.

`ensure_tables.php` is included from the includer's own variable scope, so each of
its locals is a local of the caller. Eight includers keep their decoded request body
in `$data`; when the guest-list decode assigned `$data`, login.php built
`WHERE email = ''` and answered "User not found" for every real account while
login_email.php found the same row. That was fixed once in c56f1af9ee and regressed,
so it is pinned here.

The host runs PHP 5.2.17 and every endpoint sets error_reporting(0), so a constant
added in a later version is a fatal the client sees as an empty 200. CI has no PHP
interpreter, so these are source-level assertions.
"""

import pathlib

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
API = REPO_ROOT / "favcreators" / "docs" / "api"

# Request-body key holders: read $data after requiring ensure_tables.php.
INCLUDERS = [
    "login.php",
    "save_creators.php",
    "save_events.php",
    "ft_delete_event.php",
    "ft_delete_friend.php",
    "ft_delete_hangout.php",
    "ft_log_hangout.php",
    "ft_save_event.php",
    "ft_save_friend.php",
]


def _read(name):
    return (API / name).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")


def test_ensure_tables_never_assigns_data():
    src = _read("ensure_tables.php")
    offenders = [
        (n, line.strip())
        for n, line in enumerate(src.splitlines(), 1)
        if line.lstrip().startswith("$data")
    ]
    assert not offenders, (
        "ensure_tables.php must not assign $data: it is the includer's request body "
        "(login.php then queries WHERE email = ''). Assign a distinct name. Offenders: %r"
        % (offenders,)
    )


def test_login_reads_body_after_the_include():
    src = _read("login.php")
    include_at = src.index("require_once dirname(__FILE__) . '/ensure_tables.php';")
    guard_at = src.index("if (!isset($data['email'])")
    query_at = src.index("WHERE email = '$email'")
    assert include_at < guard_at < query_at, "the body guard must sit between the include and the query"


def test_login_accepts_both_password_encodings():
    # ft_register.php and login_email.php store md5(); ensure_tables.php seeds plaintext.
    src = _read("login.php")
    assert "md5($password)" in src, "login.php must accept the md5 form used by ft_register.php"
    assert "$user['password'] === $password" in src, "the seeded plaintext rows must still log in"


def test_no_php54_only_constants():
    # JSON_PRETTY_PRINT is 5.4+; the .ca/.net hosts are 5.2.17.
    for path in sorted(API.glob("*.php")):
        body = path.read_text(encoding="utf-8", errors="replace")
        for line in body.splitlines():
            code = line.split("//")[0]
            assert "JSON_PRETTY_PRINT" not in code, (
                "%s uses JSON_PRETTY_PRINT in code; it is undefined on PHP 5.2.17 "
                "and fatals into an empty 200" % path.name
            )


def test_login_email_verifies_the_secret_in_php():
    # `WHERE email = ? AND password = md5(?)` only matched rows ft_register.php wrote.
    # The seeded/legacy rows hold plaintext, so the SQL match rejected accounts that
    # login.php accepted (prod: bob/bob -> "Invalid credentials" on both vhosts).
    src = _read("login_email.php")
    code = "\n".join(line.split("//")[0] for line in src.splitlines())
    assert "password = '" not in code.replace("password = '$password_hash'", ""), (
        "login_email.php must not compare the password inside the SQL WHERE clause"
    )
    assert "md5($password)" in code, "login_email.php must still accept the md5 form ft_register.php stores"
    assert "$password !== $user['password']" in code or "$user['password'] === $password" in code, (
        "login_email.php must compare the submitted plaintext against the stored value"
    )


def test_ensure_tables_sql_is_mariadb_compatible():
    # torontoevent.net (GoDaddy) runs MariaDB 10.11.20, not MySQL 8. The CREATE TABLE
    # batch used MySQL 8's utf8mb4_0900_ai_ci; MariaDB rejects it with "Unknown
    # collation" on every includer before IF NOT EXISTS can skip the DDL. With PHP
    # 8.3's default mysqli strict mode that exception is an empty HTTP 500
    # (ft_test_db.php, login.php, save_creators.php all include this file). Home-148.
    src = _read("ensure_tables.php")
    assert "utf8mb4_0900_ai_ci" not in src, (
        "ensure_tables.php uses the MySQL-8-only collation utf8mb4_0900_ai_ci; "
        "MariaDB (torontoevent.net) throws Unknown collation on every includer"
    )
    assert "COLLATE=utf8mb4_unicode_ci" in src


def test_db_connect_disables_mysqli_exceptions():
    # PHP 8.1+ mysqli throws mysqli_sql_exception on any query error unless
    # mysqli_report(MYSQLI_REPORT_OFF) is set; the endpoints assume false returns.
    code = "\n".join(line.split("//")[0] for line in _read("db_connect.php").splitlines())
    assert "mysqli_report(MYSQLI_REPORT_OFF);" in code


def test_deploy_workflow_ships_the_login_endpoints():
    # login.php and login_email.php were in NO upload list, so the copies served by
    # /fc/api/ only arrived through the site-wide mirror and carried stale code.
    text = (REPO_ROOT / ".github" / "workflows" / "deploy-fc-api-hotfix.yml").read_text(
        encoding="utf-8", errors="replace"
    )
    remotes = [
        "%s/%s/api/%s" % (site, prefix, name)
        for site in ("findtorontoevents.ca", "tdotevent.ca")
        for prefix in ("fc", "favcreators")
        for name in ("login.php", "login_email.php")
    ] + [
        "%s/api/%s" % (prefix, name)
        for prefix in ("fc", "favcreators")
        for name in ("login.php", "login_email.php")
    ]
    missing = [remote for remote in remotes if '"%s"' % remote not in text]
    assert not missing, "deploy-fc-api-hotfix.yml does not upload: %s" % ", ".join(missing)
