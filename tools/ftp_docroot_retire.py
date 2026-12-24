"""Retire dead weight from the findtorontoevents.ca docroots.

WHAT THIS IS FOR
  Four families of oversized, un-served files sat in the live docroots, and
  deploy paths kept re-publishing them:

    riseoftheclaw/data/rf_model.pkl   16 MB of gitignored ML model, zero HTTP
                                      consumers, copied in by `cp -r .../data/*`
                                      then uploaded by a `glob("*")` loop.
                                      Measured 2026-12-24: 6,661,081 B on
                                      findtorontoevents.ca, 6,568,281 B on
                                      torontoevent.net, 24,917,401 B on
                                      tdotevent.ca (a legacy copy: no workflow
                                      publishes riseoftheclaw/ to tdotevent.ca).
    audit/data/dashboard_data.snapshot-2026-12-03.json
                                      27,259,962 B frozen dated backup, zero repo
                                      references, re-sent to two hosts per run by
                                      a bare `*.json` glob until 2026-12-10.
    _QUARANTINE_2026-11-25/           365 MB tree, 403-served, zero references.
    audit_dashboard/                  ~49 MB byte-duplicate of /audit/ whose
                                      relative `data/...` fetches resolved here,
                                      i.e. it served October-2026 payloads
                                      (dashboard_data.json Last-Modified
                                      2026-10-17) under a URL that looks live.
                                      Purged, then replaced with a 301 +
                                      meta-refresh redirect to /audit/.

WHY A SEPARATE TOOL
  Local FTP from the maintainer's Windows host is dead (530 on every 50webs
  vhost), so deletes can only run from CI. Keeping the target table here, as
  plain data, makes the plan reviewable and assertable with no credentials and
  no network (`--plan`).

MODES
  plan            every target with its recorded size. No network.
  groups          `scope<TAB>root`, one line per credential set/root pair.
  delete-script   lftp body deleting one scope's targets (absolute paths).
  verify-script   lftp body listing one scope's targets (absolute paths).
  check           parse a verify log; exit 1 when a deleted path survived or a
                  redirect is missing, 3 when a target was never listed either
                  way (the session died, so absence is unproven), 0 clean.
  redirect        the replacement index.html / .htaccess for a host.
  remote          absolute FTP path for --path, so no lftp session ever cds.

Every delete is idempotent: `rm -f` / `rm -r -f` tolerate a target that is
already gone (a 550 on a missing path, and 403 on _QUARANTINE_2026-11-25/ was
never proof either way - a missing sibling 403s too).
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass

FILE = "file"        # single file, must end up absent
TREE = "tree"        # whole directory, must end up absent
DUMP = "dump"        # directory purged then reused for the redirect files
REDIRECT = "redirect"  # replacement file, must end up present

SCOPE_50WEBS = "50webs"
SCOPE_GODADDY = "godaddy"

ROOT_CA = "findtorontoevents.ca"
ROOT_TDO = "tdotevent.ca"

REDIRECT_DIR = "audit_dashboard"
REDIRECT_LANDING = "/audit/"

# Artifacts that prove /audit_dashboard/ is still the old duplicate. A purged
# directory is recreated for the redirect files, so the tree itself cannot be
# the test - these can.
DUMP_PROBES = (
    "data/dashboard_data.json",
    "data/dashboard_payload.json",
    "data/claudes_test_state.json",
    "data/pf_registry.json",
    "claudes_test.html",
    "funds.html",
    "BLUEPRINT.md",
)


@dataclass(frozen=True)
class Op:
    scope: str          # which FTP account (credential set)
    root: str           # cwd for the scope: a 50webs site root, or "" for GoDaddy
    path: str           # path relative to root
    kind: str
    expect_bytes: int | None
    note: str
    held: bool = False  # listed for the record, never emitted into a delete/verify


OPS = (
    Op(SCOPE_50WEBS, ROOT_CA, "riseoftheclaw/data/rf_model.pkl", FILE, 6_661_081,
       "gitignored ML model, no HTTP consumer"),
    Op(SCOPE_GODADDY, "", "riseoftheclaw/data/rf_model.pkl", FILE, 6_568_281,
       "same model mirrored to torontoevent.net"),
    Op(SCOPE_50WEBS, ROOT_TDO, "riseoftheclaw/data/rf_model.pkl", FILE, 24_917_401,
       "legacy copy: no workflow publishes riseoftheclaw/ here"),
    Op(SCOPE_GODADDY, "", "audit/data/dashboard_data.snapshot-2026-12-03.json", FILE, 27_259_962,
       "frozen 2026-12-03 backup, zero references"),
    Op(SCOPE_50WEBS, ROOT_TDO, "audit/data/dashboard_data.snapshot-2026-12-03.json", FILE, 27_259_962,
       "frozen 2026-12-03 backup, zero references"),
    # HELD, not a target. The owner ruled on this tree (kanban Home-77): keep every
    # file, delete nothing. It stays in the table so the size is on the record, but
    # `held` keeps it out of delete-script / verify-script, so no `confirm=true` run
    # can reach it. Releasing it is an owner decision plus a code edit, not a flag.
    Op(SCOPE_50WEBS, ROOT_CA, "_QUARANTINE_2026-11-25", TREE, 365_000_000,
       "HELD by owner (Home-77: keep every file) - listed, never deleted", held=True),
    Op(SCOPE_GODADDY, "", "_QUARANTINE_2026-11-25", TREE, 365_000_000,
       "HELD by owner (Home-77: keep every file) - mirror of the .ca tree", held=True),
    Op(SCOPE_50WEBS, ROOT_CA, REDIRECT_DIR, DUMP, 49_000_000,
       "stale /audit_dashboard/ duplicate -> redirect"),
    Op(SCOPE_GODADDY, "", REDIRECT_DIR, DUMP, 49_000_000,
       "stale /audit_dashboard/ duplicate -> redirect"),
    Op(SCOPE_50WEBS, ROOT_CA, f"{REDIRECT_DIR}/index.html", REDIRECT, None,
       "replacement landing page"),
    Op(SCOPE_GODADDY, "", f"{REDIRECT_DIR}/index.html", REDIRECT, None,
       "replacement landing page"),
    Op(SCOPE_50WEBS, ROOT_CA, f"{REDIRECT_DIR}/.htaccess", REDIRECT, None,
       "301 deep-link redirect"),
    Op(SCOPE_GODADDY, "", f"{REDIRECT_DIR}/.htaccess", REDIRECT, None,
       "301 deep-link redirect"),
)


def groups() -> list[tuple[str, str]]:
    """(scope, root) pairs carrying at least one target, in table order."""
    seen: list[tuple[str, str]] = []
    for op in OPS:
        key = (op.scope, op.root)
        if key not in seen:
            seen.append(key)
    return seen


def ops_for(scope: str, root: str, include_held: bool = False) -> list[Op]:
    return [op for op in OPS
            if op.scope == scope and op.root == root and (include_held or not op.held)]


def plan_text() -> str:
    out = []
    for scope, root in groups():
        where = f"{scope}:/{root}" if root else f"{scope}:/ (FTP root is the docroot)"
        ops = ops_for(scope, root, include_held=True)
        total = sum(op.expect_bytes or 0 for op in ops
                    if op.kind != REDIRECT and not op.held)
        out.append(f"## {where}  ({len(ops)} row(s), ~{total / 1e6:.1f} MB deletable)")
        for op in ops:
            size = f"{op.expect_bytes:>12,} B" if op.expect_bytes else " " * 12 + "  -"
            mark = "HELD " if op.held else ""
            out.append(f"  {mark}{op.kind:<8} {size}  {op.path:<52} {op.note}")
        out.append("")
    total = sum(op.expect_bytes or 0 for op in OPS
                if op.kind != REDIRECT and not op.held)
    out.append(f"TOTAL recorded: {total / 1e6:.1f} MB across {len(groups())} scope(s)")
    return "\n".join(out)


def remote(root: str, path: str) -> str:
    """Absolute FTP path. Every command below uses this form and never `cd`s.

    A `cd` that fails leaves the session at the FTP root, where the next
    relative `rm -r -f audit_dashboard` would delete a DIFFERENT tree than the
    one verified. Absolute paths cannot drift like that, and they make the
    delete and the verify address the same object by construction.
    """
    return f"/{root}/{path}" if root else f"/{path}"


def delete_commands(scope: str, root: str) -> list[str]:
    """lftp commands. Redirects are stored by the caller.

    Owner-held rows are skipped: this function is the ONLY place a delete line is
    produced, so `held` here means no `confirm=true` run can reach that path.
    """
    lines = []
    for op in ops_for(scope, root):
        target = remote(root, op.path)
        if op.kind == FILE:
            lines.append(f"rm -f {target}")
        elif op.kind in (TREE, DUMP):
            lines.append(f"rm -r -f {target}")
    return lines


def verify_commands(scope: str, root: str) -> list[str]:
    """One `ls -l` per path (plus `find` for a tree), all absolute.

    No markers, no shell escape: the absolute path is its own delimiter. lftp
    names the object in BOTH outcomes - `-rw-r--r-- ... /path` when the server
    lists it, `ls: Access failed: ... (/path)` when it does not - so a command
    that ran always leaves a path-bearing line. A command the session never
    reached leaves none, and `check` calls that unproven (3), not absent (0).
    """
    lines = []
    for op in ops_for(scope, root):
        target = remote(root, op.path)
        if op.kind == DUMP:
            for rel in DUMP_PROBES:
                lines.append(f"ls -l {remote(root, f'{op.path}/{rel}')}")
            continue
        lines.append(f"ls -l {target}")
        if op.kind == TREE:
            lines.append(f"find -l 2 {target}")
    return lines


_RECORD = re.compile(r"^[-dlcbps][-rwxsStTlL]{9}[.+@]?\s")


def _lists(line: str, abs_path: str) -> bool:
    """True when this record line is about abs_path itself (or something under it)."""
    if not _RECORD.match(line):
        return False
    tail = line.rstrip()
    # `ls -l /p` ends with the path; `find -l 2 /dir` yields /dir/child records.
    # A bare endswith() would also match /other/dir/p, hence the '/' form too.
    return tail.endswith(abs_path) or f"{abs_path}/" in tail


def check(scope: str, root: str, log_text: str) -> tuple[int, list[str]]:
    """Return (exit_code, report) for one scope's verify log.

    present = a listing record naming the object,
    absent  = an lftp error line naming it (the server said "no such file"),
    neither = that command never ran, so absence is unproven -> 3.
    """
    lines = log_text.splitlines()
    report: list[str] = []
    bad = unverified = 0

    def listed(path: str) -> bool | None:
        target = remote(root, path)
        named = [ln for ln in lines if target in ln]
        if any(_lists(ln, target) for ln in named):
            return True
        return False if named else None

    for op in ops_for(scope, root):
        if op.kind == DUMP:
            # The directory is intentionally recreated for the redirect files;
            # what must be gone is every artifact it used to serve.
            probes = [(rel, listed(f"{op.path}/{rel}")) for rel in DUMP_PROBES]
            unknown = [rel for rel, seen in probes if seen is None]
            survived = [rel for rel, seen in probes if seen]
            if unknown:
                unverified += len(unknown)
                report.append(f"  UNVERIFIED  {op.path} ({', '.join(unknown)} never listed)")
            if survived:
                bad += 1
                report.append(f"  FAIL        {op.path} (still serving: {', '.join(survived)})")
            elif not unknown:
                report.append(f"  ok          {op.path} (purged, redirect dir only)")
            continue

        present = listed(op.path)
        if present is None:
            unverified += 1
            report.append(f"  UNVERIFIED  {op.path} (never listed; verify session died?)")
        elif op.kind == REDIRECT:
            if present:
                report.append(f"  ok          {op.path} (redirect present)")
            else:
                bad += 1
                report.append(f"  FAIL        {op.path} (redirect missing)")
        elif present:
            bad += 1
            report.append(f"  FAIL        {op.path} (still present)")
        else:
            report.append(f"  ok          {op.path} (gone)")

    if unverified:
        report.append(f"  FAIL        {unverified} path(s) never listed - the verify "
                      "session died, so absence is unproven")
        return 3, report
    return (1 if bad else 0), report


REDIRECT_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>/audit_dashboard/ moved to /audit/</title>
<meta http-equiv="refresh" content="0;url={landing}">
<link rel="canonical" href="https://{host}{landing}">
<meta name="robots" content="noindex">
</head>
<body>
<p>This dashboard moved to <a href="{landing}">{landing}</a>.</p>
<p>Retired {date}: the copy here was a byte-duplicate of <a href="{landing}">{landing}</a>
whose relative <code>data/&hellip;</code> fetches served October-2026 payloads.</p>
</body>
</html>
"""

