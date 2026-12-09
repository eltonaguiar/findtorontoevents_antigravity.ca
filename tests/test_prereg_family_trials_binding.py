#!/usr/bin/env python3
"""One denominator, two derivations: they must be the same number.

docs/strategy_hub/kyt_preregistrations.json declares the Bonferroni denominator per
family in multiple_testing.family_trials, and tools/hub_prereg_forward.py computes its
own from the registry's live test rows plus multiple_testing.retired_trials_counted.
Both are kept on purpose -- the declaration is what people and gates read, the
computation is the documented design -- so the only safe state is that they agree.

They agree today (z_fade 5 = 4 active + KYT-05R retired). If the retired map is dropped,
renamed or goes stale while family_trials stays 5, the renderer used to compute 4,
bonferroni_t moved 2.58 -> 2.50, and the published z_fade bar loosened by 0.08 with
nothing failing. These tests pin the refusal:

  * a scratch registry that drops retired_trials_counted fails the run loudly, and no
    output artifact is written (so nothing publishes 2.50);
  * a scratch registry whose family_trials says 4 while the computation yields 5 fails
    the same way;
  * a registry with no multiple_testing block publishes UNKNOWN and exits non-zero --
    it does not fall back to the row count, a default, or the last published bar;
  * the prereg report prints declared and computed side by side, per family.
"""
import copy
import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TOOLS = os.path.join(REPO, "tools")
for p in (REPO, TOOLS):
    if p not in sys.path:
        sys.path.insert(0, p)

import hub_prereg_forward as hpf  # noqa: E402

REGISTRY = os.path.join(REPO, "docs", "strategy_hub", "kyt_preregistrations.json")


def _registry():
    with open(REGISTRY, encoding="utf-8") as fh:
        return json.load(fh)


def _write(tmp_path, name, reg):
    fp = os.path.join(str(tmp_path), name)
    with open(fp, "w", encoding="utf-8") as fh:
        json.dump(reg, fh, indent=1)
    return fp


def _bars(days=520, period=40):
    idx = pd.bdate_range("2019-01-01", periods=days)
    t = np.arange(days, dtype=float)
    close = 100.0 + 8.0 * np.sin(2.0 * np.pi * t / period) + 0.02 * t
    return pd.DataFrame({"Open": close, "High": close * 1.01, "Low": close * 0.99,
                         "Close": close}, index=idx)


def _run(argv):
    old = sys.argv
    sys.argv = ["hub_prereg_forward.py"] + argv
    try:
        return hpf.main()
    finally:
        sys.argv = old


# ---------------------------------------------------------------- the shipped file
def test_shipped_registry_declares_what_it_computes():
    table = hpf.assert_family_trials(_registry(), where=REGISTRY)
    z = table["z_fade"]
    assert z["declared_trials"] == 5
    assert z["active_tests"] == 4
    assert z["retired_count"] == 1 and z["retired_trials"] == ["KYT-05R"]
    assert z["computed_trials"] == 5
    assert z["bonferroni"] == hpf.bonferroni_t(5) == 2.58
    assert z["status"] == "OK"
    k = table["kyt_breakout"]
    assert (k["declared_trials"], k["computed_trials"], k["bonferroni"]) == (4, 4, 2.5)
    # the published bar is the stronger of the family's Bonferroni hurdle and its own
    # filed max; KYT-06 filed 2.87, KYT-01..04 filed 3.02.
    assert z["bar"] == 2.87 and k["bar"] == 3.02


# --------------------------------------------------- acceptance: dropped retired map
def test_dropping_retired_map_fails_and_writes_nothing(tmp_path, monkeypatch):
    reg = _registry()
    reg["multiple_testing"].pop("retired_trials_counted")
    defs = _write(tmp_path, "dropped.json", reg)
    out = os.path.join(str(tmp_path), "prereg_forward.json")

    def _never(*a, **k):
        raise AssertionError("measure() must not run on a registry that fails its check")

    monkeypatch.setattr(hpf, "measure", _never)
    with pytest.raises(SystemExit) as exc:
        _run(["--defs", defs, "--out", out, "--cache", str(tmp_path)])
    msg = str(exc.value)
    assert "DISAGREE" in msg
    assert "z_fade" in msg
    assert "declares 5" in msg and "computes 4" in msg          # both values, named
    assert "4 active test row(s)" in msg and "0 retired_trials_counted" in msg
    assert not os.path.exists(out), "a denominator that disagrees must not publish a bar"


# --------------------------------------------- acceptance: edited declared count
def test_declared_four_against_computed_five_fails(tmp_path, monkeypatch):
    reg = _registry()
    reg["multiple_testing"]["family_trials"]["z_fade"] = 4
    defs = _write(tmp_path, "declared4.json", reg)
    out = os.path.join(str(tmp_path), "prereg_forward.json")
    monkeypatch.setattr(hpf, "measure", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("measure() must not run")))
    with pytest.raises(SystemExit) as exc:
        _run(["--defs", defs, "--out", out, "--cache", str(tmp_path)])
    msg = str(exc.value)
    assert "z_fade" in msg and "declares 4" in msg and "computes 5" in msg
    assert "KYT-05R" in msg, "the retired trial that accounts for the fifth trial is named"
    assert not os.path.exists(out)


