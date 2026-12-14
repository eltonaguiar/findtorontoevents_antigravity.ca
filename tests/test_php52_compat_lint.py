"""Tests for tools/php52_compat_lint.py — the PHP 5.2 gate for the 50webs trees."""

import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import php52_compat_lint as lint  # noqa: E402


def _write(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body)
    return p


def test_flags_http_response_code(tmp_path):
    f = _write(tmp_path, "a.php", "<?php\nhttp_response_code(403);\n")
    file = lint.check_file(f)
    assert [x["rule"] for x in file] == ["http-response-code"]


def test_allows_guarded_http_response_code(tmp_path):
    body = (
        "<?php\n"
        "if (function_exists('http_response_code')) { http_response_code(403); }\n"
        "header('HTTP/1.1 403 Forbidden');\n"
    )
    f = _write(tmp_path, "b.php", body)
    assert lint.check_file(f) == []


def test_ignores_comments(tmp_path):
    f = _write(tmp_path, "c.php", "<?php\n// no ?? operator and no [1,2] here\n/* http_response_code(403) */\n")
    assert lint.check_file(f) == []


def test_flags_null_coalesce_and_short_array(tmp_path):
    f = _write(tmp_path, "d.php", "<?php\n$x = $a ?? 1;\n$y = ['a' => 1];\n")
    rules = {x["rule"] for x in lint.check_file(f)}
    assert {"null-coalesce", "short-array"} <= rules


def test_php52_allow_escape_hatch(tmp_path):
    f = _write(tmp_path, "e.php", "<?php\n$x = $a ?? 1; // php52-allow: legacy\n")
    assert lint.check_file(f) == []


def test_clean_file_passes(tmp_path):
    f = _write(tmp_path, "f.php", "<?php\n$y = array('a' => 1);\nif (isset($a)) { $x = $a; }\n")
    assert lint.check_file(f) == []


def test_movieshows_trees_are_clean():
    """MOVIESHOWS2 and MOVIESHOWS3 ship to 50webs and must stay 5.2-clean."""
    findings = []
    for root in lint.DEFAULT_ROOTS[:2]:
        for php in root.rglob("*.php"):
            findings.extend(lint.check_file(php))
    assert findings == [], findings


def test_full_repository_scan_is_clean():
    """The whole 50webs surface must pass the gate with no baseline in force."""
    assert not lint.BASELINE.exists(), "baseline must not exist: the trees are clean"
    assert lint.main([]) == 0


def test_strings_are_not_code(tmp_path):
    """Markdown bold inside a PHP string must not trip the power-operator rule."""
    f = _write(tmp_path, "g.php", "<?php\necho '**Note:** this is bold';\n")
    assert lint.check_file(f) == []


def test_baseline_suppresses_known_findings(tmp_path, monkeypatch):
    import json as _json
    base = tmp_path / "baseline.json"
    base.write_text(_json.dumps({"a.php|http-response-code": 1}))
    monkeypatch.setattr(lint, "BASELINE", base)
    monkeypatch.setattr(lint, "REPO_ROOT", tmp_path)
    _write(tmp_path, "a.php", "<?php\nhttp_response_code(403);\n")
    assert lint.main([str(tmp_path)]) == 0  # known -> allowed


def test_baseline_still_fails_on_new_finding(tmp_path, monkeypatch):
    import json as _json
    base = tmp_path / "baseline.json"
    base.write_text(_json.dumps({"a.php|http-response-code": 1}))
    monkeypatch.setattr(lint, "BASELINE", base)
    monkeypatch.setattr(lint, "REPO_ROOT", tmp_path)
    _write(tmp_path, "a.php", "<?php\nhttp_response_code(403);\nhttp_response_code(500);\n")
    assert lint.main([str(tmp_path)]) == 1  # second call is new -> fails


def test_flags_empty_short_array(tmp_path):
    """$x = [] has no element to anchor on - it reached production once (2026-11-26)."""
    f = _write(tmp_path, "h.php", "<?php\n$results = [];\nforeach ($a as $b) { $results[] = $b; }\n")
    rules = [x["rule"] for x in lint.check_file(f)]
    assert "short-array" in rules, rules


def test_exclusions_match_the_deploy_skip_list():
    """The lint's skip list and the .ca deploy's skip list must name the same files.

    Two mechanisms decide whether a file reaches the PHP 5.2 host: the deploy skips it
    and uploads a stub, and this lint stops scanning it. If they drift, either a file is
    deployed with 5.3+ syntax (parse error on the site) or a file is silently unlinted.
    """
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    wf = (root / ".github/workflows/torontoevent-deploy-live-monitor.yml").read_text()
    # the case statement listing files replaced by a 5.2-safe stub
    m = re.search(r"case \"\$filename\" in(.*?)esac", wf, re.S)
    assert m, "deploy skip case-statement not found"
    deployed_skips = set(re.findall(r"([a-z0-9_]+\.php)", m.group(1)))
    lint_skips = {Path(k).name for k in lint.NOT_DEPLOYED_TO_52}
    assert deployed_skips == lint_skips, (
        f"deploy skip list {sorted(deployed_skips)} != lint exclusions {sorted(lint_skips)}")


