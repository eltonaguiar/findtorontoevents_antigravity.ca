"""Tests for tools/panel_freshness_gate.py.

The gate exists because the 2026-12-08T01:23Z exploration regen moved six rows'
latest exit date BACKWARDS (SPY/TLT/GLD panels ended 2026-12-04 while FX advanced
to 2026-12-08), lost two closed trades and silently re-dated four more, and
nothing failed. These tests pin the invariant, the row+symbol naming, the
allowance contract (a written reason or nothing), the panel max-date census, and
the wiring that makes a violating regen exit non-zero.
"""
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import panel_freshness_gate as G  # noqa: E402


# --------------------------------------------------------------------- fixtures
def trade(sym, entry, exit_, reason="TIME", net=-0.64):
    return {"symbol": sym, "entry_ts": entry, "exit_ts": exit_,
            "exit_reason": reason, "net_pct": net}


def row(rid, trades, status="OBSERVE"):
    return {"id": rid, "status": status,
            "evidence": {"n": len(trades), "trades": trades}}


def hub(*rows, generated_at="2026-12-08T01:00:00+00:00"):
    return {"generated_at": generated_at, "strategies": list(rows)}


def write_hub(path, doc):
    path.write_text(__import__("json").dumps(doc), encoding="utf-8")
    return str(path)


def write_panel(dirpath, name, header, rows):
    dirpath.mkdir(parents=True, exist_ok=True)
    p = dirpath / name
    body = [",".join(header)] + [",".join(str(c) for c in r) for r in rows]
    p.write_text("\n".join(body) + "\n", encoding="utf-8")
    return p


OHLC = ["Date", "open", "high", "low", "close", "volume"]
CLOSE_ONLY = ["date", "close"]


# -------------------------------------------------------------------- as_date()
@pytest.mark.parametrize("raw,want", [
    ("2026-12-07", "2026-12-07"),
    ("2026-12-07T21:00:00", "2026-12-07"),
    ("2026-12-07 21:00:00", "2026-12-07"),
    ("2026-12-07T21:00:00+00:00", "2026-12-07"),
    ("2026-12-07T23:00:00-05:00", "2026-12-07"),
    ("2026-12-07T21:00:00.123456789Z", "2026-12-07"),
])
def test_as_date_reads_every_stamp_shape_the_hub_carries(raw, want):
    assert G.as_date(raw).isoformat() == want


@pytest.mark.parametrize("raw", [None, "", "n/a", "2026-13-40", "07/12/2026"])
def test_as_date_refuses_missing_or_unparseable(raw):
    assert G.as_date(raw) is None


# ------------------------------------------------------------------ row stats
def test_row_stats_tracks_latest_exit_per_symbol_and_skips_open_trades():
    h = hub(row("ET-12", [
        trade("SPY", "2026-12-04", "2026-12-07"),
        trade("GLD", "2026-11-27", "2026-12-01"),
        {"symbol": "SPY", "entry_ts": "2026-12-07", "exit_ts": None},   # still open
    ]))
    st = G.row_stats(h)["ET-12"]
    assert st["n"] == 3 and st["n_dated"] == 2
    assert st["max_exit"] == "2026-12-07"
    assert st["symbols"]["SPY"]["max_exit"] == "2026-12-07"
    assert st["symbols"]["GLD"]["max_exit"] == "2026-12-01"


# ---------------------------------------------------------------- regressions
def test_regression_names_row_and_symbol():
    prev = G.row_stats(hub(row("ET-05", [trade("SPY", "2026-12-01", "2026-12-07")])))
    cur = G.row_stats(hub(row("ET-05", [trade("SPY", "2026-12-01", "2026-11-30")])))
    regs = G.find_regressions(prev, cur)
    assert len(regs) == 1
    assert (regs[0]["row"], regs[0]["symbol"], regs[0]["kind"]) == ("ET-05", "SPY", "symbol")
    assert (regs[0]["previous"], regs[0]["current"]) == ("2026-12-07", "2026-11-30")


