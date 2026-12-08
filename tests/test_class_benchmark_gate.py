"""The class baseline must belong to the row's own asset class, or say so.

Regression contract for the 2026-12-08T03:39Z regen that ran without the class
panels: 223 rows were retagged "<CLASS> buy-and-hold unavailable - SPY used",
46 verdicts flipped, and the substitute was unqualified in the ranking. These
tests pin:

  * benchmark_vs_spy names the row's OWN class series and never falls back to SPY;
  * a class with no buy-and-hold series (OPTIONS) publishes a suppressed verdict;
  * render() refuses to write a page when a mapped class carries a fallback row;
  * the published-artifact gate (tools/check_class_benchmarks.py) rejects a hub
    that would ship the fallback or a suppressed verdict for a mapped class.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import strategy_hub as hub                      # noqa: E402
from tools import check_class_benchmarks as gate           # noqa: E402


def _trades(n=24, start=dt.date(2024, 1, 2), step=14):
    out = []
    for i in range(n):
        d = start + dt.timedelta(days=i * step)
        out.append({"entry_ts": d.isoformat(), "exit_ts": (d + dt.timedelta(days=7)).isoformat(),
                    "net_pct": 0.8})
    return out


def _row(cls, rid="TEST-1", trades=None):
    return {"id": rid, "name": "test row", "agent": "test", "asset_class": cls,
            "status": "OBSERVE", "side": "long", "rule": "test", "data_source": "test",
            "required_n": 10, "falsifier": "t <= 1 at n>=30",
            "evidence": {"n": len(trades or []), "trades": trades if trades is not None else _trades()}}


def _series(start=dt.date(2024, 1, 1), days=400, daily=0.0004, base=100.0):
    return {(start + dt.timedelta(days=i)).isoformat(): base * (1 + daily) ** i
            for i in range(days)}


@pytest.fixture
def panels(monkeypatch):
    monkeypatch.setattr(hub, "close_series", lambda sym: _series())
    monkeypatch.setattr(hub, "_SERIES_SRC", {})


@pytest.mark.parametrize("cls,series", [
    ("CRYPTO", "BTC-USD"), ("MEMECOIN", "BTC-USD"), ("BOND", "TLT"),
    ("FOREX", "EURUSD=X"), ("COMMODITY", "GLD"), ("EQUITY", "SPY"),
    ("ETF", "SPY"), ("FUTURES", "ES=F"), ("PENNY", "IWC")])
def test_benchmark_names_the_rows_own_class_series(panels, cls, series):
    b = hub.benchmark_vs_spy(_row(cls))
    assert b is not None
    assert b["bench_series"] == series
    assert b["verdict"] in ("BEATS_BENCHMARK", "LAGS_BENCHMARK")
    assert "unavailable" not in b["benchmark"].lower()
    assert "spy used" not in b["benchmark"].lower()


def test_options_has_no_class_benchmark_and_suppresses_the_verdict(panels):
    b = hub.benchmark_vs_spy(_row("OPTIONS"))
    assert b is not None
    assert b["verdict"] is None
    assert b["bench_series"] is None
    assert b["bench_ann_pct"] is None
    assert b["excess_ann_pct"] is None
    assert "no class benchmark available" in b["benchmark"]
    assert "unavailable" not in b["benchmark"].lower()


def test_missing_class_panel_never_substitutes_spy(monkeypatch):
    monkeypatch.setattr(hub, "close_series", lambda sym: {})
    b = hub.benchmark_vs_spy(_row("BOND"))
    assert b["verdict"] is None, "a panel-less host must not issue a SPY verdict"
    assert b["bench_series"] == "TLT"
    assert "no class benchmark available" in b["benchmark"]
    assert "spy used" not in b["benchmark"].lower()


def test_render_gate_rejects_the_fallback_string(panels):
    row = _row("BOND")
    row["benchmark"] = {"benchmark": "TLT buy-and-hold unavailable - SPY used",
                        "bench_series": "SPY", "verdict": "LAGS_BENCHMARK",
                        "excess_ann_pct": -5.0, "strat_ann_pct": 0.2}
    bad = hub.class_benchmark_gate([row])
    assert bad and "fallback" in bad[0]


def test_render_gate_rejects_a_suppressed_verdict_for_a_mapped_class(panels):
    row = _row("CRYPTO")
    row["benchmark"] = {"benchmark": "no class benchmark available for CRYPTO",
                        "bench_series": "BTC-USD", "verdict": None,
                        "bench_suppressed": "panel missing"}
    assert hub.class_benchmark_gate([row])


def test_render_gate_exempts_classes_with_no_benchmark(panels):
    row = _row("OPTIONS")
    row["benchmark"] = hub.benchmark_vs_spy(row)
    assert hub.class_benchmark_gate([row]) == []


def test_render_refuses_to_write_a_page_when_a_fallback_is_present(panels, monkeypatch):
    """The gate runs inside render(), BEFORE any artifact is written."""
    poisoned = {"benchmark": "TLT buy-and-hold unavailable - SPY used",
                "bench_series": "SPY", "verdict": "LAGS_BENCHMARK",
                "excess_ann_pct": -5.0, "strat_ann_pct": 0.2}
    monkeypatch.setattr(hub, "benchmark_vs_spy", lambda s: dict(poisoned))
    monkeypatch.setattr(hub, "apply_variants_provenance", lambda rows, *a, **k: rows)
    monkeypatch.setattr(hub, "class_benchmarks_block", lambda rows: {"BOND": {"series": "TLT"}})
    with pytest.raises(SystemExit) as ei:
        hub.render([_row("BOND")], [], [])
    assert "class benchmark gate" in str(ei.value)


def test_published_artifact_gate_rejects_a_substituted_hub(tmp_path):
    classes, no_class = gate.load_map()
    row = {"id": "BOND_TLT_TREND", "asset_class": "BOND",
           "benchmark": {"benchmark": "TLT buy-and-hold unavailable - SPY used",
                         "bench_series": "SPY", "verdict": "LAGS_BENCHMARK"}}
    payload = {"strategies": [row], "class_benchmarks": {
        "BOND": {"series": "TLT", "series_start": "2002-07-30",
                 "series_end": "2026-12-04"}}}
    errs, _warns, _sum = gate.check(payload, classes, no_class)
    assert any("fallback string" in e for e in errs)


def test_published_artifact_gate_accepts_a_class_correct_hub(panels):
    classes, no_class = gate.load_map()
    rows = [_row("BOND", "B1"), _row("OPTIONS", "O1")]
    for r in rows:
        r["benchmark"] = hub.benchmark_vs_spy(r)
    block = hub.class_benchmarks_block(rows)
    block.setdefault("CRYPTO", {"series": "BTC-USD", "series_start": "2014-09-17",
                                "series_end": "2026-12-06"})
    block.setdefault("MEMECOIN", {"series": "BTC-USD", "series_start": "2014-09-17",
                                  "series_end": "2026-12-06"})
    block.setdefault("FOREX", {"series": "EURUSD=X", "series_start": "2003-12-01",
                               "series_end": "2026-12-06"})
    block.setdefault("COMMODITY", {"series": "GLD", "series_start": "2004-11-18",
                                   "series_end": "2026-12-04"})
    block.setdefault("EQUITY", {"series": "SPY", "series_start": "1993-01-29",
                                "series_end": "2026-12-07"})
    block.setdefault("ETF", {"series": "SPY", "series_start": "1993-01-29",
                             "series_end": "2026-12-07"})
    block.setdefault("FUTURES", {"series": "ES=F", "series_start": "2000-09-18",
                                 "series_end": "2026-12-07"})
    block.setdefault("PENNY", {"series": "IWC", "series_start": "2005-08-16",
                               "series_end": "2026-12-07"})
    errs, warns, summary = gate.check({"strategies": rows,
                                       "class_benchmarks": block}, classes, no_class)
    assert errs == [], errs
    assert summary["benchmarked_rows"] == 2


def test_panel_check_is_opt_in_and_errors_when_the_file_is_missing(tmp_path):
    classes, no_class = gate.load_map()
    block = {c: {"series": s, "series_start": "2000-01-01", "series_end": "2026-01-01",
                 "published_panel": "docs/strategy_hub/class_benchmarks/%s_1d.csv" % s}
             for c, (s, _l) in classes.items()}
    payload = {"strategies": [{"id": "X", "asset_class": "BOND", "status": "OBSERVE"}],
               "class_benchmarks": block}
    # A hub checked somewhere else must not raise phantom missing-panel warnings.
    errs, warns, _ = gate.check(payload, classes, no_class)
    assert errs == [] and not [w for w in warns if "published_panel" in w]
    errs, _warns, _ = gate.check(payload, classes, no_class, root=str(tmp_path))
    assert any("published_panel" in e for e in errs)


# ---------------------------------------------------------------------------
# the summary must answer "measured against what?" with no other file open
# ---------------------------------------------------------------------------
SUMMARY = REPO_ROOT / "docs" / "strategy_hub" / "strategies.json"


def _benchmark_map():
    with open(REPO_ROOT / "tools" / "class_benchmarks.json", encoding="utf-8") as fh:
        return json.load(fh)


def test_summary_names_the_benchmark_for_every_class():
    """Every class in class_performance states its series, from the one map.

    A class with no series must still carry the key with series null and a
    label; a class with no decision at all fails here, so a future asset class
    cannot be published without a benchmark choice.
    """
    with open(SUMMARY, encoding="utf-8") as fh:
        doc = json.load(fh)
    cb = _benchmark_map()
    declared = {c: v["series"] for c, v in cb["classes"].items()}
    no_class = cb.get("no_class_benchmark") or {}
    perf = doc.get("class_performance") or {}
    assert perf, "strategies.json has no class_performance block"
    for cls, rec in perf.items():
        assert "benchmark" in rec, ("class %s has no benchmark descriptor: a reader "
                                    "cannot tell what it is measured against" % cls)
        desc = rec["benchmark"]
        if cls in declared:
            assert desc["series"] == declared[cls], (
                "class %s is measured against %r in the summary but %r in "
                "tools/class_benchmarks.json" % (cls, desc.get("series"), declared[cls]))
            assert desc["label"], "class %s has a series but no label" % cls
            assert desc["label"] != "no class benchmark available"
            assert isinstance(desc["rows_with_verdict"], int)
            assert isinstance(desc["rows_suppressed"], int)
            assert desc.get("ann_pct") is None or isinstance(desc["ann_pct"], (int, float))
            if desc.get("ann_pct") is not None:
                assert desc.get("ann_window"), (
                    "class %s publishes an annualised benchmark with no window" % cls)
        elif cls in no_class:
            assert desc["series"] is None, (
                "class %s has no buy-and-hold series but states %r"
                % (cls, desc.get("series")))
            assert desc["label"] == "no class benchmark available"
            assert desc.get("reason"), "class %s suppresses verdicts with no reason" % cls
            assert desc["rows_suppressed"] >= 0
        else:
            raise AssertionError(
                "class %s is published in class_performance but has no entry in "
                "tools/class_benchmarks.json - decide its benchmark first" % cls)


def test_options_is_published_as_an_explicit_absence_not_a_missing_key():
    with open(SUMMARY, encoding="utf-8") as fh:
        perf = json.load(fh)["class_performance"]
    if "OPTIONS" not in perf:
        pytest.skip("OPTIONS is not in this snapshot's class_performance")
    desc = perf["OPTIONS"].get("benchmark")
    assert desc is not None, "OPTIONS must carry a benchmark key, not omit it"
    assert desc["series"] is None
    assert desc["label"] == "no class benchmark available"
    assert desc["reason"]
    assert desc["rows_suppressed"] >= 0


def test_bond_answers_what_it_is_measured_against_from_the_summary_alone():
    with open(SUMMARY, encoding="utf-8") as fh:
        perf = json.load(fh)["class_performance"]
    assert "BOND" in perf
    desc = perf["BOND"]["benchmark"]
    assert desc["series"] == "TLT"
    assert "TLT" in desc["label"]


def test_descriptor_is_built_from_the_shared_map(monkeypatch):
    monkeypatch.setattr(hub, "close_series", lambda sym: _series())
    bond = _row("BOND")
    bond["benchmark"] = {"verdict": "BEATS_BENCHMARK",
                         "window": "2024-01-02 to 2024-12-31"}
    opt = _row("OPTIONS", "O1")
    opt["benchmark"] = {"verdict": None, "bench_series": None}
    descs = hub.class_benchmark_descriptors([bond, opt])
    assert descs["BOND"]["series"] == hub.CLASS_BENCH["BOND"][0]
    assert descs["BOND"]["label"] == hub.CLASS_BENCH["BOND"][1]
    assert descs["BOND"]["rows_with_verdict"] == 1
    assert descs["BOND"]["rows_suppressed"] == 0
    assert descs["OPTIONS"]["series"] is None
    assert descs["OPTIONS"]["label"] == "no class benchmark available"
    assert descs["OPTIONS"]["reason"] == hub.NO_CLASS_BENCH["OPTIONS"]
    assert descs["OPTIONS"]["rows_suppressed"] == 1


def test_an_undeclared_class_is_null_with_a_reason_not_a_silent_series(monkeypatch):
    monkeypatch.setattr(hub, "close_series", lambda sym: _series())
    desc = hub.class_benchmark_descriptors([_row("BRAND_NEW")])["BRAND_NEW"]
    assert desc["series"] is None
    assert desc["label"] == "no class benchmark available"
    assert "class_benchmarks.json" in desc["reason"]


def test_ann_pct_is_the_panels_own_return_over_the_rows_window(monkeypatch):
    # 100 -> 200 across 365 days is ~+100%/yr, whatever the class's own return is.
    start = dt.date(2024, 1, 1)
    series = {(start + dt.timedelta(days=i)).isoformat(): 100.0 * 2 ** (i / 365.0)
              for i in range(366)}
    monkeypatch.setattr(hub, "close_series", lambda sym: series)
    row = _row("BOND")
    row["benchmark"] = {"verdict": "BEATS_BENCHMARK", "window": "2024-01-01 to 2024-12-31"}
    desc = hub.class_benchmark_descriptors([row])["BOND"]
    assert desc["ann_window"] == "2024-01-01 to 2024-12-31"
    assert 99.0 < desc["ann_pct"] < 101.0
    assert "TLT" in desc["ann_basis"]
