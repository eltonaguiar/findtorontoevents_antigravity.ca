#!/usr/bin/env python3
"""Deterministic tests for tools/hub_ledger_export.py (full-population hub/ledger
reconciliation).

Everything here runs on a synthetic fixture built inside tmp_path: a 23-column
trade_log.csv with a handful of rows and a strategies_hub.json with a handful of
strategy rows. Never the real 27 MB payload, never the network, never the clock.

The behaviours these tests pin are the ones the whole provability claim rests on:

  1. the re-derivation calls the hub's OWN clustered_stats(), so it cannot
     disagree with the hub by being a different implementation;
<<<<<<< HEAD
  2. the clustered t, the trade-level (iid) t and the overlap-adjusted t are
     different numbers, and the tool records which basis the published t was
     written on - including the overlap basis, but only for a row that claims it;
=======
  2. the clustered t and the trade-level (iid) t are different numbers, and the
     tool records which basis the published t was written on;
>>>>>>> origin/main
  3. n must agree exactly - a one-trade difference is SUBSET, never MATCH;
  4. a published stat outside the tolerance is DRIFT and reports BOTH numbers;
  5. a ledger that lost its entry dates cannot reproduce the clustered stats, and
     that is reported conservatively as DRIFT (with a distinct drift_kind) rather
     than silently counted as a match;
  6. --check is a canary: 0 while the population reconciles, 2 as soon as a
     published statistic is perturbed.

Run:
  python3 -m pytest tests/test_hub_ledger_export.py -q
"""
import csv
import hashlib
import json
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import hub_ledger_export as X  # noqa: E402


# Canonical durable-log header, verified against the pinned snapshot
# docs/strategy_hub/trade_log.csv on 2026-12-05.
HEADER = ["trade_id", "agent", "row_id", "row", "symbol", "side", "entry_utc",
          "entry_et", "exit_utc", "exit_et", "hold_days", "gross_pct", "net_pct",
          "cost_bps_rt", "exit_reason", "tier", "tp", "sl", "tie_break",
          "stamp_kind", "entry_px", "exit_px", "bracket_ok"]


def trade(row_id="T-01", symbol="SPY", entry="2026-01-01T14:30:00Z",
          exit_utc="2026-01-03T20:00:00Z", side="LONG", net=1.0, gross=1.2,
          cost=10.0, tier="BACKTEST", stamp="intraday", trade_id=None):
    return {"trade_id": trade_id, "agent": "zoo", "row_id": row_id, "row": "name",
            "symbol": symbol, "side": side, "entry_utc": entry,
            "entry_et": entry.replace("T", " ").replace("Z", ""),
            "exit_utc": exit_utc, "exit_et": exit_utc, "hold_days": 2.0,
            "gross_pct": gross, "net_pct": net, "cost_bps_rt": cost,
            "exit_reason": "target", "tier": tier, "tp": "", "sl": "",
            "tie_break": "", "stamp_kind": stamp, "entry_px": 100.0,
            "exit_px": 101.2, "bracket_ok": "Y"}


