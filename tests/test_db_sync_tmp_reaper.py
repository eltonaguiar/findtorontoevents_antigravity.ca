"""Contract tests for ``tools/reap_web_tmp_scripts.py`` and its workflow.

Two properties matter more than any individual name:

* the sweep is driven by an FTPS **LIST**, never by an HTTP status (the vhosts answer 412
  for present and absent paths alike, at a threshold nobody can reproduce), and
* a name still listed after its delete was attempted fails the tick - the LIST after the
  sweep is the proof, because a 404 seen between two sync runs is a scheduling window,
  not a cleanup.

Invocation: ``python -m pytest tests/test_db_sync_tmp_reaper.py -v``
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tools.gha_stagger_minute_zero as stagger  # noqa: E402
import tools.reap_web_tmp_scripts as reap  # noqa: E402

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/db-sync-tmp-reaper.yml"
SYNC_WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/db-sync-to-mirror.yml"

OLD = 1_600_000_000.0  # far older than the 120-minute guard


class _FakeFTP:
    """The subset of ``ftplib.FTP_TLS`` the reaper uses, over an in-memory file table.

    ``files`` maps a full path to its mtime (epoch seconds). A path that is not a key is
    absent, and answers 550 the way the real server does.
    """

    def __init__(self, files, fail_login=False, refuse_delete=(), hidden=()):
        self.files = dict(files)
        self.fail_login = fail_login
        self.refuse_delete = set(refuse_delete)
        self.hidden = set(hidden)  # listed by nlst but not deletable/dateable
        self.deleted = []
        self.connected = False
        self.logged_in = False

    def connect(self, host, port=21):
        self.connected = True

    def login(self, user, password):
        if self.fail_login:
            raise __import__("ftplib").error_perm("530 Login authentication failed")
        self.logged_in = True

    def prot_p(self):
        pass

    def sendcmd(self, cmd):
        assert cmd.startswith("MDTM "), cmd
        path = cmd[5:]
        if path not in self.files:
            raise __import__("ftplib").error_perm("550 Could not get file modification time")
        import time as _t
        return "213 " + _t.strftime("%Y%m%d%H%M%S", _t.gmtime(self.files[path]))

    def delete(self, path):
        if path in self.refuse_delete or path not in self.files:
            raise __import__("ftplib").error_perm("550 Could not delete %s" % path)
        del self.files[path]
        self.deleted.append(path)

    def nlst(self, base):
        hits = [p for p in self.files if p.startswith(base.rstrip("/") + "/")]
        if not hits:
            raise __import__("ftplib").error_perm("550 %s: No such file or directory" % base)
        return hits

    def rmd(self, base):
        raise __import__("ftplib").error_perm("550 Directory not empty")

    def quit(self):
        pass

    def close(self):
        pass


def _target(files, dirs=("/www",), **kw):
    ftp = _FakeFTP(files, **kw)
    target = reap.Target("h", "u", "p", list(dirs), min_age_minutes=120)
    target.ftp = ftp
    return target, ftp


class _AccountRootFTP(_FakeFTP):
    """The 50webs login directory, as measured on the live server (2026-12-25).

    ``PWD`` is ``/`` and ``NLST .`` answers ``./name`` entries that include the
    docroot directories; ``MDTM`` on a directory answers
    ``550 I can only retrieve regular files`` and ``DELE`` on one answers 550 too.
    """

    def __init__(self, files, dirs=(), **kw):
        super().__init__(files, **kw)
        self.dirs = set(dirs)
        self.rmd_calls = []

    def nlst(self, base):
        if base in (".", ""):
            return ["./."] + ["./.."] + ["./" + d for d in sorted(self.dirs)] \
                + ["./" + f for f in self.files]
        if base in self.dirs:
            raise __import__("ftplib").error_perm("550 %s: No such file or directory" % base)
        return super().nlst(base)

    def sendcmd(self, cmd):
        path = cmd[5:]
        if path in self.dirs:
            raise __import__("ftplib").error_perm("550 I can only retrieve regular files")
        return super().sendcmd(cmd)

    def delete(self, path):
        if path in self.dirs:
            raise __import__("ftplib").error_perm("550 Could not delete %s" % path)
        super().delete(path)

    def rmd(self, base):
        self.rmd_calls.append(base)
        raise __import__("ftplib").error_perm("550 Could not remove directory")


# -- the name set ------------------------------------------------------------
def test_every_deployed_name_is_swept_including_the_echo_stubs():
    """ops-ftp-names.yml posts `<?php echo "ok"; ?>` under db_export_tmp.php itself."""
    for name in ("db_export_tmp.php", "_db_export_tmp.php", "_export_tmp.php",
                 "_db_import_tmp.php", "_probe.php", "_dbprobe.php", "zz_probe2.txt"):
        assert name in reap.DEFAULT_NAMES, name


def test_the_forward_ingest_endpoint_is_never_deleted_but_is_reported():
    """_fwd_read_tmp.php is deployed by design every 6 h; deleting it breaks the ingest."""
    assert "_fwd_read_tmp.php" in reap.KEEP
    target, ftp = _target({"/www/_fwd_read_tmp.php": OLD, "/www/_db_read_tmp.php": OLD})
    target.reap()
    assert ftp.deleted == []
    # Still visible on the report, with its age: an owner-only leftover, not a silent pass.
    assert [p for p, _age in target.keep_listed] == ["/www/_fwd_read_tmp.php",
                                                     "/www/_db_read_tmp.php"]
    assert all(age is not None for _p, age in target.keep_listed)


# -- the 50webs account root -------------------------------------------------
def test_the_account_root_is_swept_by_name_and_directories_are_never_touched():
    """`.` is the 50webs login dir (PWD `/`), one level above every served docroot.

    Measured 2026-12-25 on ftps2.50webs.com: NLST . lists ./findtorontoevents.ca,
    ./tdotevent.ca, ./mysqlbackup and 4 root files; MDTM on a directory answers
    `550 I can only retrieve regular files`. Only DEFAULT_NAMES may be deleted there.
    """
    ftp = _AccountRootFTP(
        {
            "db_export_tmp.php": OLD,          # DEFAULT_NAMES -> swept
            "_probe.php": OLD,                 # DEFAULT_NAMES -> swept
            "_fwd_read_tmp.php": OLD,          # KEEP -> never deleted, reported
            "_db_read_tmp.php": OLD,           # KEEP -> never deleted, reported
            "siteaudit-report-20261224.html": OLD,   # root artifact -> untouched
            "sitemap.xml": OLD,                      # unrelated name -> untouched
            ".htaccess": OLD,                        # dotfile -> untouched
            "another_php_file.php": OLD,             # any other .php -> untouched
        },
        dirs=("findtorontoevents.ca", "tdotevent.ca", "mysqlbackup"),
    )
    target = reap.Target("h", "u", "p", ["."], min_age_minutes=120)
    target.ftp = ftp
    target.reap()

    assert sorted(ftp.deleted) == ["_probe.php", "db_export_tmp.php"]
    # The docroot directories share the listing and are never candidates.
    assert not any(p in ftp.dirs for p in ftp.deleted)
    assert ftp.dirs == {"findtorontoevents.ca", "tdotevent.ca", "mysqlbackup"}
    assert [p for p, _age in target.keep_listed] == ["_fwd_read_tmp.php", "_db_read_tmp.php"]
    assert all(age is not None for _p, age in target.keep_listed)
    assert target.still_present == []
    assert target.failures == []


def test_a_young_file_at_the_account_root_is_kept_but_an_old_one_is_swept():
    import time
    ftp = _AccountRootFTP(
        {"db_export_tmp.php": time.time() - 60, "_db_export_tmp.php": OLD},
        dirs=("findtorontoevents.ca", "tdotevent.ca"),
    )
    target = reap.Target("h", "u", "p", ["."], min_age_minutes=120)
    target.ftp = ftp
    target.reap()
    assert ftp.deleted == ["_db_export_tmp.php"]
    assert target.kept == ["db_export_tmp.php"]
    assert target.still_present == []


def test_a_directory_at_the_account_root_named_like_a_candidate_is_kept_not_deleted():
    """Even a directory named `db_export_tmp.php` cannot be deleted: MDTM says 550."""
    ftp = _AccountRootFTP({}, dirs=("db_export_tmp.php", "findtorontoevents.ca"))
    target = reap.Target("h", "u", "p", ["."], min_age_minutes=120)
    target.ftp = ftp
    target.reap()
    assert ftp.deleted == []
    assert "db_export_tmp.php" in target.kept


def test_the_account_root_does_not_try_to_remove_a_missing_subtree():
    """`_sync_tmp` is absent at the 50webs root (550) - nothing may be rmd'd."""
    ftp = _AccountRootFTP({"db_export_tmp.php": OLD},
                           dirs=("findtorontoevents.ca", "tdotevent.ca"))
    target = reap.Target("h", "u", "p", ["."], min_age_minutes=120)
    target.ftp = ftp
    target.reap()
    assert "findtorontoevents.ca" not in ftp.rmd_calls
    assert "tdotevent.ca" not in ftp.rmd_calls
    assert ftp.deleted == ["db_export_tmp.php"]


