"""A benchmark figure must never render without the window it was measured over.

Regression contract for the 2026-12-08 display defect: the page printed
"Annualised over its own window: +49.9 %/yr vs SPY buy-and-hold +8.7 %/yr" and
never printed the window, so 223 rows quoting 33 distinct SPY values (and 8
distinct IWC values) all read as ONE class benchmark. The 10.7-vs-11.9 IWC
"contradiction" that started the argument was two rows over two windows - both
correct, indistinguishable on the page.

These tests pin:

  * benchmark_window_gate() rejects a benchmark block with no window or no
    ann_method, and render() refuses to write a page carrying one;
  * the per-row bench cells and the headline sentence print the window (and the
    compounding method) beside the figure, so two values for one series are
    visibly two windows;
  * the published artifacts pass tools/check_benchmark_windows.py.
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

from tools import strategy_hub as hub                        # noqa: E402
from tools import check_benchmark_windows as gate            # noqa: E402

IWC_A = {"benchmark": "IWC micro-cap buy-and-hold", "bench_series": "IWC",
         "bench_ann_pct": 10.7, "strat_ann_pct": 11.2, "excess_ann_pct": 0.5,
         "verdict": "BEATS_BENCHMARK", "window": "2009-12-28 to 2026-01-30",
         "ann_method": "vintage-portfolio-compounded (cohort mean, entry-date vintages)"}
IWC_B = dict(IWC_A, bench_ann_pct=11.9, window="2009-04-06 to 2026-11-24")


def _trades(n=24, start=dt.date(2024, 1, 2), step=14):
    return [{"entry_ts": (start + dt.timedelta(days=i * step)).isoformat(),
             "exit_ts": (start + dt.timedelta(days=i * step + 7)).isoformat(),
             "net_pct": 0.8} for i in range(n)]


def _row(cls="PENNY", rid="TEST-1", trades=None):
    tr = _trades() if trades is None else trades
    return {"id": rid, "name": "test row", "agent": "test", "asset_class": cls,
            "status": "OBSERVE", "side": "long", "rule": "test", "data_source": "test",
            "required_n": 10, "falsifier": "t <= 1 at n>=30",
            "evidence": {"n": len(tr), "trades": tr}}


def _series(start=dt.date(2009, 1, 1), days=1800, daily=0.0004, base=100.0):
    return {(start + dt.timedelta(days=i)).isoformat(): base * (1 + daily) ** i
            for i in range(days)}


@pytest.fixture
def panels(monkeypatch):
    monkeypatch.setattr(hub, "close_series", lambda sym: _series())
    monkeypatch.setattr(hub, "_SERIES_SRC", {})


# ---------------------------------------------------------------------------
# the gate: a benchmark block with no window / no method is unpublishable
# ---------------------------------------------------------------------------
def test_gate_rejects_a_block_without_window():
    row = _row()
    row["benchmark"] = {k: v for k, v in IWC_A.items() if k != "window"}
    bad = hub.benchmark_window_gate([row])
    assert bad and "no window" in bad[0]


def test_gate_rejects_a_block_without_ann_method():
    row = _row()
    row["benchmark"] = {k: v for k, v in IWC_A.items() if k != "ann_method"}
    bad = hub.benchmark_window_gate([row])
    assert bad and "ann_method" in bad[0]


def test_gate_rejects_both_missing_fields_on_one_row():
    row = _row()
    row["benchmark"] = {k: v for k, v in IWC_A.items()
                        if k not in ("window", "ann_method")}
    assert len(hub.benchmark_window_gate([row])) == 2


def test_gate_accepts_a_complete_block_and_ignores_rows_with_no_benchmark():
    ok = _row(rid="OK")
    ok["benchmark"] = dict(IWC_A)
    none = _row(rid="NONE")
    assert hub.benchmark_window_gate([ok, none]) == []


def test_render_refuses_to_write_a_page_when_a_row_drops_its_window(monkeypatch, panels):
    poisoned = {k: v for k, v in IWC_A.items() if k != "window"}
    monkeypatch.setattr(hub, "benchmark_vs_spy", lambda s: dict(poisoned))
    monkeypatch.setattr(hub, "apply_variants_provenance", lambda rows, *a, **k: rows)
    with pytest.raises(SystemExit) as ei:
        hub.render([_row()], [], [])
    assert "benchmark window gate" in str(ei.value)


# ---------------------------------------------------------------------------
# rendering: the figure and its window travel together
# ---------------------------------------------------------------------------
def test_bench_cells_print_series_number_and_window():
    html = hub.bench_cells(IWC_A)
    assert "IWC" in html
    assert "+10.7" in html
    assert "2009-12-28" in html and "2026-01-30" in html
    assert "row window" in html.lower() or "row-window" in html.lower()


def test_two_values_for_one_series_render_as_two_windows_not_a_contradiction():
    a, b = hub.bench_cells(IWC_A), hub.bench_cells(IWC_B)
    assert "2009-12-28" in a and "2009-04-06" in b
    assert "2009-04-06" not in a and "2009-12-28" not in b
    assert "+10.7" in a and "+11.9" in b


def test_status_cell_chip_carries_the_row_window():
    chip = hub.benchmark_window_chip(IWC_A)
    assert "row-window" in chip
    assert "2009-12-28" in chip and "2026-01-30" in chip
    assert "vintage-portfolio-compounded" in chip


def test_headline_sentence_prints_window_and_method():
    s = hub.bench_sentence_html(IWC_A)
    assert "Annualised over its own row window" in s
    assert "2009-12-28" in s and "2026-01-30" in s
    assert "vintage-portfolio-compounded" in s
    assert "+10.7" in s and "IWC micro-cap buy-and-hold" in s


def test_headline_sentence_never_prints_an_unattributed_figure():
    naked = {k: v for k, v in IWC_A.items() if k != "window"}
    assert hub.bench_sentence_html(naked) == ""


def test_suppressed_verdict_still_prints_its_window_and_no_zero_baseline():
    sup = dict(IWC_A, verdict=None, bench_ann_pct=None, bench_series=None,
               benchmark="no class benchmark available for OPTIONS - verdict suppressed")
    s = hub.bench_sentence_html(sup)
    assert "2009-12-28" in s
    assert "vs" not in s


def test_class_cell_states_the_class_figure_over_the_class_window():
    desc = {"series": "IWC", "label": "IWC micro-cap buy-and-hold",
            "ann_pct": 9.12, "ann_window": "2009-06-01 to 2026-12-07",
            "window": "2009-04-06 to 2026-12-07", "rows_with_verdict": 8}
    cell = hub.class_benchmark_cell(desc)
    assert "class benchmark" in cell
    assert "+9.1%/yr" in cell
    assert "2009-06-01" in cell and "2026-12-07" in cell
    assert "row" in cell.lower()


def test_class_cell_for_a_class_with_no_series_says_why():
    cell = hub.class_benchmark_cell({"series": None,
                                     "reason": "a position that expires has nothing to hold"})
    assert "none" in cell and "nothing to hold" in cell


# ---------------------------------------------------------------------------
# the published-artifact gate
# ---------------------------------------------------------------------------
HUB = REPO_ROOT / "docs" / "strategy_hub" / "strategies_hub.json"
PAGE = REPO_ROOT / "docs" / "strategy_hub" / "strategies.html"


def test_gate_reads_a_hub_and_rejects_a_windowless_row():
    payload = {"strategies": [{"id": "X", "benchmark": {"bench_ann_pct": 10.7,
                                                       "ann_method": "m"}}]}
    errs, _warns, _s = gate.check_hub(payload)
    assert any("no window" in e for e in errs)


def test_gate_rejects_a_class_figure_with_no_window():
    payload = {"strategies": [{"id": "X"}],
               "class_benchmarks": {"PENNY": {"series": "IWC", "ann_pct": 9.1}}}
    errs, _warns, _s = gate.check_hub(payload)
    assert any("no ann_window" in e for e in errs)


@pytest.mark.skipif(not HUB.exists(), reason="hub artifact not present")
def test_published_hub_has_a_window_and_a_method_on_every_benchmark_block():
    with open(HUB, encoding="utf-8") as fh:
        payload = json.load(fh)
    errs, _warns, summary = gate.check_hub(payload)
    assert errs == [], errs[:5]
    assert summary["benchmarked_rows"] > 100, summary


@pytest.mark.skipif(not PAGE.exists(), reason="page artifact not present")
def test_published_page_prints_the_window_with_every_figure():
    with open(PAGE, encoding="utf-8", errors="ignore") as fh:
        errs, _warns, summary = gate.check_html(fh.read())
    assert errs == [], errs[:5]
    assert summary["rows_with_bench_window"] > 100, summary