def write_csv(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def write_hub(path, rows, generated_at="2026-12-05T02:41:27.759266+00:00"):
    with open(path, "w") as fh:
        json.dump({"generated_at": generated_at, "strategies": rows}, fh)


def hub_row(rid="T-01", n=6, mean=1.0, t=None, pf=2.0, n_clusters=3,
            design_effect=2.0, win_rate=66.7, t_iid=None, extra_ev=None,
            **kw):
    """A hub row shaped like the real payload: id (not row_id) + evidence block."""
    ev = {"n": n, "mean_net_pct": mean, "t": t, "pf": pf,
          "n_clusters": n_clusters, "design_effect": design_effect,
          "win_rate": win_rate, "window": "2026-01-01 to 2026-01-06",
          "universe": ["SPY", "QQQ", "AMD"]}
    if t_iid is not None:
        ev["t_iid"] = t_iid
    if extra_ev:
        ev.update(extra_ev)
    row = {"id": rid, "name": rid, "agent": "zoo", "asset_class": "EQUITY",
           "side": "LONG", "status": "CANDIDATE", "rule": "some rule",
           "data_source": "yfinance", "required_n": 100,
           "falsifier": "mean net <= 0 at n>=100",
           "code_path": "tools/real_engine.py", "cost_bps_rt": 10.0,
           "evidence": ev}
    row.update(kw)
    return row


def clustered_trades(row_id="T-01"):
    """6 trades over 3 entry dates, 2 symbols per date, identical nets per date.

    Replicating each daily observation twice leaves mean and sd unchanged but
    multiplies the iid t by sqrt(2), so t_iid and t_clustered provably differ.
    """
    out = []
    for d, day in enumerate(["2026-01-01", "2026-01-03", "2026-01-05"]):
        val = [-1.0, 2.0, 1.5][d]
        for i, sym in enumerate(["SPY", "QQQ"]):
            out.append(trade(row_id=row_id, symbol=sym, net=val,
                             entry="%sT14:30:00Z" % day,
                             exit_utc="%sT20:00:00Z" % day))
    return out


<<<<<<< HEAD
def overlapping_trades(row_id="O-01", days=120, hold=10):
    """A daily-re-entering ledger holding 10 days: the shape overlap_stats() fires on.

    120 daily entries with a 10-day hold means each trade shares 9 of its 10
    holding days with a neighbour, so the effective sample is 12 vintages, not
    120 trades - the case whose published t the reconciler used to call drift.
    """
    import datetime
    out = []
    d0 = datetime.date(2026, 1, 1)
    vals = [1.0, -0.5, 2.0, 0.3, -1.0, 1.5]
    for i in range(days):
        e = d0 + datetime.timedelta(days=i)
        x = e + datetime.timedelta(days=hold)
        net = vals[i % len(vals)]
        out.append(trade(row_id=row_id, net=net, gross=net + 0.1,
                         entry=e.isoformat(), exit_utc=x.isoformat(),
                         stamp="date_only"))
    return out


=======
>>>>>>> origin/main
def derived_of(trades):
    """Independently run the hub's math on the fixture (the oracle)."""
    import strategy_hub as H
    recs = [{"net_pct": t["net_pct"], "entry_utc": t["entry_utc"]} for t in trades]
    return H.clustered_stats(recs)


def patch(tmp_path, monkeypatch, csv_rows, hub_rows):
    csv_path = os.path.join(str(tmp_path), "trade_log.csv")
    hub_path = os.path.join(str(tmp_path), "strategies_hub.json")
    write_csv(csv_path, csv_rows)
    write_hub(hub_path, hub_rows)
    monkeypatch.setattr(X, "CSV_PATH", csv_path)
    monkeypatch.setattr(X, "HUB_JSON", hub_path)
    monkeypatch.setattr(X, "OUT_DIR", os.path.join(str(tmp_path), "reports"))
    monkeypatch.setattr(X, "SIDE_DIR", os.path.join(str(tmp_path), "ledgers"))
    return csv_path, hub_path


# --------------------------------------------------------------------------
# the hub's own math is imported, not reimplemented
# --------------------------------------------------------------------------
def test_clustered_stats_is_imported_from_the_hub():
    import strategy_hub as H
    assert X.CLUSTERED_STATS_IMPORT_ERROR is None, X.CLUSTERED_STATS_IMPORT_ERROR
    assert X.CLUSTERED_STATS is H.clustered_stats
<<<<<<< HEAD
    # the overlap-adjusted basis is the hub's estimator too, not a reimplementation
    assert X.OVERLAP_STATS is H.overlap_stats
    assert X.OVERLAP_STATS_SRC == "tools/strategy_hub.py:overlap_stats()"
=======
>>>>>>> origin/main
    assert X.CLUSTERED_STATS_SRC == "tools/strategy_hub.py:clustered_stats()"


def test_derive_calls_the_hub_and_returns_its_numbers():
    tr = clustered_trades()
    got = X.derive(tr)
    want = derived_of(tr)
    assert got["n"] == 6
    assert got["n_clusters"] == want["n_clusters"] == 3
    assert got["design_effect"] == round(want["design_effect"], 3)
    assert got["t_clustered"] == pytest.approx(round(want["t_clustered"], 4))


def test_clustered_t_is_below_the_trade_level_t_on_replicated_days():
    got = X.derive(clustered_trades())
    assert got["t_clustered"] < got["t_iid"]
    # The whole point of clustering: replicating each of m daily observations k
    # times inflates the iid t by sqrt((k*m - 1)/(m - 1)) relative to the
    # clustered t. Here n=6 trades over m=3 entry dates, so 6 trades are only
    # worth 3 real bets.
    ratio = got["t_iid"] / got["t_clustered"]
    assert ratio == pytest.approx(math.sqrt((6 - 1) / (3 - 1)), rel=1e-3)
    assert got["design_effect"] == pytest.approx(2.0)
    assert got["n_clusters"] == 3


def test_derive_reports_ledger_dates_and_profit_factor():
    got = X.derive(clustered_trades())
    assert got["first_entry"] == "2026-01-01"
    assert got["last_entry"] == "2026-01-05"
    # wins 2.0*2 + 1.5*2 = 7.0, losses 1.0*2 = 2.0
    assert got["pf"] == pytest.approx(3.5)
    assert got["win_rate_pct"] == pytest.approx(66.667, abs=1e-3)


def test_derive_on_nothing_invents_nothing():
    got = X.derive([])
    assert got["n"] == 0
    assert got["pf"] is None and got["t_clustered"] is None


# --------------------------------------------------------------------------
# verdicts
# --------------------------------------------------------------------------
def test_match_when_n_and_every_stat_agree(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"], t_iid=d["t_iid"])
    patch(tmp_path, monkeypatch, tr, [hr])
    res = X.reconcile()
    assert res["rows"][0]["verdict"] == "MATCH"
    assert res["census"]["MATCH"] == 1


def test_drift_reports_both_numbers_for_the_offending_stat(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=9.9, t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "DRIFT"
    gap = [g for g in row["gaps"] if g["stat"] == "mean_net_pct"][0]
    assert gap["published"] == 9.9
    assert gap["rederived"] == pytest.approx(d["mean_net_pct"])


def test_no_ledger_when_evidence_declares_trades_the_csv_lacks(tmp_path, monkeypatch):
    patch(tmp_path, monkeypatch, clustered_trades("OTHER"), [hub_row("T-01", n=6)])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "NO_LEDGER"
    assert row["published"]["n"] == 6 and row["derived"]["n"] == 0


def test_subset_when_the_log_holds_a_partial_window(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=99, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "SUBSET"
    assert row["published"]["n"] == 99 and row["derived"]["n"] == 6


def test_n_off_by_one_is_subset_not_match(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=7, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "SUBSET"
    assert row["published"]["n"] == 6 + 1


def test_no_claim_when_evidence_publishes_no_trades(tmp_path, monkeypatch):
    hr = hub_row("B-01", n=0, mean=None, t=None, pf=None,
                 n_clusters=None, design_effect=None, win_rate=None)
    hr["status"] = "BLOCKED_ON_DATA"
    patch(tmp_path, monkeypatch, [], [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "NO_CLAIM"


def test_no_claim_when_evidence_block_is_absent(tmp_path, monkeypatch):
    hr = hub_row("B-02")
    hr.pop("evidence")
    patch(tmp_path, monkeypatch, [], [hr])
    assert X.reconcile()["rows"][0]["verdict"] == "NO_CLAIM"


def test_row_declaring_no_trades_but_having_a_ledger_is_not_no_claim(tmp_path, monkeypatch):
    """Conservative rule: ledger rows with no published claim are SUBSET-ish;
    the hub's own n==0 says there is nothing to reconcile, so NO_CLAIM wins,
    but the ledger count must still be visible in the row record."""
    hr = hub_row("B-03", n=0, mean=None, t=None, pf=None, n_clusters=None,
                 design_effect=None, win_rate=None)
    patch(tmp_path, monkeypatch, clustered_trades("B-03"), [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "NO_CLAIM"
    assert row["derived"]["n"] == 6


# --------------------------------------------------------------------------
# tolerance, t basis, and the date-blind ledger
# --------------------------------------------------------------------------
def test_rounding_inside_the_tolerance_still_matches(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_clustered"],
                 pf=round(d["pf"], 2),                       # hub rounds PF to 2dp
                 n_clusters=d["n_clusters"],
                 design_effect=round(d["design_effect"], 2),
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    assert X.reconcile()["rows"][0]["verdict"] == "MATCH"


def test_tolerance_constants_are_explicit():
    assert X.REL_TOL == 1e-3
    assert X.ABS_TOL == 0.005
    assert X.agrees(0.24, 0.245) is True       # 2dp rounding of PF
    assert X.agrees(0.24, 0.35) is False


def test_t_basis_records_which_t_the_hub_published(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_iid"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "MATCH"
    assert row["t_basis"] == "iid"
    # and the clustered basis is recorded as a different number, not hidden
    assert row["t_candidates"] == {"clustered": row["derived"]["t_clustered"],
                                   "iid": row["derived"]["t_iid"]}


def test_t_published_on_the_wrong_basis_is_drift(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=0.0, pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "DRIFT"
    assert [g["stat"] for g in row["gaps"]] == ["t"]


<<<<<<< HEAD
def test_derive_mints_the_overlap_block_from_the_ledger():
    d = X.derive(overlapping_trades())
    assert d["n"] == 120
    # 120 daily entries held 10 days are 12 non-overlapping bets, not 120
    assert d["n_overlap"] == 12
    assert d["hold_days"] == 10 and d["overlap_factor"] == 10.0
    assert d["t_overlap"] == pytest.approx(1.77, abs=0.01)
    assert d["t_overlap"] < d["t_clustered"]          # a different estimator, visibly
    assert d["overlap_reason"] is None


def test_derive_reports_why_no_overlap_block_exists():
    """Not every ledger is that shape; the absence is stated, never silent."""
    d = X.derive(clustered_trades())
    assert d["t_overlap"] is None and d["n_overlap"] is None
    assert "overlapping" in d["overlap_reason"]


def test_a_row_claiming_the_overlap_basis_reconciles_on_it(tmp_path, monkeypatch):
    tr = overlapping_trades()
    d = X.derive(tr)
    hr = hub_row("O-01", n=120, mean=d["mean_net_pct"], t=d["t_overlap"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"],
                 extra_ev={"t_overlap": d["t_overlap"], "n_overlap": d["n_overlap"],
                           "t_source": "overlap-adjusted (n_eff=%d of 120, hold 10d "
                                       "vs 1d entry gap)" % d["n_overlap"]})
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "MATCH"
    assert row["t_basis"] == "overlap"
    assert row["t_claimed_basis"] == "overlap"
    # the third basis is on the record, next to the two that existed before
    assert row["t_candidates"]["overlap"] == d["t_overlap"]
    assert row["t_candidates"]["clustered"] == d["t_clustered"]
    assert row["t_label_disagrees"] is False


def test_overlap_claim_whose_own_t_overlap_disagrees_is_still_drift(tmp_path, monkeypatch):
    """The honest failure path: claiming the basis does not buy a free pass."""
    tr = overlapping_trades()
    d = X.derive(tr)
    hr = hub_row("O-01", n=120, mean=d["mean_net_pct"], t=round(d["t_overlap"] + 0.5, 2),
                 pf=d["pf"], n_clusters=d["n_clusters"],
                 design_effect=d["design_effect"], win_rate=d["win_rate_pct"],
                 extra_ev={"t_overlap": d["t_overlap"], "n_overlap": d["n_overlap"],
                           "t_source": "overlap-adjusted (n_eff=12 of 120, hold 10d "
                                       "vs 1d entry gap)"})
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "DRIFT"
    assert row["drift_kind"] == "overlap_t_mismatch"
    gap = [g for g in row["gaps"] if g["stat"] == "t"][0]
    assert gap["published"] == round(d["t_overlap"] + 0.5, 2)
    assert gap["rederived"] == d["t_overlap"]      # the basis it claimed, not clustered
    assert gap["claimed_basis"] == "overlap"


def test_overlap_claim_over_a_ledger_that_cannot_produce_it_is_drift(
        tmp_path, monkeypatch):
    """A ledger with 3 entry dates has no non-overlapping sample to speak of."""
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=9.9, pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"],
                 extra_ev={"t_overlap": 9.9,
                           "t_source": "overlap-adjusted (n_eff=2 of 6, hold 10d "
                                       "vs 1d entry gap)"})
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "DRIFT"
    assert row["drift_kind"] == "overlap_t_unreproducible"
    gap = [g for g in row["gaps"] if g["stat"] == "t"][0]
    assert gap["rederived"] is None and gap["claimed_basis"] == "overlap"


def test_overlap_label_on_a_clustered_number_is_reported_as_a_label_error(
        tmp_path, monkeypatch):
    tr = overlapping_trades()
    d = X.derive(tr)
    hr = hub_row("O-01", n=120, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"],
                 extra_ev={"t_overlap": d["t_overlap"], "n_overlap": d["n_overlap"],
                           "t_source": "overlap-adjusted (n_eff=12 of 120, hold 10d "
                                       "vs 1d entry gap)"})
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    # the number reproduces, so it is not drift - but the label is wrong about
    # which estimator produced it, and that is recorded as its own finding
    assert row["verdict"] == "MATCH"
    # (this fixture's clustered and iid t coincide, so the basis reads "both";
    # what matters is that the number came out on a basis the label never names)
    assert "overlap" not in X.bases_of(row["t_basis"])
    assert row["t_label_disagrees"] is True


def test_a_row_that_claims_no_basis_gets_no_overlap_candidate(tmp_path, monkeypatch):
    """Gating on the claim keeps the other rows' candidate sets unchanged."""
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert "overlap" not in row["t_candidates"]
    assert row["t_claimed_basis"] is None


def test_published_t_never_falls_back_to_a_legacy_t_stat():
    """t_stat is a submission-era alias the mint never writes. A row with no
    admissible t must publish none, not the alias's 0.0."""
    assert X.published_of({"n": 1, "t": None, "t_stat": 0.0})["t"] is None
    assert X.published_of({"n": 6, "t": None, "t_stat": 3.0})["t"] is None
    # ... and the canonical field is still read when it exists.
    assert X.published_of({"n": 6, "t": 3.0, "t_stat": 9.9})["t"] == 3.0


def test_published_win_rate_is_the_minted_field_not_a_legacy_alias():
    ev = {"n": 841, "winrate_pct": 60.64, "win_rate": 61.2,
          "winrate_claim_pct": 61.2}
    got = X.published_of(ev)
    assert got["win_rate_pct"] == 60.64
    assert got["win_rate_claim_pct"] == 61.2
    assert got["win_rate_aliases"] == {"win_rate": 61.2}


def test_t_at_n_lt_2_is_drift_even_though_a_number_is_published(tmp_path, monkeypatch):
    """A one-trade ledger has no dispersion: a published t there is a claim the
    ledger cannot support, and it is reported as its own gap."""
    tr = [trade(row_id="ONE-1", net=1.0, entry="2026-01-01T14:30:00Z",
                exit_utc="2026-01-01T20:00:00Z")]
    hr = hub_row("ONE-1", n=1, mean=1.0, t=0.0, pf=None, n_clusters=1,
                 design_effect=1.0, win_rate=100.0)
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "DRIFT"
    assert [g["stat"] for g in row["gaps"]] == ["t_at_n_lt_2"]


def test_a_legacy_win_rate_alias_disagreeing_with_the_minted_rate_is_a_gap(
        tmp_path, monkeypatch):
    """One win rate per row: the canonical winrate_pct reconciles, but a legacy
    alias still publishing the submission's claim must be reported."""
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=61.2,
                 extra_ev={"winrate_pct": d["win_rate_pct"],
                           "winrate_claim_pct": 61.2})
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "DRIFT"
    assert [g["stat"] for g in row["gaps"]] == ["win_rate_alias"]
    gap = row["gaps"][0]
    assert gap["alias"] == "win_rate" and gap["published"] == 61.2
    assert gap["rederived"] == pytest.approx(d["win_rate_pct"])


def test_a_fraction_alias_that_is_the_same_rate_is_not_a_gap(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=round(d["win_rate_pct"] / 100.0, 3),
                 extra_ev={"winrate_pct": d["win_rate_pct"]})
    patch(tmp_path, monkeypatch, tr, [hr])
    assert X.reconcile()["rows"][0]["verdict"] == "MATCH"


=======
>>>>>>> origin/main
def test_win_rate_accepts_fraction_or_percent_units(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=round(d["win_rate_pct"] / 100.0, 3))
    patch(tmp_path, monkeypatch, tr, [hr])
    assert X.reconcile()["rows"][0]["verdict"] == "MATCH"


def test_ledger_without_entry_dates_cannot_reproduce_clustered_stats(tmp_path, monkeypatch):
    """A log that lost its stamps proves only the trade-level numbers. The hub
    still published n_clusters/design_effect/clustered t for it, so the honest
    verdict is DRIFT with a distinct drift_kind, never MATCH."""
    tr = [trade(row_id="D-01", entry="", exit_utc="", stamp="unknown", net=v)
          for v in (-1.0, 2.0, 1.5, 3.0, -0.5, 0.25)]
    d = X.derive(tr)
    hr = hub_row("D-01", n=6, mean=d["mean_net_pct"], t=4.4, pf=d["pf"],
                 n_clusters=6, design_effect=1.0, win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    row = X.reconcile()["rows"][0]
    assert row["verdict"] == "DRIFT"
    assert row["drift_kind"] == "ledger_lost_dates"
    assert row["flags"]["stamp_quality"] == "unknown"
    assert "n_clusters" in [g["stat"] for g in row["gaps"]]


# --------------------------------------------------------------------------
# auditability flags
# --------------------------------------------------------------------------
def test_flags_are_all_declared(tmp_path, monkeypatch):
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "tools"))
    with open(os.path.join(root, "tools", "real_engine.py"), "w") as fh:
        fh.write("print('x')\n")
    # stamp_quality is a property of the ledger rows, not the hub row, so the
    # caller classifies the ledger and hands the answer in.
    flags = X.audit_flags(hub_row("T-01"), ledger_n=6, root=root,
                          stamp="intraday")
    assert flags["code_resolves"] is True
    assert flags["has_data_source"] is True
    assert flags["has_window"] is True
    assert flags["has_universe"] is True
    assert flags["has_cost"] is True
    assert flags["has_required_n"] is True
    assert flags["has_falsifier"] is True
    assert flags["has_ledger"] is True
    assert flags["stamp_quality"] == "intraday"


def test_flags_for_a_bare_prose_row(tmp_path, monkeypatch):
    row = {"id": "P-01", "name": "P-01", "status": "OBSERVE",
           "code_path": "", "evidence": {"n": 0}}
    flags = X.audit_flags(row, ledger_n=0, root=str(tmp_path))
    assert flags["code_resolves"] is False
    assert flags["has_data_source"] is False
    assert flags["has_window"] is False
    assert flags["has_universe"] is False
    assert flags["has_cost"] is False
    assert flags["has_required_n"] is False
    assert flags["has_falsifier"] is False
    assert flags["has_ledger"] is False
    assert flags["stamp_quality"] == "none"


def test_code_path_must_exist_inside_the_repo(tmp_path, monkeypatch):
    row = hub_row("T-09", code_path="tools/not_written.py")
    flags = X.audit_flags(row, ledger_n=0, root=str(tmp_path))
    assert flags["has_code_path"] is True
    assert flags["code_resolves"] is False


def test_stamp_quality_date_only_when_no_time_component():
    tr = [trade(row_id="S-01", entry="2026-01-01", exit_utc="2026-01-03",
                stamp="date_only")]
    assert X.stamp_quality(tr) == "date_only"


def test_stamp_quality_mixed_ledger_is_reported_as_mixed():
    tr = [trade(row_id="S-02", entry="2026-01-01T14:30:00Z"),
          trade(row_id="S-02", entry="2026-01-02")]
    assert X.stamp_quality(tr) == "intraday+date_only"


# --------------------------------------------------------------------------
# snapshot pinning, census, output files
# --------------------------------------------------------------------------
def test_snapshot_is_pinned_with_hash_and_generated_at(tmp_path, monkeypatch):
    csv_path, hub_path = patch(tmp_path, monkeypatch, clustered_trades(),
                               [hub_row(n=6)])
    res = X.reconcile()
    snap = res["snapshot"]
    assert snap["generated_at"] == "2026-12-05T02:41:27.759266+00:00"
    for key, path in (("hub_json", hub_path), ("trade_log", csv_path)):
        want = hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]
        assert snap[key]["sha256_16"] == want
    assert snap["trade_log"]["header"] == HEADER
    assert snap["trade_log"]["rows"] == 6


def test_census_counts_every_row_once_with_percentages(tmp_path, monkeypatch):
    tr = clustered_trades("M-01")
    d = X.derive(tr)
    rows = [
        hub_row("M-01", n=6, mean=d["mean_net_pct"], t=d["t_clustered"],
                pf=d["pf"], n_clusters=d["n_clusters"],
                design_effect=d["design_effect"], win_rate=d["win_rate_pct"]),
        hub_row("D-01", n=6, mean=9.9, t=d["t_clustered"], pf=d["pf"],
                n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                win_rate=d["win_rate_pct"]),
        hub_row("N-01", n=40),
        hub_row("S-01", n=99, mean=d["mean_net_pct"], t=d["t_clustered"],
                pf=d["pf"], n_clusters=d["n_clusters"],
                design_effect=d["design_effect"], win_rate=d["win_rate_pct"]),
        hub_row("C-01", n=0, mean=None, t=None, pf=None, n_clusters=None,
                design_effect=None, win_rate=None),
    ]
    # every verdict needs its own ledger rows under its own row_id
    ledger = tr + [dict(t, row_id="D-01") for t in tr] \
        + [dict(t, row_id="S-01") for t in tr]
    patch(tmp_path, monkeypatch, ledger, rows)
    res = X.reconcile()
    cen = res["census"]
    assert cen == {"MATCH": 1, "DRIFT": 1, "NO_LEDGER": 1, "SUBSET": 1,
                   "NO_CLAIM": 1}
    assert res["totals"]["rows"] == 5
    assert res["census_pct"]["MATCH"] == pytest.approx(20.0)
    assert sum(res["census"].values()) == 5


def test_flag_census_counts_rows_per_flag(tmp_path, monkeypatch):
    patch(tmp_path, monkeypatch, clustered_trades(), [hub_row(n=6)])
    fc = X.reconcile()["flag_census"]
    assert fc["has_ledger"] == 1
    assert fc["has_window"] == 1
    assert fc["stamp_intraday"] == 1
    assert fc["code_resolves"] == 0          # fixture root has no tools/real_engine.py


def test_writes_dated_report_and_latest_alias(tmp_path, monkeypatch):
    patch(tmp_path, monkeypatch, clustered_trades(), [hub_row(n=6)])
    X.main([])
    out = os.path.join(str(tmp_path), "reports")
    assert os.path.exists(os.path.join(out, "reconcile_2026-12-05.json"))
    assert os.path.exists(os.path.join(out, "latest.json"))


def test_sidecars_hold_every_trade_and_a_hashed_manifest(tmp_path, monkeypatch):
    tr = clustered_trades("T-01")
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    X.main([])
    side = os.path.join(str(tmp_path), "ledgers")
    man = json.load(open(os.path.join(side, "manifest.json")))
    assert man["row_id"]["T-01"]["n"] == 6
    body = open(os.path.join(side, "T-01.csv")).read()
    assert len([ln for ln in body.splitlines() if ln]) == 7     # header + ALL 6 trades
    digest = hashlib.sha256(open(os.path.join(side, "T-01.csv"), "rb").read()).hexdigest()
    assert man["row_id"]["T-01"]["sha256_16"] == digest[:16]


def test_sidecar_filename_is_safe_for_hostile_row_id(tmp_path, monkeypatch):
    rid = "../../etc/passwd: CR/01"
    name = X.safe_name(rid)
    assert "/" not in name and "\\" not in name and ".." not in name
    assert X.safe_name(rid) == X.safe_name(rid)
    assert X.safe_name("") == "_"
    row = hub_row(rid, n=0, mean=None, t=None, pf=None, n_clusters=None,
                  design_effect=None, win_rate=None)
    patch(tmp_path, monkeypatch, [], [row])
    X.main([])
    assert os.listdir(os.path.join(str(tmp_path), "ledgers")) == ["manifest.json"]


def test_no_sidecars_flag_writes_nothing_to_the_ledger_dir(tmp_path, monkeypatch):
    patch(tmp_path, monkeypatch, clustered_trades(), [hub_row(n=6)])
    X.main(["--no-sidecars"])
    assert not os.path.exists(os.path.join(str(tmp_path), "ledgers"))


def test_sidecars_are_left_alone_without_refresh_and_rewritten_with_it(
        tmp_path, monkeypatch, capsys):
    """A non-empty ledgers dir is never half-replaced by accident, and is
    rewritten on purpose. A sidecar whose row_id has left the log is reported
    as stale but NOT deleted: deleting audited artefacts silently is worse."""
    patch(tmp_path, monkeypatch, clustered_trades(), [hub_row(n=6)])
    side = os.path.join(str(tmp_path), "ledgers")
    assert X.main([]) == 0
    written = sorted(f for f in os.listdir(side) if f.endswith(".csv"))
    stale = os.path.join(side, "GONE-ROW.csv")
    with open(stale, "w") as fh:
        fh.write("trade_id\n")
    assert X.main([]) == 0                      # refuses: dir not empty
    assert "already exists and is not empty" in capsys.readouterr().out
    assert os.path.exists(stale)
    assert X.main(["--refresh-sidecars"]) == 0  # explicit overwrite
    out = capsys.readouterr().out
    assert "GONE-ROW.csv" in out                # and it says the file is stale
    assert sorted(f for f in os.listdir(side) if f.endswith(".csv")) == \
        sorted(written + ["GONE-ROW.csv"])


# --------------------------------------------------------------------------
# the --check canary
# --------------------------------------------------------------------------
def clean_fixture(tmp_path, monkeypatch):
    tr = clustered_trades()
    d = X.derive(tr)
    hr = hub_row(n=6, mean=d["mean_net_pct"], t=d["t_clustered"], pf=d["pf"],
                 n_clusters=d["n_clusters"], design_effect=d["design_effect"],
                 win_rate=d["win_rate_pct"])
    patch(tmp_path, monkeypatch, tr, [hr])
    return tr, d, hr


def test_check_exits_zero_then_two_after_a_stat_is_perturbed(tmp_path, monkeypatch):
    tr, d, hr = clean_fixture(tmp_path, monkeypatch)
    assert X.main(["--check"]) == 0
    hr["evidence"]["mean_net_pct"] = 9.9
    write_hub(X.HUB_JSON, [hr])
    assert X.main(["--check"]) == 2


def test_check_exits_two_for_a_claim_with_no_ledger(tmp_path, monkeypatch):
    _, _, hr = clean_fixture(tmp_path, monkeypatch)
    hr["id"] = "GHOST"
    write_hub(X.HUB_JSON, [hr])
    assert X.main(["--check"]) == 2


def test_subset_rows_do_not_trip_the_canary_but_are_reported(tmp_path, monkeypatch):
    """SUBSET is a data-availability finding, not an arithmetic contradiction:
    it is reported, and it does not flip the exit code."""
    tr, d, hr = clean_fixture(tmp_path, monkeypatch)
    hr["evidence"]["n"] = 99
    write_hub(X.HUB_JSON, [hr])
    res = X.reconcile()
    assert res["census"]["SUBSET"] == 1
    assert X.main(["--check"]) == 0


def test_csv_and_hub_flags_read_an_explicit_snapshot(tmp_path, monkeypatch):
    """The hub regenerates every ~3 minutes, so the tool must be able to run
    against pinned copies instead of the live files."""
    clean_fixture(tmp_path, monkeypatch)
    snap_csv, snap_hub = X.CSV_PATH, X.HUB_JSON
    # now point the module defaults somewhere that does not exist at all: only
    # the explicit --csv/--hub snapshot can produce an answer
    monkeypatch.setattr(X, "CSV_PATH", os.path.join(str(tmp_path), "absent.csv"))
    monkeypatch.setattr(X, "HUB_JSON", os.path.join(str(tmp_path), "absent.json"))
    assert X.main(["--csv", snap_csv, "--hub", snap_hub, "--no-sidecars",
                   "--check"]) == 0


def test_top_flag_lists_the_worst_offender_first(tmp_path, monkeypatch):
    tr, d, hr = clean_fixture(tmp_path, monkeypatch)
    bad = hub_row("WORST", n=5000, mean=99.0, t=9.9, pf=9.0, n_clusters=1,
                  design_effect=5000.0, win_rate=99.0)
    write_hub(X.HUB_JSON, [hr, bad])
    offenders = X.worst_offenders(X.reconcile(), top=1)
    assert offenders[0]["row_id"] == "WORST"
    assert offenders[0]["verdict"] == "NO_LEDGER"
