"""Tests for tools/h119_trailing20_monitor.py (pre-registered H-119 filter)."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.h119_trailing20_monitor import (  # noqa: E402
    FORWARD_START, filter_taken, forward_only, gate_verdict, h119_rows, net_ret, summarize,
)


def _row(ts, net_px=1.0, cls="H-119", side="LONG", entry=100.0):
    return {"hypothesis_id": cls, "closed_at": ts, "side": side,
            "entry_px": entry, "exit_px": entry * (1 + net_px), "fees": 0, "funding": 0}


def test_net_ret_direction_and_costs():
    long_row = {"entry_px": 100, "exit_px": 110, "side": "LONG", "fees": 0.01, "slippage_bps": 10}
    got = net_ret(long_row)
    assert got is not None and abs(got - (0.10 - 0.01 - 0.001)) < 1e-9
    short_row = {"entry_px": 100, "exit_px": 90, "side": "SHORT"}
    got = net_ret(short_row)
    assert got is not None and abs(got - 0.10) < 1e-9
    assert net_ret({"entry_px": 0, "exit_px": 1}) is None


def test_h119_rows_filters_and_sorts():
    rows = [_row("2026-12-02", 0.01), _row("2026-12-01", 0.02), _row("2026-12-03", 0.03, cls="H-2026-11-19-01")]
    pairs = h119_rows(rows)
    assert [ts for ts, _ in pairs] == ["2026-12-01", "2026-12-02"]


def test_filter_skips_after_negative_trailing_window():
    # the window is over ALL prior rows (spec), so once 20 negatives accumulate
    # every following row is skipped until the window's mean turns >= 0
    pairs = [(f"2026-11-{i+1:02d}", -0.01) for i in range(20)] + [("2026-12-01", 0.02)]
    pairs += [("2026-12-02", 0.02)]
    taken = filter_taken(pairs)
    # first 20 rows have no full window yet -> taken; rows 21-22 see a negative window
    assert len(taken) == 20
    assert taken[-1][0] == "2026-11-20"


def test_forward_only_excludes_pre_registration_rows():
    taken = [("2026-12-19T00:00:00Z", 0.5), (FORWARD_START, 0.1), ("2026-12-20T00:00:00Z", -0.05)]
    assert forward_only(taken) == [0.1, -0.05]


def test_gate_needs_n_before_verdict():
    assert gate_verdict(summarize([0.01] * 10)).startswith("NOT_YET")


def test_gate_kills_on_low_t():
    # n>=100, positive mean but a wide dispersion -> t below 1.96
    rets = [0.10, -0.09] * 60
    stats = summarize(rets)
    assert stats["n"] == 120
    assert gate_verdict(stats).startswith("KILL")
