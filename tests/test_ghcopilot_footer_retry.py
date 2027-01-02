"""Regression: the GHCOPILOT monitor's footer edit survives a half-uploaded index.

Run 52472787172 (2026-12-29 07:26Z) failed with
`ValueError("Live audit body boundary not found; refusing footer edit")`:
deploy() read the live audit/index.html while another deploy was rewriting it
and got a file with no closing tag. The footer check is idempotent, so a short
re-read is the fix; this test drives deploy() against a fake FTP that serves a
truncated file first.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
MONITOR = REPO_ROOT / "tools" / "ghcopilot_paper_monitor.py"


@pytest.fixture(scope="module")
def monitor():
    spec = importlib.util.spec_from_file_location("ghcopilot_paper_monitor", MONITOR)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class FakeFTP:
    def __init__(self, reads):
        self.reads = list(reads)
        self.stored = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, *a):
        pass

    def prot_p(self):
        pass

    def storbinary(self, cmd, buf):
        self.stored[cmd] = buf.read()

    def retrbinary(self, cmd, callback):
        callback(self.reads.pop(0))


def _run(monitor, monkeypatch, reads):
    ftp = FakeFTP(reads)
    monkeypatch.setattr(monitor, "FTP_TLS", lambda *a, **k: ftp)
    monkeypatch.setenv("FTP_USER", "u")
    monkeypatch.setenv("FTP_PASS", "p")
    state = Path("state.json")
    monkeypatch.setattr(Path, "read_bytes", lambda self: b"{}", raising=True)
    monitor.deploy(state, link_footer=True)
    return ftp


def test_truncated_read_is_retried(monitor, monkeypatch):
    truncated = b"<html><body><p>half upload"
    complete = b"<html><body><p>ok</p></body></html>"
    ftp = _run(monitor, monkeypatch, [truncated, complete])

    stored = ftp.stored["STOR /findtorontoevents.ca/audit/index.html"]
    assert b'id="ghcopilot-paper-footer"' in stored
    assert stored.index(b"ghcopilot-paper-footer") < stored.rindex(b"</body>")


def test_footer_already_present_is_left_alone(monitor, monkeypatch):
    with_footer = b'<html><body><nav id="ghcopilot-paper-footer"></nav></body></html>'
    ftp = _run(monitor, monkeypatch, [with_footer])
    assert "STOR /findtorontoevents.ca/audit/index.html" not in ftp.stored


def test_gives_up_after_three_bad_reads(monitor, monkeypatch):
    bad = b"<html><body>no closing tag"
    with pytest.raises(ValueError, match="after 3 reads"):
        _run(monitor, monkeypatch, [bad, bad, bad])
