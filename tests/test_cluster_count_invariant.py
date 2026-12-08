#!/usr/bin/env python3
"""Tests for the entry-date cluster count (n_clusters) and its invariant.

The defect these pin: clustered_stats() read only entry_ts / signal_ts /
exit_ts / entry_utc / exit_utc, so a ledger stamped `entry_date` had no date
key at all. Every trade fell into one empty-string bucket, the hub published
`n_clusters=1` with `t=None`, and 24 rows spanning up to 361 distinct dates were
barred from ranking (3,145 trades, 3.0 % of the board).

  1. three points on three dates are three clusters, not one;
  2. the same ledger stamped entry_date or entry_ts clusters identically;
  3. a genuinely single-date ledger is still one cluster (and says so);
  4. a ledger with no dates at all says THAT, not "single entry-date cluster";
  5. n_clusters <= distinct_entry_dates is enforced per row, naming the row;
  6. t_iid is withheld below 30 trades (T-ETF-01 published -17.89 at n=2);
  7. the remint gate fails on the defective hub and passes after the repair.

Run:
  python3 -m pytest tests/test_cluster_count_invariant.py -q
"""
import copy
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as SH  # noqa: E402
import remint_hub_clusters as RM  # noqa: E402


def by_date(*nets):
    """One trade per date, stamped the way the broken ledgers were stamped."""
    return [{"entry_date": "2024-01-%02d" % (i + 2), "net_pct": v,
             "symbol": "X"} for i, v in enumerate(nets)]


# --------------------------------------------------------------------- (1)
def test_three_points_three_dates_is_three_clusters():
    trades = by_date(1.0, 2.0, 3.0)
    cs = SH.clustered_stats(trades, row_id="T-3DATE")
    assert cs["n"] == 3
    assert cs["distinct_entry_dates"] == 3
    assert cs["n_clusters"] == 3            # the acceptance criterion
    assert cs["t_clustered"] == pytest.approx(3.4641016)   # t across the 3 means
    assert cs["day_source"] == "entry_date"


def test_three_points_three_dates_cluster_t_block_publishes_t():
    tb = SH.cluster_t_block(by_date(1.0, 2.0, 3.0), row_id="T-3DATE")
    assert tb["n_clusters"] == 3
    assert tb["t"] == pytest.approx(3.46)
    assert tb["t_source"] == "entry-date clustered (entry_date)"


# --------------------------------------------------------------------- (2)
def test_entry_date_and_entry_ts_ledgers_cluster_identically():
    d = by_date(1.0, 2.0, 3.0)
    ts = [{"entry_ts": "2024-01-0%dT14:30:00" % (i + 2), "net_pct": v}
          for i, v in enumerate((1.0, 2.0, 3.0))]
    a = SH.clustered_stats(d, row_id="D")
    b = SH.clustered_stats(ts, row_id="TS")
    assert a["n_clusters"] == b["n_clusters"] == 3
    assert a["t_clustered"] == pytest.approx(b["t_clustered"])


# --------------------------------------------------------------------- (3)
def test_single_date_ledger_is_one_cluster_and_says_so():
    trades = [{"entry_date": "2024-01-02", "net_pct": v} for v in (1.0, -0.5, 2.0)]
    tb = SH.cluster_t_block(trades, row_id="T-ONEDAY")
    assert tb["n_clusters"] == 1
    assert tb["distinct_entry_dates"] == 1
    assert tb["t"] is None                       # one bet, not three observations
    assert tb["t_source"] == "undefined (single entry-date cluster)"


# --------------------------------------------------------------------- (4)
def test_undated_ledger_reports_the_real_reason():
    trades = [{"net_pct": v} for v in (1.0, 2.0)]
    tb = SH.cluster_t_block(trades, row_id="T-NODATE")
    assert tb["n_clusters"] == 1
    assert tb["distinct_entry_dates"] == 0
    assert tb["t"] is None
    assert tb["t_source"] == "trade-level (no trade carries a date)"


# --------------------------------------------------------------------- (5)
def test_invariant_helper_names_the_row():
    with pytest.raises(SH.ClusterInvariantError) as exc:
        SH.assert_cluster_invariant("FX_CARRY_LONG_HIGH_YIELD", 1, 207, 414)
    assert "FX_CARRY_LONG_HIGH_YIELD" in str(exc.value)
    assert exc.value.row_id == "FX_CARRY_LONG_HIGH_YIELD"


def test_invariant_rejects_more_clusters_than_dates():
    with pytest.raises(SH.ClusterInvariantError):
        SH.assert_cluster_invariant("BAD-K", 5, 2, 5)


