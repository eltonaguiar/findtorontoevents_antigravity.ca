#!/usr/bin/env python3
"""R6 registry invariants: canonical taxonomy only; every row has agent/hypothesis/family/N/DSR/verdict/source.

Also the two residual builder holes: an empty edge ts must WARN (undeterminable staleness, never a
silent 0) and a snapshot without a "rows" key must name its file instead of raising KeyError.
"""
import importlib.util, json, os, shutil, sys
import pytest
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

    Edge-rounds rows are 0 and there is no edge date to compare against, so staleness is
    UNDETERMINABLE: every live-lab row is reported as undated (warn only: nothing dropped),
    never as "0 stale" and never as stale-by-default (merge with the undeterminable-staleness
    fix: 0 KNOWN stale is not the same as 0 checked).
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
    assert counts["undated_live_lab_rows"] == counts["live_lab_rows"], counts
    assert counts["stale_live_lab_rows"] == 0, counts   # 0 KNOWN stale, not 0 checked
    assert not [r for r in rows if r["source_group"] == "edge_rounds"]


if __name__ == "__main__":
    test_rows_have_fields_and_taxonomy()
    test_empty_edge_snapshot_warns_instead_of_crashing()
    print("PASS trial registry invariants")


# --- the two residual builder holes (fail on main, pass on the fix) -------------------

