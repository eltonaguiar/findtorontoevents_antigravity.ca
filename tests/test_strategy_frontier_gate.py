"""Tests for the strategy frontier gate's honesty fixes (2026-12-07).

Covers:
  * entry-month clustered t (overlapping xs_momentum trades are not independent)
  * the gate refusing a spec that passes on raw OOS t but fails clustered
  * digest verdicts never printing a failure as "pass"
  * --report preserving the last tested batch
  * gap-aware stop/target fills in registry_measure.scan
  * a spec whose run raises is recorded, counted in the gate denominator, and
    abandoned after MAX_ATTEMPTS instead of being retried forever
"""
import json
import os
import sys

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import registry_measure as rm  # noqa: E402
from tools import strategy_frontier_loop as fl  # noqa: E402


def _trade(month, net, i=0):
    return {"entry_ts": "%s-%02d" % (month, i % 28 + 1), "net_pct": net}


def test_clustered_t_removes_overlap_inflation():
    # 24 months x 3 simultaneous positions (hold=63, monthly entries).
    # (helper defined below for the CI tests too)
    # Each month's three trades are identical, so raw n=72 and the raw t is
    # sqrt(3) larger than the honest cluster-level t.
    values = [2.0, -1.5, 1.0, 3.0, 0.5, -0.5, 1.5, 2.5, -2.0, 0.0,
              1.0, 2.0, -1.0, 0.5, 1.5, -0.5, 2.0, 1.0, -1.5, 0.5,
              1.0, 2.0, -0.5, 1.5]
    trades = []
    for m, v in enumerate(values):
        year, month = 2019 + m // 12, m % 12 + 1
        for k in range(3):
            trades.append({"entry_ts": "%d-%02d-%02d" % (year, month, 5 + k),
                           "net_pct": v})
    raw_t = rm.stats(trades)["t"]
    cl_t, clusters = fl._clustered_t(trades)
    assert clusters == 24
    assert raw_t is not None and cl_t is not None
    assert cl_t < raw_t
    assert abs(raw_t / cl_t - 3 ** 0.5) < 0.15


def test_clustered_ci_is_wider_than_trade_ci_on_overlapping_trades():
    # Same 24 months x 3 identical simultaneous positions: the trade bootstrap
    # treats the triples as independent evidence and returns a narrower CI.
    values = [2.0, -1.5, 1.0, 3.0, 0.5, -0.5, 1.5, 2.5, -2.0, 0.0,
              1.0, 2.0, -1.0, 0.5, 1.5, -0.5, 2.0, 1.0, -1.5, 0.5,
              1.0, 2.0, -0.5, 1.5]
    trades = _mk_oos_trades(values, per_cluster=3)
    trade_lo, trade_hi = fl._bootstrap_ci([t["net_pct"] for t in trades])
    cl_lo, cl_hi = fl._clustered_bootstrap_ci(trades)
    assert cl_lo < trade_lo and cl_hi > trade_hi


def test_evaluate_requires_clustered_ci_lower_bound(monkeypatch):
    # Strong, tight months: this spec clears every other leg of the gate.
    oos = _mk_oos_trades([2.0, 2.1, 1.9, 2.0, 2.2, 1.8, 2.1, 1.9, 2.0, 2.1, 1.9, 2.0])
    is_ = [{"entry_ts": "2010-%02d-05" % (m % 12 + 1), "net_pct": 0.8} for m in range(20)]
    spec = {"family": "xs_momentum", "universe": "equity_us", "lookback": 21,
            "top_k": 2, "max_bars": 63, "side": "LONG"}
    assert fl.evaluate(spec, is_ + oos, 1)["passed"] is True
    # ...but with no clustered CI to bound it away from zero it must not pass.
    monkeypatch.setattr(fl, "_clustered_bootstrap_ci", lambda *a, **k: (None, None))
    assert fl.evaluate(spec, is_ + oos, 1)["passed"] is False


def test_clustered_t_needs_six_clusters():
    trades = [_trade("2020-01", 1.0), _trade("2020-02", 2.0)]
    t, k = fl._clustered_t(trades)
    assert t is None and k == 2


