import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(HERE, "audit_trail", "dashboard_generator.py")


def _src():
    with open(GEN, encoding="utf-8") as fh:
        return fh.read()


def test_imports_the_shaper():
    assert "coverage_excluded_summary" in _src()


def test_payload_carries_a_coverage_key():
    src = _src()
    # The key must appear as a payload-level literal, not only inside summary.
    assert re.search(r'^\s{8}"coverage": \{', src, re.M), \
        "no top-level coverage block in the payload literal"


def test_coverage_block_is_fed_the_auto_expired_list():
    src = _src()
    # 2026-11-27: the block used to pass `auto_expired`, a local of
    # collect_all_picks() that is not in scope at payload assembly, so every
    # build died with NameError. It now passes a cohort derived in generate().
    assert "coverage_excluded_summary(_auto_expired_cohort)" in src, \
        "coverage block is not wired to an in-scope auto_expired cohort"
    assert "coverage_excluded_summary(auto_expired)" not in src, \
        "out-of-scope `auto_expired` reference is back"


def test_auto_expired_cohort_is_built_before_the_payload():
    src = _src()
    build_at = src.index("_auto_expired_cohort = [")
    payload_at = src.index('"coverage": {')
    assert build_at < payload_at, "cohort built after payload; out of scope"
    assert "_flat_expired_rows" in src[build_at - 1200:build_at], \
        "cohort should sit next to the FLAT display cohort it is derived from"
