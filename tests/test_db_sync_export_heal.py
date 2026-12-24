"""Regression tests for the mid-run 404 heal in db-sync-to-mirror's export step.

Why this file exists
--------------------
Run 51650070462 (2026-12-24) exported six of eight databases. The host served the
export script normally until 19:22:14Z, answered 500 for about two minutes, and then
returned 404 with a 992-byte Apache "Object not found!" body - the static page for a
file that is not there, not PHP running and failing. Nothing in this workflow removes
``db_export_tmp.php`` before the Cleanup step, which runs after Import, and no other
scheduled workflow of this repo deletes that path (census over the runner ``_diag``
logs of that day). The deployed file simply went away mid-run, and the export had no
way to put it back: it still held the exact bytes it uploaded at
``/tmp/export_runner.php``.

The cost was concrete. ``ejaguiar1_tvmoviestrailers`` lost its whole database, and
stocks' deferred re-run could not list its tables, so the run ended 6/8 with a stock
dump it never refreshed.

These tests pin the narrow fix:
  * a 404 on the LIST call redeploys the script from the bytes already on disk and
    re-asks the listing, so the database still exports in the same run;
  * a 5xx never redeploys (re-uploading does not fix a host refusing to run PHP);
  * the heal is capped, so a docroot that keeps dropping the file cannot become an
    upload loop;
  * with healing disabled nothing is uploaded and the database is reported failed.

They execute the workflow's real Python block against a stubbed
``urllib.request.urlopen`` and a stubbed ``lftp`` subprocess, so no network,
credentials or FTP host is involved.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from tests.test_db_sync_export_budget import (
    TABLES,
    _Resp,
    _bash,
    _dump_dir,
    _export_code,
    _export_step,
    _workflow_text,
)

EXPORT_STEP = "Export databases from findtorontoevents.ca"


def _export_step_section() -> str:
    """The export step's YAML header, up to its python heredoc."""
    text = _workflow_text()
    start = text.index(f"- name: {EXPORT_STEP}")
    return text[start:text.index("python3 - <<'PYEOF'", start)]


def test_export_step_can_reach_the_source_host_to_redeploy():
    """Without these secrets the heal would be dead code."""
    section = _export_step_section()
    assert "FTP_HOST: ${{ secrets.FTP_HOST }}" in section, (
        "the export step cannot redeploy the script: no FTP_HOST in its env"
    )
    # FTP_HOST pairs with the 50webs secrets; FTP_USER/FTP_PASS belong to FTP_SERVER
    # and answer 530 against this host (run 46796945037).
    assert "FTP_USER: ${{ secrets.FTP_USERNAME_50WEBS }}" in section, section
    assert "FTP_PASS: ${{ secrets.FTP_PASSWORD_50WEBS }}" in section, section


def test_heal_only_fires_on_404():
    """A 5xx is the host refusing to run PHP; re-uploading the file cannot help."""
    m = re.search(r"if listing is None and getattr\(err, 'code', None\) == (\d+)",
                  _export_code())
    assert m, "the export step no longer gates the redeploy on an HTTP status"
    assert m.group(1) == "404", f"heal gated on {m.group(1)}, expected 404"


