"""Regression tests for the two db-sync acceptance items of 2026-12-24.

Why these exist
---------------
The oversized-table guard refuses a table by its catalogue size before dumping it,
but the catalogue is an InnoDB estimate that under-reads badly on this host
(``at_filter_log``: 131.3 MB catalogued, 196.9 MB of dump text; another table
catalogues 5.4 MB with 4637 estimated rows while holding 44556). So the guard's
byte ceiling and the export's real cost are different quantities, and the next
ceiling has to be chosen from measured seconds per table rather than argument.
The export step therefore prints ``<db>.<table>: N.N MB SQL in N.Ns`` for every
table it lands at 1 MB or more.

A declined table also used to be invisible in the one place a reader looks: the
Summary table said ``N/8 exported cleanly`` even when a database had lost a
table, because ``exported`` counts databases. The headline now names the loss.

These tests execute the workflow's real Python blocks against a stubbed
``urllib.request.urlopen`` (export) and a status file (summary); no network,
credentials or host is involved.
"""
from __future__ import annotations

import base64
import contextlib
import gzip
import io
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request

from tests.test_db_sync_export_budget import (
    TABLES,
    _Resp,
    _bash,
    _dump_dir,
    _export_code,
    _export_step,
    _workflow_text,
)

BIG = "a" * (2 * 1024 * 1024)   # one table over the 1 MB print threshold
SMALL = "x"                       # every other table stays under it


def _run_export(tmp_path, monkeypatch):
    """Run the export block; only ``ejaguiar1_stocks.h1`` exceeds 1 MB."""
    big = (TABLES["ejaguiar1_stocks"][0],)

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        name = q["db"][0]
        table = q.get("table", ["<list>"])[0]
        if name == "__ping__":
            return _Resp(json.dumps({"ping": True}).encode())
        if table != "<list>":
            body = (BIG if table in big else SMALL).encode()
            return _Resp(json.dumps({"dumps": {
                f"{name}.{table}": base64.b64encode(gzip.compress(body)).decode()
            }}).encode())
        return _Resp(json.dumps({
            "dumps": {name: [{"name": t} for t in TABLES[name]]},
            "errors": [],
        }).encode())

    def fake_run(argv, *a, **kw):
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.setenv("EXPORT_MAX_WORKERS", "1")
    monkeypatch.setenv("FTP_HOST", "ftp.example.invalid")
    monkeypatch.setenv("FTP_USER", "fake-user")
    monkeypatch.setenv("FTP_PASS", "fake-pass")
    runner = (tmp_path / "export_runner.php").as_posix()
    lftp_script = (tmp_path / "lftp_src_heal.script").as_posix()
    (tmp_path / "export_runner.php").write_text("<?php // runner\n")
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
        with contextlib.redirect_stdout(out):
            exec(compile(code, "export_step", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    return out.getvalue(), exit_code


def test_each_landed_multi_megabyte_table_prints_its_own_dump_seconds(tmp_path, monkeypatch):
    """The next byte ceiling must come from measured seconds, not from the estimate."""
    text, exit_code = _run_export(tmp_path, monkeypatch)
    assert exit_code == 0, text
    timed = re.findall(r"(\S+\.\S+): (\d+\.\d) MB SQL in (\d+\.\d)s", text)
    assert [t[0] for t in timed] == ["ejaguiar1_stocks." + TABLES["ejaguiar1_stocks"][0]], (
        f"expected exactly the one table at or above 1 MB, got {timed}\n{text}")
    assert timed[0][1] == "2.0", timed


def _summary_code() -> str:
    """The Summary step's PYEOF2 block, dedented out of the YAML literal."""
    text = _workflow_text()
    start = text.index("- name: Summary")
    body = text[text.index("python3 - <<'PYEOF2'", start):]
    body = body[body.index("\n") + 1:]
    lines = []
    for line in body.splitlines():
        if line.strip() == "PYEOF2":
            break
        lines.append(line[10:] if line.startswith(" " * 10) else line.strip())
    return "\n".join(lines)


def _run_summary(tmp_path, payload):
    p = tmp_path / "db_sync_status.json"
    p.write_text(json.dumps(payload))
    code = _summary_code().replace("/tmp/db_sync_status.json", p.as_posix())
    out = io.StringIO()
    exit_code = 0
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(code, "summary", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    return out.getvalue(), exit_code


def test_a_declined_table_is_named_in_the_headline(tmp_path):
    """``exported`` counts databases, so without this the loss is only in the warnings."""
    text, exit_code = _run_summary(tmp_path, {
        "exported": 8, "total": 8, "errors": [],
        "declined": ["stocks.bt_backtest_trades: runner refused: too large"],
    })
    assert exit_code == 0, text
    assert "8/8 exported cleanly, 1 oversized table(s) declined" in text, text
    assert "::warning::db-sync oversized table" in text, text


def test_a_clean_run_headline_is_unchanged(tmp_path):
    text, exit_code = _run_summary(tmp_path, {
        "exported": 8, "total": 8, "errors": [], "declined": []})
    assert exit_code == 0, text
    assert "| **Databases** | 8/8 exported cleanly |" in text, text
    assert "declined" not in text, text
