"""A fill that names its instrument under another key must not export as n/a.

Measured 2026-12-08 on the published hub: 6,934 of 106,981 fills carried
`symbol: n/a`, and 2,714 of those named the instrument in the same dict under
`ticker` (43), `instrument` (187), `proxy` (2,345) or a single-token `position`
(139). write_all_trades() read only `symbol`, so those fills were published with
no instrument and no price test could apply to them.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.strategy_hub import _normalize_trade, promote_symbol_aliases  # noqa: E402


def test_symbol_is_never_overwritten():
    trade = promote_symbol_aliases({"symbol": "TLT", "instrument": "IEF", "proxy": "SPY"})
    assert trade["symbol"] == "TLT"
    assert "symbol_source" not in trade


def test_aliases_promote_in_documented_order():
    assert promote_symbol_aliases({"symbol": "n/a", "ticker": "goro"})["symbol"] == "GORO"
    assert promote_symbol_aliases({"symbol": None, "instrument": "ES=F"})["symbol"] == "ES=F"
    proxy = promote_symbol_aliases({"proxy": "NG=F"})
    assert (proxy["symbol"], proxy["symbol_source"], proxy["symbol_role"]) == (
        "NG=F", "proxy", "traded_proxy")


def test_single_token_position_promotes_and_direction_words_do_not():
    assert promote_symbol_aliases({"position": "FXA"})["symbol"] == "FXA"
    assert promote_symbol_aliases({"position": "LONG ES=F"})["symbol"] == "ES=F"
    for label in ("short", "long", "LONG"):
        assert "symbol" not in promote_symbol_aliases({"position": label}), label


def test_pair_label_is_not_guessed():
    for label in ("long_tlt_short_tip", "long_hyg_short_lqd", "long_slv_short_uso"):
        assert "symbol" not in promote_symbol_aliases({"position": label}), label


def test_underscore_direction_label_names_one_instrument():
    # 370 published fills carried `long_tlt` (209), `short_vxx` (136) or `short_tlt` (25):
    # a side plus ONE instrument, which the old `"_" in text` refusal threw away as a
    # pair label. Two tokens after the prefix still name two legs and stay unguessed.
    promoted = promote_symbol_aliases({"position": "long_tlt"})
    assert (promoted["symbol"], promoted["symbol_source"]) == ("TLT", "position")
    assert promote_symbol_aliases({"position": "short_vxx"})["symbol"] == "VXX"
    assert promote_symbol_aliases({"position": "SHORT_TLT"})["symbol"] == "TLT"
    for label in ("long_tlt_short_tip", "long_cper_short_slv", "tlt_short"):
        assert "symbol" not in promote_symbol_aliases({"position": label}), label


def test_normalize_trade_promotes_both_date_and_symbol_aliases():
    trade = _normalize_trade({"entry_date": "2004-09-30", "exit_date": "2005-06-06",
                              "instrument": "ES=F", "net_pct": 1.76})
    assert trade["entry_ts"] == "2004-09-30"
    assert trade["exit_ts"] == "2005-06-06"
    assert trade["symbol"] == "ES=F"
    assert trade["symbol_source"] == "instrument"


def test_normalize_trade_is_idempotent():
    once = _normalize_trade({"proxy": "SPY", "entry_ts": "2020-01-02"})
    twice = _normalize_trade(dict(once))
    assert once == twice

def test_side_label_names_one_instrument():
    # Measured 2026-12-08: 1,186 fills across 7 rows published `symbol: n/a` in the hub
    # while the export's _split_side_symbol resolved the same `side` label. The alias
    # promotion never read `side`.
    promoted = promote_symbol_aliases({"side": "LONG_ETH"})
    assert (promoted["symbol"], promoted["symbol_source"], promoted["symbol_role"]) == (
        "ETH", "side", "side_label")
    assert promote_symbol_aliases({"side": "LONG USDCHF=X"})["symbol"] == "USDCHF=X"
    assert promote_symbol_aliases({"position": "long", "side": "LONG_HYG"})["symbol"] == "HYG"
    # a position that names an instrument still wins over the side field
    assert promote_symbol_aliases({"position": "TLT", "side": "LONG_HYG"})["symbol"] == "TLT"
    for label in ("LONG", "short"):
        assert "symbol" not in promote_symbol_aliases({"side": label}), label
    assert "symbol" not in promote_symbol_aliases({"side": "LONG_ETH_SHORT_BTC"})


def test_pair_fill_publishes_both_legs_instead_of_one_symbol():
    # 835 hub fills named both legs in their own dict and still exported with no
    # instrument: long/short fields (361) and pair labels (474). A pair has no single
    # symbol; symbol stays unset and symbol_legs carries LONG|SHORT.
    fields = promote_symbol_aliases({"long": "XRP-USD", "short": "DOGE-USD"})
    assert "symbol" not in fields
    assert (fields["symbol_legs"], fields["legs_source"], fields["symbol_role"]) == (
        "XRP-USD|DOGE-USD", "long_short_fields", "pair")
    label = promote_symbol_aliases({"position": "long_tlt_short_tip"})
    assert "symbol" not in label and label["symbol_legs"] == "TLT|TIP"
    # side order is read, not assumed: the reversed label must not flip LONG|SHORT
    assert promote_symbol_aliases({"position": "short_tlt_long_tip"})["symbol_legs"] == "TIP|TLT"
    assert promote_symbol_aliases({"side": "LONG_BTC_SHORT_ETH"})["symbol_legs"] == "BTC|ETH"


def test_single_leg_and_bare_direction_publish_no_legs():
    for trade in ({"position": "long_tlt"}, {"side": "LONG"}, {"position": "long"},
                  {"entry_ts": "2020-01-02"}):
        out = promote_symbol_aliases(dict(trade))
        assert "symbol_legs" not in out, trade


def test_composite_pair_label_also_carries_the_legs():
    out = _normalize_trade({"side": "LONG_ETH_SHORT_BTC", "net_pct": 1.0})
    assert out["symbol"] == "ETH/BTC (pair LONG SHORT)"
    assert out["symbol_legs"] == "ETH|BTC" and out["legs_source"] == "pair_label"


def test_leg_disclosure_does_not_relabel_a_named_symbol():
    out = promote_symbol_aliases({"symbol": "TLT", "position": "long_tlt_short_tip"})
    assert out["symbol"] == "TLT" and "symbol_legs" not in out
