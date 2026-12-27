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


# --- builder behaviour on pinned inputs (these fail on the pre-fix builder) -----------------
# Every test below copies the real inputs to a tmp tree and points the builder there, so it
# exercises the same bytes as a rebuild without touching docs/TRIAL_REGISTRY.*.
import shutil

INPUTS = os.path.join(ROOT, "docs", "trial_registry_inputs")
EDGE = "edge_rounds_registry_2026-12-15.jsonl"
SUMMARY = "edge_rounds_summary_2026-12-15.json"


def point_at_tmp(mod, tmp_path):
    inp = tmp_path / "inp"
    shutil.copytree(INPUTS, inp)
    docs = tmp_path / "docs"
    docs.mkdir()
    mod.INP = str(inp)
    mod.LEDGER = str(inp / "audit3_ledger_2026-12-15.json")
    mod.OUT_JSON = str(docs / "TRIAL_REGISTRY.json")
    mod.OUT_MD = str(docs / "TRIAL_REGISTRY.md")
    return inp


def md_family_n(md, family):
    # the edge section row is | family | variants | rounds | N | verdicts | dates |
    for line in md.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 6 and cells[0] == family:
            return int(cells[3])
    raise AssertionError("family %r not found in the markdown edge table" % family)


def test_empty_edge_snapshot_warns_instead_of_crashing(tmp_path):
    """An empty edge-rounds snapshot must warn, not crash: max() on no rows needs a default.

    Edge-rounds rows are 0 and there is no edge date to compare against, so staleness is
    UNDETERMINABLE: every live-lab row is reported as undated (warn only: nothing dropped),
    never as "0 stale" and never as stale-by-default (merge with the undeterminable-staleness
    fix: 0 KNOWN stale is not the same as 0 checked).
    """
    b = _load_builder()
    inp = point_at_tmp(b, tmp_path)
    open(inp / EDGE, "w").close()
    # load_rows returns the summary too on this branch; the position of counts/stale_info is unchanged
    res = b.load_rows()
    rows, counts, stale_info = res[0], res[1], res[3]
    assert counts["edge_rounds_rows"] == 0, counts
    assert stale_info["edge_ts"] == "" and stale_info["edge_max"] == 0, stale_info
    assert counts["undated_live_lab_rows"] == counts["live_lab_rows"], counts
    assert counts["stale_live_lab_rows"] == 0, counts   # 0 KNOWN stale, not 0 checked
    assert not [r for r in rows if r["source_group"] == "edge_rounds"]


def test_missing_family_counter_warns_and_keeps_last_value(tmp_path, capsys):
    """A round snapshot without trials_total must not reset the family N to 0.

    On the pre-fix builder this family renders N = 0 with no warning: the absent counter
    silently understates multiplicity, always in the flattering direction.
    """
    mod = _load_builder()
    inp = point_at_tmp(mod, tmp_path)
    p = inp / EDGE
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    last = {}
    for r in rows:
        last[r["family"]] = r          # chain order: the last row per family wins
    family = max(last, key=lambda f: int(last[f].get("trials_total") or 0))
    expected = int(last[family]["trials_total"])
    assert expected > 0
    last[family].pop("trials_total")
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    assert mod.main([]) == 0
    err = capsys.readouterr().err
    assert "WARN" in err and family in err and "keeping the last known" in err, err
    assert md_family_n(open(mod.OUT_MD, encoding="utf-8").read(), family) == expected


def test_corrupt_edge_summary_fails_before_any_output(tmp_path, capsys):
    """A corrupt edge-rounds summary must fail the build with the file named, and write nothing.

    On the pre-fix builder the summary was read after the JSON was written, so the build died
    with a raw JSONDecodeError after overwriting docs/TRIAL_REGISTRY.json (leaving the MD stale).
    """
    mod = _load_builder()
    inp = point_at_tmp(mod, tmp_path)
    with open(mod.OUT_JSON, "w", encoding="utf-8") as fh:
        fh.write("sentinel json\n")
    (inp / SUMMARY).write_text('{"rows": 835, "chain_valid": true, "trials_rep', encoding="utf-8")

    assert mod.main([]) == 2
    assert open(mod.OUT_JSON, encoding="utf-8").read() == "sentinel json\n"
    assert not os.path.exists(mod.OUT_MD)
    assert SUMMARY in capsys.readouterr().err


def test_corrupt_edge_summary_fails_check_too(tmp_path):
    """--check returns before the markdown, so on the pre-fix builder it exits 0 on a corrupt summary."""
    mod = _load_builder()
    inp = point_at_tmp(mod, tmp_path)
    (inp / SUMMARY).write_text("not json", encoding="utf-8")
    assert mod.main(["--check"]) == 2


def test_missing_edge_summary_fails_check(tmp_path):
    """A missing summary is a missing input, not a silent skip (--check exited 0 on the pre-fix builder)."""
    mod = _load_builder()
    inp = point_at_tmp(mod, tmp_path)
    os.remove(inp / SUMMARY)
    assert mod.main(["--check"]) == 2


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


# --- --check must compare the COMMITTED registry with a fresh rebuild (fail on main) -----