def test_held_and_advanced_rows_do_not_fire():
    prev = G.row_stats(hub(row("CM-03", [trade("NG=F", "2026-11-30", "2026-12-07")]),
                           row("FX-02", [trade("EURUSD=X", "2026-11-30", "2026-12-07")])))
    cur = G.row_stats(hub(row("CM-03", [trade("NG=F", "2026-11-30", "2026-12-07")]),
                          row("FX-02", [trade("EURUSD=X", "2026-11-30", "2026-12-08")])))
    assert G.find_regressions(prev, cur) == []


def test_symbol_regression_is_caught_even_when_the_row_max_advances():
    """The row-level test alone would pass: FX moved forward, SPY moved back."""
    prev = G.row_stats(hub(row("MIX", [trade("SPY", "2026-12-04", "2026-12-07"),
                                       trade("EURUSD=X", "2026-12-01", "2026-12-07")])))
    cur = G.row_stats(hub(row("MIX", [trade("SPY", "2026-12-04", "2026-12-04"),
                                      trade("EURUSD=X", "2026-12-01", "2026-12-08")])))
    regs = G.find_regressions(prev, cur)
    assert [(r["row"], r["symbol"], r["current"]) for r in regs] == [("MIX", "SPY", "2026-12-04")]


def test_row_emptied_is_fatal():
    """BD-02/04/08/10 lost 455 trades to a silent drop on 2026-12-08."""
    prev = G.row_stats(hub(row("BD-02", [trade("TLT", "2005-05-19", "2005-06-20")])))
    cur = G.row_stats(hub(row("BD-02", [])))
    regs = G.find_regressions(prev, cur)
    assert len(regs) == 1 and regs[0]["kind"] == "row_emptied"
    assert regs[0]["n_previous"] == 1 and regs[0]["n_current"] == 0


def test_row_missing_is_fatal():
    prev = G.row_stats(hub(row("ET-05", [trade("SPY", "2026-12-01", "2026-12-07")])))
    cur = G.row_stats(hub(row("ET-06", [trade("SPY", "2026-12-01", "2026-12-07")])))
    regs = G.find_regressions(prev, cur)
    assert regs and regs[0]["kind"] == "row_missing" and regs[0]["row"] == "ET-05"


# ------------------------------------------------------------------ allowances
def test_allowance_without_a_reason_is_refused():
    with pytest.raises(ValueError) as err:
        G.parse_allowances(["ET-05:SPY"])
    assert "reason" in str(err.value)


def test_allowance_with_a_reason_waives_the_violation():
    allowed = G.parse_allowances(["ET-05:SPY=rule re-specified 2026-12-08"])
    regs = [{"row": "ET-05", "symbol": "SPY", "kind": "symbol",
             "previous": "2026-12-07", "current": "2026-11-30", "n_previous": 407, "n_current": 406}]
    fatal, waived = G.apply_allowances(regs, allowed)
    assert fatal == [] and waived[0]["reason"] == "rule re-specified 2026-12-08"


# ------------------------------------------------------------------ incident
def test_incident_separates_lost_trades_from_redated_ones():
    prev = hub(row("ET-05", [trade("SPY", "2026-12-01", "2026-12-07", "MONTH_PNL", -0.64)]),
               row("BD-06", [trade("TLT", "2026-12-04", "2026-12-07")]))
    cur = hub(row("ET-05", []),
              row("BD-06", [trade("TLT", "2026-12-03", "2026-12-04")]))
    inc = G.trade_incident(prev, cur)
    assert inc["closed_trades_lost"] == 1
    assert inc["closed_trades_redated"] == 1
    assert inc["lost"][0]["row"] == "ET-05" and inc["lost"][0]["exit_ts"] == "2026-12-07"
    red = inc["redated"][0]
    assert (red["previous"]["exit_ts"], red["current"]["exit_ts"]) == ("2026-12-07", "2026-12-04")


def test_incident_does_not_count_a_forward_advance_as_rewritten_history():
    prev = hub(row("FX-02", [trade("EURUSD=X", "2026-11-30", "2026-12-07")]))
    cur = hub(row("FX-02", [trade("EURUSD=X", "2026-11-30", "2026-12-08")]))
    inc = G.trade_incident(prev, cur)
    assert inc["closed_trades_redated"] == 0
    assert inc["closed_trades_redated_later"] == 1  # one trade, one forward move
    assert inc["closed_trades_lost"] == 0


