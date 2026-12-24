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
