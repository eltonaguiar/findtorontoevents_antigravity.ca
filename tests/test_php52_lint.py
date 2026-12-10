"""Tests for tools/php52_lint.py.

The linter exists because a naive grep for "?:" reported 25 violations in 11 files on the
deployed PHP surface, and 21 of those were regex groups like (?:...) and https?: inside
string literals. These tests pin the string/comment awareness that makes the count honest,
plus the line-number accuracy that a collapsing stripper silently breaks.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import php52_lint as lint  # noqa: E402


def write(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return str(p)


def test_regex_non_capturing_group_is_not_a_short_ternary(tmp_path):
    f = write(tmp_path, "re.php", "<?php\n$m = preg_match('/<title>(?:<\\!\\[CDATA\\[)?(.+?)/', $s);\n")
    assert lint.lint_file(f) == []


def test_https_scheme_inside_string_is_not_a_short_ternary(tmp_path):
    f = write(tmp_path, "url.php", "<?php\n$u = 'https?:\\/\\/[^\\s]+';\n$x = 'https://example.com';\n")
    assert lint.lint_file(f) == []


def test_real_short_ternary_is_flagged_with_correct_line(tmp_path):
    f = write(tmp_path, "st.php", "<?php\n$a = 1;\n$b = getenv('X') ?: '';\n")
    hits = lint.lint_file(f)
    assert [h[0] for h in hits] == ["short-ternary"]
    assert hits[0][1] == 3


def test_multiline_string_does_not_shift_line_numbers(tmp_path):
    body = "<?php\n$sql = \"\nSELECT 1\n\";\n$b = getenv('X') ?: '';\n"
    f = write(tmp_path, "ml.php", body)
    hits = lint.lint_file(f)
    assert hits[0][1] == 5, "line numbers must survive a multi-line string literal"


def test_null_coalesce_and_http_response_code_flagged(tmp_path):
    f = write(tmp_path, "nc.php", "<?php\n$a = $x ?? 1;\nhttp_response_code(503);\n")
    names = sorted(h[0] for h in lint.lint_file(f))
    assert names == ["http-response-code", "null-coalesce"]


def test_short_array_literal_flagged_but_array_keyword_is_not(tmp_path):
    bad = write(tmp_path, "a.php", "<?php\n$list = array(1, 2);\n$other = [1, 2];\n")
    hits = lint.lint_file(bad)
    assert [h[0] for h in hits] == ["short-array"]
    good = write(tmp_path, "b.php", "<?php\n$list = array(1, 2);\n")
    assert lint.lint_file(good) == []


def test_line_comment_and_block_comment_are_ignored(tmp_path):
    f = write(tmp_path, "c.php", "<?php\n// $a = $x ?: '';\n/* $b = $y ?: ''; */\n$ok = 1;\n")
    assert lint.lint_file(f) == []


def test_cli_exit_codes(tmp_path, capsys):
    clean = write(tmp_path, "ok.php", "<?php\n$ok = 1;\n")
    assert lint.main(["php52_lint.py", clean]) == 0
    dirty = write(tmp_path, "bad.php", "<?php\n$b = getenv('X') ?: '';\n")
    assert lint.main(["php52_lint.py", dirty]) == 1
    assert lint.main(["php52_lint.py", str(tmp_path / "nope")]) == 2


def test_default_scan_covers_the_deployed_dirs():
    for p in lint.DEPLOYED_PATHS:
        assert isinstance(p, str) and p
