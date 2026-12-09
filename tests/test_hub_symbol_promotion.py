#!/usr/bin/env python3
"""The hub's own ledger must carry the instrument its fills name - and legs in one order.

Measured 2026-12-09 on the 296-row board: 6,891 of 106,790 fills in
`evidence.trades` published `symbol: n/a`, while `write_all_trades()` had been
promoting exactly those names for the FLAT export since 2026-12-08. The two
surfaces therefore disagreed about the same fill, and the ledger of record was the
one that lost the attribution: no price test can apply to a fill that names no
instrument, and every per-symbol view drops it.

The rule is the same one the export uses and invents nothing:
    symbol -> ticker -> instrument -> proxy -> single-token position
           -> single-token side -> pair legs (symbol_legs)
A pair label names no ONE instrument, so it publishes `symbol_legs` instead of a
guessed symbol.

Also pinned: `evidence.trades[].legs[]` order is stable (SIDE then symbol). It used
to follow the fill's own price-key order, so two consecutive regens on identical
input swapped ETHBTC's legs - harmless numerically, but a diff on every mirror.

Run:
  python3 -m pytest tests/test_hub_symbol_promotion.py -q
"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


# ---------------------------------------------------------------- attribution

def test_proxy_names_the_series_the_engine_traded():
    t = {"proxy": "SPY", "entry_ts": "2004-10-20", "exit_ts": "2004-10-27",
         "gross_pct": 0.906, "net_pct": 0.656}
    out = H.promote_symbol_aliases(dict(t))
    assert out["symbol"] == "SPY"
    assert out["symbol_source"] == "proxy"
    # a traded proxy is not the instrument itself; the role says so
    assert out["symbol_role"] == "traded_proxy"


def test_ticker_and_instrument_keys_are_read():
    for key in ("ticker", "instrument"):
        out = H.promote_symbol_aliases({key: "uso"})
        assert out["symbol"] == "USO", key
        assert out["symbol_source"] == key


def test_single_token_position_and_side_labels():
    out = H.promote_symbol_aliases({"position": "LONG ES=F"})
    assert (out["symbol"], out["symbol_source"], out["symbol_role"]) == ("ES=F", "position", "position_label")
    out = H.promote_symbol_aliases({"side": "LONG_ETH"})
    assert out["symbol"] == "ETH"
    assert out["symbol_source"] == "side"


def test_pair_label_publishes_legs_never_a_guessed_symbol():
    out = H.promote_symbol_aliases({"position": "long_tlt_short_tip"})
    assert out.get("symbol") in (None, "")
    assert out["symbol_legs"] == "TLT|TIP"
    assert out["legs_source"] == "pair_label"


def test_clean_symbol_is_never_overwritten_and_promotion_is_idempotent():
    once = H.promote_symbol_aliases({"symbol": "gld", "proxy": "SPY"})
    assert once["symbol"] == "GLD"
    assert "symbol_source" not in once
    twice = H.promote_symbol_aliases(copy.deepcopy(once))
    assert twice == once


def test_placeholder_symbols_are_not_a_name():
    out = H.promote_symbol_aliases({"symbol": "n/a", "proxy": "COPX"})
    assert out["symbol"] == "COPX"


# ------------------------------------------------------- reclassify integration

def _minimal_row(trade):
    return {
        "id": "T-PROMOTE-1", "agent": "test", "name": "promotion",
        "asset_class": "FUTURES", "status": "CANDIDATE", "cost_bps_rt": 6,
        "evidence": {"trades": [dict(trade)]},
    }


def test_reclassify_promotes_the_hubs_own_ledger_and_keeps_the_statistics():
    trade = {"proxy": "SPY", "entry_ts": "2020-01-02", "exit_ts": "2020-01-16",
             "gross_pct": 1.0, "net_pct": 0.94, "cost_bps_rt": 6, "tier": "BACKTEST"}
    row = _minimal_row(trade)
    before = copy.deepcopy(row)
    H.reclassify_from_trades([row])
    got = row["evidence"]["trades"][0]
    assert got["symbol"] == "SPY", "the hub ledger must carry the promoted instrument"
    # the promotion is attribution only: no statistic may move
    assert row["evidence"].get("n") == 1
    assert before["evidence"]["trades"][0].get("net_pct") == got.get("net_pct")


# ------------------------------------------------------------- legs stability

def _pair_fill(reverse_keys):
    """A long LQD / short HYG fill; price keys inserted in either order."""
    items = [("entry_date", "2020-01-02"), ("exit_date", "2020-01-16"),
             ("position", "long_lqd_short_hyg"),
             ("entry_lqd_price", 100.0), ("exit_lqd_price", 102.0),
             ("entry_hyg_price", 100.0), ("exit_hyg_price", 101.0),
             ("cost_bps_rt", 6), ("tier", "BACKTEST"), ("net_pct", 0.5)]
    if reverse_keys:
        items = list(reversed(items))
    return dict(items)


def test_legs_order_is_stable_and_long_first():
    a = _pair_fill(False)
    b = _pair_fill(True)
    H.stamp_multi_leg_ledger([a])
    H.stamp_multi_leg_ledger([b])
    ka = [(l["side"], l["symbol"]) for l in a["legs"]]
    kb = [(l["side"], l["symbol"]) for l in b["legs"]]
    assert ka == kb, "legs order must not depend on the fill's own key order"
    assert ka[0][0] == "LONG", "LONG leg first, like symbol_legs' side ordering"