def test_incident_caps_per_row_so_a_big_row_cannot_hide_the_others():
    """BD-02 lost 105 trades; that must not push ET-05/ET-12 out of the report."""
    prev = hub(row("BD-02", [trade("TLT", "2005-01-%02d" % d, "2005-02-%02d" % d)
                             for d in range(1, 11)]),
               row("ET-05", [trade("SPY", "2026-12-01", "2026-12-07", "MONTH_PNL", -0.64)]))
    cur = hub(row("BD-02", []), row("ET-05", []))
    inc = G.trade_incident(prev, cur)
    assert inc["lost_by_row"] == {"BD-02": 10, "ET-05": 1}
    assert {x["row"] for x in inc["lost"]} == {"BD-02", "ET-05"}
    assert len([x for x in inc["lost"] if x["row"] == "BD-02"]) == 5  # capped, not dropped


# ------------------------------------------------------------------ CLI verdict
def _run(tmp_path, prev_doc, cur_doc, extra=()):
    prev_p = write_hub(tmp_path / "prev.json", prev_doc)
    cur_p = write_hub(tmp_path / "cur.json", cur_doc)
    table = tmp_path / "out" / "panel_freshness.json"
    rc = G.main(["--previous", prev_p, "--current", cur_p,
                 "--panel-dir", str(tmp_path / "panel"),
                 "--table-out", str(table), *extra])
    payload = __import__("json").loads(table.read_text(encoding="utf-8")) if table.exists() else None
    return rc, payload


def test_main_exits_nonzero_and_writes_the_incident_report(tmp_path):
    # ET-05 lost a whole SPY trade (n 407 -> 406) and its latest exit went back.
    prev = hub(row("ET-05", [trade("SPY", "2026-11-02", "2026-11-30"),
                             trade("SPY", "2026-12-01", "2026-12-07")]))
    cur = hub(row("ET-05", [trade("SPY", "2026-11-02", "2026-11-30")]))
    rc, payload = _run(tmp_path, prev, cur)
    assert rc == 1
    assert payload["verdict"] == "REGRESSION"
    assert payload["regressions"][0]["symbol"] == "SPY"
    assert payload["incident"]["closed_trades_lost"] == 1
    assert "max(exit_ts)" in payload["invariant"]


def test_main_passes_and_exits_zero_when_history_advances(tmp_path):
    prev = hub(row("FX-02", [trade("EURUSD=X", "2026-11-30", "2026-12-07")]))
    cur = hub(row("FX-02", [trade("EURUSD=X", "2026-11-30", "2026-12-08")]))
    rc, payload = _run(tmp_path, prev, cur)
    assert rc == 0 and payload["verdict"] == "PASS"


def test_main_refuses_an_allowance_without_a_reason(tmp_path):
    prev = hub(row("ET-05", [trade("SPY", "2026-12-01", "2026-12-07")]))
    cur = hub(row("ET-05", [trade("SPY", "2026-12-01", "2026-11-30")]))
    rc, _ = _run(tmp_path, prev, cur, extra=("--allow", "ET-05:SPY"))
    assert rc == 2


def test_main_records_an_allowed_violation_with_its_reason(tmp_path):
    prev = hub(row("ET-05", [trade("SPY", "2026-12-01", "2026-12-07")]))
    cur = hub(row("ET-05", [trade("SPY", "2026-12-01", "2026-11-30")]))
    rc, payload = _run(tmp_path, prev, cur,
                       extra=("--allow", "ET-05:SPY=rule re-specified 2026-12-08"))
    assert rc == 0 and payload["verdict"] == "PASS"
    assert payload["allowed"][0]["reason"] == "rule re-specified 2026-12-08"


