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
        assert row["raw_verdict"] == c["verdict"]
        assert row["verdict"] in ("PROVEN", "FORWARD", "NOT_PROVEN", "KILLED", "PARKED", "INSUFFICIENT_DATA")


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


def _data():
    return json.load(open(os.path.join(DATA, "audit4_data.json"), encoding="utf-8"))


def test_claims_table_complete():
    d = _data()
    claims = d["claims"]
    assert len(claims) >= 12
    src_files = {v["file"] for v in d["sources"].values()}
    allowed = set(d["taxonomy"]["allowed"])
    for c in claims:
        for k in ("claim", "metric", "n", "benchmark", "gate", "source_file",
                  "source_generated_at", "date", "replication", "falsifier", "label", "taxonomy"):
            assert k in c, (c.get("claim"), k)
        assert c["source_file"] in src_files
        assert c["taxonomy"] in allowed
        assert "n=" in c["metric"] or "n " in c["metric"]
        assert re.match(r"^\d{4}-\d{2}-\d{2}", c["date"])
        assert c["replication"]


def test_taxonomy_only_and_no_banned_wording():
    d = _data()
    allowed = set(d["taxonomy"]["allowed"])
    assert allowed == {"PROVEN", "FORWARD", "NOT_PROVEN", "KILLED", "PARKED", "INSUFFICIENT_DATA"}
    h = open(PAGE, encoding="utf-8").read()
    for w in ("promising", "robust"):
        assert not re.search(r"\b%s\b" % w, h, re.I), w
    # raw verdict words only inside the generated blocks (markers, not the static page body)
    gen = ""
    for key in ("MASTHEAD", "BANNER", "S02", "SECTIONS"):
        a = h.find("<!-- AUDIT4-BUILD:%s:START -->" % key)
        b = h.find("<!-- AUDIT4-BUILD:%s:END -->" % key)
        if a != -1 and b > a:
            gen += h[a:b]
    for raw in (r"\bKILL\b", r"\bWEAK\b", r"\bINSUFFICIENT_N\b", r"\bCANDIDATE\b", r"\bNOT_READY\b",
                r"PROVEN_T2"):
        assert not re.search(raw, gen), raw


def test_sources_and_data_dictionary():
    d = _data()
    for k in ("audit3_ledger", "audit_surface_truth", "intrabar_truth_by_class",
              "strategy_perf_by_class", "audit4_forward_slots", "audit4_measurement_state",
              "audit4_replications", "audit4_corrections"):
        assert d["sources"][k]["file"].endswith(".json")
        assert d["sources"][k].get("generated_at") or d["sources"][k].get("as_of")
    dd = d["data_dictionary"]
    for key in ("classes[].n", "classes[].pf", "classes[].pf_population", "classes[].dsr_excess",
                "classes[].verdict", "classes[].benchmark.alpha_pct", "claims[].gate",
                "claims[].replication", "forward_slots.slots[].n_marks",
                "masthead.denominators.classes_total"):
        assert key in dd, key
    assert d["reproduce"]["commands"] and d["reproduce"]["raw_json"]["audit4_data"].endswith("audit4_data.json")


def test_anti_slop_sections_present():
    h = open(PAGE, encoding="utf-8").read()
    for text in ("Honest denominators", "Burned window", "What this page is not",
                 "12 &mdash; CLAIMS", "13 &mdash; CORRECTIONS LOG", "14 &mdash; REPRODUCE",
                 "data-build=\"claims\"", "replication (agents)", "falsifier",
                 "exploratory", "preregistered", "raw.githubusercontent.com"):
        assert text in h, text
    assert "10 &mdash; FORWARD SLOTS" in h and "11 &mdash; MEASUREMENT STATE" in h
    assert "KILOCODE" in h and "hermes" in h


def test_page_has_no_raw_dict_repr_and_stays_small():
    # #2352: update_snapshot_dates was handed the ledger dict instead of L["generated_at"],
    # putting a 627k-char dict repr into the Sources line and /audit3 5x'}]} in the header.
    h = open(PAGE, encoding="utf-8").read()
    assert len(h) < 200000, len(h)
    assert "'schema':" not in h
    assert re.search(r"/audit3 \d{2}:\d{2}Z", h)
    assert re.search(r"<code>audit3_ledger\.json</code>\s*\(\d{4}-\d{2}-\d{2} \d{2}:\d{2}Z\)", h)


def test_qa_page_flags_dict_repr_and_size():
    import importlib.util
    spec = importlib.util.spec_from_file_location("audit4_build", os.path.join(ROOT, "tools", "audit4_build.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    h = open(PAGE, encoding="utf-8").read()
    assert mod.qa_page(h) == []
    bad = h + "\n<code>audit3_ledger.json</code> ({'schema': 'audit3.v1'})"
    assert any("dict repr" in e for e in mod.qa_page(bad))
    bad_header = re.sub(r"/audit3 \d{2}:\d{2}Z", "/audit3 5x'}]}", h, count=1)
    assert any("/audit3 HH:MMZ" in e for e in mod.qa_page(bad_header))
    big = h + "x" * (200001 - len(h))
    assert any("size ceiling" in e for e in mod.qa_page(big))