# -- the age guard -----------------------------------------------------------
def test_an_old_orphan_is_deleted_from_every_configured_directory():
    target, ftp = _target({"/www/db_export_tmp.php": OLD,
                           "/www/other/db_export_tmp.php": OLD})
    target.dirs = ["/www", "/www/other"]
    target.reap()
    assert sorted(ftp.deleted) == ["/www/db_export_tmp.php", "/www/other/db_export_tmp.php"]
    assert target.still_present == []


def test_a_young_file_is_kept_because_a_live_run_may_own_it():
    """The 120-minute guard replaces an "is a sync running" API check."""
    import time
    target, ftp = _target({"/www/db_export_tmp.php": time.time() - 60})
    target.reap()
    assert ftp.deleted == []
    assert target.kept == ["/www/db_export_tmp.php"]
    # Kept-because-young is not a finding: it is the state a live run leaves behind.
    assert target.still_present == []


def test_an_unreadable_mtime_is_kept_not_deleted():
    target, ftp = _target({"/www/db_export_tmp.php": 0.0})
    ftp.sendcmd = lambda cmd: "213 not-a-timestamp"
    target.reap()
    assert ftp.deleted == []


# -- the signal --------------------------------------------------------------
def test_a_missing_path_answers_550_and_is_counted_absent():
    target, ftp = _target({})
    target.reap()
    assert target.failures == []
    assert target.absent >= len(reap.DEFAULT_NAMES)
    assert target.still_present == []