# --------------------------------------------------------------- panel census
def test_panel_table_reports_convention_and_sessions_behind(tmp_path):
    panel = tmp_path / "panel"
    write_panel(panel, "SPY_1d.csv", OHLC, [
        ("2026-12-03", 1, 1, 1, 1, 1), ("2026-12-04", 1, 1, 1, 1, 1)])
    write_panel(panel, "TLT_1d.csv", OHLC, [
        ("2026-12-03", 1, 1, 1, 1, 1), ("2026-12-04", 1, 1, 1, 1, 1)])
    write_panel(panel, "EURUSD=X_1d.csv", OHLC, [
        ("2026-12-04", 1, 1, 1, 1, 1), ("2026-12-07", 1, 1, 1, 1, 1),
        ("2026-12-08", 1, 1, 1, 1, 1)])
    write_panel(panel, "GLD_1d.csv", CLOSE_ONLY, [
        ("2026-12-04", 1.0), ("2026-12-07", 1.0)])
    t = G.panel_table(str(panel), hub(row("EQ-08", [trade("SPY", "2026-12-01", "2026-12-04")])))
    assert t["panel_max"] == "2026-12-08"
    assert t["symbols"]["SPY"]["last_date"] == "2026-12-04"
    assert t["symbols"]["SPY"]["sessions_behind"] == 2
    assert t["symbols"]["SPY"]["convention"] == "ohlc"
    assert t["symbols"]["GLD"]["convention"] == "close_only"
    stale = {s["symbol"]: s["sessions_behind"] for s in t["stale"]}
    assert stale["SPY"] == 2 and stale["TLT"] == 2 and "EURUSD=X" not in stale
    assert any("close-only" in w for w in t["warnings"])
    assert "| SPY |" in t["table_markdown"]


def test_panel_table_flags_a_row_count_tiebreak_that_picks_a_staler_file(tmp_path):
    """panel_file() resolves by row count, not recency - the table must say so.

    This is the FX shadowing shape: a longer, older `GC_F_1d.csv` wins the
    resolver over the fresher ticker-as-is `GC=F_1d.csv` that ends two sessions
    later. Without this line a stopped feed looks like a healthy long history.
    """
    panel = tmp_path / "panel"
    write_panel(panel, "GC=F_1d.csv", OHLC, [
        ("2026-12-04", 1, 1, 1, 1, 1), ("2026-12-07", 1, 1, 1, 1, 1),
        ("2026-12-08", 1, 1, 1, 1, 1)])
    write_panel(panel, "GC_F_1d.csv", OHLC, [
        ("2026-12-01", 1, 1, 1, 1, 1), ("2026-12-02", 1, 1, 1, 1, 1),
        ("2026-12-03", 1, 1, 1, 1, 1), ("2026-12-04", 1, 1, 1, 1, 1)])
    t = G.panel_table(str(panel), hub(row("CM-05", [trade("GC=F", "2026-11-30", "2026-12-04")])))
    res = t["resolution"]["GC=F"]
    assert res["chosen"] == "GC_F_1d.csv" and res["freshest"] == "GC=F_1d.csv"
    assert any("row-count tiebreak" in w for w in t["warnings"])
    assert t["symbols"]["GC_F"]["fresher_candidate"]["file"] == "GC=F_1d.csv"


# --------------------------------------------------------------------- wiring
def test_cron_runner_invokes_the_gate_before_publishing():
    src = (ROOT / "tools" / "cron_explore_strategies.py").read_text(encoding="utf-8")
    assert "panel_freshness_gate.py" in src
    assert "--previous" in src and "git:HEAD" in src
    assert "panel_freshness.json" in src
    # the regen must return non-zero, not merely log a warning
    assert "sys.exit(main())" in src
    assert "return 1" in src
    # the yfinance refresh must log every symbol: the nine ETF/bond feeds that
    # went backwards were exactly the ones the 20-line tail dropped.
    i = src.index("yfinance refresh")
    assert "tail=0" in src[i - 200:i + 400]


def test_workflow_publishes_the_table_and_fails_the_run():
    wf = yaml.safe_load((ROOT / ".github/workflows/strategy-exploration.yml").read_text(encoding="utf-8"))
    steps = wf["jobs"]["explore"]["steps"]
    gate = [s for s in steps if s.get("id") == "gate"]
    assert gate, "the exploration workflow must keep a gate step"
    assert "panel_freshness_gate.py" in gate[0]["run"]
    assert "--table-out docs/strategy_hub/panel_freshness.json" in gate[0]["run"]
    commit = [s for s in steps if s.get("name") == "Commit updates"][0]
    assert "docs/strategy_hub/panel_freshness.json" in commit["run"]
    # Select the verdict step by BEHAVIOUR, not by its name. It was renamed to
    # "Run-level verdict (panel freshness, benchmark window, hub regenerated)" on
    # 2026-12-09; this assertion then failed with `assert []` even though the step
    # still exits 1 when freshness_ok is false. A step name is not the contract -
    # the non-zero exit is - so match on the run body instead.
    verdict = [s for s in steps
               if "steps.gate.outputs.freshness_ok" in (s.get("run") or "")]
    assert verdict, "a refusing regen must exit non-zero after the incident is committed"
    body = verdict[0]["run"]
    assert "exit 1" in body, "the verdict step must exit non-zero, not merely warn"
    assert '!= "true"' in body or "!= 'true'" in body, "it must test the gate output"


