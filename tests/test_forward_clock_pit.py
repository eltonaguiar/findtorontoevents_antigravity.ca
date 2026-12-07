"""Tests for the frontier forward clock, its PIT gate, and digest registration status."""
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import tools.forward_clock_frontier as fc  # noqa: E402
from tools.pit_universe_check import _score, eligible_symbols  # noqa: E402
from tools.strategy_frontier_loop import _registered_specs  # noqa: E402


def _rec(n=30, mean=1.0, t_raw=5.0, t_cl=5.0, clusters=30, pf=1.5):
    return {"n": n, "mean_net_pct": mean, "t_raw": t_raw, "t_clustered": t_cl,
            "clusters": clusters, "pf": pf}


def test_verdict_underpowered_is_untested_never_pass():
    v, why = fc.verdict(_rec(n=5))
    assert v == "UNTESTED"
    assert "only 5" in why


def test_verdict_kills_negative_mean_at_full_size():
    v, why = fc.verdict(_rec(mean=-0.2))
    assert v == "KILL" and "mean net" in why


def test_verdict_untested_when_clusters_short():
    v, _ = fc.verdict(_rec(clusters=8, t_cl=9.0))
    assert v == "UNTESTED"


def test_verdict_kills_clustered_leg():
    v, why = fc.verdict(_rec(t_cl=1.4))
    assert v == "KILL" and "clustered t" in why


def test_verdict_kills_raw_leg():
    v, why = fc.verdict(_rec(t_raw=1.2))
    assert v == "KILL" and "raw t" in why


def test_verdict_passes_only_when_every_leg_clears():
    v, _ = fc.verdict(_rec())
    assert v == "PASS"


def test_pit_missing_blocks_equity_promotion(monkeypatch, tmp_path):
    monkeypatch.setattr(fc, "PIT_JSON", str(tmp_path / "absent.json"))
    status, promotable = fc.pit_status({"family": "xs_momentum", "lookback": 21, "top_k": 1})
    assert status == "MISSING" and promotable is False


def test_pit_universe_dependent_blocks_promotion(monkeypatch, tmp_path):
    p = tmp_path / "pit.json"
    p.write_text('{"pit": {"lb21_top1": {"verdict": "UNIVERSE_DEPENDENT"}}}')
    monkeypatch.setattr(fc, "PIT_JSON", str(p))
    status, promotable = fc.pit_status({"family": "xs_momentum", "lookback": 21, "top_k": 1})
    assert status == "UNIVERSE_DEPENDENT" and promotable is False


def test_pit_holds_still_carries_delisting_caveat(monkeypatch, tmp_path):
    p = tmp_path / "pit.json"
    p.write_text('{"pit": {"lb63_top2": {"verdict": "HOLDS_ON_PIT_UNIVERSE"}}}')
    monkeypatch.setattr(fc, "PIT_JSON", str(p))
    status, promotable = fc.pit_status({"family": "xs_momentum", "lookback": 63, "top_k": 2})
    assert status == "PIT_HOLDS_DELISTING_BIAS_REMAINS" and promotable is True


def test_single_instrument_is_not_blocked_by_pit():
    status, promotable = fc.pit_status({"family": "drawdown_recovery"})
    assert status == "N/A_SINGLE_INSTRUMENT" and promotable is True


def _frame(start, n=400, drift=0.001):
    idx = pd.date_range(start, periods=n, freq="D")
    close = [100.0 * (1 + drift) ** i for i in range(n)]
    return pd.DataFrame({"open": close, "high": close, "low": close,
                         "close": close}, index=idx)


def test_pit_eligibility_requires_history_before_the_date():
    young = _frame("2024-01-01")
    old = _frame("2020-01-01")
    frames = {"YOUNG": young, "OLD": old}
    month_end = pd.Timestamp("2024-03-29")
    got = eligible_symbols(frames, month_end, lookback=126)
    assert "YOUNG" not in got          # only ~60 bars by then
    assert "OLD" in got


def test_pit_score_reports_both_t_legs():
    idx = pd.date_range("2020-01-01", periods=40, freq="30D")
    trades = [{"entry_ts": str(d.date()), "net_pct": 1.0} for d in idx]
    rec = _score(trades)
    expected = len({t["entry_ts"][:7] for t in trades})
    assert rec["n"] == 40 and rec["clusters"] == expected
    # identical returns give zero variance, so no t is defined -- not a pass
    assert rec["t_clustered"] is None


def test_registered_specs_maps_the_seven_frontier_entries():
    reg = _registered_specs()
    assert len(reg) == 7
    assert reg["851aaabb5510"] == "H-316"
    assert all(v.startswith("H-") for v in reg.values())


def test_write_gate_ignores_generated_at(tmp_path):
    """A tick with no new evidence must not dirty the report files."""
    import json
    p = tmp_path / "doc.json"
    p.write_text(json.dumps({"generated_at": "2026-12-07T00:00:00+00:00", "rows": [1]}))
    assert not fc._changed({"generated_at": "2026-12-08T00:00:00+00:00", "rows": [1]}, str(p))
    assert fc._changed({"generated_at": "2026-12-08T00:00:00+00:00", "rows": [2]}, str(p))
    assert fc._changed({"rows": [1]}, str(tmp_path / "missing.json"))


def test_write_gate_treats_tuples_as_lists(tmp_path):
    """Fresh docs carry tuples, files carry lists: that is not a change.

    Without this the gate never fires and every tick rewrites the report.
    """
    import json
    p = tmp_path / "doc.json"
    p.write_text(json.dumps({"generated_at": "a", "rows": [{"ci": [None, 1.5]}]}))
    assert not fc._changed({"generated_at": "b", "rows": [{"ci": (None, 1.5)}]}, str(p))