def test_version_gated_constants_and_php7_builtins_are_flagged(tmp_path):
    """PHP_FLOAT_MAX needs 7.2 and intdiv needs 7.0: clean syntax is not 5.2 compatibility.

    sports_value_analyze_lib.php carried PHP_FLOAT_MAX and would have fataled on the 5.2 host
    even after a perfect ?? / closure rewrite. The rule set covered functions and syntax but
    not version-gated constants, so this pins both halves.
    """
    src = tmp_path / "sample.php"
    src.write_text("<?php\nfunction f($x){ return PHP_FLOAT_MAX; }\n$y = intdiv(4, 2);\n$ok = 'fine';\n")
    rules = {f["rule"] for f in lint.check_file(src)}
    assert "version-gated-const" in rules
    assert "php7-builtin" in rules


def test_flags_short_ternary_but_not_regex_groups_or_coalesce(tmp_path):
    """?: is PHP 5.3+ and a whole-file parse error on the 5.2 host (PR #2263 class).

    The rule must fire on a real shorthand ternary in code, and stay silent for the
    lookalikes that live in regex literals: PCRE non-capturing groups (?:...) and
    https?:, which the string/comment stripper blanks out before matching.
    """
    f = _write(tmp_path, "st.php", (
        "<?php\n"
        "$err = ($stmt->error ?: $conn->error);\n"
        "$fallback = $a ?? $b;\n"
        "$ns = $obj?->prop;\n"
        "$pat = '/<meta[^>]+(?:content|name)/i';\n"
        "if (preg_match('#^https?://#', $u)) { $ok = 1; }\n"
        "// no short ternary ?: here\n"
    ))
    rules = [x["rule"] for x in lint.check_file(f)]
    assert rules.count("short-ternary") == 1, rules
    assert "null-coalesce" in rules, rules
    assert "nullsafe" in rules, rules


def test_flags_version_gated_mysqli_methods(tmp_path):
    """mysqli::begin_transaction() is 5.5+ - the call that 500'd every streamer batch (#2264/#2270).

    A method call parses like ordinary code, so the rule set skipped it; on the 5.2.17
    host it is "Call to undefined method mysqli::begin_transaction()", a zero-byte 500.
    commit()/rollback() are 5.0+ and must stay clean, and a mention inside a string is
    not code.
    """
    f = _write(tmp_path, "mt.php", (
        "<?php\n"
        "$conn->begin_transaction();\n"
        "$conn->savepoint('sp1');\n"
        "$conn->release_savepoint('sp1');\n"
        "$conn->commit();\n"
        "$conn->rollback();\n"
        "$msg = 'no ->begin_transaction() inside a string';\n"
    ))
    rules = [x["rule"] for x in lint.check_file(f)]
    assert rules == ["mysqli-begin-transaction", "mysqli-savepoint", "mysqli-release-savepoint"], rules


def test_flags_stmt_get_result_but_not_store_result(tmp_path):
    """mysqli_stmt::get_result() needs mysqlnd (5.3+) - the next 5.2 fatal after begin_transaction (#2272).

    store_result()/bind_result()/fetch()/free_result() are the 5.2-safe replacement and
    must stay clean; a mention inside a string is not code.
    """
    f = _write(tmp_path, "gr.php", (
        "<?php\n"
        "$r = $stmt->get_result();\n"
        "$stmt->store_result();\n"
        "$stmt->bind_result($a, $b);\n"
        "$stmt->fetch();\n"
        "$stmt->free_result();\n"
        "$msg = 'no ->get_result() inside a string';\n"
    ))
    rules = [x["rule"] for x in lint.check_file(f)]
    assert rules == ["mysqli-stmt-get-result"], rules


def test_flags_throwable_catch_but_not_exception(tmp_path):
    """catch (Throwable) is 7.0+; on 5.2 the catch never matches Exception and the error escapes."""
    f = _write(tmp_path, "tc.php", (
        "<?php\n"
        "try { do_it(); } catch (Throwable $e) { echo $e->getMessage(); }\n"
        "try { do_it(); } catch (Exception $e) { echo $e->getMessage(); }\n"
    ))
    rules = [x["rule"] for x in lint.check_file(f)]
    assert rules.count("throwable-catch") == 1, rules
