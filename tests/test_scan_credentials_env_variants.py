#!/usr/bin/env python3
"""Pins the `.env` coverage in tools/scan_credentials_git.py.

The scanner used to enumerate `.env` and `.env.{local,prod,production}`, so every other
suffix walked through: `favcreators/docs/api/.env.events` carried a full
`EVENTS_MYSQL_*` block (including a password) in the public repo from 2026-12-17 and the
pre-commit hook, `--local` and `--staged` all returned clean. The rule is now "any .env
variant", with the placeholders people are meant to commit still exempt.

Pinned here because this is a gate: a narrowing that still returns False for
`.env.events` would leave the same hole invisible.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.scan_credentials_git import bad_path, scan_text  # noqa: E402

SECRET_DIRS = [
    ".env",
    ".env.local",
    ".env.prod",
    ".env.production",
    ".env.events",
    ".env.favcreators",
    ".env.staging",
    "favcreators/docs/api/.env.events",
    "favcreators/public/api/.env.events",
    "live-monitor/api/.env.production",
]

PLACEHOLDERS = [
    ".env.example",
    ".env.sample",
    ".env.template",
    ".env.dist",
    "live-monitor/api/.env.example",
    "favcreators/docs/api/.env.example",
]


def test_every_env_variant_is_a_sensitive_name():
    for path in SECRET_DIRS:
        assert bad_path(path), "%r is a credential file that the scanner lets through" % path


def test_the_placeholder_files_people_commit_are_still_fine():
    for path in PLACEHOLDERS:
        assert not bad_path(path), "%r is the pattern we want people to use" % path


def test_the_suffix_rule_does_not_swallow_everything():
    # `.environment.md` and `my.env` are not dotenv files; the rule anchors on a
    # basename that starts with `.env`.
    for path in ["docs/environment.md", "config/my.env", "notes/.envrc.md"]:
        assert not bad_path(path), "%r is not a dotenv credential file" % path


def test_a_password_inside_a_dotenv_file_is_still_caught_by_content():
    # Belt and braces: if the file is renamed, the value shape has to trip the scan.
    # The assignment is assembled at runtime so this test file does not itself match
    # the `password assignment` rule when it is committed: the pre-commit hook runs
    # scan_credentials_git.py --staged, and a literal fixture here blocks every commit
    # that stages this file (observed 2026-12-24 on a merge of main into
    # fix/secret-rotation-gate: "BLOCKED - staged content contains credentials:
    # tests/test_scan_credentials_env_variants.py password assignment (line 67)").
    line = "EVENTS_MYSQL_PASSWORD = " + "'" + "abcdefghijkl" + "'" + "\n"
    assert scan_text(line, "anything.txt"), \
        "a quoted password assignment must be caught by content, not only by filename"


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
    print("%d/%d dotenv-name cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
