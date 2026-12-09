"""Tests for tools/check_panel_filename_resolution.py.

The guard is a CI gate, so it needs its own evidence: it must catch the pattern
that removed FOREX's in-sample period, and must NOT fire on the comments and
docstrings that describe that pattern.
"""
<<<<<<< HEAD
=======
import os
>>>>>>> origin/main
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_panel_filename_resolution as guard  # noqa: E402


def _scan(tmp_path, source):
    p = tmp_path / "sample.py"
    p.write_text(source)
    return guard.scan_file(str(p))


def test_catches_sanitised_build(tmp_path):
    hits = _scan(tmp_path, 'p = CACHE / ("%s_1d.csv" % sym.replace("=", "_"))\n')
    assert len(hits) == 1 and hits[0][0] == 1


def test_catches_single_quote_form(tmp_path):
    hits = _scan(tmp_path, "return sym.replace('=', '_') + '_1d.csv'\n")
    assert len(hits) == 1


def test_ignores_comment_that_names_the_files(tmp_path):
    src = ('# EURUSD=X_1d.csv is the long one, EURUSD_X_1d.csv the short one\n'
           'p = panel_file(sym)\n')
    assert _scan(tmp_path, src) == []


def test_ignores_docstring_prose(tmp_path):
    src = ('"""Covers the bug: "%s_1d.csv" % sym.replace("=", "_") read 2021+."""\n'
           "p = panel_file(sym)\n")
    assert _scan(tmp_path, src) == []


def test_resolver_call_is_clean(tmp_path):
    src = "p = panel_file(sym, CACHE)\nif not p:\n    raise FileNotFoundError(sym)\n"
    assert _scan(tmp_path, src) == []


def test_inline_marker_exempts_with_reason(tmp_path):
    src = ('p = panel_file(sym) or CACHE / ("%s_1d.csv" % sym.replace("=", "_"))  '
           "# panel-filename-ok: fallback only\n")
    hits = _scan(tmp_path, src)
    assert len(hits) == 1 and hits[0][2] == "fallback only"


def test_marker_on_preceding_line_exempts(tmp_path):
    src = ('safe = sym.replace("=", "_")   # panel-filename-ok: write target only\n'
           'p = CACHE / ("%s_1d.csv" % safe)\n')
    hits = _scan(tmp_path, src)
    assert len(hits) == 1 and hits[0][2] == "write target only"


def test_allowlist_parses_reasons():
    allow = guard.allowlist()
    assert "tools/panel_paths.py" in allow
    assert "resolver" in allow["tools/panel_paths.py"].lower()
    for path, why in allow.items():
        assert (ROOT / path).exists(), path
        assert why.strip(), "allowlist entry without a reason: %s" % path


def test_repository_is_clean():
    """The real tree must pass - that is exactly what CI runs."""
    assert guard.main.__name__ == "main"
    violations = []
    allow = guard.allowlist()
    for path in guard.py_files(guard.DEFAULT_ROOTS):
<<<<<<< HEAD
        rel = str(Path(path).relative_to(ROOT)) if str(path).startswith(str(ROOT)) else path
=======
        # Always report (and match) repo-relative POSIX paths: the allowlist is written
        # that way, and a Windows checkout would otherwise produce tools\\panel_paths.py,
        # never match its entry, and fail every exempted file.
        rel = os.path.relpath(str(path), str(ROOT)).replace(os.sep, "/")
>>>>>>> origin/main
        for lineno, line, reason in guard.scan_file(path):
            if not reason and rel not in allow:
                violations.append("%s:%d %s" % (rel, lineno, line[:80]))
    assert violations == []