def _run(tmp_path, monkeypatch, *, refuse=None, down_at=(), down_after_requests=None,
         redeploy_works=True, heal_enabled=None, heal_max=None, heal_cooldown_s=None,
         ping_attempts="1"):
    """Execute the export block against a docroot that may have lost the script.

    ``refuse`` maps a database to a non-404 LIST status it always answers (the 5xx
    case). ``down_at`` names a database whose LIST finds the deployed file already
    gone. ``down_after_requests`` drops the file after that many table requests were
    served - the shape of run 51650070462, healthy at first and then dead.
    ``redeploy_works`` decides whether the fake ``lftp`` restores the file, i.e.
    whether the host serves the uploaded bytes again.
    """
    refuse = refuse or {}
    pending = set(down_at)
    deployed = [True]
    served = [0]
    dropped = [False]
    lftp_calls: list[list[str]] = []

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        name = q["db"][0]
        table = q.get("table", ["<list>"])[0]
        if name == "__ping__":
            if deployed[0]:
                return _Resp(json.dumps({"ping": True}).encode())
            raise urllib.error.HTTPError(url, 404, "Not Found", {},
                                         io.BytesIO(b"<html>Object not found!</html>"))
        if table != "<list>":
            served[0] += 1
            body = f"INSERT INTO {table} VALUES (1);\n".encode()
            if (down_after_requests is not None and not dropped[0]
                    and served[0] >= down_after_requests):
                # The docroot went away mid-run: the table that just answered is the
                # last one this run may serve.
                dropped[0] = True
                deployed[0] = False
            return _Resp(json.dumps(
                {"dumps": {name + "." + table:
                           base64.b64encode(gzip.compress(body)).decode()}}
            ).encode())
        # A LIST: the deployed file may already be gone at this point.
        if name in pending:
            pending.discard(name)
            deployed[0] = False
        if name in refuse:
            raise urllib.error.HTTPError(url, refuse[name], "Refused", {}, None)
        if not deployed[0]:
            raise urllib.error.HTTPError(url, 404, "Not Found", {},
                                         io.BytesIO(b"Object not found!"))
        return _Resp(json.dumps(
            {"dumps": {name: [{"name": t} for t in TABLES[name]]}, "errors": []}
        ).encode())

    def fake_run(argv, *a, **kw):
        assert argv[0] == "lftp", argv
        lftp_calls.append(list(argv))
        script = Path(argv[2]).read_text()
        assert "-o db_export_tmp.php" in script, script
        assert "cd /findtorontoevents.ca" in script, script
        if redeploy_works:
            deployed[0] = True
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.setenv("EXPORT_MAX_WORKERS", "1")
    monkeypatch.setenv("EXPORT_HEAL_PING_ATTEMPTS", ping_attempts)
    monkeypatch.setenv("EXPORT_HEAL_PING_DELAY_S", "0")
    # The step's env: without these three the heal cannot upload anything.
    monkeypatch.setenv("FTP_HOST", "ftp.example.invalid")
    monkeypatch.setenv("FTP_USER", "fake-user")
    monkeypatch.setenv("FTP_PASS", "fake-pass")
    if heal_enabled is not None:
        monkeypatch.setenv("EXPORT_HEAL_ENABLED", heal_enabled)
    if heal_max is not None:
        monkeypatch.setenv("EXPORT_HEAL_MAX", str(heal_max))
    # Wall clock, not a virtual one: two heals in the same test are milliseconds apart,
    # so the production 60 s cooldown would mask the cap these tests are checking.
    monkeypatch.setenv("EXPORT_HEAL_COOLDOWN_S",
                       "0" if heal_cooldown_s is None else str(heal_cooldown_s))

    # The block's absolute paths are rewritten under tmp_path: these tests must not
    # read or write anything a real runner owns.
    runner = (tmp_path / "export_runner.php").as_posix()
    lftp_script = (tmp_path / "lftp_src_heal.script").as_posix()
    (tmp_path / "export_runner.php").write_text("<?php // runner\n")

    # The step's real shell preamble runs first, with the REAL subprocess.run; the
    # fake only exists for the python block below.
    preamble = _export_step().replace("/tmp/db_sync", _dump_dir(tmp_path))
    subprocess.run([_bash(), "-euo", "pipefail", "-c", preamble], check=True,
                   cwd=tmp_path, capture_output=True, text=True)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(time, "sleep", lambda s: None)

    code = (_export_code()
            .replace("/tmp/db_sync", _dump_dir(tmp_path))
            .replace("/tmp/export_runner.php", runner)
            .replace("/tmp/lftp_src_heal.script", lftp_script))
    out = io.StringIO()
    exit_code = 0
    try:
        import contextlib
        with contextlib.redirect_stdout(out):
            exec(compile(code, "export_step", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    # The lftp script carries the password; the runner is reused between jobs, so the
    # step must have removed it whatever the upload did.
    assert not Path(lftp_script).exists(), "the lftp script with the password was left on disk"
    return out.getvalue(), exit_code, lftp_calls, deployed


def _dumps(tmp_path) -> dict[str, str]:
    return {p.stem: p.read_text() for p in (tmp_path / "db_sync").glob("*.b64gz")}


def test_list_404_redeploys_and_the_database_still_exports(tmp_path, monkeypatch):
    """tvmoviestrailers was lost outright to exactly this: a 404 on its table list."""
    text, exit_code, lftp_calls, _ = _run(
        tmp_path, monkeypatch, down_at={"ejaguiar1_tvmoviestrailers"})
    assert exit_code == 0, text
    assert len(lftp_calls) == 1, f"expected one redeploy, got {len(lftp_calls)}: {text}"
    assert "table list answered 404" in text, text
    assert "redeploying from" in text, text
    assert "serves again" in text, text
    assert "Total exported: 8/8" in text, text
    assert "ejaguiar1_tvmoviestrailers" in _dumps(tmp_path), text


def test_a_mid_run_404_is_recovered_for_the_remaining_databases(tmp_path, monkeypatch):
    """The docroot went away mid-run: the export heals and finishes the queue.

    This is run 51650070462's shape - the first databases exported, then every
    later request answered the 404 body until the run ended at 6/8.
    """
    text, exit_code, lftp_calls, _ = _run(
        tmp_path, monkeypatch, down_after_requests=5)
    assert exit_code == 0, text
    assert len(lftp_calls) == 1, f"expected one redeploy, got {len(lftp_calls)}: {text}"
    assert "table list answered 404" in text, text
    # Healed once and kept going: no database may be reported as unlistable.
    assert "table list failed" not in text, text
    assert "Total exported: 8/8" in text, text


def test_a_5xx_never_redeploys(tmp_path, monkeypatch):
    """500/503 is the host refusing to run PHP. Uploading the file again cannot fix it."""
    text, exit_code, lftp_calls, _ = _run(
        tmp_path, monkeypatch, refuse={"ejaguiar1_tvmoviestrailers": 503})
    assert lftp_calls == [], f"redeployed on a 5xx: {text}"
    assert "table list failed" in text, text
    assert "Total exported: 7/8" in text, text
    assert exit_code == 0, text


def test_a_failed_redeploy_is_reported_and_capped(tmp_path, monkeypatch):
    """A docroot that keeps dropping the file must not become an upload loop.

    The upload itself succeeds here; the host just never serves the file again, and
    the 404 body cannot tell that apart from a wrong path. The cap must hold, and it
    counts ATTEMPTS rather than successes for exactly this shape.
    """
    text, exit_code, lftp_calls, _ = _run(
        tmp_path, monkeypatch, down_at={"ejaguiar1_tvmoviestrailers"}, heal_max=1,
        redeploy_works=False)
    assert len(lftp_calls) == 1, f"cap was not honoured: {len(lftp_calls)} uploads\n{text}"
    assert "never answered ping=true" in text, text
    assert "already tried 1x this run" in text, text
    assert "Total exported: 7/8" in text, text
    assert exit_code == 0, text


def test_healing_can_be_turned_off(tmp_path, monkeypatch):
    """EXPORT_HEAL_ENABLED=0 keeps the old behaviour, for a host that must not be written."""
    text, exit_code, lftp_calls, _ = _run(
        tmp_path, monkeypatch, down_at={"ejaguiar1_tvmoviestrailers"}, heal_enabled="0")
    assert lftp_calls == [], text
    assert "healing disabled" in text, text
    assert "ejaguiar1_tvmoviestrailers: table list failed" in text, text
    assert "Total exported: 7/8" in text, text
