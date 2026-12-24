"""Tests for tools/genome_provenance_gate.py.

The gate exists because the 2026-12-24 DARWIN run committed fabricated prices
(ETHUSDT 26484.45 / SOLUSDT 62167.42 against real 1567.03 / 60.98). Each test
below is one way that file could have been caught before `git commit`.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import genome_provenance_gate as gate  # noqa: E402

NOW = datetime(2026, 12, 24, 18, 0, tzinfo=timezone.utc)


def _picks(**over):
    payload = {
        "generated_at": (NOW - timedelta(minutes=5)).isoformat(),
        "system": "genetic_programmer",
        "data_source": "real",
        "synthetic_symbols": [],
        "total_picks": 1,
        "picks": [{"symbol": "ETHUSDT", "direction": "LONG", "data_source": "real"}],
    }
    payload.update(over)
    return payload


def _portfolios(positions):
    return {
        "generated_at": (NOW - timedelta(minutes=2)).isoformat(),
        "system": "darwin_portfolio_tracker",
        "portfolios": {"genesis": {"name": "GENESIS", "open_positions": positions}},
    }


@pytest.fixture
def files(tmp_path, monkeypatch):
    def write(picks=None, portfolios=None):
        p = tmp_path / "gp_active_picks.json"
        q = tmp_path / "darwin_portfolios.json"
        p.write_text(json.dumps(picks if picks is not None else _picks()))
        q.write_text(json.dumps(portfolios if portfolios is not None
                                else _portfolios([{"symbol": "ETHUSDT", "entry_price": 1560.0}])))
        monkeypatch.setattr(gate, "PICKS", p)
        monkeypatch.setattr(gate, "PORTFOLIOS", q)
        monkeypatch.setattr(gate, "SIBLINGS", [])
        # Freeze the gate's clock at NOW. Without this, a fixture stamped NOW-5min
        # is audited against the real wall clock, so from NOW + 175 minutes on the
        # age check refuses a "clean" payload and this file goes permanently red on
        # every branch. Patching the module-level _now() covers audit() and main()
        # in one place and survives a refactor that stops passing `now` explicitly.
        monkeypatch.setattr(gate, "_now", lambda: NOW)
    return write


def _audit(**kw):
    kw.setdefault("now", NOW)
    kw.setdefault("price_lookup", lambda sym: {"ETHUSDT": 1567.03, "SOLUSDT": 60.98}.get(sym))
    return gate.audit(**kw)


def test_clean_run_passes(files):
    files()
    result = _audit()
    assert result["ok"], result
    assert result["errors"] == []


def test_synthetic_label_is_refused(files):
    files(picks=_picks(data_source="synthetic", synthetic_symbols=["ETHUSDT"]))
    result = _audit()
    assert not result["ok"]
    assert any("fabricated bars may not be published" in e for e in result["errors"])


def test_missing_label_is_refused(files):
    payload = _picks()
    payload.pop("data_source")
    files(picks=payload)
    assert not _audit()["ok"]


def test_real_label_with_synthetic_symbols_is_refused(files):
    files(picks=_picks(synthetic_symbols=["ETHUSDT"]))
    assert not _audit()["ok"]


def test_stale_picks_are_refused(files):
    files(picks=_picks(generated_at=(NOW - timedelta(hours=6)).isoformat()))
    result = _audit()
    assert not result["ok"]
    assert any("did not produce this cycle" in e for e in result["errors"])


def test_the_2026_12_24_numbers_are_caught_by_the_price_check(files):
    """The exact fabricated entries: 16.8x and 1019x above the real quote."""
    files(portfolios=_portfolios([
        {"symbol": "ETHUSDT", "entry_price": 26484.45163195362},
        {"symbol": "SOLUSDT", "entry_price": 62167.421123003165},
    ]))
    result = _audit()
    assert not result["ok"]
    joined = " ".join(result["errors"])
    assert "ETHUSDT" in joined and "SOLUSDT" in joined
    assert "not market data" in joined


def test_a_normal_price_move_passes(files):
    files(portfolios=_portfolios([{"symbol": "ETHUSDT", "entry_price": 1900.0}]))
    assert _audit()["ok"], _audit()["errors"]


def test_zero_entry_price_is_refused(files):
    """gp_active_picks.json ships entry_price 0; a zero here is not a position."""
    files(portfolios=_portfolios([{"symbol": "ETHUSDT", "entry_price": 0}]))
    assert not _audit()["ok"]


def test_price_check_can_be_disabled(files):
    files(portfolios=_portfolios([{"symbol": "SOLUSDT", "entry_price": 62167.42}]))
    assert _audit(price_check=False)["ok"]


def test_no_live_quote_warns_instead_of_failing(files):
    files(portfolios=_portfolios([{"symbol": "WATTSUSDT", "entry_price": 3.0}]))
    result = _audit(price_lookup=lambda s: None)
    assert result["ok"], result["errors"]
    assert any("price cross-check did not run" in w for w in result["warnings"])


def test_missing_pick_file_is_refused(files, monkeypatch, tmp_path):
    files()
    monkeypatch.setattr(gate, "PICKS", tmp_path / "nope.json")
    assert not _audit()["ok"]


def test_unreadable_json_is_refused(files, tmp_path, monkeypatch):
    files()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    monkeypatch.setattr(gate, "PICKS", bad)
    result = _audit()
    assert not result["ok"]
    assert any("not readable JSON" in e for e in result["errors"])


def test_stale_sibling_only_warns(files, tmp_path, monkeypatch):
    files()
    sib = tmp_path / "mape_active_picks.json"
    sib.write_text(json.dumps({"generated_at": (NOW - timedelta(hours=9)).isoformat()}))
    monkeypatch.setattr(gate, "SIBLINGS", [sib])
    result = _audit()
    assert result["ok"], result["errors"]
    assert any("did not evolve" in w for w in result["warnings"])


def test_report_lines_are_annotations():
    lines = gate.report({"ok": False, "errors": ["boom"], "warnings": ["meh"]})
    assert lines[0].startswith("::error title=genome provenance::")
    assert lines[1].startswith("::warning title=genome provenance::")
    assert "REFUSED" in lines[-1]


def test_main_exits_nonzero_on_refusal(files, capsys):
    files(picks=_picks(data_source="synthetic", synthetic_symbols=["ETHUSDT"]))
    assert gate.main(["--no-price-check"]) == 1
    assert "::error" in capsys.readouterr().out


def test_main_exits_zero_when_clean(files):
    # The fixture freezes gate._now() at NOW, so main() no longer reads the wall
    # clock and this stays green whenever CI runs. Before that, it inverted for
    # good once the real clock passed 20:55Z on 2026-12-24.
    files()
    assert gate.main([]) == 0


def test_main_still_refuses_a_stale_payload(files, capsys):
    """The age gate must keep biting; freezing the clock is not a way to hide it.

    This is the counterweight to the frozen fixture: if _now() were patched to
    something the age check never looks at, or the age check were relaxed, this
    fails while test_main_exits_zero_when_clean still passes.
    """
    files(picks=_picks(generated_at=(NOW - timedelta(hours=6)).isoformat()))
    assert gate.main([]) != 0
    out = capsys.readouterr().out
    assert "did not produce this cycle" in out
    assert "min old (limit 180)" in out


def test_workflow_runs_the_gate_before_the_commit():
    yml = (ROOT / ".github" / "workflows" / "darwin-evolution.yml").read_text(encoding="utf-8")
    assert "genome_provenance_gate.py" in yml
    gate_at = yml.index("genome_provenance_gate.py")
    commit_at = yml.index("git commit -m \"DARWIN ENGINE")
    assert gate_at < commit_at, "the gate must run before the commit step"


def test_workflow_does_not_enable_synthetic_data():
    yml = (ROOT / ".github" / "workflows" / "darwin-evolution.yml").read_text(encoding="utf-8")
    assert "GENOME_ALLOW_SYNTHETIC: \"1\"" not in yml
    assert "GENOME_ALLOW_SYNTHETIC: 1" not in yml
