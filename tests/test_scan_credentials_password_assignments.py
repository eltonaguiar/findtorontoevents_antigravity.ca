#!/usr/bin/env python3
"""The `password assignment` rule must catch literals, not code that builds one.

2026-12-24: after tools/scan_credentials_git.py gained its content rules (#2677),
the pre-commit hook blocked every commit that staged three workflow files that
only *build* env-file lines:

    lines.append('MYSQL_PASSWORD="' + db_pass + '"')      # deploy-fc-api-hotfix.yml:49
    lines.append('MYSQL_PASSWORD="' + db_pass + '"')      # deploy-fc-api-env-godaddy.yml:48
    lines.append('MYSQL_PASSWORD="' + db_pass + '"')      # mirror-site.yml:274

The single-quoted branch of the regex matched ` + db_pass + ` inside the Python
string, because it accepted any 8+ characters between the outer quotes - including
the other quote type. Any merge of origin/main into a branch that also changed
one of those files could not be committed.

Fixture strings are assembled at runtime so this test file does not itself match
the rule when it is staged.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.scan_credentials_git import scan_text  # noqa: E402

Q = "'"
DQ = '"'


def _code_lines():
    return [
        "lines.append(" + Q + "MYSQL_PASSWORD=" + DQ + Q + " + db_pass + " + Q + DQ + Q + ")",
        "    " + DQ + "DB_STOCKS_PASSWORD=" + DQ + " + q(stocks_pw) + " + DQ + "\\n" + DQ + " +",
        "    password: " + DQ + "{{ secrets.DB_PASSWORD }}" + DQ,
        "password = " + DQ + "abcdefghij" + DQ + " + suffix",
        "password = " + DQ + "abcdefghij" + DQ + ".strip()",
        "password = os.environ[" + Q + "DB_PASS" + Q + "]",
        "const password = form.querySelector(" + Q + ".pw" + Q + ").value",
    ]


def _literal_lines():
    return [
        "EVENTS_MYSQL_PASSWORD = " + Q + "abcdefghijkl" + Q,
        "MYSQL_PASSWORD=" + DQ + "abcdefghijkl" + DQ,
        "password: supersecret123",
        "DB_SPORTS_PASSWORD=abcdefghijkl",
        "pwd = " + Q + "correct horse battery" + Q,
    ]


def test_code_building_a_password_is_not_a_secret():
    for line in _code_lines():
        assert scan_text(line + "\n", "x.yml") == [], \
            "code that builds a password must not be flagged: %r" % line


def test_password_literals_are_still_caught():
    for line in _literal_lines():
        assert scan_text(line + "\n", "x.yml"), \
            "a literal password assignment must still be caught: %r" % line


def test_the_staged_workflow_files_are_clean():
    # The three files that blocked the hook on main as of 2026-12-24.
    for rel in (
        ".github/workflows/deploy-fc-api-hotfix.yml",
        ".github/workflows/deploy-fc-api-env-godaddy.yml",
        ".github/workflows/mirror-site.yml",
    ):
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            assert scan_text(fh.read(), rel) == [], "%s must not trip the password assignment rule" % rel


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
            print("PASS %s" % name)
        except Exception as exc:  # noqa: BLE001 - this is the case runner
            failed += 1
            print("FAIL %s: %s" % (name, exc))
    print("%d/%d password-assignment cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
