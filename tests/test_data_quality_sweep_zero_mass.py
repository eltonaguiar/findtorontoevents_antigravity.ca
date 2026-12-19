"""Zero-mass PF guard in tools/data_quality_sweep.py.

A profit factor is only a ratio of real outcomes when most resolved trades
actually moved. The pick book is dominated by rows whose pnl_pct is exactly
0.0, so a strategy can display a high PF from a handful of wins while its
expectancy is ~0. These tests pin the three decisions of the guard: which
rows count, when a strategy is flagged, and when it is spared.
"""
import json

import pytest

from tools import data_quality_sweep as dqs


def _row(strategy: str, pnl: float, status: str = "CLOSED") -> dict:
    return {"strategy": strategy, "pnl_pct": pnl, "status": status}


def _write(tmp_path, rows):
    path = tmp_path / "closed_picks.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    return path


@pytest.fixture()
def closed(tmp_path, monkeypatch):
    def _install(rows):
        path = _write(tmp_path, rows)
        monkeypatch.setattr(dqs, "CLOSED", path)
        return dqs.check_closed()

    return _install


def _zero_mass(result):
    return [f for f in result["findings"] if f["kind"] == "zero_mass_profit_factor"]


def test_high_pf_on_majority_flat_rows_is_flagged(closed):
    # 30 flat + 10 wins, no losses: flat share 0.75, PF is censored (no losses).
    rows = [_row("flatty", 0.0) for _ in range(30)] + [_row("flatty", 1.0) for _ in range(10)]
    result = closed(rows)
    flagged = _zero_mass(result)
    assert len(flagged) == 1
    detail = flagged[0]["detail"][0]
    assert detail["strategy"] == "flatty"
    assert detail["n"] == 40
    assert detail["flat_share"] == 0.75
    assert detail["pf_ex_flat"] is None  # no losing trades -> censored, not a ratio


def test_high_pf_from_few_wins_is_flagged_with_its_pf(closed):
    # flat share 0.75; wins 5*2.0=10, losses 5*1.0=5 -> PF 2.0.
    rows = (
        [_row("luckbox", 0.0) for _ in range(30)]
        + [_row("luckbox", 2.0) for _ in range(5)]
        + [_row("luckbox", -1.0) for _ in range(5)]
    )
    detail = _zero_mass(closed(rows))[0]["detail"][0]
    assert detail["strategy"] == "luckbox"
    assert detail["pf_ex_flat"] == 2.0
    assert detail["flat_share"] == 0.75


def test_flat_share_below_half_is_spared(closed):
    # 10 flat of 40: share 0.25, PF 1.0.
    rows = (
        [_row("honest", 0.0) for _ in range(10)]
        + [_row("honest", 1.0) for _ in range(10)]
        + [_row("honest", -1.0) for _ in range(20)]
    )
    assert _zero_mass(closed(rows)) == []


def test_mostly_flat_but_low_pf_is_spared(closed):
    # flat share 0.625, wins 8*1.0=8, losses 7*1.0=7 -> PF 1.14 < 1.5.
    rows = (
        [_row("meh", 0.0) for _ in range(25)]
        + [_row("meh", 1.0) for _ in range(8)]
        + [_row("meh", -1.0) for _ in range(7)]
    )
    assert _zero_mass(closed(rows)) == []


def test_small_sample_is_spared(closed):
    # Same pathological shape, but only 29 resolved rows < ZERO_MASS_MIN_ROWS.
    rows = [_row("tiny", 0.0) for _ in range(25)] + [_row("tiny", 1.0) for _ in range(4)]
    assert _zero_mass(closed(rows)) == []


def test_only_the_zero_mass_strategy_is_listed(closed):
    rows = (
        [_row("bad", 0.0) for _ in range(30)]
        + [_row("bad", 1.0) for _ in range(10)]
        + [_row("good", 1.0) for _ in range(15)]
        + [_row("good", -1.0) for _ in range(15)]
    )
    detail = _zero_mass(closed(rows))[0]["detail"]
    assert [d["strategy"] for d in detail] == ["bad"]


def test_unresolved_rows_do_not_count(closed):
    # 29 flat OPEN rows must not push the strategy over the sample floor.
    rows = (
        [_row("pending", 0.0, status="OPEN") for _ in range(25)]
        + [_row("pending", 1.0) for _ in range(4)]
    )
    assert _zero_mass(closed(rows)) == []
