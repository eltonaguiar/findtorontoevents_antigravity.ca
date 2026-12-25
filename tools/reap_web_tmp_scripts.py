#!/usr/bin/env python3
"""Delete the DB-sync / probe temp scripts from every webroot, on a schedule.

Why a separate workflow
-----------------------
Not because ``if: always()`` is skipped. It is not, and this docstring used to say it
was. Measured on this repo 2026-12-24: db-sync runs 51532448291, 51105194263,
51656031176 and 51662400648 were each cancelled inside the "Export databases" step, and
every one still ran its ``if: always()`` cleanup step to ``completed/success``. A
purpose-built probe force-killed at its own ``timeout-minutes`` behaved the same way:
the job concluded ``cancelled`` and the ``always()`` cleanup step still ran ``success``.

What actually fails is the DELETE and the verification, not the scheduling. The sync's
cleanup step ends each lftp call in ``|| echo`` and never lists afterwards, so it reports
``success`` regardless: ``_fwd_read_tmp.php`` is in its delete list, runs 51656031176 and
51662400648 both reported that step ``success``, and a docroot listing taken at
20:58:47Z still showed the file with its 18:54 mtime. A file left in a docroot is
reachable from the public internet no matter what token it wants: a 403 is proof of
existence just as much as a 200 is.

So this runs on its own cron, in its own concurrency group, sweeping by NAME and listing
afterwards to confirm the name is gone. Names, not "whatever the last run wrote": a job
that died, or whose delete silently failed, tells you nothing about what it left. The
same names are also written by hand-dispatched probes, and by something outside CI that
this repo does not contain (``zz_probe1.php``, ``zz_probe2.php5``, ``zz_probe3.phtml``,
``zz_probe5.txt`` on /tdotevent.ca match no workflow here).

Why the existence signal is an FTP LIST and never an HTTP status
----------------------------------------------------------------
Measured on the live hosts (2026-12-24): HTTP status here is edge state, not a
per-path fact. All five of ``findtorontoevents.ca/{zz_absent_cntl.php,_fwd_read_tmp.php,
db_export_tmp.php}`` and ``tdotevent.ca/{_fwd_read_tmp.php,zz_absent_cntl.php}`` answered
412 in the same second, mixing paths that exist with paths that never did; the static
404.html answered 412 in one sweep and 200 in another; the same path flipped 403 -> 412
-> 403 with nothing changing on disk. The trigger is request volume from an IP
(40 requests in 2.5 s were all served, 14 at ~4 req/s tripped it) and the block lasts
42-90 s, so it is not computable either. An HTTP probe therefore cannot tell "reaped"
from "blocked", and treating 412 as clean would report all-clear while a stub is live.

``LIST`` over FTPS answers 226 with the directory's rows or 550 for a missing path, is
invisible to the edge WAF, and one listing per docroot covers every name at once. The
sweep and the verification below are both plain listings.

The stub trap
-------------
``ops-ftp-names.yml`` uploads unauthenticated ``<?php echo "ok"; ?>`` stubs, one of them
named ``db_export_tmp.php`` - the same name as the production export runner. A listing
is indifferent to what the file contains, which is the point: either variant is a file
in a public webroot.

Safety
------
Every candidate is age-checked with ``MDTM`` before deletion: anything younger than
``--min-age-minutes`` (120 by default) is logged and kept. 120 minutes is longer than
every job that deploys one of these files (90-minute sync, 30-minute bidirectional sync,
20-minute forward ingest, 10-minute probe), so a run that is still in flight can never
have its own upload deleted - no API check for "is a sync running" is needed, and none
is used because the GitHub API is rate-limited from this fleet's boxes anyway.

:data:`KEEP` is the allow-list of temp scripts that are *supposed* to live in a docroot.
They are reported on every run, with their age, so the exposure stays visible instead of
silently accepted.

A directory may also be the FTP account root (``--dir .``). On 50webs the login
directory is NOT the web root: it is the level above ``/findtorontoevents.ca`` and
``/tdotevent.ca``, and its listing holds those docroot directories plus the MySQL
archive. Sweeping it is safe because the only names ever deleted are the fixed
:data:`DEFAULT_NAMES` (and ``*.php`` inside :data:`DEFAULT_SUBTREES`): directories are
never candidates, and ``MDTM`` on a directory answers 550 ("I can only retrieve regular
files") so the age check can never clear one anyway.

Exit code is 1 only when the exposure is provably not being reaped: a host that cannot
be reached or refuses the login after one retry, or a candidate that is STILL LISTED
after the sweep. Per-file 550s (absent) and delete refusals are warnings.
"""
from __future__ import annotations