def _mk_oos_trades(monthly_values, per_cluster=3):
    out = []
    for m, v in enumerate(monthly_values):
        year, month = 2019 + m // 12, m % 12 + 1
        for k in range(per_cluster):
            out.append({"entry_ts": "%d-%02d-%02d" % (year, month, 3 + k),
                        "net_pct": v})
    return out


def test_evaluate_rejects_raw_pass_that_fails_clustered():
    # Cluster means have a t of ~1.5; tripling each month gives raw t ~2.6.
    # With 1 prior test the gate is 1.96, so the raw stat passes and the
    # clustered stat must still veto it.
    cluster_means = [3.0, -1.0, 2.0, -0.5, 2.5, -1.5, 3.5, -2.0,
                     1.5, 0.5, -1.0, 2.0]
    oos = _mk_oos_trades(cluster_means)
    is_ = [{"entry_ts": "2010-%02d-05" % (m % 12 + 1), "net_pct": 0.8} for m in range(20)]
    spec = {"family": "xs_momentum", "universe": "equity_us", "lookback": 21,
            "top_k": 2, "max_bars": 63, "side": "LONG"}
    r = fl.evaluate(spec, is_ + oos, 1)
    assert r["oos"]["t"] >= r["t_threshold"]          # raw would have passed
    assert r["oos_t_clustered"] < r["t_threshold"]    # clustered vetoes
    assert r["passed"] is False


def test_verdict_never_reports_failure_as_pass():
    assert fl._verdict({"passed": True}) == "SURVIVOR"
    assert fl._verdict({"passed": False, "oos": {"t": 0.4}}) == "fail"
    assert fl._verdict({"passed": False, "oos": {"t": None}}) == "n/a (no OOS)"
    assert fl._verdict({"passed": False, "oos": {}}) == "n/a (no OOS)"


def test_report_preserves_last_run_table(tmp_path, monkeypatch):
    out = tmp_path / "frontier"
    out.mkdir()
    for name in ("OUT", "QUEUE", "TESTED", "SURVIVORS", "DIGEST", "LAST_RUN"):
        monkeypatch.setattr(fl, name, str(out / (name.lower() + ".json")))
    monkeypatch.setattr(fl, "DIGEST", str(out / "LATEST.md"))
    row = {"spec": {"family": "breakout", "universe": "equity_us"}, "n": 100,
           "is": {"mean_net_pct": 0.5}, "oos": {"mean_net_pct": 0.2, "t": 4.5},
           "oos_t_clustered": 4.2, "t_threshold": 4.0, "passed": True,
           "tested_at": "2026-12-07T00:00:00+00:00"}
    fl.write_digest([row])
    assert "SURVIVOR" in open(fl.DIGEST).read()
    fl.write_digest([])  # what --report does
    text = open(fl.DIGEST).read()
    assert "SURVIVOR" in text
    assert "Queue is empty" not in text
    assert json.load(open(fl.LAST_RUN))["rows"][0]["n"] == 100


def _sandbox(tmp_path, monkeypatch):
    out = tmp_path / "frontier"
    out.mkdir()
    for name, fname in (("OUT", "out"), ("QUEUE", "queue.json"),
                        ("TESTED", "tested.jsonl"), ("SURVIVORS", "survivors.json"),
                        ("DIGEST", "LATEST.md"), ("LAST_RUN", "last_run.json"),
                        ("WAVE_FILE", "wave.json")):
        monkeypatch.setattr(fl, name, str(out / fname))
    return out


def _one_spec():
    return {"family": "breakout", "universe": "equity_us", "side": "LONG",
            "prior_high": 20, "max_bars": 14}


def test_failed_run_is_recorded_counted_and_retried(tmp_path, monkeypatch):
    _sandbox(tmp_path, monkeypatch)
    spec = _one_spec()
    monkeypatch.setattr(fl, "next_batch", lambda n, **kw: [spec])
    monkeypatch.setattr(fl, "run_spec", lambda s: (_ for _ in ()).throw(RuntimeError("no bars")))
    monkeypatch.setattr(sys, "argv", ["fl", "--batch", "1"])

    assert fl.main() == 0
    recs = [json.loads(l) for l in open(fl.TESTED)]
    assert len(recs) == 1
    assert recs[0]["failed"] is True and "no bars" in recs[0]["error"]
    # counts toward the gate's denominator, and shows up in the digest
    assert fl._tested_line_count() == 1
    text = open(fl.DIGEST).read()
    assert "failed to run" in text
    # a failed spec is not reported as finished by load_tested_ids
    assert fl.load_tested_ids() == set()


