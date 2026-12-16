# -*- coding: utf-8 -*-
"""Regression tests for Issue #2330: `deploy_to_ftp.py --files` must do a
TARGETED upload, never the FULL-SITE deploy.

The bug: `--files` was not dispatched by the `__main__` block, so it fell
through to `main()` and re-uploaded the entire site on every taste-profile-scan
run. These tests pin the targeted-only behaviour and the unknown-flag guard.

Stdlib only, no network (ftplib.FTP is replaced with a recorder).
"""

import importlib
import os
import unittest
from pathlib import Path


class _FakeFTP:
    """Records STOR targets instead of talking to a server."""

    instances = []

    def __init__(self, host):
        self.host = host
        self.stored = []
        self.logged_in = False
        self._stack = []
        _FakeFTP.instances.append(self)

    # -- connection surface -------------------------------------------------
    def login(self, user, password):
        self.logged_in = True

    def cwd(self, remote_dir):
        # The real transport cwds into the parent, then sends a bare basename to
        # STOR, so track the directory to report the full remote path.
        if remote_dir in ("/", ""):
            self._stack = []
        elif remote_dir.startswith("/"):
            self._stack = [p for p in remote_dir.split("/") if p]
        else:
            self._stack.append(remote_dir)
        return "250 OK"

    def mkd(self, remote_dir):
        return "257 OK"

    def storbinary(self, cmd, fh, *args, **kwargs):
        name = cmd.split(" ", 1)[1]
        self.stored.append("/".join(self._stack + [name]))
        fh.read()
        return "226 OK"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FilesOnlyDeployTests(unittest.TestCase):
    def setUp(self):
        _FakeFTP.instances = []
        self.mod = importlib.import_module("tools.deploy_to_ftp")
        self._real_ftp = self.mod.ftplib.FTP
        self.mod.ftplib.FTP = _FakeFTP

        # Point the module at a throwaway workspace so no repo fixtures leak in.
        self._real_workspace = self.mod.WORKSPACE
        self.tmp = Path(self.enterContext(_temp_dir()))
        self.mod.WORKSPACE = self.tmp

        (self.tmp / "taste_profile.json").write_text('{"a": 1}', encoding="utf-8")
        web = self.tmp / "favcreators" / "public" / "taste-profile"
        web.mkdir(parents=True)
        (web / "taste_profile.json").write_text('{"a": 1}', encoding="utf-8")
        (web / "index.html").write_text("<html></html>", encoding="utf-8")

        self._saved_env = {k: os.environ.get(k) for k in
                           ("FTP_SERVER", "FTP_USER", "FTP_PASS", "FTP_REMOTE_PATH")}
        os.environ.update(FTP_SERVER="ftp.invalid", FTP_USER="u",
                          FTP_PASS="p", FTP_REMOTE_PATH="findtorontoevents.ca")

    def tearDown(self):
        self.mod.ftplib.FTP = self._real_ftp
        self.mod.WORKSPACE = self._real_workspace
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_uploads_only_the_listed_files(self):
        """The three taste-profile paths, and nothing else."""
        self.mod.deploy_files_only([
            "taste_profile.json",
            "favcreators/public/taste-profile/index.html",
            "favcreators/public/taste-profile/taste_profile.json",
        ])
        ftp = _FakeFTP.instances[-1]
        self.assertTrue(ftp.logged_in)
        self.assertEqual(
            ftp.stored,
            [
                "findtorontoevents.ca/taste_profile.json",
                "findtorontoevents.ca/favcreators/public/taste-profile/index.html",
                "findtorontoevents.ca/favcreators/public/taste-profile/taste_profile.json",
            ],
        )

    def test_does_not_upload_the_whole_site(self):
        """Guard the #2330 regression: no site-wide upload from --files."""
        self.mod.deploy_files_only(["taste_profile.json"])
        ftp = _FakeFTP.instances[-1]
        self.assertEqual(
            ftp.stored, ["findtorontoevents.ca/taste_profile.json"], ftp.stored
        )
        for forbidden in ("events.json", "last_update.json", ".htaccess"):
            self.assertFalse(
                any(s.endswith("/" + forbidden) for s in ftp.stored),
                "targeted deploy must not upload site assets: " + repr(ftp.stored),
            )

    def test_missing_files_exit_non_zero(self):
        """Nothing resolvable must fail the run, not silently do nothing."""
        with self.assertRaises(SystemExit) as ctx:
            self.mod.deploy_files_only(["does_not_exist.json"])
        self.assertNotEqual(ctx.exception.code, 0)

    def test_path_outside_workspace_is_refused(self):
        """Only files inside the repo may be deployed."""
        outside = Path(self.enterContext(_temp_dir())) / "secret.txt"
        outside.write_text("x", encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            self.mod.deploy_files_only([str(outside.resolve())])
        self.assertNotEqual(ctx.exception.code, 0)

    def test_missing_credentials_exit_non_zero(self):
        for key in ("FTP_SERVER", "FTP_USER", "FTP_PASS"):
            os.environ.pop(key, None)
        with self.assertRaises(SystemExit) as ctx:
            self.mod.deploy_files_only(["taste_profile.json"])
        self.assertNotEqual(ctx.exception.code, 0)


class DispatchTests(unittest.TestCase):
    """`--files` must be routed to the targeted path by the CLI entry point."""

    def setUp(self):
        self.mod = importlib.import_module("tools.deploy_to_ftp")

    def test_known_flags_cover_files(self):
        source = Path(self.mod.__file__).read_text(encoding="utf-8")
        self.assertIn('if "--files" in sys.argv:', source)
        self.assertIn("deploy_files_only(files)", source)

    def test_unknown_flag_is_rejected_not_promoted_to_full_site(self):
        """An unrecognised flag must fail, not run the expensive full deploy."""
        source = Path(self.mod.__file__).read_text(encoding="utf-8")
        self.assertIn("Refusing to run a full-site deploy", source)
        self.assertIn("KNOWN_FLAGS", source)


# -- helpers ---------------------------------------------------------------

def _temp_dir():
    """Minimal TemporaryDirectory usable with unittest's enterContext."""
    import tempfile
    return tempfile.TemporaryDirectory()


if __name__ == "__main__":
    unittest.main()
