"""A pipeline step's diagnostic lines must survive the run logger's tail window.

Measured 2026-12-09: tools/strategy_hub.py printed
`price-derive: CH-A2 unpriced=1602 reason=...` about 1,200 lines before its
summary; cron_explore_strategies.run() kept only the last 20 lines, so two
review cycles read the run log as "the derivation never ran". A step that tries
and fails must look different from one that never tried.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import cron_explore_strategies as ce


def _script(tmp_path, n=40, diag_at=(3,)):
    """A script printing n numbered lines with diagnostics at the given indices."""
    lines = []
    for i in range(n):
        if i in diag_at:
            lines.append("price-derive: CH-A2 unpriced=1602 reason=skipped:nopanel:SPY=1602")
        else:
            lines.append("filler line %02d" % i)
    p = tmp_path / "step.py"
    p.write_text("\n".join("print(%r)" % ln for ln in lines) + "\n", encoding="utf-8")
    return p


def test_midrun_diagnostic_survives_tail(tmp_path, monkeypatch):
    logfile = tmp_path / "run.md"
    monkeypatch.setattr(ce, "LOG_FILE", str(logfile))
    rc = ce.run([sys.executable, str(_script(tmp_path))], "fake step", timeout=60, tail=20)
    assert rc is True
    text = logfile.read_text(encoding="utf-8")
    assert "price-derive: CH-A2 unpriced=1602" in text, text
    # the tail window still bounds ordinary output
    assert "filler line 39" in text
    assert "filler line 05" not in text


def test_tail_only_when_no_diagnostics(tmp_path, monkeypatch):
    logfile = tmp_path / "run.md"
    monkeypatch.setattr(ce, "LOG_FILE", str(logfile))
    rc = ce.run([sys.executable, str(_script(tmp_path, diag_at=()))], "fake step", timeout=60, tail=5)
    assert rc is True
    text = logfile.read_text(encoding="utf-8")
    assert "filler line 39" in text
    assert "filler line 20" not in text


def test_skip_and_warn_prefixes_forwarded(tmp_path, monkeypatch):
    logfile = tmp_path / "run.md"
    monkeypatch.setattr(ce, "LOG_FILE", str(logfile))
    p = tmp_path / "step.py"
    p.write_text(
        "lines = ['noise %d' % i for i in range(30)]\n"
        "lines[2] = 'SKIP: no futures series under data/cache/futures_roll'\n"
        "lines[4] = 'WARN: panel basis differs'\n"
        "for ln in lines: print(ln)\n",
        encoding="utf-8")
    assert ce.run([sys.executable, str(p)], "fake step", timeout=60, tail=5) is True
    text = logfile.read_text(encoding="utf-8")
    assert "SKIP: no futures series" in text
    assert "WARN: panel basis differs" in text


def test_tail_zero_keeps_everything_once(tmp_path, monkeypatch):
    logfile = tmp_path / "run.md"
    monkeypatch.setattr(ce, "LOG_FILE", str(logfile))
    assert ce.run([sys.executable, str(_script(tmp_path))], "fake step", timeout=60, tail=0) is True
    text = logfile.read_text(encoding="utf-8")
    assert text.count("price-derive: CH-A2 unpriced=1602") == 1, text
    assert "filler line 00" in text and "filler line 39" in text


def test_diagnostic_forwarding_is_bounded(tmp_path, monkeypatch):
    logfile = tmp_path / "run.md"
    monkeypatch.setattr(ce, "LOG_FILE", str(logfile))
    p = tmp_path / "step.py"
    p.write_text(
        "for i in range(ce_max + 5): print('price-derive: row-%d unpriced=100 reason=x' % i)\n"
        "for i in range(3): print('tail %d' % i)\n"
        .replace("ce_max", str(ce.DIAG_MAX_LINES)),
        encoding="utf-8")
    assert ce.run([sys.executable, str(p)], "fake step", timeout=60, tail=3) is True
    text = logfile.read_text(encoding="utf-8")
    assert text.count("price-derive: row-") == ce.DIAG_MAX_LINES
    assert "further diagnostic line(s) trimmed" in text