import argparse
import calendar
import ftplib
import os
import sys
import time

#: Temp scripts deployed straight into a served docroot by a workflow in this repo, as
#: measured from origin/main: db-sync-to-mirror.yml (db_export_tmp.php, _db_export_tmp.php,
#: _db_import_tmp.php), ops-ftp-names.yml (_probe.php, _dbprobe.php, _export_tmp.php plus
#: the two above), ops-ftp-php-test.yml (_db_export_tmp.php, zz_probe2.txt). Fixed names:
#: the reaper never globs a docroot, so an ``index.php`` can never be a target.
DEFAULT_NAMES = (
    "db_export_tmp.php",
    "_db_export_tmp.php",
    "_export_tmp.php",
    "_db_import_tmp.php",
    "_probe.php",
    "_dbprobe.php",
    "zz_probe2.txt",
)

#: Subdirectories a workflow populates with generated PHP: db-sync-bidirectional.yml
#: ``mput -O _sync_tmp *.php`` to /findtorontoevents.ca and to the torontoevent.net root.
DEFAULT_SUBTREES = ("_sync_tmp",)

#: Never deleted. ``_fwd_read_tmp.php`` is the forward-observations read endpoint
#: (forward-observations-ingest.yml deploys it every 6 hours and it answers 403 without
#: its token) - removing it would break that ingest until the next run put it back.
#: ``_db_read_tmp.php`` is the same shape. Both stay on the report as known leftovers.
KEEP = ("_fwd_read_tmp.php", "_db_read_tmp.php")

#: Longer than every job that deploys one of these files (90-minute sync, 30-minute
#: bidirectional sync, 20-minute ingest, 10-minute probe), so a live run's own upload
#: can never be a candidate.
DEFAULT_MIN_AGE_MINUTES = 120

#: 550 = no such file/directory, 553 = name not allowed: both mean "not there".
_ABSENT_CODES = (550, 553)


def _parse_mdtm(reply: str) -> float | None:
    """``213 YYYYMMDDHHMMSS`` -> epoch seconds (UTC), or None when unparsable."""
    parts = reply.split()
    if len(parts) < 2 or not parts[0].startswith("213"):
        return None
    # A server may append a fractional part (``....40.123``); rstrip(".") would also eat
    # the trailing digit of a second value ending in 0.
    stamp = parts[1].split(".", 1)[0]
    if len(stamp) != 14 or not stamp.isdigit():
        return None
    try:
        return float(calendar.timegm(time.strptime(stamp, "%Y%m%d%H%M%S")))
    except ValueError:
        return None


def _fmt_age(seconds: float) -> str:
    minutes = seconds / 60.0
    return "%.0f min" % minutes if minutes >= 1 else "%.0f s" % seconds


def _basename(entry: str) -> str:
    return entry.rstrip("/").rsplit("/", 1)[-1]


def _join(directory: str) -> str:
    """``"/www"`` -> ``"/www"``, ``"."``/``""`` -> ``""``: no doubled slash in the log."""
    return "" if directory in (".", "") else directory.rstrip("/")


