#!/usr/bin/env python3
"""R6 registry invariants: canonical taxonomy only; every row has agent/hypothesis/family/N/DSR/verdict/source."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
d = json.load(open(os.path.join(ROOT, "docs", "TRIAL_REGISTRY.json"), encoding="utf-8"))


def test_rows_have_fields_and_taxonomy():
    allow = set(d["taxonomy"])
    for r in d["rows"]:
        for k in ("agent", "hypothesis", "family", "n", "dsr", "verdict", "source"):
            assert k in r and str(r[k]).strip(), (k, r)
        assert r["verdict"] in allow, r["verdict"]
    assert d["counts"]["total_rows"] == len(d["rows"])
    assert d["counts"]["ledger_tested_cells"] == 65
    assert d["counts"]["edge_rounds_rows"] == 835
    # dated live-lab snapshot: one row per trial the live lab ran that the
    # 2026-12-15 inputs do not carry (H116-H121, plus H122 and the H123
    # correction trial).
    assert d["counts"]["live_lab_rows"] == 8
    assert d["counts"]["by_source_group"]["live_lab"] == 4
    live = [r for r in d["rows"] if r.get("source_group") == "live_lab"]
    assert len(live) == 4
    for r in live:
        assert r["verdict"] in allow, r["verdict"]
        assert r["n"] and r["dsr"] and r["source"]
    # builder defect (ii): hypothesis_id and note are carried through, so the
    # H116-H119 ID-collision note reaches the registry
    assert all(r.get("hypothesis_id") for r in live)
    assert all(r.get("note") for r in live)
    by_id = {r.get("hypothesis_id"): r for r in d["rows"] if r.get("hypothesis_id")}
    collided = [by_id[h] for h in ("H116", "H117", "H118", "H119")]
    assert all("collide" in (r.get("note") or "").lower() for r in collided), [r.get("note") for r in collided]
    # H122 carries a correction_note (collapsed arms); H123 is the correction trial
    assert "collapse" in (by_id["H122"].get("correction_note") or "").lower()
    assert "correction" in (by_id["H123"].get("correction_note") or "").lower()
    # builder defect (i): the Counts table in TRIAL_REGISTRY.md sums to the real total
    md = open(os.path.join(ROOT, "docs", "TRIAL_REGISTRY.md"), encoding="utf-8").read()
    import re
    m = re.search(r"\| source group \| rows \|(.*?)\| \*\*total\*\*", md, re.S)
    assert m, "Counts table not found"
    nums = [int(x) for x in re.findall(r"\| [^|]+ \| (\d+) \|", m.group(1))]
    assert sum(nums) == d["counts"]["total_rows"], (sum(nums), d["counts"]["total_rows"])
    assert "live_lab" in m.group(1)
    assert "Live-lab trials" in md


if __name__ == "__main__":
    test_rows_have_fields_and_taxonomy()
    print("PASS trial registry invariants")