def test_invariant_allows_the_undated_bucket():
    # three dated trades + one undated trade = 4 clusters over 3 dates
    SH.assert_cluster_invariant("OK", 4, 3, 4, undated=1)
    with pytest.raises(SH.ClusterInvariantError):
        SH.assert_cluster_invariant("BAD", 4, 3, 4, undated=0)


def test_the_shipped_defect_is_caught_by_the_guard(monkeypatch):
    """Re-introduce the exact bug (drop entry_date from the key list) and the
    guard must fail loudly, naming the row AND the field it missed - not publish
    n_clusters=1 with t=None."""
    monkeypatch.setattr(SH, "_HUB_DAY_KEYS",
                        tuple(k for k in SH._HUB_DAY_KEYS if k != "entry_date"))
    with pytest.raises(SH.ClusterKeyMismatch) as exc:
        SH.clustered_stats(by_date(1.0, 2.0, 3.0), row_id="SHIPPED-DEFECT")
    assert "SHIPPED-DEFECT" in str(exc.value)
    assert exc.value.witness_key == "entry_date"
    assert exc.value.cluster_key is None
    assert exc.value.idx == 0


def test_the_witness_covers_every_cluster_key():
    """The witness is the superset the clustering must keep up with."""
    assert set(SH._HUB_DAY_KEYS) <= set(SH._LEDGER_DATE_WITNESS)


# --------------------------------------------------------------------- (6)
def test_t_iid_withheld_below_30_trades():
    tb = SH.cluster_t_block(
        [{"entry_ts": "2024-01-0%dT14:30:00" % (i + 2), "net_pct": (1.0, -3.0)[i]}
         for i in range(2)], row_id="T-ETF-01")
    assert tb["t_iid"] is None
    assert "n=2 < 30" in tb["t_iid_suppressed"]


def test_t_iid_published_at_30_trades():
    trades = [{"entry_ts": "2024-%02d-%02dT14:30:00" % (1 + i // 28, 1 + i % 28),
               "net_pct": 0.5 if i % 2 else -0.2} for i in range(30)]
    tb = SH.cluster_t_block(trades, row_id="T-30")
    assert tb["t_iid"] is not None
    assert "t_iid_suppressed" not in tb


# --------------------------------------------------------------------- (7)
def defective_hub():
    """A one-row hub carrying the published defect: 3 trades, 3 dates, 1 cluster."""
    return {"strategies": [{
        "id": "FX_TEST_DEFECT", "status": "OBSERVE",
        "evidence": {"n": 3, "mean_net_pct": 2.0, "pf": 3.0,
                     "t": None, "t_iid": 3.46, "n_clusters": 1,
                     "t_source": "undefined (single entry-date cluster)",
                     "trades": by_date(1.0, 2.0, 3.0)}}]}


def test_gate_rejects_the_defective_hub():
    hub = defective_hub()
    assert RM.check(hub) == 1


def test_remint_repairs_the_hub_and_the_gate_passes():
    hub = defective_hub()
    before = copy.deepcopy(hub)
    rows, violations = RM.remint(hub, apply=True, verbose=False)
    assert not violations
    assert len(rows) == 1
    ev = hub["strategies"][0]["evidence"]
    assert ev["n_clusters"] == 3
    assert ev["t"] == pytest.approx(3.46)
    assert ev["t_source"] == "entry-date clustered (entry_date)"
    # status is NOT re-ranked by the repair
    assert hub["strategies"][0]["status"] == before["strategies"][0]["status"]
    assert RM.check(hub) == 0


# --------------------------------------------------------------------- (8)
def test_flat_export_stamps_the_date_family_it_found():
    """trade_log.csv wrote a blank entry_utc + stamp_kind 'unknown' for every
    entry_date ledger, so nothing downstream (the reconciliation, the page's
    stamp filter) could see the dates the hub held."""
    row = {"id": "FX_X", "agent": "zoo", "name": "x"}
    rec = SH._trade_row(row, {"entry_date": "2024-01-02",
                              "exit_date": "2024-01-09", "net_pct": 1.0})
    assert rec["entry_utc"] == "2024-01-02"
    assert rec["exit_utc"] == "2024-01-09"
    assert rec["stamp_kind"] == "date_only"
    assert rec["hold_days"] == 7.0
    # an intraday stamp still keeps its clock
    rec2 = SH._trade_row(row, {"entry_ts": "2024-01-02T14:30:00",
                               "exit_ts": "2024-01-03T15:00:00", "net_pct": 1.0})
    assert rec2["entry_utc"] == "2024-01-02 14:30"
    assert rec2["stamp_kind"] == "intraday"
