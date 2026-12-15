"""QA for tools/audit4_build.py -> audit_dashboard/data/audit4_data.json + audit_dashboard/audit4.html.

Read-only: runs the builder with --check (no writes) and inspects the committed outputs.
"""
import json
import math
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "audit_dashboard", "data")
PAGE = os.path.join(ROOT, "audit_dashboard", "audit4.html")


def _run_check():
    return subprocess.run([sys.executable, os.path.join(ROOT, "tools", "audit4_build.py"), "--check"],
                          capture_output=True, text=True, cwd=ROOT)


def test_builder_check_exits_zero():
    r = _run_check()
    assert r.returncode == 0, r.stdout + r.stderr


def test_audit4_data_rows_and_fields():
    d = json.load(open(os.path.join(DATA, "audit4_data.json"), encoding="utf-8"))
    assert d["schema"] == "audit4.data.v1"
    rows = d["classes"]
    assert len(rows) == 10
    for r in rows:
        for k in ("n", "pf", "pf_population", "dsr_excess", "verdict", "benchmark"):
            assert k in r, (r.get("class"), k)
        assert r["pf_population"] in (None, "audit3", "intrabar", "policy_clean")
        assert set(r["populations"]) == {"audit3", "intrabar", "policy_clean"}
    by = {r["class"]: r for r in rows}
    # numbers are read from audit3_ledger.json, not hard-coded
    led = json.load(open(os.path.join(DATA, "audit3_ledger.json"), encoding="utf-8"))
    for c in led["classes"]:
        row = by[c["asset_class"]]
        assert row["pf_population"] == "audit3"
        assert row["n"] == c["n"] and row["pf"] == c["pf"]
        assert row["dsr_excess"] == c.get("dsr_local")
        assert row["verdict"] == c["verdict"]


def test_no_non_finite_floats():
    d = json.load(open(os.path.join(DATA, "audit4_data.json"), encoding="utf-8"))

    def walk(o):
        if isinstance(o, float):
            assert not (math.isnan(o) or math.isinf(o))
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(d)


def test_page_guards_sections_and_links():
    h = open(PAGE, encoding="utf-8").read()
    for marker in ("The Challenger Ledger", "0 proven", "<table"):
        assert marker in h, marker
    assert not re.search(r">inf<|NaN", h)
    assert h.count("<script") == h.count("</script>")
    for key in ("BANNER", "S02", "SECTIONS"):
        assert "<!-- AUDIT4-BUILD:%s:START -->" % key in h
        assert "<!-- AUDIT4-BUILD:%s:END -->" % key in h
    for text in ("10 &mdash; FORWARD SLOTS", "11 &mdash; MEASUREMENT STATE",
                 "DSR on excess returns", "etf_xsmom", "crypto_funding_carry",
                 "Per-Asset-Class Plan Tracker", "Marginal-Profit Plan",
                 "95% CI"):
        assert text in h, text
    assert "R1" in h and "R6" in h
