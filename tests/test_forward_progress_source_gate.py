#!/usr/bin/env python3
"""The forward-progress WRITER must refuse a gate that disagrees with the registry.

`docs/strategy_hub/forward_progress.json` is published by tools/hub_forward_progress.py
straight from `prereg_forward.json`'s measured `gate` block. Measured 2026-12-08, that
artifact carried the z_fade bar as `t_min 2.50 / trials 4` while the registry declared
five z_fade trials (KYT-05R retired but still counted) and the runner enforced 2.58 - so
a forward t in [2.50, 2.58) read PASS on the site and FORWARD_FAILED in the runner.
Cycle 77 added a gate over the MIRROR (review tools/forward_progress_parity.py). These
tests pin the same assertion at the SOURCE, where the artifact is written.

Every failure case below is a shape that used to be published silently:
  * a measured hurdle below the enforced one (the exact 2.50/4 defect),
  * a denominator the registry does not declare, or declares differently,
  * a missing denominator (UNKNOWN must refuse, not default),
  * a retired trial leaking into the published rows,
  * an open leg marked days before the artifact's own generated_at.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import hub_forward_progress as HFP  # noqa: E402
from tools.forward_horizon import derive as horizon_derive  # noqa: E402


def _gate(filed=2.24, trials=1, t_min=None):
    """A measured gate block shaped like the runner writes it."""
    from statistics import NormalDist
    z = (round(NormalDist().inv_cdf(1 - 0.05 / (2.0 * max(1, trials))), 2)
         if trials is not None else None)
    g = {"min_closed_trades": 100, "min_net_pct": 0, "min_pf": 1.2, "min_t": filed,
         "min_n": 100, "pf_min": 1.2}
    if trials is not None:
        g["trials"] = trials
    if trials is not None:
        g["t_min"] = max(filed, z) if t_min is None else t_min
    return g


def _test(tid="PR-1", family="z_fade", gate=None, mark_date=None,
          open_positions=None, filed=2.24, trials=1):
    t = {"id": tid, "family": family, "params": {"lookback": 200, "threshold": 0.9},
         "asset_class": "FOREX", "universe": ["EURUSD=X"], "rule": "z-fade",
         "forward_start": "2026-12-03", "registered_at": "2026-12-03T20:30:00Z",
         "gate": gate if gate is not None else _gate(filed=filed, trials=trials),
         "in_sample": {"n": 120, "mean_net_pct": 0.4, "pf": 1.4, "t": 3.1},
         "entry_filter": None, "cost_bps_rt": 3.0,
         "n": 0, "mean_net_pct": 0.0, "t": 0.0, "pf": 0.0, "win_pct": 0.0,
         "first": None, "last": None, "max_dd_pct": None,
         "open_positions": open_positions if open_positions is not None else [],
         "verdict": "INSUFFICIENT_N (0/100 closed forward trades)", "errors": []}
    if mark_date:
        t["open_positions"] = [{"symbol": "EURUSD=X", "side": "LONG", "mark": 1.1,
                                "mark_date": mark_date, "unrealized_pct": 0.2}]
    return t


def _registry(tests=None, declared=None, retired=None, superseded=None):
    """Declared family_trials defaults to the COMPUTED denominator (coherent fixture)."""
    tests = tests if tests is not None else [
        {"id": "PR-1", "family": "z_fade", "gate": {"min_t": 2.24}},
    ]
    retired = retired or {}
    if declared is None:
        declared = {}
        live = {t["id"] for t in tests}
        for t in tests:
            declared[t["family"]] = declared.get(t["family"], 0) + 1
        for rid, fam in retired.items():
            if rid not in live:
                declared[fam] = declared.get(fam, 0) + 1
    # Every publishable test must carry a FROZEN horizon (the writer refuses one that
    # does not), so the fixture files a coherent block derived exactly as --stamp does.
    for t in tests:
        t.setdefault("forward_start", "2026-12-03")
        t.setdefault("in_sample", {"n": 120, "first": "2019-10-16", "last": "2026-11-01"})
        t.setdefault("gate", {}).setdefault("min_closed_trades", 100)
        t.setdefault("horizon", horizon_derive(t, declared_at="2026-12-08T00:00:00Z"))
    return {"registered_at": "2026-12-03T20:30:00Z",
            "tests": tests,
            "superseded_entries": superseded or [],
            "multiple_testing": {
                "family_trials": declared,
                "retired_trials_counted": retired,
            }}


def _write(tmp_path, registry, fwd):
    d = os.path.join(str(tmp_path), "defs.json")
    f = os.path.join(str(tmp_path), "fwd.json")
    with open(d, "w", encoding="utf-8") as fh:
        json.dump(registry, fh)
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(fwd, fh)
    return d, f


def _build(tmp_path, registry, fwd, **kw):
    d, f = _write(tmp_path, registry, fwd)
    return HFP.build(HFP.today(), defs_path=d, fwd_path=f, **kw)


def test_publishes_the_enforced_hurdle_and_drops_a_retired_trial(tmp_path):
    reg = _registry(tests=[{"id": "PR-1", "family": "z_fade", "gate": {"min_t": 2.24}}],
                    declared={"z_fade": 2},
                    retired={"OLD-1": "z_fade"},
                    superseded=[{"id": "OLD-1", "family": "z_fade"}])
    fwd = {"generated_at": "2026-12-08T00:00:00Z", "registered_at": "2026-12-03",
           "tests": [_test(trials=2), _test(tid="OLD-1", trials=2)]}
    doc = _build(tmp_path, reg, fwd)
    assert [t["id"] for t in doc["tests"]] == ["PR-1"], "a retired trial was published"
    assert doc["tests"][0]["gate"]["t_min"] == pytest.approx(2.24)
    prov = doc["gate_provenance"]
    assert prov["family_trials"]["z_fade"] == {"declared": 2, "computed": 2}
    assert prov["tests"]["PR-1"]["trials"] == 2


def test_refuses_a_measured_hurdle_below_the_enforced_one(tmp_path):
    # The exact pre-fix shape: registry 5 z_fade trials, measurement says 4 / 2.50.
    reg = _registry(tests=[{"id": "PR-1", "family": "z_fade", "gate": {"min_t": 2.24}}],
                    declared={"z_fade": 5},
                    retired={"OLD-1": "z_fade", "OLD-2": "z_fade", "OLD-3": "z_fade",
                             "OLD-4": "z_fade"},
                    superseded=[{"id": "OLD-1"}, {"id": "OLD-2"}, {"id": "OLD-3"},
                                {"id": "OLD-4"}])
    fwd = {"tests": [_test(gate=_gate(filed=2.24, trials=4, t_min=2.50))]}
    with pytest.raises(SystemExit) as exc:
        _build(tmp_path, reg, fwd)
    msg = str(exc.value)
    assert "gate.t_min" in msg and "2.5" in msg and "2.58" in msg


def test_refuses_a_declared_denominator_that_disagrees_with_the_computed_one(tmp_path):
    # Declared 4 but 1 live test + 1 retired trial = 2 computed.
    reg = _registry(declared={"z_fade": 4}, retired={"OLD-1": "z_fade"},
                    superseded=[{"id": "OLD-1"}])
    fwd = {"tests": [_test()]}
    with pytest.raises(SystemExit) as exc:
        _build(tmp_path, reg, fwd)
    assert "family_trials=4" in str(exc.value)


def test_refuses_a_missing_denominator_instead_of_defaulting(tmp_path):
    reg = _registry(declared={"z_fade": 1})
    fwd = {"tests": [_test(gate=_gate(trials=None))]}
    with pytest.raises(SystemExit) as exc:
        _build(tmp_path, reg, fwd)
    assert "denominator is UNKNOWN" in str(exc.value)


def test_refuses_a_stale_open_leg_mark(tmp_path):
    reg = _registry()
    fwd = {"tests": [_test(mark_date="2026-12-01")]}   # 7 days before today
    with pytest.raises(SystemExit) as exc:
        _build(tmp_path, reg, fwd, max_mark_age_days=3)
    assert "stale close" in str(exc.value)


def test_accepts_a_fresh_open_leg_mark(tmp_path):
    reg = _registry()
    fwd = {"tests": [_test(mark_date=HFP.today().strftime("%Y-%m-%d"))]}
    doc = _build(tmp_path, reg, fwd, max_mark_age_days=3)
    assert doc["tests"][0]["realized"]["open_positions"][0]["mark"] == 1.1


def test_live_registry_declares_the_denominator_the_runner_computes():
    """Bind the shipped registry to its own rule (5 z_fade trials incl. KYT-05R)."""
    defs = HFP.load(HFP.DEFS)
    declared = (defs.get("multiple_testing") or {}).get("family_trials") or {}
    computed = HFP.family_denominators(defs)
    assert computed == {k: int(v) for k, v in declared.items()}
    gates, problems = HFP.expected_gates(defs)
    assert problems == []
    assert gates["PR-2026-12-03-01"]["trials"] == 5
    assert gates["PR-2026-12-03-01"]["t_min"] == pytest.approx(2.58)
    assert gates["KYT-05"]["t_min"] == pytest.approx(2.58)
    assert "KYT-05R" not in gates, "a retired trial must not be a published gate"


def test_render_prints_the_frozen_horizon(tmp_path):
    """The published page must print the filed deadline, not just the pace date.

    Measured 2026-12-08: the writer put `horizon` in the JSON but `render()` (the
    function that writes forward_progress.html) never called `rows_html()`, where the
    horizon text lived -- so the page a reader sees still showed only the realized-pace
    projection, which moves with progress. A test with no filed block must SAY so.
    """
    reg = _registry()
    fwd = {"generated_at": "2026-12-08T00:00:00Z", "registered_at": "2026-12-03",
           "tests": [_test(trials=1)]}
    doc = _build(tmp_path, reg, fwd)
    page = HFP.render(doc)
    end = doc["tests"][0]["horizon"]["end_date"]
    assert "fixed horizon %s" % end in page, page[:500]
    assert "fixed horizon 2031" in page or "fixed horizon 20" in page
    without = json.loads(json.dumps(doc))
    without["tests"][0].pop("horizon")
    assert "fixed horizon UNKNOWN" in HFP.render(without)


def test_refuses_a_test_with_no_filed_horizon(tmp_path):
    """The evidence kill needs a fixed date; a registry that files none cannot publish."""
    reg = _registry()
    del reg["tests"][0]["horizon"]
    fwd = {"generated_at": "2026-12-08T00:00:00Z", "registered_at": "2026-12-03",
           "tests": [_test(trials=2)]}
    with pytest.raises(SystemExit) as exc:
        _build(tmp_path, reg, fwd)
    assert "no horizon block" in str(exc.value)


def test_refuses_a_horizon_that_moved_after_registration(tmp_path):
    """Editing in_sample after the block was filed must be visible, not silently drift."""
    reg = _registry()
    t = reg["tests"][0]
    # A span short enough that the implied horizon sits inside the cap, so a changed
    # trade count really does move the date (a capped fixture would hide the drift).
    t["in_sample"] = {"n": 60, "first": "2025-09-01", "last": "2026-10-06"}
    t["horizon"] = horizon_derive(t, declared_at="2026-12-08T00:00:00Z")
    assert t["horizon"]["horizon_days"] == 667
    t["in_sample"]["n"] = 30                        # a slower rate implies a later date
    fwd = {"generated_at": "2026-12-08T00:00:00Z", "registered_at": "2026-12-03",
           "tests": [_test(trials=1)]}
    with pytest.raises(SystemExit) as exc:
        _build(tmp_path, reg, fwd)
    assert "does not reproduce" in str(exc.value)


def test_published_page_prints_every_frozen_horizon():
    """The ARTIFACT, not just the code: every published test carries its marker.

    Cycle 81 proved `render()` prints the horizon and shipped an artifact generated
    BEFORE that fix, so the page a reader saw still showed only the pace projection.
    This binds the two files that are committed together: if they disagree, the page
    was produced by a renderer this code no longer is.
    """
    doc = HFP.load(HFP.OUT_JSON)
    page = open(HFP.OUT_HTML, encoding="utf-8").read()
    HFP.assert_page_horizons(page, doc["tests"])      # SystemExit names any missing id


def test_main_refuses_to_write_a_page_without_the_horizon(tmp_path, monkeypatch):
    """A render that drops the marker must publish NOTHING, not a page without it.

    This drives `main()` end to end, so it must publish from a FIXTURE registry and a
    FIXTURE artifact: with no `--defs`/`--measured` it read the live
    docs/strategy_hub/*.json, and then any live state that trips an EARLIER guard
    (measured 2026-12-12: an open FX leg marked 2026-12-13 against generated_at
    2026-12-12) refused before the render check and failed the assertion below for a
    reason that has nothing to do with the horizon marker. The refusal under test is
    the one raised after `build()`, so the inputs are pinned here instead.
    """
    defs, measured = _write(tmp_path, _registry(),
                            {"generated_at": "2026-12-08T00:00:00Z",
                             "registered_at": "2026-12-03",
                             "tests": [_test(trials=1)]})
    out_json = os.path.join(str(tmp_path), "fp.json")
    out_html = os.path.join(str(tmp_path), "fp.html")
    monkeypatch.setattr(HFP, "render", lambda doc: "<html>no deadline here</html>")
    monkeypatch.setattr(sys, "argv", ["hub_forward_progress.py",
                                      "--defs", defs,
                                      "--measured", measured,
                                      "--out-json", out_json,
                                      "--out-html", out_html])
    with pytest.raises(SystemExit) as exc:
        HFP.main()
    assert "no fixed-horizon marker on the page" in str(exc.value)
    assert not os.path.exists(out_json), "the JSON was published beside a page with no horizon"
    assert not os.path.exists(out_html)