HTACCESS = """# /{dirname}/ was retired {date}: it was a byte-duplicate of {landing}
# whose relative `data/...` fetches resolved here and served October-2026
# payloads (dashboard_data.json Last-Modified 2026-10-17). Deep links still work.
RedirectMatch 301 ^/{dirname}/(.*)$ {landing}$1
"""


def redirect_bytes(host: str, date: str) -> dict[str, bytes]:
    """{relative path: content} for the replacement files of one host."""
    return {
        f"{REDIRECT_DIR}/index.html":
            REDIRECT_HTML.format(landing=REDIRECT_LANDING, host=host, date=date).encode(),
        f"{REDIRECT_DIR}/.htaccess":
            HTACCESS.format(dirname=REDIRECT_DIR, landing=REDIRECT_LANDING, date=date).encode(),
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["plan", "groups", "delete-script",
                                     "verify-script", "redirect", "check", "remote"])
    ap.add_argument("--scope")
    ap.add_argument("--root", default="")
    ap.add_argument("--host", default=ROOT_CA)
    ap.add_argument("--path", help="redirect mode: emit only this relative path")
    ap.add_argument("--date", default="2026-12-24")
    ap.add_argument("--log")
    args = ap.parse_args(argv)

    if args.mode == "plan":
        print(plan_text())
        return 0

    if args.mode == "groups":
        for scope, root in groups():
            print(f"{scope}\t{root}")
        return 0

    if args.mode == "redirect":
        payload = redirect_bytes(args.host, args.date)
        if args.path:
            if args.path not in payload:
                ap.error(f"unknown redirect file {args.path!r}; have {sorted(payload)}")
            sys.stdout.write(payload[args.path].decode())
            return 0
        for rel, data in payload.items():
            sys.stdout.write(f"### {rel}\n{data.decode()}")
        return 0

    if args.mode == "remote":
        if not args.path:
            ap.error("--path is required for remote")
        print(remote(args.root, args.path))
        return 0

    if not args.scope:
        ap.error("--scope is required for this mode")

    if args.mode == "delete-script":
        print("\n".join(delete_commands(args.scope, args.root)))
        return 0

    if args.mode == "verify-script":
        print("\n".join(verify_commands(args.scope, args.root)))
        return 0

    if args.mode == "check":
        if not args.log:
            ap.error("--log is required for check")
        with open(args.log, encoding="utf-8", errors="replace") as fh:
            code, report = check(args.scope, args.root, fh.read())
        print("\n".join(report))
        return code

    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
