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
    counts = d["counts"]
    # internal consistency: the counts must describe the rows they were built
    # from, never a remembered number. The registry is regenerated whenever the
    # input snapshots change, so today's totals are not an invariant.
    assert counts["total_rows"] == len(d["rows"])
    assert sum(counts["by_source_group"].values()) == counts["total_rows"], (
        sum(counts["by_source_group"].values()), counts["total_rows"])
    assert sum(counts["by_verdict"].values()) == counts["total_rows"]
    # one named counter per single-source group: each must agree with the group
    # it counts (a counter that drifts from its group is the defect this guards)
    for name, group in (("ledger_tested_cells", "audit3_ledger"),
                        ("agent_tab_rows", "agent_tabs"),
                        ("registered_forward_rows", "registered_forward"),
                        ("edge_rounds_rows", "edge_rounds")):
        assert counts[name] == counts["by_source_group"].get(group, 0), (
            name, counts[name], group, counts["by_source_group"].get(group))
    # dated live-lab snapshot: one row per trial the live lab ran that the
    # 2026-12-15 inputs do not carry. Snapshot rows keep their own source_group
    # when one is set (the H116-H119 collision groups), so live_lab_rows may be
    # larger than the live_lab group; it can never be smaller.
    live = [r for r in d["rows"] if r.get("source_group") == "live_lab"]
    assert counts["by_source_group"].get("live_lab", 0) == len(live)
    assert len(live) <= counts["live_lab_rows"] <= counts["total_rows"], (
        len(live), counts["live_lab_rows"], counts["total_rows"])
    # warn-only staleness guard: stale rows are a subset of the ingested live-lab rows
    assert 0 <= counts["stale_live_lab_rows"] <= counts["live_lab_rows"], (
        counts["stale_live_lab_rows"], counts["live_lab_rows"])
    for r in live:
        assert r["verdict"] in allow, r["verdict"]
        assert r["n"] and r["dsr"] and r["source"]
    # builder defect (ii): hypothesis_id and note are carried through, so the
    # H116-H119 ID-collision note reaches the registry
    assert all(r.get("hypothesis_id") for r in live)
    assert all(r.get("note") for r in live)
    by_id = {}
    for r in d["rows"]:
        if r.get("hypothesis_id"):
            by_id.setdefault(r["hypothesis_id"], r)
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
    assert sum(nums) == counts["total_rows"], (sum(nums), counts["total_rows"])
    assert "live_lab" in m.group(1)
    assert "Live-lab trials" in md


def _load_builder():
    """Import tools/trial_registry_build.py by path (it is a script, not a package)."""
    import importlib.util
    p = os.path.join(ROOT, "tools", "trial_registry_build.py")
    spec = importlib.util.spec_from_file_location("trial_registry_build", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_empty_edge_snapshot_warns_instead_of_crashing():
    """An empty edge-rounds snapshot must warn, not crash: max() on no rows needs a default.

    Edge-rounds rows are 0 and, since there is no edge date to compare against, every
    live-lab row from a dated snapshot is reported stale (warn only: nothing dropped).
    """
    import shutil, tempfile
    b = _load_builder()
    inp = os.path.join(ROOT, "docs", "trial_registry_inputs")
    with tempfile.TemporaryDirectory() as tmp:
        for fn in os.listdir(inp):
            if fn.startswith("live_lab_trials_"):
                shutil.copy(os.path.join(inp, fn), tmp)
        for fn in ("agent_tab_hypotheses_2026-12-15.json", "registered_forward_2026-12-15.json"):
            shutil.copy(os.path.join(inp, fn), tmp)
        open(os.path.join(tmp, "edge_rounds_registry_2026-12-15.jsonl"), "w").close()
        old = b.INP
        b.INP = tmp
        try:
            rows, counts, L, stale_info = b.load_rows()
        finally:
            b.INP = old
    assert counts["edge_rounds_rows"] == 0, counts
    assert stale_info["edge_ts"] == "" and stale_info["edge_max"] == 0, stale_info
    assert counts["stale_live_lab_rows"] == counts["live_lab_rows"], counts
    assert not [r for r in rows if r["source_group"] == "edge_rounds"]


if __name__ == "__main__":
    test_rows_have_fields_and_taxonomy()
    test_empty_edge_snapshot_warns_instead_of_crashing()
    print("PASS trial registry invariants")