def _hint(line, panel):
    reg = {"row": "FX-02", "symbol": "EURUSD=X", "kind": "symbol",
           "previous": "2026-12-25", "current": "2026-12-23",
           "n_previous": 130, "n_current": 129}
    return G._fmt_regression(reg, panel)


def test_regression_line_names_the_panel_gap_when_the_source_stops_short():
    panel = {"symbols": {"EURUSD=X": {"last_date": "2026-12-24"}}}
    line = _hint(None, panel)
    assert "[panel EURUSD=X ends 2026-12-24" in line
    assert "source stopped serving bars" in line


def test_regression_line_has_no_gap_hint_when_the_panel_covers_the_exit():
    panel = {"symbols": {"EURUSD=X": {"last_date": "2026-12-25"}}}
    line = _hint(None, panel)
    assert "ends 2026-12-25" in line
    assert "source stopped serving bars" not in line


def test_regression_line_is_unchanged_without_a_panel():
    reg = {"row": "FX-02", "symbol": "EURUSD=X", "kind": "symbol",
           "previous": "2026-12-25", "current": "2026-12-23",
           "n_previous": 130, "n_current": 129}
    assert G._fmt_regression(reg) == ("REGRESSION row=FX-02 symbol=EURUSD=X kind=symbol "
                                      "latest_exit 2026-12-25 -> 2026-12-23 (n 130 -> 129)")


# ------------------------------------------------- null-close census (issue #2846)
def test_panel_table_counts_a_null_close_and_flags_the_last_row(tmp_path):
    """A bar with no close is not a bar: the census must say the file ends NULL.

    Measured 2026-12-27: EURUSD=X_1d.csv was 5986 rows ending 2026-12-25 in both
    the last passing run and the failing one, but the 12-25 row had OHLC and a
    null close. A row-count/last-date census alone reads that as fresh.
    """
    panel = tmp_path / "panel"
    write_panel(panel, "EURUSD=X_1d.csv", OHLC, [
        ("2026-12-23", 1, 1, 1, 1, 1),
        ("2026-12-24", 1, 1, 1, 1, 1),
        ("2026-12-25", 1.07, 1.07, 1.07, "", 0)])
    t = G.panel_table(str(panel), hub(row("FX-02", [trade("EURUSD=X", "2026-12-24", "2026-12-25")])))
    info = t["symbols"]["EURUSD=X"]
    assert info["last_date"] == "2026-12-25"
    assert info["null_close_rows"] == 1
    assert info["null_close_last_date"] == "2026-12-25"
    assert info["last_row_close_null"] is True
    assert any("null close" in w and "EURUSD=X" in w for w in t["warnings"]), t["warnings"]


def test_panel_table_does_not_flag_a_clean_panel(tmp_path):
    panel = tmp_path / "panel"
    write_panel(panel, "SPY_1d.csv", OHLC, [("2026-12-04", 1, 1, 1, 1, 1)])
    t = G.panel_table(str(panel), hub(row("EQ-08", [trade("SPY", "2026-12-01", "2026-12-04")])))
    assert t["symbols"]["SPY"]["null_close_rows"] == 0
    assert not any("null close" in w for w in t["warnings"])


def test_panel_table_reads_the_literal_nan_spelling(tmp_path):
    panel = tmp_path / "panel"
    write_panel(panel, "EURUSD=X_1d.csv", OHLC, [
        ("2026-12-24", 1, 1, 1, 1, 1), ("2026-12-25", 1, 1, 1, "NaN", 0)])
    t = G.panel_table(str(panel), hub(row("FX-02", [trade("EURUSD=X", "2026-12-24", "2026-12-25")])))
    assert t["symbols"]["EURUSD=X"]["null_close_rows"] == 1
