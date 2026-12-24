#!/usr/bin/env python3
"""Pins the polarity of the rotation check.

`tools/test_db_credentials.py` fails when a *working* password stops working. This one
fails when a *retired* password still works. Getting the polarity backwards would make
the rotation look finished the moment it broke every consumer, so the decision table is
pinned here: any live candidate is exit 1, dead-but-unreachable is exit 2, and a
candidate value never appears in the report or the JSON artifact.

No network and no MySQL driver: probes are injected.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import contextlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import probe_db_password_liveness as probe  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "probe_db_password_liveness.py")
CANDIDATE = "candidate-value-zzq"

USERS = ["ejaguiar1_stocks", "ejaguiar1_events"]


class Denied(Exception):
    def __init__(self, errno):
        super().__init__(errno, "denied")
        self.args = (errno, "denied")


class _Cursor:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        assert sql == probe.PROBE_SQL, "the probe must run the cheapest auth-only statement"

    def fetchone(self):
        return ("ejaguiar1_stocks@%",)


class _Conn:
    def __init__(self):
        self.closed = False

    def cursor(self):
        return _Cursor()

    def close(self):
        self.closed = True


def _connect(accept, errno=1045, record=None):
    """A fake driver: authenticate only the password in `accept`."""
    def connect(**kwargs):
        if record is not None:
            record.append(dict(kwargs))
        if kwargs["password"] == accept:
            return _Conn()
        raise Denied(errno)
    return connect


def _run(argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    saved = sys.stdin
    sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = probe.main(argv)
    finally:
        sys.stdin = saved
    return code, out.getvalue() + err.getvalue()


def test_a_live_candidate_is_exit_1_and_names_the_account_but_not_the_value():
    rows = probe.evaluate([CANDIDATE], USERS, _connect(CANDIDATE), "h", 3306, 1)
    code, body = probe.report(rows, [CANDIDATE], USERS, "h", 3306)
    assert code == 1, "an account that still accepts a retired password must fail the check"
    assert "ejaguiar1_stocks@%" in body, "the matched account row is the actionable half"
    assert CANDIDATE not in body, "the report must never print the password"
    assert all(row["verdict"] == "live" for row in rows)


def test_dead_everywhere_is_exit_0():
    rows = probe.evaluate(["other"], USERS, _connect(CANDIDATE), "h", 3306, 1)
    code, body = probe.report(rows, ["other"], USERS, "h", 3306)
    assert code == 0, body
    assert "all dead" in body


def test_unreachable_is_exit_2_not_green():
    rows = probe.evaluate(["other"], USERS, _connect(CANDIDATE, errno=2003), "h", 3306, 1)
    code, body = probe.report(rows, ["other"], USERS, "h", 3306)
    assert code == 2, "a password that could not be tested is not a dead password"
    assert "could not be evaluated" in body


def test_one_live_among_unknowns_still_fails():
    class Mixed:
        def __call__(self, **kwargs):
            if kwargs["password"] == "retired":
                return _Conn()
            raise Denied(2003)
    rows = probe.evaluate(["retired", "unreachable"], USERS, Mixed(), "h", 3306, 1)
    code, _ = probe.report(rows, ["retired", "unreachable"], USERS, "h", 3306)
    assert code == 1, "an unknown probe must not downgrade a proven live password"


def test_a_1045_is_dead_and_nothing_else_is():
    assert probe.classify(Denied(1045)) == ("dead", 1045)
    assert probe.classify(Denied(1044)) == ("unknown", 1044)
    assert probe.classify(Denied(2003)) == ("unknown", 2003)
    assert probe.classify(OSError("dns")) == ("unknown", None), \
        "a name that does not resolve says nothing about the password"


def test_candidates_are_parsed_from_json_object_text_and_de_duplicated():
    assert probe.parse_candidates('["a", "a", "", " b "]') == ["a", "b"]
    assert probe.parse_candidates('{"stocks": "a", "events": "b"}') == ["a", "b"]
    assert probe.parse_candidates("a\n\nb\r\n") == ["a", "b"]
    assert probe.parse_candidates("") == []
    for bad in ('["a"', '{"a": '):
        try:
            probe.parse_candidates(bad)
        except ValueError:
            continue
        raise AssertionError("malformed candidate JSON must not be silently accepted: %r" % bad)


def test_no_candidates_is_exit_2_and_no_probe_runs():
    def must_not_probe(*args, **kwargs):
        raise AssertionError("no candidate was supplied, so no connection may be opened")

    original = probe.evaluate
    probe.evaluate = must_not_probe
    try:
        code, body = _run(["--candidates-env", "NO_SUCH_VARIABLE_HERE"])
    finally:
        probe.evaluate = original
    assert code == 2, "a run with nothing to test must not render green"
    assert "tests nothing" in body


def test_the_artifact_carries_no_candidate_value():
    rows = probe.evaluate([CANDIDATE], USERS, _connect(CANDIDATE), "h", 3306, 1)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "out.json")
        original_evaluate = probe.evaluate
        probe.evaluate = lambda *a, **k: rows
        try:
            os.environ["DB_PASSWORD_CANDIDATES"] = json.dumps([CANDIDATE])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = probe.main(["--json", path, "--users", ",".join(
                    u.split("_", 1)[1] for u in USERS)])
        finally:
            probe.evaluate = original_evaluate
            os.environ.pop("DB_PASSWORD_CANDIDATES", None)
        assert code == 1
        written = open(path, encoding="utf-8").read()
        assert CANDIDATE not in written, "the artifact must not be a copy of the password list"
        doc = json.loads(written)
        assert doc["schema"] == "db-password-liveness/v1" and doc["ok"] is False
        assert doc["candidates"] == 1


def test_the_tool_itself_contains_no_password_literal():
    """The repo is public: this tool must not be the next copy of the credentials."""
    text = open(TOOL, encoding="utf-8").read()
    assert "1234560" not in text, \
        "the weak-suffix family must be supplied by the caller, not committed here"
    assert "DB_PASSWORD_CANDIDATES" in text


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
    print("%d/%d liveness cases passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