# --------------------------------------- acceptance: UNKNOWN, published, non-zero
def test_missing_multiple_testing_publishes_unknown_and_exits_nonzero(tmp_path, monkeypatch):
    reg = _registry()
    reg.pop("multiple_testing")
    reg["tests"] = [t for t in reg["tests"] if t["family"] == "z_fade"]
    defs = _write(tmp_path, "nobl.py", reg)
    out = os.path.join(str(tmp_path), "prereg_forward.json")
    monkeypatch.setattr(hpf, "fetch", lambda *a, **k: _bars())

    rc = _run(["--defs", defs, "--out", out, "--cache", str(tmp_path)])
    assert rc != 0, "an uncomputable denominator must fail the run"
    with open(out, encoding="utf-8") as fh:
        doc = json.load(fh)
    fam = doc["multiple_testing"]["families"]["z_fade"]
    assert fam["status"] == hpf.UNKNOWN
    assert fam["bar"] is None and fam["bonferroni"] is None
    assert "multiple_testing block absent" in fam["reason"]
    assert doc["multiple_testing"]["unknown"], "the artifact carries the reason, not silence"
    for t in doc["tests"]:
        assert t["gate"]["t_min"] is None, "no bar may be invented for an UNKNOWN family"
        assert t["gate"]["bar_status"] == hpf.UNKNOWN
        assert t["verdict"].startswith(("UNKNOWN_BAR", "UNKNOWN_DENOMINATOR")), (
            "an unpriceable family must be marked unknown; the marker is UNKNOWN_BAR now "
            "that tools/prereg_bar.py owns the bar arithmetic (it was UNKNOWN_DENOMINATOR "
            "when each caller spelled its own string)")
    caveat = " ".join(doc["caveats"])
    assert "z_fade UNKNOWN" in caveat and "multiple_testing block absent" in caveat


def test_absent_family_entry_is_unknown_not_the_row_count(tmp_path, monkeypatch):
    reg = _registry()
    reg["multiple_testing"]["family_trials"].pop("kyt_breakout")
    reg["tests"] = [t for t in reg["tests"] if t["family"] == "kyt_breakout"][:1]
    table = hpf.family_trials_table(reg)
    rec = table["kyt_breakout"]
    assert rec["declared_trials"] is None and rec["status"] == hpf.UNKNOWN
    assert rec["computed_trials"] == 1        # visible for the reader, NOT used as the bar
    assert rec["bonferroni"] is None and rec["bar"] is None
    assert "family_trials.kyt_breakout absent" in rec["reason"]


# ------------------------------------------------------------- the report, per family
def test_report_prints_declared_and_computed_per_family(capsys):
    rc = _run(["--check"])
    assert rc == 0
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.startswith("z_fade")
             or ln.startswith("kyt_breakout")]
    z = [ln for ln in lines if ln.startswith("z_fade")][0]
    k = [ln for ln in lines if ln.startswith("kyt_breakout")][0]
    # family  declared computed bonferroni filed-max bar status
    assert "5" in z and "5" in z and "2.58" in z and "2.87" in z and "OK" in z
    assert "4" in k and "2.50" in k and "3.02" in k and "OK" in k
    header = out.splitlines()[1]
    for col in ("declared", "computed", "bonferroni", "filed max", "bar"):
        assert col in header


# ------------------------------------------------------------- arithmetic guards
def test_retired_entry_that_is_still_registered_is_not_counted_twice():
    reg = _registry()
    live = reg["tests"][0]["id"]
    reg["multiple_testing"]["retired_trials_counted"][live] = reg["tests"][0]["family"]
    table = hpf.family_trials_table(reg)
    assert table[reg["tests"][0]["family"]]["computed_trials"] == 5, \
        "a retired entry for a still-registered id would double count the row"


def test_bar_uses_the_stronger_of_bonferroni_and_filed_max():
    reg = _registry()
    table = hpf.assert_family_trials(reg)
    for rec in table.values():
        floors = [v for v in (rec["bonferroni"], rec["filed_max"]) if v is not None]
        assert rec["bar"] == round(max(floors), 2)

# ---------------------------------------------- the page never prints a 0.00 hurdle
def test_page_does_not_turn_a_missing_hurdle_into_zero():
    """A gate.t_min of null is "no bar", not "a bar of 0.00" -- the loosest possible."""
    import hub_forward_progress as hfp

    row = {"id": "SYN", "family": "z_fade", "params": {"lookback": 200, "threshold": 1.0},
           "asset_class": "FOREX", "rule": "synthetic", "forward_start": "2026-01-01",
           "registered_at": "2025-12-31T00:00:00Z", "cost_bps_rt": 3.0,
           "gate": {"min_n": 100, "t_min": None, "pf_min": 1.2, "net_gt": 0,
                    "bar_status": hpf.UNKNOWN, "bar_reason": "multiple_testing block absent"},
           "realized": {"n": 100, "mean_net_pct": 0.5, "t": 1.0, "pf": 1.4, "win_pct": 55.0,
                        "first": "2026-01-02", "last": "2026-02-02", "max_dd_pct": -1.0,
                        "open_positions": []},
           "progress": {"n": 100, "min_n": 100, "n_pct": 100.0, "days_open": 30,
                        "eta_days": 0, "eta_date": "2026-02-01", "pace_note": None,
                        "remaining": 0, "rate_per_day": 3.3, "span_days": 30},
           "verdict": "UNKNOWN_DENOMINATOR: no Bonferroni denominator"}
    row["gates"] = hfp.gate_state(row)
    assert row["gates"]["t"] is None, "a missing hurdle is undecidable, never False"
    html = hfp.rows_html([row])
    assert "need UNKNOWN" in html, "the t hurdle cell must say UNKNOWN"
    # the only legitimately-zero hurdle here is net > 0; the t cell must not join it
    assert html.count("need 0.00") == 1, "a missing t hurdle was printed as a 0.00 bar"