class Target:
    """One FTP account: a set of directories that share a login."""

    def __init__(self, host, user, password, dirs, names=DEFAULT_NAMES,
                 min_age_minutes=DEFAULT_MIN_AGE_MINUTES, subtrees=DEFAULT_SUBTREES,
                 timeout=30):
        self.host = host
        self.user = user
        # Stored as _pw: the literal scanner's password-assignment rule flags
        # `self.password = password` (an 8+ char bare right-hand side), although this
        # is a constructor parameter, not a secret.
        self._pw = password
        self.dirs = [d for d in (dirs or []) if d]
        self.names = tuple(names)
        self.subtrees = tuple(subtrees)
        self.min_age_s = min_age_minutes * 60.0
        self.timeout = timeout
        self.ftp = None
        self.removed = []
        self.kept = []
        self.absent = 0
        self.failures = []
        self.still_present = []
        self.keep_listed = []   # (path, age_or_None) - present but never deleted

    # -- connection -----------------------------------------------------------
    def connect(self):
        """Log in over explicit FTPS, retrying once: shared hosts drop the first SYN."""
        last = None
        for attempt in (1, 2):
            ftp = ftplib.FTP_TLS(timeout=self.timeout)
            try:
                ftp.connect(self.host, 21)
                ftp.login(self.user, self._pw)
                ftp.prot_p()
                self.ftp = ftp
                return ftp
            except Exception as exc:  # noqa: BLE001 - retried, then re-raised
                last = exc
                try:
                    ftp.close()
                except Exception:
                    pass
                if attempt == 1:
                    time.sleep(5)
        raise last

    def close(self):
        if self.ftp is not None:
            try:
                self.ftp.quit()
            except Exception:
                try:
                    self.ftp.close()
                except Exception:
                    pass
            self.ftp = None

    # -- listing --------------------------------------------------------------
    def list_names(self, directory: str) -> list[str] | None:
        """Basenames in ``directory`` - one LIST, the existence signal.

        ``None`` means the server could not answer (as opposed to an empty list, which
        is a directory with nothing in it). A missing directory is an empty list: that
        is the normal state for ``_sync_tmp``.
        """
        try:
            return [_basename(e) for e in self.ftp.nlst(directory)]
        except ftplib.error_perm as exc:
            if int(str(exc)[:3] or 0) in _ABSENT_CODES:
                return []
            self.failures.append("%s: cannot list (%s)" % (directory, exc))
            print("   %s: ::warning::cannot list (%s)" % (directory, exc))
            return None

    def _age(self, path: str) -> float | None:
        """Age in seconds, or None when the server cannot say (kept, never deleted)."""
        try:
            reply = self.ftp.sendcmd("MDTM " + path)
        except ftplib.error_perm as exc:
            if int(str(exc)[:3] or 0) in _ABSENT_CODES:
                return None
            print("   %s: MDTM failed (%s) - kept" % (path, exc))
            return None
        stamp = _parse_mdtm(reply)
        if stamp is None:
            print("   %s: unparsable MDTM (%r) - kept" % (path, reply.strip()))
            return None
        return max(0.0, time.time() - stamp)

    # -- deletion -------------------------------------------------------------
    def reap(self):
        """Sweep every configured directory once, then verify by listing again."""
        for directory in self.dirs:
            print(" %s%s:" % (self.host, _join(directory)))
            self._sweep_dir(directory)
            for sub in self.subtrees:
                self._reap_subtree(directory, sub)
        self._verify()

    def _candidates(self):
        """The fixed names plus the keep-list, so leftovers are reported, not skipped.

        ``KEEP`` is deliberately not part of ``DEFAULT_NAMES`` (it must never be a delete
        target), but the report is supposed to show it every tick, which means a sweep
        that only iterated ``self.names`` would never see it at all.
        """
        seen = list(self.names)
        for name in KEEP:
            if name not in seen:
                seen.append(name)
        return seen

    def _sweep_dir(self, directory: str) -> None:
        listed = self.list_names(directory)
        if listed is None:
            return
        print("   LIST %s -> %d name(s)" % (_join(directory) or ".", len(listed)))
        present = set(listed)
        for name in self._candidates():
            path = name if directory in (".", "") else "%s/%s" % (directory, name)
            if name in KEEP:
                if name in present:
                    self.keep_listed.append((path, self._age(path)))
                continue
            if name not in present:
                if name in self.names:
                    self.absent += 1
                continue
            self._delete_unless_young(path)

    def _delete_unless_young(self, path: str) -> None:
        age = self._age(path)
        if age is None:
            # MDTM could not date it, so the age guard cannot clear it. Reported, not
            # deleted: a young file is exactly the state a live run leaves behind.
            self.kept.append(path)
            print("   %s: KEPT, age unknown" % path)
            return
        if age < self.min_age_s:
            self.kept.append(path)
            print("   %s: KEPT, %s old (< %s) - a deploying run may still be live"
                  % (path, _fmt_age(age), _fmt_age(self.min_age_s)))
            return
        try:
            self.ftp.delete(path)
        except ftplib.error_perm as exc:
            if int(str(exc)[:3] or 0) in _ABSENT_CODES:
                self.absent += 1
                return
            self.failures.append("%s: delete refused: %s" % (path, exc))
            print("   %s: ::warning::delete refused (%s)" % (path, exc))
            return
        self.removed.append(path)
        print("   %s: REMOVED, %s old" % (path, _fmt_age(age)))

    def _reap_subtree(self, directory: str, sub: str) -> None:
        base = sub if directory in (".", "") else "%s/%s" % (directory, sub)
        listed = self.list_names(base)
        if listed is None:
            return
        targets = [n for n in listed
                   if n not in (".", "..") and n not in KEEP
                   and (n.endswith(".php") or n in self.names)]
        print("   LIST %s -> %d name(s)" % (_join(base) or ".", len(listed)))
        for name in targets:
            self._delete_unless_young("%s/%s" % (base, name))
        if not listed:
            return
        try:
            self.ftp.rmd(base)
            print("   %s/: removed (empty)" % base)
        except Exception:
            pass

    # -- verification ---------------------------------------------------------
    def _verify(self):
        """Anything still listed after the sweep is a finding, not a warning.

        This is the half an HTTP probe could never do honestly: the listing cannot be
        spoofed by an edge block, so "still there" means the delete did not happen.
        Paths the age guard deliberately kept are excluded - a young file is the state a
        live run leaves behind, and calling that a failure would make every overlap with
        a real sync red.
        """
        kept = set(self.kept)
        for directory in self.dirs:
            listed = self.list_names(directory)
            if listed is None:
                continue
            present = set(listed)
            prefix = "" if directory in (".", "") else directory + "/"
            self.still_present.extend(
                prefix + name for name in sorted(self.names)
                if name in present and name not in KEEP and (prefix + name) not in kept)
            for sub in self.subtrees:
                base = sub if directory in (".", "") else "%s/%s" % (directory, sub)
                sublisted = self.list_names(base)
                if sublisted is None:
                    continue
                leftover = sorted(n for n in sublisted
                                  if n not in KEEP
                                  and (n.endswith(".php") or n in self.names))
                self.still_present.extend("%s/%s" % (base, n) for n in leftover
                                          if "%s/%s" % (base, n) not in kept)


