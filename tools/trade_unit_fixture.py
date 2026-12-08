#!/usr/bin/env python3
"""A fixed sample and fixed rule texts, for pinning TD-1 (tests/test_trade_unit_conformance.py).

Nothing here touches the network and nothing here is a strategy: the sample is a
deterministic price path and the two rules are written out in full below, so the trade
count a conformant implementation must produce can be pinned to a number in
docs/strategy_hub/kyt_preregistrations.json (trade_definition.conformance).

The point is not that these rules are good. The point is that a second implementation
of the SAME written rule either reproduces the pinned count or says which clause it
read differently - which is the disagreement the registry used to be unable to name.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

SAMPLE_BARS = 705          # business days from 2019-01-01 (leaves the last dip open)
DIP_WINDOW = 20            # lookback for the dip signal
DIP_PCT = 0.02             # "a dip is 2% below the 20-bar-old close"
HOLD_MAX = 10              # timeout: exit at the close HOLD_MAX bars after entry
REBAL_EVERY = 60           # bars between rebalances for the 4-leg rule
REBAL_LEGS = 4             # 2 long (top panels) + 2 short (bottom panels)


def bars(n=SAMPLE_BARS, period=40):
    """The fixed sample: one deterministic price path, OHLC + volume."""
    idx = pd.bdate_range("2019-01-01", periods=n)
    t = np.arange(n, dtype=float)
    close = 100.0 + 8.0 * np.sin(2.0 * math.pi * t / period) + 0.02 * t
    return pd.DataFrame({"Open": close, "High": close * 1.01, "Low": close * 0.99,
                         "Close": close, "Volume": np.full(n, 1_000_000.0)}, index=idx)


def _leg(frame, entry_i, exit_i, symbol, pos, exit_reason, episode_id=None, weight=1.0):
    ep, xp = float(frame["Close"].iloc[entry_i]), float(frame["Close"].iloc[exit_i])
    net = (xp / ep - 1.0) * 100.0 * pos * weight
    leg = {"entry_ts": str(frame.index[entry_i].date()),
           "exit_ts": str(frame.index[exit_i].date()),
           "side": "LONG" if pos > 0 else "SHORT",
           "entry_px": round(ep, 6), "exit_px": round(xp, 6),
           "gross_pct": round(net, 4), "net_pct": round(net, 4),
           "exit_reason": exit_reason, "symbol": symbol}
    if episode_id is not None:
        leg["episode_id"] = episode_id
    return leg


# --------------------------------------------------------------------------- rule 1
RULE_DIP_TIMEOUT = (
    "Daily bars, long only, ONE position at a time. Enter at the close when "
    "close <= close[t-20] * (1 - 0.02). Exit at the close of the first bar whose close "
    "is >= the entry price, or at the close 10 bars after entry (timeout), whichever "
    "comes first. A dip signal that fires while the position is open is IGNORED. An "
    "episode still open on the last bar is left open (not a closed trade).")


def dip_timeout_legs(frame=None, ignore_in_position=True, drop_timeouts=False,
                     overlap_in_position=False):
    """Legs produced by RULE_DIP_TIMEOUT (and by the two misreadings of it).

    ignore_in_position=False reproduces the reading that takes every new signal: it
    closes the held leg and reopens on the same bar, so the same sample yields more
    trades. drop_timeouts=True reproduces the reading that only a signal exit closes a
    trade, which silently deletes every timeout exit.
    Returns (legs, n_in_position_signals_ignored).
    """
    frame = bars() if frame is None else frame
    close = frame["Close"].astype(float)
    legs, pos, entry_i, ignored = [], 0, None, 0
    for i in range(DIP_WINDOW, len(frame)):
        signal = close.iloc[i] <= close.iloc[i - DIP_WINDOW] * (1 - DIP_PCT)
        if pos == 0:
            if signal:
                pos, entry_i = 1, i
            continue
        if signal and overlap_in_position:
            # The worst reading: a new signal opens a second position on top of the one
            # already held. Two episodes then cover the same bars, which TD-1 reports as
            # a violation instead of quietly counting two trades.
            legs.append(_leg(frame, i, min(i + HOLD_MAX, len(frame) - 1),
                             "SYNTH", pos, "OVERLAP"))
            ignored += 1
            continue
        if signal and not ignore_in_position:
            legs.append(_leg(frame, entry_i, i, "SYNTH", pos, "SIGNAL"))
            pos, entry_i = 1, i
            continue
        if signal:
            ignored += 1
        held = i - entry_i
        recovered = close.iloc[i] >= close.iloc[entry_i]
        if recovered:
            legs.append(_leg(frame, entry_i, i, "SYNTH", pos, "SIGNAL"))
            pos = 0
        elif held >= HOLD_MAX:
            if not drop_timeouts:
                legs.append(_leg(frame, entry_i, i, "SYNTH", pos, "TIMEOUT"))
            pos = 0
    if pos:
        legs.append({"entry_ts": str(frame.index[entry_i].date()), "symbol": "SYNTH",
                     "side": "LONG", "entry_px": round(float(close.iloc[entry_i]), 6),
                     "exit_reason": None})     # open at the sample end: censored
    return legs, ignored


# --------------------------------------------------------------------------- rule 2
RULE_FOUR_LEG_REBAL = (
    "Four synthetic panels, a cross-sectional rebalance every 60 bars: rank the panels "
    "by their 12-bar return, go long the top 2 and short the bottom 2 at 0.5 weight "
    "each, hold for 60 bars. ONE trade = ONE rebalance (one round trip); the four legs "
    "are that trade's legs.")


def four_leg_rebalance_legs(frame=None, episode_ids=True):
    """Legs produced by RULE_FOUR_LEG_REBAL, four legs per round trip.

    episode_ids=False reproduces the reading that counts every leg as a trade: same
    legs, four times the n. A rebalance with fewer than REBAL_EVERY bars left is left
    open (censored).
    """
    frame = bars() if frame is None else frame
    t = np.arange(len(frame), dtype=float)
    # Four panels with DIFFERENT paths (period, phase, drift), not scaled copies of one:
    # scaled copies would rank identically every rebalance and a 2-long/2-short book on
    # them would net to exactly 0.0, which would pin a return that tests nothing.
    specs = ((0.15, 37.0, 0.0, 0.010), (0.12, 53.0, 1.1, -0.004),
             (0.18, 61.0, 2.2, 0.006), (0.10, 71.0, 3.3, 0.001))
    panels = {}
    for i, (amp, period, phase, drift) in enumerate(specs, start=1):
        panels["P%02d" % i] = pd.Series(
            100.0 + 100.0 * amp * np.sin(2.0 * math.pi * t / period + phase) + drift * t,
            index=frame.index)
    rebalances = list(range(DIP_WINDOW, len(frame) - REBAL_EVERY, REBAL_EVERY))
    legs = []
    for r, i in enumerate(rebalances):
        momentum = {p: float(s.iloc[i] / s.iloc[i - 12] - 1.0) for p, s in panels.items()}
        ranked = sorted(momentum, key=lambda p: momentum[p])
        longs, shorts = ranked[-2:], ranked[:2]
        eid = "REBAL-%03d" % r if episode_ids else None
        for p in longs:
            legs.append(_leg(pd.DataFrame({"Close": panels[p]}), i, i + REBAL_EVERY,
                             p, 1, "TIME", eid, weight=0.5))
        for p in shorts:
            legs.append(_leg(pd.DataFrame({"Close": panels[p]}), i, i + REBAL_EVERY,
                             p, -1, "TIME", eid, weight=0.5))
    # A final rebalance opened five bars before the sample end can never hold its 60
    # bars: its legs are open, so the whole round trip is censored (TD-1 clause 3).
    tail = len(frame) - 5
    eid = "REBAL-%03d" % len(rebalances) if episode_ids else None
    for p in ["P01", "P02"]:
        leg = {"entry_ts": str(frame.index[tail].date()), "symbol": p,
               "side": "LONG", "exit_reason": None}
        if eid:
            leg["episode_id"] = eid
        legs.append(leg)
    return legs


def dip_timeout_row():
    """The forward-runner row for RULE_DIP_TIMEOUT on this sample (z_fade semantics).

    Used to pin the count the RUNTIME produces end to end (hub_prereg_forward.measure),
    not just the count trade_unit gives a hand-built leg list.
    """
    return {"id": "CONF-DIP-TIMEOUT", "family": "z_fade", "asset_class": "FOREX",
            "params": {"lookback": DIP_WINDOW, "threshold": 1.0}, "universe": ["SYNTH"],
            "forward_start": str(bars().index[60].date()),
            "registered_at": str(bars().index[0].date()) + "T00:00:00Z",
            "cost_bps_rt": 0.0,
            "gate": {"min_closed_trades": 1, "min_net_pct": -100.0,
                     "min_t": 0.0, "min_pf": 0.0}}


def four_leg_rebalance_row():
    """The forward-runner row for RULE_FOUR_LEG_REBAL (four legs per round trip).

    Pins the count the RUNTIME produces when a generator emits several legs for one
    decision - the case where a runner reading n_legs would quietly pass a gate that a
    round-trip count fails.
    """
    return {"id": "CONF-FOUR-LEG", "family": "z_fade", "asset_class": "EQUITY",
            "params": {"lookback": DIP_WINDOW, "threshold": 1.0},
            # ONE universe entry: the legs name their own instruments, and a runner loop
            # over four symbols would fetch the same fixture four times and quadruple n.
            "universe": ["MULTI"],
            "forward_start": str(bars().index[20].date()),
            "registered_at": str(bars().index[0].date()) + "T00:00:00Z",
            "cost_bps_rt": 0.0,
            "gate": {"min_closed_trades": 100, "min_net_pct": -100.0,
                     "min_t": 0.0, "min_pf": 0.0}}