def _built(tmp_path):
    """Run a real build into tmp, returning (mod, inp, out_json path) with out.json written."""
    mod, inp = _builder(tmp_path)
    assert mod.main([]) == 0
    return mod, inp, tmp_path / "out.json"


def test_check_passes_when_committed_matches_rebuild(tmp_path, capsys):
    """--check on a matching committed file exits 0 (generated_at_utc is the only ignored field)."""
    mod, _, out_json = _built(tmp_path)
    doc = json.loads(out_json.read_text(encoding="utf-8"))
    doc["generated_at_utc"] = "1999-01-01T00:00:00Z"     # timestamp only: not drift
    out_json.write_text(json.dumps(doc), encoding="utf-8")
    capsys.readouterr()
    assert mod.main(["--check"]) == 0
    assert "matches a fresh rebuild" in capsys.readouterr().out


def test_check_fails_when_committed_registry_is_placeholder(tmp_path, capsys):
    """--check exited 0 with the committed registry replaced by {"rows": 0}; it must fail now."""
    mod, _, out_json = _built(tmp_path)
    out_json.write_text('{"rows": 0}', encoding="utf-8")
    capsys.readouterr()
    assert mod.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert "DRIFT" in err and out_json.name in err
    assert "missing from committed registry" in err and "counts" in err
    assert "rows: committed=0 rebuilt=" in err


def test_check_fails_when_one_row_drifts(tmp_path, capsys):
    """A single edited row in the committed registry must be named by index, exit 1, write nothing."""
    mod, _, out_json = _built(tmp_path)
    doc = json.loads(out_json.read_text(encoding="utf-8"))
    original = doc["rows"][0]["verdict"]
    doc["rows"][0]["verdict"] = "PROVEN" if original != "PROVEN" else "KILLED"
    out_json.write_text(json.dumps(doc), encoding="utf-8")
    before = out_json.read_text(encoding="utf-8")
    capsys.readouterr()
    assert mod.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert "DRIFT" in err and "rows[0]" in err
    assert out_json.read_text(encoding="utf-8") == before     # --check never writes


def test_check_fails_when_count_drifts(tmp_path, capsys):
    """A stale summary count (all rows intact) is drift too."""
    mod, _, out_json = _built(tmp_path)
    doc = json.loads(out_json.read_text(encoding="utf-8"))
    doc["counts"]["total_rows"] = len(doc["rows"]) + 1
    out_json.write_text(json.dumps(doc), encoding="utf-8")
    capsys.readouterr()
    assert mod.main(["--check"]) == 1
    err = capsys.readouterr().err
    assert "DRIFT" in err and "counts.total_rows" in err


def test_check_fails_on_missing_or_corrupt_committed_registry(tmp_path, capsys):
    """A missing or unreadable committed file is an error naming the file, exit 2."""
    mod, _, out_json = _built(tmp_path)
    out_json.write_text("not json", encoding="utf-8")
    capsys.readouterr()
    assert mod.main(["--check"]) == 2
    err = capsys.readouterr().err
    assert "CHECK FAIL" in err and out_json.name in err and "cannot read" in err
    out_json.unlink()
    capsys.readouterr()
    assert mod.main(["--check"]) == 2
    assert "CHECK FAIL" in capsys.readouterr().err


def test_edge_max_warning_uses_family_n_not_row_max(tmp_path, capsys):
    """edge_max must be the largest FAMILY N (last row per family), not max() over every row.

    An earlier cumulative snapshot that carries a higher counter than its family's last row
    (a restatement / correction) made the old max() print a larger number than the family table.
    """
    mod, inp = _builder(tmp_path)
    p = inp / "edge_rounds_registry_2026-12-15.jsonl"
    er = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    # inflate the FIRST snapshot row only: its family's last row still has the real counter
    er[0]["trials_total"] = 9999
    p.write_text("".join(json.dumps(e) + "\n" for e in er), encoding="utf-8")
    last = {}
    for e in er:
        last[e["family"]] = int(e.get("trials_total") or 0)
    expected = max(last.values())
    assert expected != 9999
    assert mod.main([]) == 0
    err = capsys.readouterr().err
    assert "WARN" in err and "not in the multiplicity denominator" in err
    assert "edge max family N %d" % expected in err
    assert "9999" not in err
    md = (tmp_path / "out.md").read_text(encoding="utf-8")
    assert "max family N %d" % expected in md and "9999" not in md
    out = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    # the family table and the warning agree on the same number
    assert "| %s |" % max(last, key=lambda f: last[f]) in md


def test_every_raw_verdict_is_explicitly_mapped():
    """No row may reach the taxonomy through the silent NOT_PROVEN fallback in tax()."""
    mod = _load_builder()
    raw = sorted({str(r.get("raw_verdict")).upper() for r in d["rows"]
                  if r.get("raw_verdict") is not None})
    unmapped = [w for w in raw if w not in mod.MAP]
    assert not unmapped, unmapped
    # a 4/4 backtest PASS is not PROVEN (nothing is promoted); only an explicit
    # PROVEN/PROVEN_T2 source verdict is.
    assert mod.tax("PASS") == "NOT_PROVEN"
    assert mod.tax("PROVEN_T2") == "PROVEN"
