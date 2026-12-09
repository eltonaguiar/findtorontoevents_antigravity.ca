"""Row-identity guard (kanban t_e3de3c8c).

A closed-pick row may carry a symbol in its id (``iso_<src>_<SYM>_<digits>`` or
``<system>::<SYM>::<stamp>``). When a merge/backfill grafts one pick's fields
into another pick's row the id and the payload stop agreeing and the book
publishes a chimera: id ``..._ARBUSDT_...`` (crypto SHORT entered 0.1176) with
payload ``NZDUSD=X`` and an ``exit_price`` of 0.1123 (ARB-scale). That row then
enters the PF registry under the wrong asset class.

These tests pin:
  * id-symbol extraction for both id shapes (and no false positives),
  * conflict detection incl. suffix equivalence and the allowlist escape hatch,
  * the quarantine registry (drop + record, idempotent),
  * that every closed-pick writer calls the guard.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine import row_identity as ri  # noqa: E402


CHIMERA = {
    "id": "iso_battleground_luxalgo_ARBUSDT_8170007329",
    "strategy": "forex_zscore_200d_fade",
    "symbol": "NZDUSD=X",
    "category": "forex",
    "asset_class": "CRYPTO",
    "status": "WON",
    "entry_price": None,
    "exit_price": 0.1123,
    "pnl_pct": 0.045068,
    "dedup_key": "f5b81171302aba1e",
}


# ---------------------------------------------------------------- id parsing
@pytest.mark.parametrize("pid,expected", [
    ("iso_battleground_luxalgo_ARBUSDT_8170007329", "ARBUSDT"),
    ("iso_regime_terminal_QQQ_924016458", "QQQ"),
    ("iso_battleground_luxalgo_WIFUSDT_5821597090", "WIFUSDT"),
    ("multi_asset_forex_rsi2::AUDUSD=X::2026-11-16_2149", "AUDUSD=X"),
    ("multi_asset_cot_positioning::GC=F::2026-12-03_0553", "GC=F"),
])
def test_symbol_from_id(pid, expected):
    assert ri.symbol_from_id(pid) == expected


@pytest.mark.parametrize("pid", [
    "",
    None,
    "b0c94efc-d3e2-4ef0-9955-dcdd413a9a02",
    "v1::fallback::TLT|LONG|etf_risk_parity||ETF",   # synthetic outcome key
    "iso_short",
])
def test_symbol_from_id_unknown_shapes(pid):
    assert ri.symbol_from_id(pid) == ""


# ------------------------------------------------------------ conflict logic
def test_arbusdt_chimera_is_flagged():
    reason = ri.identity_conflict(CHIMERA)
    assert "ARBUSDT" in reason and "NZDUSD=X" in reason


def test_payload_match_is_clean():
    row = {"id": "iso_battleground_luxalgo_ARBUSDT_8170007329", "symbol": "ARBUSDT"}
    assert ri.identity_conflict(row) == ""


@pytest.mark.parametrize("id_symbol,payload_symbol", [
    ("EURUSD=X", "EURUSD=X"),
    ("EURUSD", "EURUSD=X"),      # suffix is formatting, not identity
    ("BTC-USD", "BTCUSDT"),      # quote convention is formatting
    ("btcusdt", "BTCUSDT"),      # case is formatting
])
def test_formatting_is_not_identity(id_symbol, payload_symbol):
    row = {"id": f"iso_x_{id_symbol}_1234567890", "symbol": payload_symbol}
    assert ri.identity_conflict(row) == ""


@pytest.mark.parametrize("id_symbol,payload_symbol", [
    ("ADAUSDT", "STXUSDT"),
    ("XRPUSDT", "ICPUSDT"),
    ("QQQ", "NG=F"),
])
def test_cross_instrument_is_a_conflict(id_symbol, payload_symbol):
    row = {"id": f"iso_x_{id_symbol}_1234567890", "symbol": payload_symbol}
    assert ri.identity_conflict(row)


def test_missing_symbol_is_not_a_conflict():
    # fail-open: no payload symbol means we cannot disprove the id
    assert ri.identity_conflict({"id": "iso_x_ARBUSDT_1234567890"}) == ""


def test_allowlist_clears_a_conflict():
    assert ri.identity_conflict(CHIMERA, allowlist=[CHIMERA["id"]]) == ""


# ---------------------------------------------------------------- quarantine
def test_quarantine_rows_drops_and_records(tmp_path, monkeypatch):
    registry = tmp_path / "row_identity_quarantine.json"
    monkeypatch.setattr(ri, "DEFAULT_REGISTRY", registry)
    clean = {"id": "iso_x_ETHUSDT_1234567890", "symbol": "ETHUSDT"}
    kept, dropped = ri.quarantine_rows([CHIMERA, clean], label="test-book")
    assert kept == [clean]
    assert dropped == [CHIMERA]
    reg = json.loads(registry.read_text())
    assert reg["schema"] == ri.REGISTRY_SCHEMA
    assert [r["id"] for r in reg["rows"]] == [CHIMERA["id"]]
    assert reg["rows"][0]["row"]["exit_price"] == 0.1123  # payload retained
    assert reg["rows"][0]["source"] == "test-book"


def test_quarantine_is_idempotent(tmp_path, monkeypatch):
    registry = tmp_path / "row_identity_quarantine.json"
    monkeypatch.setattr(ri, "DEFAULT_REGISTRY", registry)
    ri.quarantine_rows([CHIMERA], label="a")
    ri.quarantine_rows([CHIMERA], label="b")
    reg = json.loads(registry.read_text())
    assert len(reg["rows"]) == 1


def test_quarantine_respects_registry_allowlist(tmp_path, monkeypatch):
    registry = tmp_path / "row_identity_quarantine.json"
    registry.write_text(json.dumps({"rows": [], "alias_allowlist": [CHIMERA["id"]]}))
    monkeypatch.setattr(ri, "DEFAULT_REGISTRY", registry)
    kept, dropped = ri.quarantine_rows([CHIMERA])
    assert dropped == [] and kept == [CHIMERA]


def test_quarantine_fails_soft_on_non_list():
    kept, dropped = ri.quarantine_rows({"not": "a list"}, persist_registry=False)
    assert dropped == []


# ------------------------------------------------------------------- wiring
@pytest.mark.parametrize("rel,needle", [
    ("alpha_engine/outcome_resolver.py", "_quarantine_identity_conflicts"),
    ("alpha_engine/force_close_breached.py", "_quarantine_identity_conflicts"),
    ("alpha_engine/active_picks_sync.py", "identity_conflict"),
    ("alpha_engine/isolated_signal_integrator.py", "identity_conflict"),
])
def test_closed_pick_writers_call_the_guard(rel, needle):
    src = (REPO_ROOT / rel).read_text(encoding="utf-8")
    assert needle in src, f"{rel} no longer applies the row-identity guard"
