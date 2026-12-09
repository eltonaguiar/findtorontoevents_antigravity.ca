#!/usr/bin/env python3
"""A pair fill's prices live per leg - publish legs[], not "unpriced".

Measured 2026-12-08 on the 296-row board: four rows / 760 fills carried every leg's
entry and exit price (`entry_lqd_price`/`exit_hyg_price`, `entry_long_px`/
`entry_short_px`), and price_coverage reported n_priced = 0 for all of them with the
note "no single entry_px/exit_px can be published without blending legs". The ledger
HAD the prices; the page said unpriced, and no reader could re-price one fill.

The fix separates a FACT from a MEASUREMENT:
  * legs[] (symbol, side, entry/exit px, leg return, signed return) is a fact of the
    fill's own record - published whenever the record carries two priced legs;
  * weight is a measurement - published ONLY when one equal weighting reproduces the
    row's own price return on every fill (gross_pct when present, else net_pct),
    otherwise null and flagged <uncertain>, never invented.

Both conventions the board actually uses are pinned here (equal half notional for the
dollar-neutral BOND pairs, equal full notional for the cross-sectional momentum pair),
plus the residual comparison against GROSS so a 20 bps cost cannot masquerade as
"no weighting reproduces" (HERMES-CRYPTO-ALT-CROSS-MOM summed to gross -4.2658 and
net -4.4658; comparing to net read the cost as a 0.20 pp modelling failure).

Run:
  python3 -m pytest tests/test_multi_leg_ledger.py -q
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


def bond_fill(long_ret, short_ret, net_pct=None, gross_pct=None):
    """A dollar-neutral pair fill: long LQD / short HYG.

    `long_ret` and `short_ret` are the legs' PRICE returns in percent; the short leg's
    contribution is -short_ret, so the dollar-neutral blend is their mean.
    """
    e = 100.0
    t = {"entry_date": "2020-01-02", "exit_date": "2020-01-16",
         "position": "long_lqd_short_hyg",
         "entry_lqd_price": e, "exit_lqd_price": e * (1 + long_ret / 100.0),
         "entry_hyg_price": e, "exit_hyg_price": e * (1 + short_ret / 100.0),
         "cost_bps_rt": 6, "tier": "BACKTEST"}
    t["net_pct"] = (long_ret - short_ret) / 2.0 if net_pct is None else net_pct
    if gross_pct is not None:
        t["gross_pct"] = gross_pct
    return t


def test_half_notional_pair_stamps_legs_and_weight():
    tr = [bond_fill(0.5, -1.4), bond_fill(1.0, 2.0)]
    blk = H.stamp_multi_leg_ledger(tr)
    assert blk["n_leg_priced_fills"] == 2
    assert blk["weighting"] == "equal_half_notional"
    assert blk["weight_per_leg"] == 0.5
    assert blk["reproduces_recorded_return"] is True
    assert blk["max_abs_resid_pct"] < 0.01
    legs = tr[0]["legs"]
    assert [l["symbol"] for l in legs] == ["LQD", "HYG"]
    assert legs[0]["side"] == "LONG" and legs[1]["side"] == "SHORT"
    assert legs[0]["weight"] == 0.5
    assert tr[0]["legs_source"] == "per_leg_price_fields"


def test_full_notional_pair_is_detected_not_assumed():
    """A 200%-gross pair (sum of leg returns) must NOT be labelled half-notional."""
    tr = []
    for lr, sr in ((5.0, -9.0), (-2.0, 4.5)):
        t = {"entry_date": "2020-01-02", "exit_date": "2020-01-16",
             "position": "long_gld_short_uso",
             "entry_long_price": 100.0, "exit_long_price": 100.0 * (1 + lr / 100.0),
             "entry_short_price": 100.0, "exit_short_price": 100.0 * (1 + sr / 100.0),
             "net_pct": lr - sr, "cost_bps_rt": 12, "tier": "BACKTEST"}
        tr.append(t)
    blk = H.stamp_multi_leg_ledger(tr)
    assert blk["weighting"] == "equal_full_notional"
    assert blk["weight_per_leg"] == 1.0
    assert [l["symbol"] for l in tr[0]["legs"]] == ["GLD", "USO"]


def test_gross_is_the_reference_so_cost_is_not_a_modelling_failure():
    """net = sum(legs) - cost. Comparing to net alone flagged a reproducing pair."""
    tr = []
    for lr, sr in ((8.0, -12.0), (3.0, -1.0)):
        gross = lr - sr
        tr.append({"entry_date": "2020-01-02", "exit_date": "2020-01-08",
                   "long": "XRP-USD", "short": "DOGE-USD",
                   "entry_long_px": 1.0, "exit_long_px": 1 + lr / 100.0,
                   "entry_short_px": 1.0, "exit_short_px": 1 + sr / 100.0,
                   "gross_pct": gross, "net_pct": gross - 0.20,
                   "cost_bps_rt": 20, "tier": "BACKTEST"})
    blk = H.stamp_multi_leg_ledger(tr)
    assert blk["reproduces_recorded_return"] is True, blk
    assert blk["max_abs_resid_pct"] <= 0.05
    assert blk["weighting"] == "equal_full_notional"


def test_unreproducible_pair_publishes_legs_with_null_weight():
    """A pair whose returns no equal weighting explains must not be given one."""
    tr = []
    for lr, sr in ((2.0, -3.0), (-1.0, 1.0)):
        # net deliberately 1.7x away from both the sum and the mean
        tr.append({"entry_date": "2020-01-02", "exit_date": "2020-01-09",
                   "position": "long_tlt_short_tip",
                   "entry_tlt_price": 100.0, "exit_tlt_price": 100.0 * (1 + lr / 100.0),
                   "entry_tip_price": 100.0, "exit_tip_price": 100.0 * (1 + sr / 100.0),
                   "net_pct": 7.0 * (1 if lr > 0 else -1), "cost_bps_rt": 6,
                   "tier": "BACKTEST"})
    blk = H.stamp_multi_leg_ledger(tr)
    assert blk["reproduces_recorded_return"] is False
    assert blk["weighting"] is None and blk["weight_per_leg"] is None
    assert "<uncertain>" in blk["note"]
    # the legs are still published - the prices are facts even when the weight is not
    assert tr[0]["legs"] and tr[0]["legs"][0]["weight"] is None


def test_priced_legs_without_named_instruments_are_counted_not_guessed():
    tr = [{"entry_date": "2020-01-02", "exit_date": "2020-01-16",
           "entry_aaa_price": 10.0, "exit_aaa_price": 11.0,
           "entry_bbb_price": 20.0, "exit_bbb_price": 19.0,
           "net_pct": 2.5, "cost_bps_rt": 6, "tier": "BACKTEST"}]
    blk = H.stamp_multi_leg_ledger(tr)
    assert blk["n_unresolved_fills"] == 1
    assert blk["n_leg_priced_fills"] == 0
    assert "legs" not in tr[0]


def test_single_leg_ledger_is_untouched():
    tr = [{"entry_ts": "2020-01-02", "exit_ts": "2020-01-09", "symbol": "BTC-USD",
           "side": "LONG", "entry_px": 100.0, "exit_px": 110.0, "net_pct": 9.9,
           "cost_bps_rt": 10, "tier": "BACKTEST"}]
    assert H.stamp_multi_leg_ledger(tr) is None
    assert "legs" not in tr[0]


def test_export_column_renders_legs_and_stays_empty_for_single_leg():
    legs = [{"symbol": "LQD", "side": "LONG", "entry_px": 101.9, "exit_px": 102.2},
            {"symbol": "HYG", "side": "SHORT", "entry_px": 60.5, "exit_px": 61.3}]
    assert H._legs_px_export(legs) == "LQD LONG 101.9>102.2 | HYG SHORT 60.5>61.3"
    assert H._legs_px_export(None) is None
    assert H._legs_px_export([]) is None


def _row(rid, trades):
    return {"id": rid, "agent": "test", "name": rid, "asset_class": "BOND",
            "side": "BOTH", "status": "OBSERVE", "rule": "pair rule",
            "data_source": "d", "required_n": 100,
            "falsifier": "mean net <= 0 at n>=100",
            "evidence": {"n": len(trades), "trades": trades}}


def test_reclassify_publishes_the_block_and_the_coverage_count():
    """Wiring proof: the row carries evidence.multi_leg and price_coverage.leg_priced_n."""
    trades = [bond_fill(0.4, 0.8, net_pct=-0.2) for _ in range(6)]
    trades[0]["entry_date"] = "2020-01-02"
    for i, t in enumerate(trades[1:], start=1):
        t["entry_date"] = "2020-%02d-02" % (i + 1)
    row = _row("PAIR-01", trades)
    H.reclassify_from_trades([row])
    ev = row["evidence"]
    assert ev["price_coverage"]["leg_priced_n"] == 6
    assert "legs (weighting equal_half_notional)" in ev["price_coverage"]["note"]
    assert ev["multi_leg"]["n_leg_priced_fills"] == 6
    assert ev["multi_leg"]["leg_symbols"] == ["HYG", "LQD"]
    assert all(t.get("legs") for t in ev["trades"])


def test_reclassify_leaves_a_single_leg_row_without_the_block():
    trades = [{"entry_ts": "2020-01-%02d" % (d + 1), "exit_ts": "2020-02-%02d" % (d + 1),
               "symbol": "TLT", "side": "LONG", "entry_px": 100.0 + d,
               "exit_px": 101.0 + d, "net_pct": 0.5, "cost_bps_rt": 6,
               "tier": "BACKTEST"} for d in range(6)]
    row = _row("SINGLE-01", trades)
    H.reclassify_from_trades([row])
    assert "multi_leg" not in row["evidence"]
    assert "leg_priced_n" not in row["evidence"]["price_coverage"]


# --- bare instrument-token leg keys (measured 2026-12-09) --------------------
# HERMES-CRYPTO-ETHBTC-RATIO-MR shipped 75 fills as `entry_btc`/`exit_btc` +
# `entry_eth`/`exit_eth` with side "LONG_BTC_SHORT_ETH". _LEG_PX_KEY requires a
# `_price`/`_px` suffix, so both legs were invisible and the row published
# price_coverage.n_priced = 0 although it carried every leg's prices.

def ethbtc_fill(btc_ret, eth_ret, gross=None):
    t = {"entry_date": "2020-01-16", "exit_date": "2020-01-29",
         "side": "LONG_BTC_SHORT_ETH",
         "entry_btc": 8812.4814, "exit_btc": 8812.4814 * (1 + btc_ret / 100.0),
         "entry_eth": 166.3328, "exit_eth": 166.3328 * (1 + eth_ret / 100.0),
         "net_pct": btc_ret - eth_ret, "cost_bps_rt": 20, "tier": "BACKTEST"}
    if gross is not None:
        t["gross_pct"] = gross
    return t


def test_label_named_instrument_keys_are_legs():
    tr = [ethbtc_fill(5.7208, 5.241, gross=0.479839),
          ethbtc_fill(-2.0, 3.0, gross=-5.0)]
    blk = H.stamp_multi_leg_ledger(tr)
    assert blk is not None
    assert blk["n_leg_priced_fills"] == 2
    assert blk["n_unresolved_fills"] == 0
    assert blk["leg_symbols"] == ["BTC", "ETH"]
    legs = {l["symbol"]: l for l in tr[0]["legs"]}
    assert legs["BTC"]["side"] == "LONG" and legs["ETH"]["side"] == "SHORT"
    assert legs["BTC"]["entry_px"] == 8812.4814
    assert round(legs["BTC"]["leg_return_pct"], 4) == 5.7208
    assert blk["weighting"] == "equal_full_notional"
    assert blk["reproduces_recorded_return"] is True
    assert blk["max_abs_resid_pct"] <= 0.05


def test_bare_instrument_keys_are_not_legs_without_a_naming_label():
    """The label is the evidence. Without it the keys are not attributed."""
    t = ethbtc_fill(5.7208, 5.241, gross=0.479839)
    t.pop("side")
    assert H.stamp_multi_leg_ledger([t]) is None
    assert "legs" not in t


def test_single_instrument_price_keys_are_not_legs():
    tr = [{"entry_ts": "2020-01-02", "exit_ts": "2020-01-09", "symbol": "BTC-USD",
           "side": "LONG", "entry_price": 100.0, "exit_price": 110.0,
           "net_pct": 9.9, "cost_bps_rt": 10, "tier": "BACKTEST"}]
    assert H.stamp_multi_leg_ledger(tr) is None
    assert "legs" not in tr[0]


def test_date_columns_can_never_become_leg_families():
    """`entry_date`/`entry_ts` must not be read as instrument tokens."""
    t = {"entry_date": "2020-01-16", "exit_date": "2020-01-29",
         "entry_ts": "2020-01-16", "exit_ts": "2020-01-29",
         "side": "LONG_DATE_SHORT_TS", "net_pct": 1.0, "cost_bps_rt": 6}
    assert H._leg_price_families(t) == {}
    assert H.stamp_multi_leg_ledger([t]) is None
