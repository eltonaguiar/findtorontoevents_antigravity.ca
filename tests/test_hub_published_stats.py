#!/usr/bin/env python3
"""Tests for tools/remint_hub_published_stats.py and its two publishers.

The contract this card fixes:

  * the published win rate is the row's own ledger rate (`winrate_pct`); a
    legacy alias may survive only when it reproduces that rate in its unit;
  * the claim is preserved as a claim (`winrate_claim_pct`), never as the rate;
  * `t_stat` is never published, and no row publishes a t at n<2.

Synthetic fixtures only: no 49 MB hub, no network.
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as SH          # noqa: E402
import remint_hub_published_stats as R  # noqa: E402


def trades(n=10, wins=6, start_day=1):
    return [{"symbol": "SPY", "side": "LONG",
             "entry_utc": "2026-01-%02dT14:30:00Z" % (start_day + i),
             "exit_utc": "2026-01-%02dT20:00:00Z" % (start_day + i),
             "net_pct": 1.0 if i < wins else -1.0, "tier": "BACKTEST"}
            for i in range(n)]


def row(rid, trs, **ev_extra):
    ev = {"n": len(trs), "trades": trs}
    ev.update(ev_extra)
    return {"id": rid, "name": rid, "status": "CANDIDATE", "evidence": ev}


def hub(rows):
    return {"generated_at": "2026-12-08T00:00:00+00:00", "strategies": rows}


# --------------------------------------------------------------------------
# strategy_hub publishers
# --------------------------------------------------------------------------
def test_publish_t_block_drops_the_legacy_alias_and_the_n1_t():
    ev = {"n": 1, "t": None, "t_stat": 0.0}
    SH.publish_t_block(ev, SH.cluster_t_block(trades(1, 1)))
    assert ev["t"] is None
    assert "t_stat" not in ev
    assert ev["t_source"].startswith("undefined")


def test_publish_t_block_publishes_the_clustered_t_at_n_ge_2():
    trs = trades(6, 4)
    ev = {"n": 6}
    SH.publish_t_block(ev, SH.cluster_t_block(trs))
    assert ev["t"] is not None and "t_stat" not in ev


def test_publish_win_rate_replaces_a_percent_claim_and_keeps_the_claim():
    ev = {"win_rate": 61.2}
    wr = SH.publish_win_rate(ev, {}, [1.0] * 510 + [-1.0] * 331)   # 60.68 %
    assert ev["winrate_pct"] == wr == 60.64
    assert ev["win_rate"] == wr            # the alias no longer publishes the claim
    assert ev["winrate_claim_pct"] == 61.2  # the claim is still there, labelled
    assert "winrate_note" in ev


def test_publish_win_rate_leaves_a_consistent_fraction_alias_alone():
    ev = {"win_rate": 0.5}
    wr = SH.publish_win_rate(ev, {}, [1.0] * 50 + [-1.0] * 50)
    assert wr == 50.0
    assert ev["win_rate"] == 0.5          # same number, same unit: untouched
    assert ev["winrate_pct"] == 50.0


def test_publish_win_rate_rewrites_a_fraction_that_is_a_different_rate():
    ev = {"win_rate": 0.51}
    SH.publish_win_rate(ev, {}, [1.0] * 50 + [-1.0] * 50)   # ledger 50 %
    assert ev["win_rate"] == 0.5


def test_win_rate_alias_tolerance_matches_the_reconciler():
    import hub_ledger_export as X
    assert SH.WIN_RATE_ABS_TOL == X.ABS_TOL
    assert SH.WIN_RATE_REL_TOL == X.REL_TOL
    # a 1-decimal display rounding agrees; a converted claim does not
    assert SH.win_rate_alias_agrees(63.9, 63.92) is True
    assert SH.win_rate_alias_agrees(61.2, 60.64) is False
    # 33.4 rounds 33.44 to 1dp but sits outside the reconciler's tolerance, so
    # the mint must re-publish it at its own precision (the N04 row)
    assert SH.win_rate_alias_agrees(33.4, 33.44) is False


# --------------------------------------------------------------------------
# the repair tool
# --------------------------------------------------------------------------
def write_hub(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(hub(rows), fh)


def test_check_fails_on_an_alias_claim_and_a_legacy_t_stat(tmp_path):
    p = str(tmp_path / "hub.json")
    write_hub(p, [
        row("CLEAN", trades(10, 6), winrate_pct=60.0, win_rate=60.0),
        row("CLAIM", trades(10, 6), winrate_pct=60.0, win_rate=70.0,
            winrate_claim_pct=70.0),
        row("ONE-1", trades(1, 1), t=None, t_stat=0.0),
    ])
    before = open(p, encoding="utf-8").read()
    assert R.main(["--hub", p, "--check"]) == 1
    assert open(p, encoding="utf-8").read() == before      # --check writes nothing


def test_apply_fixes_exactly_the_named_fields_and_then_passes(tmp_path):
    p = str(tmp_path / "hub.json")
    claim = row("CLAIM", trades(10, 6), winrate_pct=60.0, win_rate=70.0,
                winrate_claim_pct=70.0)
    claim["status_note"] = "untouched"
    rows = [
        row("CLEAN", trades(10, 6), winrate_pct=60.0, win_rate=60.0),
        claim,
        row("ONE-1", trades(1, 1), t=None, t_stat=0.0),
    ]
    write_hub(p, rows)
    assert R.main(["--hub", p, "--apply"]) == 0
    assert R.main(["--hub", p, "--check"]) == 0
    got = json.load(open(p, encoding="utf-8"))
    by = {r["id"]: r for r in got["strategies"]}
    assert by["CLEAN"]["evidence"] == rows[0]["evidence"]          # byte-identical
    assert by["CLAIM"]["evidence"]["win_rate"] == 60.0
    assert by["CLAIM"]["evidence"]["winrate_claim_pct"] == 70.0    # claim kept
    assert by["CLAIM"]["status_note"] == "untouched"
    assert "t_stat" not in by["ONE-1"]["evidence"]
    assert by["ONE-1"]["evidence"]["t"] is None


def test_apply_fills_the_win_rate_a_ledger_bearing_row_never_published(tmp_path):
    """BD-02/04/08/10 and CR-08 gained a ledger without a win rate: n>0 and
    winrate_pct absent. The repair publishes the ledger's own rate."""
    p = str(tmp_path / "hub.json")
    write_hub(p, [row("BD-02", trades(10, 4))])       # 40 %
    assert R.main(["--hub", p, "--apply"]) == 0
    ev = json.load(open(p, encoding="utf-8"))["strategies"][0]["evidence"]
    assert ev["winrate_pct"] == 40.0
