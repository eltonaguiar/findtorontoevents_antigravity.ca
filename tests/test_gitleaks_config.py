"""Guard the .gitleaks.toml suppression config (#1993).

gitleaks v8 decodes a single top-level ``[allowlist]`` table. A top-level
``[[allowlists]]`` array is silently ignored, which made every repo-wide
suppression inert. These tests pin the config to the form gitleaks actually
honours and assert that no intended pattern was dropped.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / ".gitleaks.toml"
GITLEAKS = shutil.which("gitleaks")

# Patterns that must live in the single global [allowlist] table.
GLOBAL_REGEXES = [
    r"""\$\{\{\s*secrets\.[A-Z0-9_]+\s*\}\}""",
    r"""(?i)(?:YOUR_[A-Z0-9_]+|REPLACE_?ME|<[A-Z0-9_]+>|PLACEHOLDER|DUMMY|FAKE|EXAMPLE|CHANGEME|xxx+)""",
    r'''"(?:score|weight|threshold|factor)"\s*:\s*[0-9.]+''',
    r"""cryptoscan2026""",
]

GLOBAL_PATHS = [
    r"""tests/fixtures/""",
    r"""tests/data/""",
    r"""paper_trading/tests/fixtures/""",
    r"""docs/.*example.*""",
    r"""docs/.*sample.*""",
    r"""(?:^|/)\.env\.example$""",
    r"""config\.env\.template$""",
    r"""(?:^|/)GHACTIONS_PR_ISSUES/""",
    r"""(?:^|/)updates/.*\.md$""",
    r"""(?:^|/)reports/.*\.md$""",
    r"""(?:^|/)Kimi_Agent_AI Algorithm Prompting Guide/""",
    r"""(?:^|/)cross_aggregation/data/forward_test_results\.json$""",
    r"""(?:^|/)backtest_results/cursor_results\.json$""",
    r"""(?:^|/)alpha_engine/data/(?:traditional_portfolio_state|closed_picks)\.json$""",
    r"""(?:^|/)audit_dashboard/data/pf_portfolios\.json$""",
    r"""(?:^|/)signal_aggregator/dashboard_data\.json$""",
    r"""(?:^|/)tools/data/dsr_audit_results\.json$""",
    r"""(?:^|/)copy_trader_intel/data/.*\.json$""",
    r"""(?:^|/)tools/deflated_sharpe_results\.json$""",
    r"""(?:^|/)reports/deflated_sharpe_corrected_.*\.json$""",
    r"""(?:^|/)quan_engine/failover_system\.py$""",
    r"""(?:^|/)tools/publish_hf_findings\.py$""",
    r"""(?:^|/)tools/trading_agents_signal_sidecar\.py$""",
    r"""(?:^|/)alpha_engine/kpi_monitor\.py$""",
    r"""(?:^|/)\.ruflo/wizard\.py$""",
    r"""(?:^|/)copy_trader_intel/coinglass_scraper\.py$""",
    r""".gitleaks.toml""",
    r"""(?:^|/)\.git/""",
]

# Whole-line patterns must be rule-level on generic-api-key (regexTarget = line).
LINE_TARGETED_REGEXES = [
    r"""\$\{\{\s*secrets\.[A-Z0-9_]+\s*(?:\|\|[^}]*)?\}\}""",
    r"""^\s*(?:key|restore-keys):\s*(?:pip|pead-cache|npm|node|cargo|go)-[A-Za-z0-9._${} /-]*$""",
]


def _load_config() -> dict:
    with CONFIG_PATH.open("rb") as fh:
        return tomllib.load(fh)


def test_config_parses_and_extends_defaults():
    cfg = _load_config()
    assert cfg["extend"]["useDefault"] is True


def test_no_inert_top_level_allowlists_array():
    # The v8 bug: [[allowlists]] is not decoded. Only the singular table works.
    cfg = _load_config()
    assert "allowlists" not in cfg, "top-level [[allowlists]] is inert in gitleaks v8"
    assert isinstance(cfg.get("allowlist"), dict)


def test_global_allowlist_keeps_every_regex_and_path():
    cfg = _load_config()
    allowlist = cfg["allowlist"]
    assert allowlist["regexes"] == GLOBAL_REGEXES
    assert allowlist["paths"] == GLOBAL_PATHS
    # Default (secret) target: line-targeting these over-suppressed 98 findings.
    assert "regexTarget" not in allowlist


def test_line_targeted_patterns_are_rule_level():
    cfg = _load_config()
    rules = {rule["id"]: rule for rule in cfg.get("rules", [])}
    assert "generic-api-key" in rules
    rule_allowlists = rules["generic-api-key"]["allowlists"]
    line_entries = [a for a in rule_allowlists if a["regexTarget"] == "line"]
    assert [a["regexes"] for a in line_entries] == [[r] for r in LINE_TARGETED_REGEXES]
    secret_entries = [a for a in rule_allowlists if a["regexTarget"] == "secret"]
    # exact-value secret-targeted entries merged from #2028 must be preserved
    assert secret_entries, "secret-targeted exact-value allowlists missing"


def test_aws_fixture_value_allowlisted():
    # An earlier commit of this PR (628dd154) wrote a literal fake AWS key into
    # this file. The PR-diff scan walks every commit in the range, so that dead
    # literal is re-reported unless its exact value stays allowlisted.
    cfg = _load_config()
    rules = {rule["id"]: rule for rule in cfg.get("rules", [])}
    assert "aws-access-token" in rules
    fixture = "AK" + "IAQYLPMN5HHNGI7XK2"
    assert any(
        a.get("regexTarget", "secret") == "secret" and a["regexes"] == ["^" + fixture + "$"]
        for a in rules["aws-access-token"]["allowlists"]
    ), "synthetic aws fixture allowlist missing"


@pytest.mark.skipif(GITLEAKS is None, reason="gitleaks binary not available")
def test_synthetic_cache_key_suppressed_but_real_secret_trips(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    # Build both synthetic values from fragments: a contiguous literal here
    # self-flags the PR-diff scan, while the files written below still carry
    # the exact runtime values this test scans for.
    cache_line = ": ".join(["ke" + "y", "pip" + "-walk-forward-py311-v1"]) + "\n"
    (src / "cache.yml").write_text(cache_line, encoding="utf-8")
    # Deliberately NOT the value allowlisted for the historical PR-diff finding
    # (see test_aws_fixture_value_allowlisted): this one must still trip.
    fake_id = "AK" + "IAQYLP" + "MN5HHNGI7XK3"
    (src / "fake-aws.py").write_text(
        "aws_access_key_" + 'id = "' + fake_id + '"\n', encoding="utf-8"
    )
    report = tmp_path / "report.json"
    subprocess.run(
        [
            GITLEAKS, "dir", str(src),
            "--config", str(CONFIG_PATH),
            "--no-banner", "--redact",
            "--report-format", "json", "--report-path", str(report),
            "--exit-code", "0",
        ],
        check=True, capture_output=True, text=True,
    )
    findings = json.loads(report.read_text(encoding="utf-8") or "[]")
    pairs = {(f["RuleID"], Path(f["File"]).name) for f in findings}
    # The cache key is a non-secret and is cleared by the line-targeted allowlist.
    assert not any(rule == "generic-api-key" and name == "cache.yml" for rule, name in pairs), pairs
    # A genuinely fake AWS key still trips: the allowlist did not widen the scan.
    assert ("aws-access-token", "fake-aws.py") in pairs, pairs