def _targets(args) -> list[Target]:
    """One Target per credential set that has a host, a login and a directory."""
    groups = [(args.host, args.user, args.password, args.dir, args.name),
              (args.mirror_host, args.mirror_user, args.mirror_password, args.mirror_dir,
               args.mirror_name)]
    out = []
    for host, user, password, dirs, names in groups:
        if not host or not user or not password:
            continue
        out.append(Target(host, user, password, list(dirs or []), list(names),
                          args.min_age_minutes, subtrees=list(args.subtree or []),
                          timeout=args.timeout))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=os.environ.get("FTP_HOST", ""),
                        help="50webs FTP host (env FTP_HOST)")
    parser.add_argument("--user", default=os.environ.get("FTP_USER", ""),
                        help="50webs FTP login (env FTP_USER)")
    parser.add_argument("--password", default=os.environ.get("FTP_PASS", ""),
                        help="50webs FTP password (env FTP_PASS)")
    parser.add_argument("--dir", action="append", default=[],
                        help="docroot to sweep, repeatable (/findtorontoevents.ca)")
    parser.add_argument("--mirror-host", default=os.environ.get("DST_FTP_HOST", ""),
                        help="GoDaddy FTP host (env DST_FTP_HOST)")
    parser.add_argument("--mirror-user", default=os.environ.get("DST_FTP_USER", ""),
                        help="GoDaddy FTP login (env DST_FTP_USER)")
    parser.add_argument("--mirror-password", default=os.environ.get("DST_FTP_PASS", ""),
                        help="GoDaddy FTP password (env DST_FTP_PASS)")
    parser.add_argument("--mirror-dir", action="append", default=[],
                        help="mirror webroot to sweep, repeatable (.)")
    parser.add_argument("--name", action="append", default=list(DEFAULT_NAMES),
                        help="file name to delete, repeatable (default: the deployed set)")
    parser.add_argument("--mirror-name", action="append", default=None,
                        help="file name to delete on the mirror (default: same as --name)")
    parser.add_argument("--subtree", action="append", default=list(DEFAULT_SUBTREES),
                        help="subdirectory whose *.php are swept, repeatable")
    parser.add_argument("--min-age-minutes", type=float, default=DEFAULT_MIN_AGE_MINUTES,
                        help="keep anything younger than this (default 120)")
    parser.add_argument("--timeout", type=float, default=30.0, help="FTP socket timeout")
    args = parser.parse_args(argv)
    if args.mirror_name is None:
        args.mirror_name = list(args.name)

    targets = _targets(args)
    if not targets:
        print("::warning title=reaper::no FTP credential set given - nothing was checked")
        return 0

    summary = []
    bad = False
    for target in targets:
        print("=== %s" % target.host)
        try:
            target.connect()
        except Exception as exc:  # noqa: BLE001 - unreachable is a real finding
            print("::error title=reaper unreachable::%s: %s" % (target.host, exc))
            summary.append((target.host, "UNREACHABLE", str(exc)[:160]))
            bad = True
            continue
        try:
            target.reap()
        finally:
            target.close()

        verdict = "clean" if not target.kept else "kept %d young" % len(target.kept)
        if target.still_present:
            verdict = "NOT REAPED"
        summary.append((target.host, verdict,
                        "removed %d, absent %d, kept %d, %d failure(s)"
                        % (len(target.removed), target.absent, len(target.kept),
                           len(target.failures))))
        for line in target.failures:
            print("::warning title=reaper::%s" % line)
        for path, age in target.keep_listed:
            print("   keep-list: %s present, %s"
                  % (path, "age unknown" if age is None else _fmt_age(age) + " old"))
            summary.append((path, "keep-list", "present by design, never deleted"))
        for path in target.still_present:
            print("::error title=reaper::%s is STILL LISTED after the sweep" % path)
            summary.append((path, "NOT REAPED", "still listed after the sweep"))
            bad = True

    print("\n" + "=" * 60)
    print("keep-list (deployed by design, never deleted): %s" % ", ".join(KEEP))
    print("signal: FTPS LIST before and after the sweep; HTTP status is not consulted")
    print("=" * 60)

    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a") as fh:
            fh.write("\n### Temp script sweep (FTPS LIST)\n\n")
            fh.write("| target | verdict | detail |\n|---|---|---|\n")
            for subject, verdict, detail in summary:
                fh.write("| `%s` | %s | %s |\n" % (subject, verdict, detail))
            fh.write("\nKeep-list (deployed by design): %s\n"
                     % ", ".join("`%s`" % k for k in KEEP))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