def test_spec_is_abandoned_after_max_attempts(tmp_path, monkeypatch):
    _sandbox(tmp_path, monkeypatch)
    spec = _one_spec()
    monkeypatch.setattr(fl, "build_queue", lambda: [spec])
    monkeypatch.setattr(fl, "next_batch",
                        lambda n, **kw: [s for s in fl.build_queue()
                                         if fl.spec_id(s) not in fl.load_tested_ids()
                                         and fl.load_tested_state()[1].get(fl.spec_id(s), 0) < fl.MAX_ATTEMPTS][:n])
    monkeypatch.setattr(fl, "run_spec", lambda s: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(sys, "argv", ["fl", "--batch", "1"])

    for _ in range(fl.MAX_ATTEMPTS):
        assert fl.main() == 0
    assert fl._tested_line_count() == fl.MAX_ATTEMPTS
    # queue advances instead of retrying the broken spec forever
    assert fl.next_batch(1) == []
    assert "gave up after %d attempts" % fl.MAX_ATTEMPTS in open(fl.DIGEST).read()


def test_digest_persists_the_stale_flag_it_reports(tmp_path, monkeypatch):
    _sandbox(tmp_path, monkeypatch)
    live = {"id": "aaaa", "spec": {"family": "breakout", "universe": "equity_us"}, "n": 60,
            "oos": {"mean_net_pct": 1.0, "t": 9.0}, "oos_t_clustered": 8.0,
            "ci95_clustered": [5.0, 12.0]}
    dead = {"id": "bbbb", "spec": {"family": "xs_momentum", "universe": "equity_us"}, "n": 200,
            "oos": {"mean_net_pct": 1.0, "t": 9.0}, "oos_t_clustered": 1.5,
            "ci95_clustered": [-1.0, 4.0]}
    json.dump([live, dead], open(fl.SURVIVORS, "w"))
    fl.write_digest([])
    written = {s["id"]: s for s in json.load(open(fl.SURVIVORS))}
    assert written["aaaa"]["stale"] is False
    assert written["bbbb"]["stale"] is True     # clustered t and CI both veto
    text = open(fl.DIGEST).read()
    assert "1 of 2 survivors still clear" in text


def _frame():
    idx = pd.date_range("2020-01-01", periods=8, freq="D")
    df = pd.DataFrame({
        "open": [100, 100, 90, 92, 93, 94, 95, 96],
        "high": [101, 101, 95, 93, 94, 95, 96, 97],
        "low": [99, 99, 89, 91, 92, 93, 94, 95],
        "close": [100, 100, 91, 92, 93, 94, 95, 96],
    }, index=idx)
    df.attrs["ind"] = {"atr": pd.Series([2.0] * len(df), index=idx)}
    return df


def test_stop_gap_fills_at_open_not_stop():
    df = _frame()
    sig = pd.Series(False, index=df.index)
    sig.iloc[0] = True  # signal bar 0 -> entry at open of bar 1 = 100
    trades = rm.scan(df, "X", sig, None, 0, stop_mult=1.0, max_bars=3)
    assert len(trades) == 1
    # stop = 100 - 2 = 98; bar 2 opens at 90 (below the stop) and trades to 89,
    # so the honest fill is the open (90), never a better stop price.
    assert trades[0]["exit_reason"] == "STOP"
    assert trades[0]["exit_px"] == 90


def test_target_gap_fills_at_better_open():
    df = _frame()
    df.loc[df.index[2], "open"] = 110
    df.loc[df.index[2], "high"] = 111
    df.loc[df.index[2], "low"] = 109
    sig = pd.Series(False, index=df.index)
    sig.iloc[0] = True  # entry at open of bar 1 = 100, target = 102
    trades = rm.scan(df, "X", sig, None, 0, target_mult=1.0, max_bars=3)
    assert len(trades) == 1
    assert trades[0]["exit_reason"] == "TARGET"
    assert trades[0]["exit_px"] == 110