def _builder(tmp_path):
    """The builder loaded from the repo, with its inputs copied to a temp dir."""
    spec = importlib.util.spec_from_file_location(
        "trial_registry_build_under_test", os.path.join(ROOT, "tools", "trial_registry_build.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    inp = tmp_path / "inputs"
    shutil.copytree(mod.INP, inp)
    mod.INP = str(inp)
    mod.OUT_JSON = str(tmp_path / "out.json")
    mod.OUT_MD = str(tmp_path / "out.md")
    return mod, inp


def _snapshot_rows(inp):
    return {f.name: json.loads(f.read_text(encoding="utf-8"))["rows"]
            for f in sorted(inp.glob("live_lab_trials_*.json"))}


def test_empty_edge_ts_warns_instead_of_reporting_zero_stale(tmp_path, capsys):
    """With rows present but every ts empty, staleness is UNDETERMINABLE: warn, never print 0."""
    mod, inp = _builder(tmp_path)
    p = inp / "edge_rounds_registry_2026-12-15.jsonl"
    lines = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    for e in lines:
        e["ts"] = ""
    p.write_text("".join(json.dumps(e) + "\n" for e in lines), encoding="utf-8")
    expected = sum(len(rs) for rs in _snapshot_rows(inp).values())
    assert expected > 0
    assert mod.main([]) == 0          # warn only: never exit 1
    err = capsys.readouterr().err
    assert "WARN" in err
    assert "no edge-round ts" in err and "cannot be checked for staleness" in err
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out["counts"]["undated_live_lab_rows"] == expected
    assert out["counts"]["stale_live_lab_rows"] == 0   # 0 KNOWN stale, not 0 checked
    assert out["counts"]["live_lab_rows"] == expected
    md = (tmp_path / "out.md").read_text(encoding="utf-8")
    assert "UNDETERMINABLE" in md


@pytest.mark.parametrize("fn", [
    "live_lab_trials_2026-12-26_ext_H234-H248.json",   # LL["rows"]
    "agent_tab_hypotheses_2026-12-15.json",            # A["rows"]
    "registered_forward_2026-12-15.json",              # G["rows"]
])
def test_missing_rows_key_is_a_clear_error_naming_the_file(tmp_path, capsys, fn):
    """Valid JSON without a rows key: one clear line naming the file, no bare KeyError."""
    mod, inp = _builder(tmp_path)
    (inp / fn).write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as ei:
        mod.main([])
    msg = str(ei.value)
    assert msg.startswith("ERROR:") and fn in msg and '"rows"' in msg
    assert "Traceback" not in capsys.readouterr().err
    assert not (tmp_path / "out.json").exists()


def test_full_input_warns_and_counts_every_newer_snapshot(tmp_path, capsys):
    """Pinned inputs: every live-lab snapshot dated after the edge ts is counted in the WARN."""
    mod, inp = _builder(tmp_path)
    edge_date = max((json.loads(l).get("ts") or "")[:10]
                    for l in (inp / "edge_rounds_registry_2026-12-15.jsonl")
                    .read_text(encoding="utf-8").splitlines() if l.strip())
    expected = 0
    n_files = 0
    for f in sorted(inp.glob("live_lab_trials_*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        if (doc.get("as_of") or "")[:10] > edge_date:
            expected += len(doc["rows"])
            n_files += 1
    assert mod.main([]) == 0
    err = capsys.readouterr().err
    assert "WARN" in err and "not in the multiplicity denominator" in err
    assert "%d live-lab snapshot(s), %d rows" % (n_files, expected) in err
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out["counts"]["stale_live_lab_rows"] == expected
    assert out["counts"]["undated_live_lab_rows"] == 0


# --- the remaining silent-pass paths (fail on main, pass on the fix) -----------------

def test_ledger_without_cells_is_a_clear_error_naming_the_file(tmp_path, capsys):
    """L.get("cells", []) silently dropped every ledger row (905 rows, exit 0, no notice)."""
    mod, inp = _builder(tmp_path)
    p = inp / "audit3_ledger_2026-12-15.json"
    mod.LEDGER = str(p)          # the builder computes LEDGER at import; point it at the copy
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc.pop("cells")
    p.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(SystemExit) as ei:
        mod.main([])
    msg = str(ei.value)
    assert msg.startswith("ERROR:") and p.name in msg and '"cells"' in msg
    assert "Traceback" not in capsys.readouterr().err
    assert not (tmp_path / "out.json").exists()


def test_missing_ledger_snapshot_names_the_live_fallback(tmp_path, capsys):
    """A missing dated ledger snapshot fell back to the live ledger with no notice anywhere."""
    mod, inp = _builder(tmp_path)
    (inp / "audit3_ledger_2026-12-15.json").unlink()
    mod.LEDGER_SNAPSHOT = str(inp / "audit3_ledger_2026-12-15.json")
    live = tmp_path / "audit3_ledger.json"
    live.write_text(json.dumps({"generated_at": "2026-12-24T00:00:00Z", "cells": []}), encoding="utf-8")
    mod.LEDGER_LIVE = str(live)
    mod.LEDGER = mod.LEDGER_SNAPSHOT if os.path.exists(mod.LEDGER_SNAPSHOT) else mod.LEDGER_LIVE
    assert mod.main([]) == 0
    err = capsys.readouterr().err
    assert "INFO: ledger input" in err
    assert "audit3_ledger.json" in err and "LIVE" in err and "audit3_ledger_2026-12-15.json" in err
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out["inputs"]["audit3_ledger.json"]["dated_snapshot"] is False
    assert out["inputs"]["audit3_ledger.json"]["path"] == "audit3_ledger.json"


def test_snapshot_without_as_of_is_named_in_the_warn(tmp_path, capsys):
    """No as_of: rows were ingested but never compared, and the file was never mentioned."""
    mod, inp = _builder(tmp_path)
    p = inp / "live_lab_trials_2026-12-26_ext_H213.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc.pop("as_of")
    p.write_text(json.dumps(doc), encoding="utf-8")
    assert mod.main([]) == 0
    err = capsys.readouterr().err
    assert "WARN" in err and p.name in err and "no as_of" in err
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out["counts"]["undated_live_lab_rows"] == len(doc["rows"])


def test_two_snapshots_with_the_same_date_warn(tmp_path, capsys):
    """Two snapshots dated the same day: both ingested, nothing said about it."""
    mod, inp = _builder(tmp_path)
    src = inp / "live_lab_trials_2026-12-26_ext_H213.json"
    copy = inp / "live_lab_trials_2026-12-26_ext_H213_copy.json"
    shutil.copy(src, copy)
    assert mod.main([]) == 0
    err = capsys.readouterr().err
    assert "WARN" in err and "more than one live-lab snapshot" in err
    assert src.name in err and copy.name in err
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert out["counts"]["duplicate_date_extra_rows"] == 1
