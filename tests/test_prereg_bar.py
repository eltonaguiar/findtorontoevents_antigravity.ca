#!/usr/bin/env python3
"""The forward-test bar comes from the registry's declared denominator, never from rows.

The defect these pin: tools/hub_prereg_forward.py -- the producer of
docs/strategy_hub/prereg_forward.json, and through it of the hub page -- counted the
test rows in the payload for each family's Bonferroni denominator. z_fade has FIVE
filed trials (bonferroni_t = 2.58); four of them are live rows and the fifth,
KYT-05R, is a superseded re-registration that still counts
(counts_in_bonferroni_denominator: true). A row count reads 4 and publishes
bonferroni_t = 2.50, so every z_fade row that filed 2.24 reads "need 2.50" where the
runner enforces 2.58 -- a bar that loosens by 0.08 with nothing red.

Cases
  A bonferroni      -- prereg_bar.bonferroni_t is the same function as the lab's
  B registry        -- the denominator IS multiple_testing.family_trials: z_fade 5
                       (bonferroni 2.58, bar 2.87), kyt_breakout 4 (2.50, bar 3.02)
  C not row count   -- the live row count (4) is not the denominator and 2.50 is
                       never published for z_fade
  D unknown family  -- a registry without family_trials.z_fade publishes UNKNOWN with
                       a reason, not 2.50
  E unknown block   -- a registry without multiple_testing publishes UNKNOWN and says
                       the block is absent
  F KYT-05R counted -- the retired trial is in the denominator (4 live + 1 retired = 5)
                       and dropping it moves the bar to 2.50 where a reader can see it
  G policy          -- a denominator smaller than its rows, or a larger one with no
                       retired trial named, is an error rather than a quiet edit
  H renderer e2e    -- main() on the real registry (prices stubbed) writes family_bars,
                       per-row gates 2.58/2.87/3.02 and a caveat stating the trials
  I unknown exit    -- main() on a registry missing z_fade's denominator writes
                       UNKNOWN and exits non-zero
  J page panel      -- strategy_hub.prereg_panel prints "need UNKNOWN", never 0.00
  K banned values   -- no reader-visible block prints 2.24 (or 0.00) as a bar

Runs standalone (python tests/test_prereg_bar.py) and under pytest.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import shutil
from unittest import mock

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import prereg_bar as pb  # noqa: E402
import hub_prereg_forward as hpf  # noqa: E402
import hub_variation_lab as lab  # noqa: E402
import strategy_hub as hub  # noqa: E402

KPR = os.path.join(ROOT, "docs", "strategy_hub", "kyt_preregistrations.json")


def _registry():
    with open(KPR, encoding="utf-8") as fh:
        return json.load(fh)


def _rows(reg, family):
    return [t for t in reg.get("tests") or [] if t.get("family") == family]


def _bars(reg):
    p = tempfile.mkdtemp(prefix="bar_reg_")
    path = os.path.join(p, "kyt_preregistrations.json")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(reg, fh, indent=1)
    return path


def _bars_frame(days=600):
    """Synthetic daily bars with volume: enough warm-up for ATR14/BB20/DC55/vol20."""
    idx = pd.bdate_range("2018-01-01", periods=days)
    t = np.arange(days, dtype=float)
    close = 100.0 + 9.0 * np.sin(2.0 * np.pi * t / 37.0) + 0.03 * t
    return pd.DataFrame({"Open": close, "High": close * 1.012, "Low": close * 0.988,
                         "Close": close, "Volume": 1_000_000.0}, index=idx)


def _stub_fetch(*_a, **_k):
    return _bars_frame()


def _run_main(registry_path, out_path, cache_dir):
    argv = ["hub_prereg_forward.py", "--defs", registry_path, "--out", out_path,
            "--cache", cache_dir]
    with mock.patch.object(sys, "argv", argv), \
            mock.patch.object(hpf, "fetch", _stub_fetch), \
            mock.patch.object(hpf.vixfade, "fetch", _stub_fetch):
        return hpf.main()


def _published(registry=None):
    """Run the renderer on the real registry with stub prices; return its document."""
    reg = registry if registry is not None else _registry()
    d = tempfile.mkdtemp(prefix="bar_run_")
    try:
        out = os.path.join(d, "prereg_forward.json")
        rc = _run_main(_bars(reg), out, os.path.join(d, "cache"))
        with open(out, encoding="utf-8") as fh:
            doc = json.load(fh)
        return rc, doc
    finally:
        shutil.rmtree(d, ignore_errors=True)


# --------------------------------------------------------------------------
# A
# --------------------------------------------------------------------------
def test_bonferroni_is_the_labs_own_function():
    for k in list(range(1, 60)) + [146, 200]:
        assert pb.bonferroni_t(k) == lab.bonferroni_t(k), k
    assert (pb.bonferroni_t(4), pb.bonferroni_t(5), pb.bonferroni_t(12)) == (2.50, 2.58, 2.87)


# --------------------------------------------------------------------------
# B
# --------------------------------------------------------------------------
def test_denominator_is_declared_in_the_registry():
    reg = _registry()
    declared = reg["multiple_testing"]["family_trials"]
    assert pb.family_trials(reg) == declared
    assert (declared["z_fade"], declared["kyt_breakout"]) == (5, 4)

    bars = pb.family_bars(reg)
    zf, kb = bars["z_fade"], bars["kyt_breakout"]
    assert (zf["status"], zf["trials"], zf["bonferroni"], zf["filed"], zf["bar"]) == \
        ("OK", 5, 2.58, 2.87, 2.87), zf
    assert (kb["status"], kb["trials"], kb["bonferroni"], kb["filed"], kb["bar"]) == \
        ("OK", 4, 2.50, 3.02, 3.02), kb


# --------------------------------------------------------------------------
# C
# --------------------------------------------------------------------------
def test_the_row_count_is_not_the_denominator():
    reg = _registry()
    rows = _rows(reg, "z_fade")
    row_count = len(rows)
    assert row_count == 4, row_count            # KYT-05 pulled; KYT-05R retired
    assert pb.bonferroni_t(row_count) == 2.50   # what the defect published

    bars = pb.family_bars(reg)["z_fade"]
    assert bars["trials"] == 5 != row_count
    assert bars["bonferroni"] == 2.58 != pb.bonferroni_t(row_count)
    # and the row-level gate the runner enforces is the registry's floor, not 2.50
    for t in rows:
        hurdle, why = pb.test_bar(t, pb.family_bars(reg))
        assert why is None
        assert hurdle is not None and hurdle != 2.50, (t.get("id"), hurdle)


# --------------------------------------------------------------------------
# D
# --------------------------------------------------------------------------
def test_missing_family_entry_is_unknown_not_a_row_count():
    reg = copy.deepcopy(_registry())
    del reg["multiple_testing"]["family_trials"]["z_fade"]
    bars = pb.family_bars(reg)["z_fade"]
    assert bars["status"] == pb.UNKNOWN, bars
    assert bars["bar"] is None and bars["trials"] is None, bars
    assert bars["reason"] == "multiple_testing.family_trials.z_fade absent from registry", bars
    assert pb.unknown_families(reg["tests"], pb.family_bars(reg)) == \
        [("z_fade", "multiple_testing.family_trials.z_fade absent from registry")]
    # every z_fade row is uncomputable, and nothing substitutes the row count
    for t in _rows(reg, "z_fade"):
        hurdle, why = pb.test_bar(t, pb.family_bars(reg))
        assert hurdle is None and why, (t.get("id"), hurdle, why)
    assert pb.bar_text("z_fade", bars) == (
        "z_fade UNKNOWN - multiple_testing.family_trials.z_fade absent from registry")


# --------------------------------------------------------------------------
# E
# --------------------------------------------------------------------------
def test_missing_multiple_testing_block_is_unknown_with_reason():
    reg = copy.deepcopy(_registry())
    reg.pop("multiple_testing", None)
    bars = pb.family_bars(reg)
    assert {f: r["status"] for f, r in bars.items()} == {"z_fade": pb.UNKNOWN,
                                                         "kyt_breakout": pb.UNKNOWN}, bars
    assert bars["z_fade"]["reason"] == "multiple_testing block absent from registry"
    warnings = pb.policy_warnings(reg)
    assert any("no multiple_testing block" in w for w in warnings), warnings


# --------------------------------------------------------------------------
# F
# --------------------------------------------------------------------------
def test_kyt_05r_stays_counted_and_the_move_is_visible():
    reg = _registry()
    sup = {e.get("id"): e for e in reg.get("superseded_entries") or []}
    assert "KYT-05R" in sup, "the re-registration fell out of superseded_entries"
    assert sup["KYT-05R"].get("counts_in_bonferroni_denominator") is True, sup["KYT-05R"]
    assert "KYT-05R" not in [t.get("id") for t in reg["tests"]]
    assert pb.policy_warnings(reg) == [], pb.policy_warnings(reg)

    live = len(_rows(reg, "z_fade"))
    retired = [r for r, f in (reg["multiple_testing"].get("retired_trials_counted") or {}).items()
               if f == "z_fade" and r not in {t.get("id") for t in reg["tests"]}]
    assert live + len(retired) == pb.family_trials(reg)["z_fade"] == 5

    # Declaring 4 trials is a decision the registry can make -- and then the bar MOVES,
    # in the sentence a reader sees, instead of the denominator quietly shrinking.
    four = copy.deepcopy(reg)
    four["multiple_testing"]["family_trials"]["z_fade"] = 4
    rec = pb.family_bars(four)["z_fade"]
    assert (rec["trials"], rec["bonferroni"], rec["bar"]) == (4, 2.50, 2.87), rec
    assert "z_fade 2.87 at 4 filed trials - bonferroni_t(4) 2.50" in pb.bar_text("z_fade", rec)
    assert "at 5 filed trials" in pb.bar_text("z_fade", pb.family_bars(reg)["z_fade"])


# --------------------------------------------------------------------------
# G
# --------------------------------------------------------------------------
def test_denominator_must_reconcile_with_the_registrys_own_rows():
    reg = _registry()
    small = copy.deepcopy(reg)
    small["multiple_testing"]["family_trials"]["z_fade"] = 3     # < 4 live rows
    assert any("smaller than the rows it covers" in w
               for w in pb.policy_warnings(small)), pb.policy_warnings(small)

    unexplained = copy.deepcopy(reg)
    unexplained["multiple_testing"].pop("retired_trials_counted", None)
    assert any("name the retired trial" in w
               for w in pb.policy_warnings(unexplained)), pb.policy_warnings(unexplained)

    orphan = copy.deepcopy(reg)
    orphan["multiple_testing"]["family_trials"]["ghost_family"] = 2
    assert any("ghost_family" in w and "no test rows" in w
               for w in pb.policy_warnings(orphan)), pb.policy_warnings(orphan)


# --------------------------------------------------------------------------
# H
# --------------------------------------------------------------------------
def test_renderer_publishes_the_registrys_bars():
    rc, doc = _published()
    assert rc == 0, "a registry that states its denominators must not fail the run"
    fams = doc["family_bars"]
    assert (fams["z_fade"]["trials"], fams["z_fade"]["bar"]) == (5, 2.87), fams["z_fade"]
    assert (fams["kyt_breakout"]["trials"], fams["kyt_breakout"]["bar"]) == (4, 3.02), \
        fams["kyt_breakout"]

    gates = {t["id"]: t["gate"] for t in doc["tests"]}
    assert gates["PR-2026-12-03-01"]["t_min"] == 2.58, gates["PR-2026-12-03-01"]
    assert gates["PR-2026-12-03-02"]["t_min"] == 2.58
    assert gates["KYT-05"]["t_min"] == 2.58
    assert gates["KYT-06"]["t_min"] == 2.87
    for kid in ("KYT-01", "KYT-02", "KYT-03", "KYT-04"):
        assert gates[kid]["t_min"] == 3.02, (kid, gates[kid])
    for tid, gate in gates.items():
        assert gate["bar_status"] == "OK", (tid, gate)

    caveat = [c for c in doc["caveats"] if "Bonferroni-corrected within each family" in c]
    assert len(caveat) == 1, doc["caveats"]
    assert "z_fade 2.87 at 5 filed trials - bonferroni_t(5) 2.58" in caveat[0], caveat[0]
    assert "kyt_breakout 3.02 at 4 filed trials - bonferroni_t(4) 2.50" in caveat[0], caveat[0]
    assert "2.24" not in caveat[0], "the filed 2.24 is not a published bar"


# --------------------------------------------------------------------------
# I
# --------------------------------------------------------------------------
def test_missing_denominator_exits_nonzero_and_publishes_unknown():
    reg = copy.deepcopy(_registry())
    del reg["multiple_testing"]["family_trials"]["z_fade"]
    rc, doc = _published(reg)
    assert rc != 0, "an UNKNOWN bar exited 0"
    assert doc["family_bars"]["z_fade"]["status"] == pb.UNKNOWN, doc["family_bars"]["z_fade"]
    assert doc["family_bars"]["z_fade"]["bar"] is None

    for t in [t for t in doc["tests"] if t["family"] == "z_fade"]:
        g = t["gate"]
        assert g["t_min"] is None and g["t_min_text"] == pb.UNKNOWN, (t["id"], g)
        assert g["bar_status"] == pb.UNKNOWN
        assert t["verdict"].startswith("UNKNOWN_BAR"), (t["id"], t["verdict"])
        assert "2.50" not in json.dumps(g), (t["id"], g)
    caveat = [c for c in doc["caveats"] if "Bonferroni-corrected within each family" in c][0]
    assert "z_fade UNKNOWN - multiple_testing.family_trials.z_fade absent from registry" in caveat
    # kyt_breakout still prices (2.50 is its honest floor); z_fade must publish no number
    assert "z_fade 2.50" not in caveat and "z_fade 2.87" not in caveat, caveat


# --------------------------------------------------------------------------
# J
# --------------------------------------------------------------------------
def test_hub_panel_prints_unknown_not_zero():
    rc, doc = _published()
    d = tempfile.mkdtemp(prefix="bar_panel_")
    try:
        with open(os.path.join(d, "prereg_forward.json"), "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        shutil.copyfile(KPR, os.path.join(d, "kyt_preregistrations.json"))
        with mock.patch.object(hub, "HUB", d):
            ok_panel = hub.prereg_panel()
        assert "need 2.58" in ok_panel and "need 2.87" in ok_panel and "need 3.02" in ok_panel, \
            ok_panel[:1200]
        assert "2.24" not in ok_panel, "2.24 is back on the page as a bar"
        assert "need 0.00" not in ok_panel

        # the registry that cannot state z_fade's denominator: the page says UNKNOWN
        broken = copy.deepcopy(_registry())
        del broken["multiple_testing"]["family_trials"]["z_fade"]
        with open(os.path.join(d, "kyt_preregistrations.json"), "w", encoding="utf-8") as fh:
            json.dump(broken, fh)
        with mock.patch.object(hub, "HUB", d):
            bad_panel = hub.prereg_panel()
        assert "need UNKNOWN" in bad_panel, bad_panel[:1200]
        assert "need 0.00" not in bad_panel, "an incomputable bar rendered as a free pass"
        assert "need 2.50" not in bad_panel
    finally:
        shutil.rmtree(d, ignore_errors=True)


# --------------------------------------------------------------------------
# K
# --------------------------------------------------------------------------
def test_check_mode_gates_the_denominator_without_fetching():
    reg = _registry()
    d = tempfile.mkdtemp(prefix="bar_check_")
    try:
        real = _bars(reg)
        argv = ["hub_prereg_forward.py", "--defs", real, "--check"]
        with mock.patch.object(sys, "argv", argv):
            assert hpf.main() == 0
        broken = copy.deepcopy(reg)
        del broken["multiple_testing"]["family_trials"]["z_fade"]
        argv = ["hub_prereg_forward.py", "--defs", _bars(broken), "--check"]
        with mock.patch.object(sys, "argv", argv):
            assert hpf.main() == 1, "--check passed a registry it cannot price"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-58s %s" % (name, exc))
        except Exception as exc:                      # noqa: BLE001
            failed += 1
            print("ERR  %-58s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