def test_a_refused_delete_that_leaves_the_name_listed_fails_the_tick():
    """LIST after the sweep is the proof; a 550 on delete no longer reads as "gone"."""
    target, ftp = _target({"/www/_probe.php": OLD}, refuse_delete=["/www/_probe.php"])
    target.reap()
    assert target.removed == []
    assert target.still_present == ["/www/_probe.php"]


def test_the_verification_is_a_second_listing_not_an_http_request():
    """A 404 between two sync runs is a window, not a cleanup - only LIST decides.

    Measured 2026-12-24: absent and present paths answered 412 in the same second, and
    ``torontoevent.net`` answered 000 for all nine names. There is no HTTP reading left
    that means "absent", so the module must not contain an HTTP client at all.
    """
    source = Path(reap.__file__).read_text(encoding="utf-8")
    code = source.split('"""', 2)[2]  # module docstring explains the history; exclude it
    for forbidden in ("import urllib", "import requests", "import http", "import socket"):
        assert forbidden not in code, f"{forbidden} must not be reachable from the reaper"
    assert "still listed" in source.lower()


def test_one_listing_per_docroot_finds_every_name_at_once():
    """19 individual URL probes would be blocked by volume; a LIST cannot be."""
    target, ftp = _target({"/www/db_export_tmp.php": OLD, "/www/_probe.php": OLD,
                           "/www/zz_probe2.txt": OLD})
    calls = []
    original = ftp.nlst
    ftp.nlst = lambda base: (calls.append(base), original(base))[1]
    target.reap()
    # sweep + verify, twice per directory - independent of how many names are checked.
    assert calls.count("/www") == 2
    assert sorted(ftp.deleted) == ["/www/_probe.php", "/www/db_export_tmp.php",
                                   "/www/zz_probe2.txt"]


def test_the_sync_subtree_is_swept_and_known_names_inside_it_are_not_spared():
    target, ftp = _target({"/www/_sync_tmp/ensure_sync_tables.php": OLD,
                           "/www/_sync_tmp/keep.txt": OLD})
    target.reap()
    assert "/www/_sync_tmp/ensure_sync_tables.php" in ftp.deleted
    # Only .php (and the fixed names) inside the generated-php directory.
    assert "/www/_sync_tmp/keep.txt" not in ftp.deleted


# -- exit code ---------------------------------------------------------------
def test_main_goes_red_when_a_host_refuses_the_login_twice(monkeypatch, capsys):
    def fake_connect(self):
        raise __import__("ftplib").error_perm("530 Login authentication failed")

    monkeypatch.setattr(reap.Target, "connect", fake_connect)
    code = reap.main(["--host", "h", "--user", "u", "--password", "p", "--dir", "/www"])
    assert code == 1
    assert "reaper unreachable" in capsys.readouterr().out


def test_main_is_quiet_and_green_without_credentials(capsys):
    code = reap.main([])
    assert code == 0
    assert "no FTP credential set" in capsys.readouterr().out


def test_main_reports_still_listed_and_exits_1(monkeypatch, capsys):
    ftp = _FakeFTP({"/www/db_export_tmp.php": OLD}, refuse_delete=["/www/db_export_tmp.php"])
    monkeypatch.setattr(reap.Target, "connect", lambda self: setattr(self, "ftp", ftp))
    monkeypatch.setattr(reap.Target, "close", lambda self: None)
    code = reap.main(["--host", "h", "--user", "u", "--password", "p", "--dir", "/www"])
    out = capsys.readouterr().out
    assert code == 1
    assert "STILL LISTED after the sweep" in out


