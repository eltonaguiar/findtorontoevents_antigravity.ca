"""Regression tests: isolated_signal_integrator must consult
``audit_trail.quality_gates.BLOCKED_SOURCE_SYSTEMS``.

Background (Refs #2629): PR #2650 added ``genome_mutation_lab`` to
``BLOCKED_SOURCE_SYSTEMS`` (now 32 members), so ``is_blocked_source_system``
and ``passes_active_gate`` reject it. But ``integrate_isolated_signals`` never
checked that list, so a mutation-lab pick staged from
``genome/data/mutation_lab_picks.json`` still passed integration as
``genome_mutation_lab: 1 loaded -> 1 passed``.

These tests pin the guard at the integrator:

* a pick from a blocked source is refused (not returned) and the reason is
  logged;
* the guard is the existing quality_gates helper (the list is not duplicated);
* a blocked ``source_system`` carried on the raw pick is refused even when the
  normalizer relabels it to an allowed source;
* a blocked ``source_system`` produced by a normalizer is refused even when the
  SOURCES entry name and the raw pick are allowed;
* an unblocked source still loads normally.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import alpha_engine.isolated_signal_integrator as iso
from audit_trail import quality_gates as qg


MUTATION_LAB_REL = "genome/data/mutation_lab_picks.json"
GENOME_REL = "genome/data/active_picks.json"


@pytest.fixture
def integrator(monkeypatch, tmp_path):
    """Point the integrator's REPO_ROOT at an empty temp dir."""
    monkeypatch.setattr(iso, "REPO_ROOT", tmp_path)
    monkeypatch.delenv("MAX_CONCURRENT_PER_SYMBOL", raising=False)
    return iso


def _mutation_lab_pick(source_system: str = "mutation_lab") -> dict:
    """Same shape as genome.mutation_lab.promoter writes."""
    return {
        "symbol": "BTCUSDT",
        "direction": "SHORT",
        "entry_price": 49333.97,
        "take_profit": 46839.6,
        "stop_loss": 50807.92,
        "confidence": 0.78,
        "strategy": "C2_inv_mom_PriceRocMeanReversio",
        "source_system": source_system,
        "trust_tier": "SANDBOX",
        "mutation_type": "loser_invert",
        "parent_strategy": "AdaptiveMomentum",
        "timestamp": "2026-12-25T00:48:08+00:00",
        "category": "crypto",
    }


def _genome_pick(**overrides) -> dict:
    pick = {
        "symbol": "ETHUSDT",
        "direction": "LONG",
        "entry_price": 3000.0,
        "take_profit": 3060.0,
        "stop_loss": 2940.0,
        "confidence": 0.65,
        "strategy": "genome_trend",
        "status": "ACTIVE",
        "timestamp": "2026-12-25T00:48:08+00:00",
    }
    pick.update(overrides)
    return pick


def _stage(repo_root: Path, rel_path: str, payload: object) -> None:
    target = repo_root / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload), encoding="utf-8")


# ---------------------------------------------------------------- blocked
def test_blocked_mutation_lab_source_is_skipped(integrator, tmp_path, capsys):
    """The exact residual gap: a genome_mutation_lab pick must not pass."""
    assert qg.is_blocked_source_system("genome_mutation_lab") is True
    _stage(tmp_path, MUTATION_LAB_REL, {"picks": [_mutation_lab_pick()]})

    out = integrator.integrate_isolated_signals(existing_picks=[])

    assert out == [], f"blocked genome_mutation_lab pick was integrated: {out}"
    captured = capsys.readouterr().out
    assert "Skipping source genome_mutation_lab" in captured
    assert "BLOCKED_SOURCE_SYSTEMS: genome_mutation_lab" in captured


def test_guard_uses_the_quality_gates_helper(integrator):
    """The integrator imports the existing helper, so the list stays single-source."""
    assert integrator.is_blocked_source_system is qg.is_blocked_source_system
    assert integrator._blocked_source_reason("genome_mutation_lab") == (
        "BLOCKED_SOURCE_SYSTEMS: genome_mutation_lab"
    )
    assert integrator._blocked_source_reason("QuanEngine") == (
        "BLOCKED_SOURCE_SYSTEMS: QuanEngine"
    )
    assert integrator._blocked_source_reason("genome") == ""


def test_removing_the_guard_lets_the_blocked_pick_through(
    integrator, tmp_path, monkeypatch
):
    """If the guard is neutralized the pick passes, so the refusal above is the guard's doing."""
    _stage(tmp_path, MUTATION_LAB_REL, {"picks": [_mutation_lab_pick()]})
    monkeypatch.setattr(integrator, "is_blocked_source_system", lambda _name: False)

    out = integrator.integrate_isolated_signals(existing_picks=[])

    assert len(out) == 1
    assert out[0]["source_system"] == "genome_mutation_lab"


def test_blocked_raw_source_system_refused_from_allowed_file(
    integrator, tmp_path, capsys
):
    """Defense-in-depth: an unblocked SOURCES entry whose raw pick carries a
    blocked source_system is refused even though the normalizer relabels it to
    an allowed source (genome)."""
    _stage(tmp_path, GENOME_REL, [
        _genome_pick(),
        _genome_pick(symbol="SOLUSDT", source_system="quan_engine"),
    ])

    out = integrator.integrate_isolated_signals(existing_picks=[])

    assert [p["symbol"] for p in out] == ["ETHUSDT"]
    captured = capsys.readouterr().out
    assert "Blocked pick SOLUSDT" in captured
    assert "BLOCKED_SOURCE_SYSTEMS: quan_engine" in captured


def test_blocked_normalized_source_system_refused(
    integrator, tmp_path, monkeypatch, capsys
):
    """Defense-in-depth: a pick the normalizer labels with a blocked source is
    refused even when the SOURCES entry name and the raw pick are allowed."""
    _stage(tmp_path, GENOME_REL, [_genome_pick()])

    def _normalize_to_blocked(pick):
        return {
            "symbol": pick["symbol"],
            "direction": pick["direction"],
            "confidence": pick["confidence"],
            "strategy": pick["strategy"],
            "source_system": "genome_mutation_lab",
        }

    monkeypatch.setitem(integrator._NORMALIZERS, "genome", _normalize_to_blocked)

    out = integrator.integrate_isolated_signals(existing_picks=[])

    assert out == []
    assert "BLOCKED_SOURCE_SYSTEMS: genome_mutation_lab" in capsys.readouterr().out


# ---------------------------------------------------------------- unblocked
def test_unblocked_source_loads_normally(integrator, tmp_path):
    """Negative control: an unblocked source still integrates as before."""
    assert qg.is_blocked_source_system("genome") is False
    _stage(tmp_path, GENOME_REL, [_genome_pick()])

    out = integrator.integrate_isolated_signals(existing_picks=[])

    assert len(out) == 1
    assert out[0]["symbol"] == "ETHUSDT"
    assert out[0]["source_system"] == "genome"
    assert out[0]["original_source"] == "genome"
    assert out[0]["status"] == "ACTIVE"
