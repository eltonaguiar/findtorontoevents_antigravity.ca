#!/usr/bin/env python3
"""Which `ejaguiar1_*` MySQL accounts still accept a candidate password?

This answers the question a rotation turns on: once the owner changes a password, is
the OLD one dead on every account row? `tools/test_db_credentials.py` asks the opposite
question - do the *current* secrets still authenticate, exit 1 when one is broken - so
the two are not interchangeable and neither replaces the other.

Candidates come from outside this file, never from it. The repository is public, so a
list of the passwords under test would be the very leak this is meant to close. Pass
them as JSON in an environment variable or one per line on stdin:

    DB_PASSWORD_CANDIDATES='["...","..."]' python tools/probe_db_password_liveness.py
    printf '%s\\n' "$OLD" | python tools/probe_db_password_liveness.py --candidates-stdin

Values never reach stdout, the JSON artifact or the step summary: a result names the
account (`user@host` as MySQL matched it) and the verdict, and a candidate is referred
to by its 1-based index only. `--candidates-env` reads a variable whose name you choose,
so the caller can keep the value out of the process list where the platform allows it.

Which accounts are probed: the ten databases `tools/test_db_credentials.py` covers, so
there is one list of the `ejaguiar1_*` users in this repository, not two.

Exit codes: 0 no account accepts any candidate, 1 at least one does (an old password is
still live), 2 nothing conclusive could be established. 2 is deliberate: an account that
could not be reached is not an account whose password is dead, and a check that tested
nothing must not render green.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.test_db_credentials import DBS  # noqa: E402  (single user list in this repo)

USER_PREFIX = "ejaguiar1_"
DEFAULT_CANDIDATES_ENV = "DB_PASSWORD_CANDIDATES"

# mysql error numbers, by what they prove about the PASSWORD (not about the network)
DEAD = {1045}          # "Access denied for user ... (using password: YES)" - wrong password
UNKNOWN = {1044, 1129, 1130, 1203, 1040, 2002, 2003, 2013, 2059}

# Cheapest statement that cannot succeed before authentication completes.
PROBE_SQL = "SELECT CURRENT_USER()"


def candidates_from_env(name, environ=None):
    """JSON array/object or newline-separated text in one variable."""
    raw = (environ if environ is not None else os.environ).get(name) or ""
    return parse_candidates(raw)


def parse_candidates(raw):
    """Accept a JSON array, a JSON object (values used), or one-per-line text."""
    text = (raw or "").strip()
    if not text:
        return []
    if text[:1] in "[{":
        try:
            loaded = json.loads(text)
        except ValueError:
            raise ValueError("candidates are not valid JSON")
        if isinstance(loaded, dict):
            loaded = list(loaded.values())
        if not isinstance(loaded, list):
            raise ValueError("candidates JSON must be an array or an object")
        values = [str(v) for v in loaded]
    else:
        values = [line.strip() for line in text.splitlines()]
    out, seen = [], set()
    for value in values:
        value = value.strip()
        if not value or value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out


def classify(exc):
    """Map a driver exception to dead / unknown. A password is only 'dead' on 1045."""
    errno = getattr(exc, "args", (None,))[0]
    if isinstance(errno, int) and errno in DEAD:
        return "dead", errno
    if isinstance(errno, int) and errno in UNKNOWN:
        return "unknown", errno
    return "unknown", errno if isinstance(errno, int) else None


def probe_account(connect, user, password, host="mysql.50webs.com", port=3306, timeout=8):
    """One authentication attempt. Returns a verdict dict, never the password."""
    try:
        conn = connect(host=host, port=port, user=user, password=password,
                       connect_timeout=timeout, read_timeout=timeout, write_timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - the driver raises its own hierarchy
        verdict, errno = classify(exc)
        return {"user": user, "verdict": verdict, "errno": errno, "account": None}
    try:
        with conn.cursor() as cur:
            cur.execute(PROBE_SQL)
            row = cur.fetchone()
        account = row[0] if row else None
        return {"user": user, "verdict": "live", "errno": None, "account": account}
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 - a close failure cannot change the verdict
            pass


def evaluate(candidates, users, connect, host, port, timeout):
    results = []
    for index, password in enumerate(candidates, 1):
        for user in users:
            row = probe_account(connect, user, password, host, port, timeout)
            row["candidate"] = index
            results.append(row)
    return results


def verdict_for(results):
    """(exit code, one-line verdict). Any live is 1; anything untested is not green."""
    live = [r for r in results if r["verdict"] == "live"]
    unknown = [r for r in results if r["verdict"] == "unknown"]
    if live:
        return 1, "%d of %d probe(s) authenticated - a candidate password is LIVE" % (
            len(live), len(results))
    if unknown:
        return 2, ("no candidate authenticated but %d of %d probe(s) could not be evaluated "
                   "(unreachable, or denied before the password was checked)"
                   % (len(unknown), len(results)))
    if not results:
        return 2, "nothing was probed - an empty account list is not a pass"
    return 0, "no candidate authenticated against any of %d account(s) - all dead" % len(results)


def report(results, candidates, users, host, port):
    lines = ["### DB password liveness (old passwords must be dead)", "",
             "| account | candidate # | verdict | as matched by MySQL |",
             "| --- | --- | --- | --- |"]
    for row in results:
        lines.append("| `%s` | %d | **%s** | `%s` |" % (
            row["user"], row["candidate"], row["verdict"], row.get("account") or "-"))
    code, verdict = verdict_for(results)
    lines += ["",
              "- host: `%s:%d`, %d candidate(s) x %d account(s) = %d probe(s)"
              % (host, port, len(candidates), len(users), len(results)),
              "- verdict: **%s**" % verdict,
              "",
              "Candidate values are not printed and are not in the artifact: only their "
              "1-based index is. Re-run this after rotating; `dead` on every row is the "
              "only passing result."]
    return code, "\n".join(lines)


def _self_test():
    """The decision table, with no network and no driver."""
    class Denied(Exception):
        def __init__(self, errno):
            super().__init__(errno)
            self.args = (errno, "denied")

    class Conn:
        def __init__(self):
            self.closed = False

        def cursor(self):
            class Cur:
                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def execute(self, sql):
                    assert sql == PROBE_SQL

                def fetchone(self):
                    return ("ejaguiar1_stocks@%",)
            return Cur()

        def close(self):
            self.closed = True

    def connect_ok(**kwargs):
        assert kwargs["password"] == "right"
        return Conn()

    def connect_denied(**kwargs):
        raise Denied(1045)

    def connect_unreachable(**kwargs):
        raise Denied(2003)

    cases = [
        ("live candidate is exit 1", ["right"], connect_ok, 1),
        ("wrong password is exit 0", ["wrong"], connect_denied, 0),
        ("unreachable is exit 2, not green", ["wrong"], connect_unreachable, 2),
    ]
    users = ["ejaguiar1_stocks"]
    failed = 0
    for name, cands, connect, expected in cases:
        rows = evaluate(cands, users, connect, "h", 3306, 1)
        code, _ = verdict_for(rows)
        if code != expected:
            failed += 1
            print("FAIL %s: exit %r, expected %r" % (name, code, expected))
        else:
            print("PASS %s" % name)
    if parse_candidates('["a","a","", "b"]') != ["a", "b"]:
        failed += 1
        print("FAIL candidate de-duplication")
    else:
        print("PASS candidate de-duplication")
    print("%d self-test case(s) failed" % failed)
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--candidates-env", default=DEFAULT_CANDIDATES_ENV,
                        help="environment variable holding the candidates "
                             "(JSON array/object, or one per line). Default: %s"
                             % DEFAULT_CANDIDATES_ENV)
    parser.add_argument("--candidates-stdin", action="store_true",
                        help="read one candidate per line from stdin instead")
    parser.add_argument("--users", default=",".join(DBS),
                        help="comma-separated database suffixes (default: the ten)")
    parser.add_argument("--host", default=os.environ.get("DB_HOST", "mysql.50webs.com"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("DB_PORT", "3306")))
    parser.add_argument("--timeout", type=float, default=8.0)
    parser.add_argument("--json", dest="json_out")
    parser.add_argument("--step-summary", default=None)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        return _self_test()

    users = [USER_PREFIX + part.strip() for part in args.users.split(",") if part.strip()]
    if not users:
        print("::error::--users selected no account; an empty account list is not a pass")
        return 2
    try:
        if args.candidates_stdin:
            candidates = parse_candidates(sys.stdin.read())
        else:
            candidates = candidates_from_env(args.candidates_env)
    except ValueError as exc:
        print("::error::cannot read candidates: %s" % exc)
        return 2
    if not candidates:
        print("::error::no candidates supplied (set %s or pass --candidates-stdin); "
              "a liveness check that tests nothing is not evidence that the old "
              "passwords are dead" % args.candidates_env)
        return 2

    try:
        import pymysql
    except ImportError:
        print("::error::pymysql not installed - `pip install pymysql`")
        return 2

    results = evaluate(candidates, users, pymysql.connect, args.host, args.port, args.timeout)
    code, body = report(results, candidates, users, args.host, args.port)
    _, verdict = verdict_for(results)
    print(body)
    if args.step_summary:
        with open(args.step_summary, "a", encoding="utf-8") as handle:
            handle.write("\n" + body + "\n")
    if args.json_out:
        directory = os.path.dirname(os.path.abspath(args.json_out))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"schema": "db-password-liveness/v1",
                       "generated_utc": datetime.datetime.now(datetime.timezone.utc)
                                                .strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "host": args.host, "port": args.port,
                       "candidates": len(candidates), "users": users,
                       "probes": results, "verdict": verdict,
                       "ok": code == 0}, handle, indent=2)
            handle.write("\n")
    for row in results:
        if row["verdict"] == "live":
            print("::error::candidate #%d still authenticates as `%s` (%s) - rotate it"
                  % (row["candidate"], row["user"], row.get("account") or "account unknown"))
    return code


if __name__ == "__main__":
    sys.exit(main())