def test_a_clean_pass_exits_zero_and_says_so(monkeypatch, capsys):
    ftp = _FakeFTP({"/www/db_export_tmp.php": OLD})
    monkeypatch.setattr(reap.Target, "connect", lambda self: setattr(self, "ftp", ftp))
    monkeypatch.setattr(reap.Target, "close", lambda self: None)
    code = reap.main(["--host", "h", "--user", "u", "--password", "p", "--dir", "/www"])
    assert code == 0, capsys.readouterr().out
    assert ftp.deleted == ["/www/db_export_tmp.php"]


def test_the_summary_names_the_keep_list_every_run(monkeypatch, capsys):
    ftp = _FakeFTP({"/www/_fwd_read_tmp.php": OLD})
    monkeypatch.setattr(reap.Target, "connect", lambda self: setattr(self, "ftp", ftp))
    monkeypatch.setattr(reap.Target, "close", lambda self: None)
    reap.main(["--host", "h", "--user", "u", "--password", "p", "--dir", "/www"])
    out = capsys.readouterr().out
    assert "keep-list" in out and "_fwd_read_tmp.php" in out


# -- the workflow ------------------------------------------------------------
def test_the_workflow_has_its_own_cron_and_concurrency_group():
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    # PyYAML parses the bare `on:` key as True on YAML 1.1; accept either spelling.
    triggers = doc.get("on") or doc.get(True)
    cron = triggers["schedule"][0]["cron"]
    # 2026-12-24: `*/10 * * * *` still fires at minute 0 -- the busiest dispatch slot
    # of every hour -- and the schedule-guards check fails on it. 3-59/10 is the same
    # cadence, phase-shifted off :00. Asserted through the policy tool so the test and
    # the lint gate cannot disagree about what "can fire at minute 0" means.
    assert cron == "3-59/10 * * * *", cron
    assert not stagger.needs_move(cron.split()[0]), (
        f"{cron!r} can still fire at minute 0; the lint gate would refuse it"
    )
    group = doc["concurrency"]["group"]
    assert group == "db-sync-tmp-reaper"
    assert "${{" not in group, "a shared group would queue this behind the 90-minute sync"
    assert doc["concurrency"]["cancel-in-progress"] is False
    sync = yaml.safe_load(SYNC_WORKFLOW.read_text(encoding="utf-8"))
    assert sync["concurrency"]["group"] != group


def test_the_workflow_sweeps_both_50webs_docroots_and_the_mirror_root():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "/findtorontoevents.ca" in text and "/tdotevent.ca" in text
    assert "FTPGODADDYHOST_TE_DOTNET" in text
    assert "tools/reap_web_tmp_scripts.py" in text
    doc = yaml.safe_load(text)
    steps = doc["jobs"]["reap"]["steps"]
    reap_steps = [s for s in steps if "reap_web_tmp_scripts.py" in s.get("run", "")]
    assert len(reap_steps) == 2
    # Both passes must be attempted even if the first host is down.
    assert all(s.get("if") == "always()" for s in reap_steps)
    # And no `continue-on-error`: an unreachable host means the exposure is not being reaped.
    assert not any("continue-on-error" in s for s in reap_steps)


def test_the_50webs_pass_sweeps_the_account_root_too():
    """The FTP login dir (`.`) is one level above both docroots and must be swept.

    Before this, only /findtorontoevents.ca and /tdotevent.ca were passed, so a
    DEFAULT_NAMES leftover at the 50webs account root could never be reached.
    """
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = doc["jobs"]["reap"]["steps"]
    webs = [s for s in steps if "reap_web_tmp_scripts.py" in s.get("run", "")
            and "FTP_USERNAME_50WEBS" in str(s.get("env", {}))]
    assert len(webs) == 1
    run = webs[0]["run"]
    assert "--dir ." in run
    assert "--dir /findtorontoevents.ca" in run
    assert "--dir /tdotevent.ca" in run
    assert "--min-age-minutes 120" in run
    # No globbing / name overrides: the fixed DEFAULT_NAMES (plus KEEP reporting)
    # and the _sync_tmp subtree only.
    assert "--name" not in run
    assert "--subtree" not in run


def test_the_workflow_never_references_the_other_hosts_ftp_secrets():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "secrets.FTP_USER }}" not in text
    assert "secrets.FTP_PASS }}" not in text


def test_the_workflow_passes_no_http_probe_base():
    """The 412 edge state is why the HTTP check was removed; no flag may re-add it."""
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "--probe-base" not in text
    assert "https://findtorontoevents.ca" not in text
    assert "curl" not in text



def test_the_log_shows_what_each_listing_returned(capsys):
    """Each directory's LIST count is printed, so the log proves it was read (not skipped)."""
    target, _ftp = _target({"/www/_probe.php": OLD})
    target.reap()
    out = capsys.readouterr().out
    assert "LIST /www -> 1 name(s)" in out
    assert "LIST /www/_sync_tmp -> 0 name(s)" in out
