#!/usr/bin/env python3
"""challengers.py — the published anomalies, tested on the hub's own panel.

House rules for every challenger below (declared ONCE, applied uniformly, no
per-strategy tuning):

  * signal is measured on the CLOSE of day t (or on the last close of month m);
  * the fill is the OPEN of t+1 (never the close that produced the signal);
  * cost is the hub's own round-trip cost map, copied from
    tools/strategy_hub.py:53 — CRYPTO 20, EQUITY 10, ETF 8, FOREX 4,
    COMMODITY 12, BOND 6 bps. No challenger gets a friendlier number than the
    rows in trade_log.csv are charged;
  * each challenger has exactly ONE pre-declared parameter set. If a parameter
    set needed tuning to work, that is reported as a failure, not hidden;
  * trade dicts use the same field names the hub auditor reads, so
    stats.py / baselines.py score a challenger with the same ruler as a hub row.

Overlap with the live board is flagged in `hub_overlap` for every challenger:
several of these families ALREADY exist on the board (turn-of-month is
HERMES-N07, 12-1 momentum is ET-02, dual momentum is E1-MIMO, FX month-end is
FX-09 ELIMINATED, FX 200d fade is FX-02 ELIMINATED / HERMES-02 CANDIDATE,
flight-to-quality is BD-05). Those rows are REPLICATIONS on the full panel
history with a different parameter set, not new claims — the point of running
them is to find out whether the family survives at all, or whether the board's
verdict was parameter luck.
"""
from __future__ import annotations

import bisect
import calendar
import datetime as dt

# Verbatim copy of the hub cost map (tools/strategy_hub.py:53), round-trip bps.
COST = {"CRYPTO": 20, "EQUITY": 10, "ETF": 8, "FOREX": 4, "COMMODITY": 12,
        "BOND": 6, "MEMECOIN": 60, "PENNY": 30, "OPTIONS": 25, "FUTURES": 6,
        "PREDICTION": 0}


# ---------------------------------------------------------------- helpers ---
def idx_on_or_before(dates, d):
    j = bisect.bisect_right(dates, d) - 1
    return j if j >= 0 else None


def first_of_next_month(dates, i):
    """Index of the first session after month boundary of dates[i]."""
    j = i + 1
    if j >= len(dates):
        return None
    return j


def month_last_indices(dates):
    out = []
    for i in range(len(dates) - 1):
        a, b = dates[i], dates[i + 1]
        if (a.year, a.month) != (b.year, b.month):
            out.append(i)
    return out


def add_months(d, k):
    y, m = d.year, d.month + k
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return dt.date(y, m, 1)


def mk_trade(symbol, ser, i0, i1, side, cost_bps, basis="oc"):
    """Build one trade dict. basis: oc = open(i0)->close(i1),
    oo = open(i0)->open(i1), cc = close(i0)->close(i1). Returns None when the
    bar pair is unusable."""
    if i0 is None or i1 is None or i0 >= i1:
        return None
    if i1 >= len(ser.dates):
        return None
    if basis == "oc":
        a, b = ser.o[i0], ser.adj[i1]
    elif basis == "oo":
        a, b = ser.o[i0], ser.o[i1]
    else:
        a, b = ser.adj[i0], ser.adj[i1]
    if not a or not b:
        return None
    gross = (b / a - 1.0) * 100.0
    if side == "SHORT":
        gross = -gross
    cost = cost_bps / 100.0
    return {
        "symbol": symbol,
        "side": side,
        "entry_date": ser.dates[i0],
        "exit_date": ser.dates[i1],
        "hold_days": (ser.dates[i1] - ser.dates[i0]).days,
        "gross_pct": round(gross, 6),
        "net_pct": round(gross - cost, 6),
        "cost_bps_rt": cost_bps,
        # fill provenance: baselines.same_window_bh prices the identical
        # window from these, so BASELINE A always uses the challenger's own
        # fill basis instead of assuming open->close.
        "entry_px": a,
        "exit_px": b,
        "fill_basis": basis,
    }


def with_cost(trades, cost_bps):
    """Re-price the same signals at a different round-trip cost (2x test)."""
    out = []
    for t in trades:
        c = cost_bps / 100.0
        u = dict(t)
        u["cost_bps_rt"] = cost_bps
        u["net_pct"] = round(u["gross_pct"] - c, 6)
        out.append(u)
    return out


def _monthly_opens(ser):
    """[(last_index_of_month_m, first_index_of_month_m+1, first_index_of_m+2)]"""
    d = ser.dates
    out = []
    for i in month_last_indices(d):
        e = i + 1
        if e >= len(d):
            continue
        out.append((i, e))
    return out


# ------------------------------------------------------------ batch A ------
def tom_spy(panel):
    """Turn-of-month: LONG SPY from the open of the first session of the month,
    out at the close of the 3rd session. Classic Fruhan/Stambaugh-Fleming-Williams
    effect; this is the honest full-history version of HERMES-N07 (which adds a
    2% stop and was measured from 2019)."""
    s = panel.get("SPY")
    c = COST["ETF"]
    out = []
    for i in range(len(s.dates)):
        d = s.dates[i]
        if i == 0 or (s.dates[i - 1].year, s.dates[i - 1].month) != (d.year, d.month):
            j = min(i + 2, len(s.dates) - 1)
            t = mk_trade("SPY", s, i, j, "LONG", c)
            if t:
                out.append(t)
    return out


def monday_spy(panel):
    """Weekend effect: LONG SPY at the Monday open, out at the Monday close.
    French (1980). If the weekend effect is real this harvests it; if the gap is
    already open, this loses exactly the cost."""
    s = panel.get("SPY")
    c = COST["ETF"]
    out = []
    for i, d in enumerate(s.dates):
        if d.weekday() != 0:
            continue
        t = mk_trade("SPY", s, i, i, "LONG", c)   # i==i handled below
        if t is None:
            # mk_trade needs i1>i0; same-bar open->close is a valid trade
            a, b = s.o[i], s.adj[i]
            if a and b:
                g = (b / a - 1.0) * 100.0
                out.append({"symbol": "SPY", "side": "LONG", "entry_date": d,
                            "exit_date": d, "hold_days": 0,
                            "gross_pct": round(g, 6),
                            "net_pct": round(g - c / 100.0, 6),
                            "cost_bps_rt": c})
    return out


def fx_month_end(panel):
    """Month-end FX rebalancing (Neville & Drake, CLO): LONG the 7 hub pairs
    from the open of the last session of the month, out at the close of the 2nd
    session of the next month."""
    c = COST["FOREX"]
    out = []
    for sym in ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X",
                "USDCHF=X", "NZDUSD=X"]:
        s = panel.get(sym)
        for i in month_last_indices(s.dates):
            j = min(i + 2, len(s.dates) - 1)
            t = mk_trade(sym, s, i, j, "LONG", c)
            if t:
                out.append(t)
    return out


# ------------------------------------------------------------ batch B ------
def _tsmom(panel, universe, cls, look=12, skip=1):
    """Moskowitz-Ooi-Pedersen time-series momentum, 12-1, monthly.

    Anchors are POSITIONAL month-ends, not calendar arithmetic: with ml[n] the
    index of the last session of month m_n, the signal is
        mom = adj[ml[n - skip]] / adj[ml[n - skip - look]] - 1
    i.e. the trailing 12-month return EXCLUDING the most recent month, exactly
    as MOP define it. (An earlier draft dated this with add_months +
    idx_on_or_before, which silently produced an 11-2 window because the first
    of the month maps back to the previous month's last session.)
    Entry = first session of month m+1 open; exit = first session of m+2 open."""
    c = COST[cls]
    out = []
    for sym in universe:
        s = panel.get(sym)
        ml = month_last_indices(s.dates)
        for n in range(len(ml)):
            i_sig = ml[n]
            i_ref = ml[n - skip] if n - skip >= 0 else None
            i_far = ml[n - skip - look] if n - skip - look >= 0 else None
            e = i_sig + 1                      # first session of m+1
            e2 = ml[n + 1] + 1 if n + 1 < len(ml) else None   # m+2
            if i_ref is None or i_far is None or e2 is None:
                continue
            if e >= len(s.dates) or e2 >= len(s.dates):
                continue
            if not s.adj[i_far] or not s.adj[i_ref]:
                continue
            mom = s.adj[i_ref] / s.adj[i_far] - 1.0
            side = "LONG" if mom > 0 else "SHORT"
            t = mk_trade(sym, s, e, e2, side, c, basis="oo")
            if t:
                t["signal_mom_pct"] = round(mom * 100.0, 3)
                out.append(t)
    return out


def tsmom_etf(panel):
    return _tsmom(panel, ["SPY", "QQQ", "IWM", "GLD"], "ETF")


def tsmom_bond(panel):
    return _tsmom(panel, ["TLT", "IEF", "LQD", "SHY", "HYG"], "BOND")


def tsmom_fx(panel):
    return _tsmom(panel, ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X",
                          "USDCAD=X", "USDCHF=X", "NZDUSD=X"], "FOREX")


def faber_tactical(panel):
    """Faber normal-10: LONG SPY while the monthly close is above its 10-month
    SMA, cash otherwise; monthly rebalance at the next open."""
    s = panel.get("SPY")
    c = COST["ETF"]
    d = s.dates
    monthly = month_last_indices(d)
    out = []
    in_pos = None
    for n, i in enumerate(monthly):
        if n < 10:
            continue
        closes = [s.adj[k] for k in monthly[n - 10:n]]
        if not all(closes):
            continue
        sma = sum(closes) / 10.0
        signal = s.adj[i] > sma
        e = i + 1
        if e >= len(d):
            continue
        if signal and in_pos is None:
            in_pos = e
        elif not signal and in_pos is not None:
            t = mk_trade("SPY", s, in_pos, e, "LONG", c, basis="oo")
            if t:
                out.append(t)
            in_pos = None
    if in_pos is not None:
        t = mk_trade("SPY", s, in_pos, len(d) - 1, "LONG", c, basis="oo")
        if t:
            out.append(t)
    return out


# Quote-convention map for the hub's 7 FOREX pairs. The panel mixes two
# conventions, and ranking raw pair returns across them is meaningless:
# EURUSD=X is USD-per-EUR (price up = EUR strong), USDJPY=X is JPY-per-USD
# (price up = JPY weak = USD strong). So cross-sectional ranking is done in
# CURRENCY-vs-USD space and then mapped back to a tradeable side on the pair.
FX_CCY = [("EURUSD=X", "EUR", "USD_PER_BASE"),
          ("GBPUSD=X", "GBP", "USD_PER_BASE"),
          ("AUDUSD=X", "AUD", "USD_PER_BASE"),
          ("NZDUSD=X", "NZD", "USD_PER_BASE"),
          ("USDJPY=X", "JPY", "USD_IS_BASE"),
          ("USDCAD=X", "CAD", "USD_IS_BASE"),
          ("USDCHF=X", "CHF", "USD_IS_BASE")]


def fx_cs_momentum(panel):
    """Cross-sectional FX momentum in currency space (Asness-Moskowitz-Pedersen
    style, 12-month version adapted to the hub's panel).

    Universe = the 7 hub pairs = 7 currencies vs USD. Rank the currencies on
    the trailing 12-month return vs USD, skip the most recent month (the MOP
    12-1 convention, which is what makes this momentum rather than reversal),
    LONG the top 3 currencies and SHORT the bottom 3 for one month, equal
    notional. Every leg is the pair the hub actually trades, so cost stays the
    hub's 4 bps; the portfolio is USD-neutral by construction (3 currencies
    bought against USD, 3 sold for USD), unlike every long-only FX row on the
    board. Returns are measured in each pair's own quote currency, which is
    what this panel supports; no FX forward or swap points exist here, so carry
    is NOT in these numbers."""
    ser = {pair: panel.get(pair) for pair, _, _ in FX_CCY}
    uni = [p for p, _, _ in FX_CCY]
    common = panel.common_dates(uni)
    c = COST["FOREX"]
    out = []
    anchors = [k for k in range(len(common) - 1)
               if (common[k].year, common[k].month) !=
               (common[k + 1].year, common[k + 1].month)]
    # month-end anchors of the NEXT month = exit anchors
    def next_anchor(k):
        j = k + 1
        while j < len(common) - 1 and \
                (common[j].year, common[j].month) == (common[k + 1].year,
                                                      common[k + 1].month):
            j += 1
        return j if j < len(common) else None

    def ccy_price(pair, conv, i):
        """Price of one unit of the foreign currency in USD."""
        v = ser[pair].adj[i]
        if not v:
            return None
        return v if conv == "USD_PER_BASE" else 1.0 / v

    for k in anchors:
        if k < 260:                     # need 12 months of history + buffer
            continue
        d0, d1 = common[k], common[k + 1]
        k2 = next_anchor(k)
        if k2 is None:
            continue
        d2 = common[k2]
        ranks = {}
        ok = True
        for pair, ccy, conv in FX_CCY:
            s = ser[pair]
            # 12-1: from the month-end 13 months back to the month-end 1 month
            # back, both resolved on that pair's own calendar.
            i_ref = None
            i_far = None
            for back in (1, 13):
                # walk back `back` months on the common calendar, then resolve
                jj = k
                steps = 0
                while jj > 0 and steps < back:
                    if (common[jj].year, common[jj].month) != \
                            (common[jj - 1].year, common[jj - 1].month):
                        steps += 1
                    jj -= 1
                idx = idx_on_or_before(s.dates, common[jj])
                if idx is None:
                    ok = False
                    break
                if back == 1:
                    i_ref = idx
                else:
                    i_far = idx
            if not ok or i_ref is None or i_far is None:
                ok = False
                break
            p_ref = ccy_price(pair, conv, i_ref)
            p_far = ccy_price(pair, conv, i_far)
            if not p_ref or not p_far:
                ok = False
                break
            ranks[ccy] = p_ref / p_far - 1.0
        if not ok or len(ranks) != len(FX_CCY):
            continue
        order = sorted(FX_CCY, key=lambda x: ranks[x[1]])
        losers, winners = order[:3], order[-3:]
        for group, want_strong in ((winners, True), (losers, False)):
            for pair, ccy, conv in group:
                i0 = ser[pair].ix.get(d1)
                i1 = ser[pair].ix.get(d2)
                if i0 is None or i1 is None:
                    continue
                # long the currency == long USD_PER_BASE pair, short USD_IS_BASE
                if conv == "USD_PER_BASE":
                    side = "LONG" if want_strong else "SHORT"
                else:
                    side = "SHORT" if want_strong else "LONG"
                t = mk_trade(pair, ser[pair], i0, i1, side, c, basis="oo")
                if t:
                    t["ccy"] = ccy
                    t["ccy_rank_ret_pct"] = round(ranks[ccy] * 100.0, 3)
                    out.append(t)
    return out


def donchian_55_20_spy(panel):
    """Turtle Donchian: LONG SPY at the open after a close takes a 55-day high;
    out at the open after a close makes a 20-day low. Wilder/Turtle rule, no
    stops, no exit tuning."""
    s = panel.get("SPY")
    c = COST["ETF"]
    d, adj = s.dates, s.adj
    out = []
    in_pos = None
    for i in range(55, len(d) - 1):
        hi = max(adj[i - 54:i + 1])
        lo = min(adj[i - 19:i + 1])
        if in_pos is None and adj[i] >= hi:
            in_pos = i + 1
        elif in_pos is not None and adj[i] <= lo:
            t = mk_trade("SPY", s, in_pos, i + 1, "LONG", c, basis="oo")
            if t:
                out.append(t)
            in_pos = None
    if in_pos is not None:
        t = mk_trade("SPY", s, in_pos, len(d) - 1, "LONG", c, basis="oo")
        if t:
            out.append(t)
    return out


# ------------------------------------------------------------ batch C ------
def _ratio_series(panel, num, den):
    a, b = panel.get(num), panel.get(den)
    out = {}
    for i, d in enumerate(a.dates):
        j = b.ix.get(d)
        if j is None or not b.adj[j]:
            continue
        out[d] = a.adj[i] / b.adj[j]
    return out


def vxx_contango_short(panel):
    """Volatility risk premium: SHORT VXX while VIX < VIX3M (futures in
    contango), out when VIX >= VIX3M. Charged COMMODITY 12 bps (an ETN short is
    not an ETF 4 bps fill). VXX only exists from 2018-01-25 on this panel, so
    the window is short and the volmageddon tail is inside it."""
    vxx, vix, v3m = panel.get("VXX"), panel.get("VIX"), panel.get("VIX3M")
    c = COST["COMMODITY"]
    d = vxx.dates
    out = []
    in_pos = None
    for i in range(1, len(d) - 1):
        day = d[i]
        if day not in vix.ix or day not in v3m.ix:
            continue
        ratio = v3m.adj[v3m.ix[day]] / vix.adj[vix.ix[day]] if vix.adj[vix.ix[day]] else None
        if ratio is None:
            continue
        if in_pos is None and ratio > 1.0:
            in_pos = i + 1
        elif in_pos is not None and ratio < 0.95:
            t = mk_trade("VXX", vxx, in_pos, i + 1, "SHORT", c, basis="oo")
            if t:
                out.append(t)
            in_pos = None
    if in_pos is not None:
        t = mk_trade("VXX", vxx, in_pos, len(d) - 1, "SHORT", c, basis="oo")
        if t:
            out.append(t)
    return out


def vix_spike_long_spy(panel):
    """Buy when there is blood in the streets: LONG SPY at the open after VIX
    closes above 30, out at the open after VIX closes back below 20."""
    spy, vix = panel.get("SPY"), panel.get("VIX")
    c = COST["ETF"]
    d = spy.dates
    out = []
    in_pos = None
    for i in range(1, len(d) - 1):
        day = d[i]
        j = vix.ix.get(day)
        if j is None:
            continue
        lvl = vix.adj[j]
        if in_pos is None and lvl > 30.0:
            in_pos = i + 1
        elif in_pos is not None and lvl < 20.0:
            t = mk_trade("SPY", spy, in_pos, i + 1, "LONG", c, basis="oo")
            if t:
                out.append(t)
            in_pos = None
    if in_pos is not None:
        t = mk_trade("SPY", spy, in_pos, len(d) - 1, "LONG", c, basis="oo")
        if t:
            out.append(t)
    return out


def credit_appetite_hyg_ief(panel):
    """Credit risk appetite (Minsky/Hyman): monthly, hold HYG while HYG's
    trailing 3-month return beats IEF's, else hold IEF. Bond-class relative
    strength through the credit channel."""
    c = COST["BOND"]
    out = []
    hyg, ief = panel.get("HYG"), panel.get("IEF")
    common = panel.common_dates(["HYG", "IEF"])
    anchors = [k for k in range(len(common) - 1)
               if (common[k].year, common[k].month) !=
               (common[k + 1].year, common[k + 1].month)]
    for k in anchors:
        if k < 70:
            continue
        d0, d1 = common[k], common[k + 1]
        s3, s3b = add_months(d0, -3), add_months(d0, -1)
        pick = None
        vals = {}
        for u, ser in (("HYG", hyg), ("IEF", ief)):
            a = ser.ix.get(d0)
            b = idx_on_or_before(ser.dates, s3)
            e = idx_on_or_before(ser.dates, s3b)
            if a is None or b is None or e is None or not ser.adj[b]:
                pick = None
                break
            vals[u] = ser.adj[e] / ser.adj[b] - 1.0
        else:
            pick = "HYG" if vals["HYG"] > vals["IEF"] else "IEF"
        if not pick:
            continue
        ser = hyg if pick == "HYG" else ief
        i0 = ser.ix.get(d1)
        if i0 is None:
            continue
        k2 = k + 1
        while k2 < len(common) - 1 and \
                (common[k2].year, common[k2].month) == (common[k + 1].year,
                                                        common[k + 1].month):
            k2 += 1
        i1 = ser.ix.get(common[k2]) if k2 < len(common) else None
        t = mk_trade(pick, ser, i0, i1, "LONG", c, basis="oo")
        if t:
            out.append(t)
    return out


def flight_to_quality_tlt(panel):
    """Flight to quality: LONG TLT at the open after SPY closes down >=2% on
    the day, out 5 sessions later. Full-history version of the retired BD-05
    (which used a 1-day horizon and a different trigger)."""
    spy, tlt = panel.get("SPY"), panel.get("TLT")
    c = COST["BOND"]
    out = []
    for i in range(1, len(spy.dates)):
        a, b = spy.adj[i - 1], spy.adj[i]
        if not a:
            continue
        if (b / a - 1.0) > -0.02:
            continue
        j = tlt.ix.get(spy.dates[i])
        if j is None or j + 1 >= len(tlt.dates):
            continue
        e = j + 1
        x = min(e + 4, len(tlt.dates) - 1)
        t = mk_trade("TLT", tlt, e, x, "LONG", c, basis="oc")
        if t:
            out.append(t)
    return out


def duration_momentum_tlt_shy(panel):
    """Duration momentum: monthly, LONG TLT while TLT's trailing 6-month return
    is positive, else hold SHY (cash proxy). Adrian-Moench-Bollerslev duration
    momentum, no vol scaling."""
    c = COST["BOND"]
    out = []
    tlt, shy = panel.get("TLT"), panel.get("SHY")
    # one state machine over the TLT signal
    d = tlt.dates
    for i, e in _monthly_opens(tlt):
        sig = idx_on_or_before(d, add_months(d[i], -6))
        k2 = None
        for k in range(e + 1, len(d)):
            if (d[k].year, d[k].month) != (d[e].year, d[e].month):
                k2 = k
                break
        if sig is None or k2 is None or not tlt.adj[sig]:
            continue
        up = tlt.adj[i] / tlt.adj[sig] - 1.0
        pick = "TLT" if up > 0 else "SHY"
        s2 = tlt if pick == "TLT" else shy
        i0 = s2.ix.get(d[e])
        i1 = s2.ix.get(d[k2])
        t = mk_trade(pick, s2, i0, i1, "LONG", c, basis="oo")
        if t:
            out.append(t)
    return out


def carry_roll_lqd_ief(panel):
    """Carry/roll in credit: monthly, LONG LQD while the LQD/IEF ratio is above
    its own 12-month average, else LONG IEF. Harvests the corporate spread when
    the credit channel is working, retreats to Treasuries when it is not."""
    c = COST["BOND"]
    ratio = _ratio_series(panel, "LQD", "IEF")
    lqd, ief = panel.get("LQD"), panel.get("IEF")
    dates = sorted(ratio)
    anchors = [k for k in range(len(dates) - 1)
               if (dates[k].year, dates[k].month) !=
               (dates[k + 1].year, dates[k + 1].month)]
    out = []
    for k in anchors:
        if k < 260:
            continue
        window = [ratio[dates[x]] for x in range(k - 252, k + 1)]
        avg = sum(window) / len(window)
        pick = "LQD" if ratio[dates[k]] > avg else "IEF"
        ser = lqd if pick == "LQD" else ief
        i0 = ser.ix.get(dates[k + 1])
        if i0 is None:
            continue
        k2 = k + 1
        while k2 < len(dates) - 1 and \
                (dates[k2].year, dates[k2].month) == (dates[k + 1].year,
                                                      dates[k + 1].month):
            k2 += 1
        i1 = ser.ix.get(dates[k2]) if k2 < len(dates) else None
        t = mk_trade(pick, ser, i0, i1, "LONG", c, basis="oo")
        if t:
            out.append(t)
    return out


# -------------------------------------------------------- descriptive ------
def overnight_intraday_decomp(panel):
    """DESCRIPTIVE, not a trade set: split SPY's total return into overnight
    (close->next open) and intraday (open->close) legs over the full history.
    This is the structural claim behind the hub's overnight/intraday rows
    (FU-01 is ELIMINATED with t_cl -3.19), measured without any position."""
    s = panel.get("SPY")
    on_eq, id_eq = 1.0, 1.0
    on_n = id_n = 0
    on_sum = id_sum = 0.0
    for i in range(1, len(s.dates)):
        pc, po = s.adj[i - 1], s.o[i]
        io, ic = s.o[i], s.adj[i]
        if pc and po and io and ic:
            on = (po / pc - 1.0) * 100.0
            idr = (ic / io - 1.0) * 100.0
            on_eq *= (1 + on / 100.0)
            id_eq *= (1 + idr / 100.0)
            on_sum += on
            id_sum += idr
            on_n += 1
            id_n += 1
    return {
        "kind": "descriptive",
        "symbol": "SPY",
        "n_days": on_n,
        "first": s.dates[1].isoformat(),
        "last": s.dates[-1].isoformat(),
        "cum_overnight_pct": round((on_eq - 1.0) * 100.0, 1),
        "cum_intraday_pct": round((id_eq - 1.0) * 100.0, 1),
        "mean_overnight_pp": round(on_sum / on_n, 4) if on_n else None,
        "mean_intraday_pp": round(id_sum / id_n, 4) if id_n else None,
    }


def sector_rotation_proxy(panel):
    """NOT TESTABLE as specified: the panel has 4 broad ETFs and 3 megacaps, not
    the 11 GICS sectors. Reported as a data gap rather than faked with a 4-asset
    'sector' board (a 4-asset relative-strength rotation is E1-MIMO faber_top2,
    which is already on the board)."""
    return {"kind": "not_testable",
            "reason": "hub_scan has no sector ETFs (XLK/XLE/...); 4 broad ETFs "
                      "cannot support a sector-rotation claim"}


# ------------------------------------------------------------- registry ----
REGISTRY = [
    {"id": "CH-A1", "name": "turn_of_month_long_spy_k3", "cls": "ETF",
     "cost_bps": COST["ETF"], "fn": tom_spy,
     "rule": "LONG SPY from the open of the 1st session of each month, out at "
             "the close of the 3rd session",
     "published": "Fruhan 1980; Stambaugh-Fleming-Williams 2021 JF",
     "hub_overlap": "HERMES-N07 turn_of_month_long_spy (CANDIDATE, adds a 2% "
                    "stop, window from 2019)"},
    {"id": "CH-A2", "name": "monday_long_spy", "cls": "ETF",
     "cost_bps": COST["ETF"], "fn": monday_spy,
     "rule": "LONG SPY at the Monday open, out at the Monday close",
     "published": "French 1980 JFE (weekend effect)",
     "hub_overlap": "none on the board"},
    {"id": "CH-A3", "name": "month_end_fx_long_7pairs", "cls": "FOREX",
     "cost_bps": COST["FOREX"], "fn": fx_month_end,
     "rule": "LONG each of the 7 hub pairs from the open of the last session of "
             "the month to the close of the 2nd session of the next month",
     "published": "Neville & Drake 2015/2018 (Currency Month-End Flows, CLO)",
     "hub_overlap": "FX-09 month_end_reversal (ELIMINATED) — different side and "
                    "window; this is the rebalancing-direction version"},
    {"id": "CH-B1", "name": "tsmom_12_1_etf", "cls": "ETF",
     "cost_bps": COST["ETF"], "fn": tsmom_etf,
     "rule": "Monthly, per symbol (SPY/QQQ/IWM/GLD): sign of the 12-1 trailing "
             "return decides LONG or SHORT, held open-to-open one month",
     "published": "Moskowitz-Ooi-Pedersen 2012 JFE",
     "hub_overlap": "ET-02 sector_momentum_12_1 (cross-sectional variant)"},
    {"id": "CH-B2", "name": "tsmom_12_1_bond", "cls": "BOND",
     "cost_bps": COST["BOND"], "fn": tsmom_bond,
     "rule": "Same 12-1 TSM applied to TLT/IEF/LQD/SHY/HYG",
     "published": "Moskowitz-Ooi-Pedersen 2012 JFE",
     "hub_overlap": "BD-01 duration_momentum (retired, 6m signal only)"},
    {"id": "CH-B3", "name": "tsmom_12_1_fx", "cls": "FOREX",
     "cost_bps": COST["FOREX"], "fn": tsmom_fx,
     "rule": "Same 12-1 TSM applied to the 7 hub FX pairs, LONG or SHORT",
     "published": "Moskowitz-Ooi-Pedersen 2012 JFE",
     "hub_overlap": "FX-02/HERMES-02 zscore_200d_fade are reversal, not trend"},
    {"id": "CH-B4", "name": "faber_tactical_10m_spy", "cls": "ETF",
     "cost_bps": COST["ETF"], "fn": faber_tactical,
     "rule": "LONG SPY while the monthly close is above its 10-month SMA, cash "
             "otherwise; rebalance at the next open",
     "published": "Faber 2007 JTA; Faber 2013 quantitative dual momentum",
     "hub_overlap": "E1-MIMO faber_top2 (PROVEN-class row, 2-asset top-2 "
                    "rotation SPY/GLD)"},
    {"id": "CH-B5", "name": "fx_cs_mom_ccy_space_12_1_top3_bottom3", "cls": "FOREX",
     "cost_bps": COST["FOREX"], "fn": fx_cs_momentum,
     "rule": "Monthly on the 7 hub pairs, in CURRENCY-vs-USD space (the panel "
             "mixes USD-per-base and base-per-USD quotes): rank the 7 "
             "currencies on the 12-1 trailing return vs USD, LONG the top 3 "
             "and SHORT the bottom 3 for one month, equal notional, "
             "USD-neutral",
     "published": "Asness-Moskowitz-Pedersen 2013 JF; FX momentum literature",
     "hub_overlap": "none (no cross-sectional FX row on the board)"},
    {"id": "CH-B6", "name": "donchian_55_20_spy", "cls": "ETF",
     "cost_bps": COST["ETF"], "fn": donchian_55_20_spy,
     "rule": "LONG SPY at the open after a 55-day high close, out at the open "
             "after a 20-day low close",
     "published": "Wilder/Turtle trend system",
     "hub_overlap": "HERMES-N04 donchian20_breakout_h40_2atr (shorter lookback)"},
    {"id": "CH-C1", "name": "short_vxx_contango", "cls": "COMMODITY",
     "cost_bps": COST["COMMODITY"], "fn": vxx_contango_short,
     "rule": "SHORT VXX from the open after VIX3M/VIX > 1 (contango), out at "
             "the open after VIX3M/VIX < 0.95",
     "published": "volatility risk premium / contango carry literature",
     "hub_overlap": "no short-vol row survives on the board; window starts "
                    "2018-01-25 (VXX listing on this panel)"},
    {"id": "CH-C2", "name": "vix_spike_long_spy", "cls": "ETF",
     "cost_bps": COST["ETF"], "fn": vix_spike_long_spy,
     "rule": "LONG SPY at the open after VIX closes > 30, out at the open after "
             "VIX closes < 20",
     "published": "contrarian panic investing (Barro-Ursano/Drexler-Said)",
     "hub_overlap": "OP-* put/call rows are the options analogue (ELIMINATED)"},
    {"id": "CH-C3", "name": "credit_appetite_hyg_vs_ief", "cls": "BOND",
     "cost_bps": COST["BOND"], "fn": credit_appetite_hyg_ief,
     "rule": "Monthly: hold HYG while its trailing 3-month return beats IEF's, "
             "else hold IEF",
     "published": "credit-cycle / risk-appetite literature (Borio et al.)",
     "hub_overlap": "ET-06 hyg_lqd_carry (t_cl -1.225 despite mean +1.0%) and "
                    "BD-08 carry_roll_down (retired)"},
    {"id": "CH-C4", "name": "flight_to_quality_tlt_5d", "cls": "BOND",
     "cost_bps": COST["BOND"], "fn": flight_to_quality_tlt,
     "rule": "LONG TLT at the open after SPY closes down >=2% on the day, out 5 "
             "sessions later",
     "published": "flight-to-quality / safe-haven literature",
     "hub_overlap": "BD-05 flight_to_quality (retired, n=48 mean -0.8561)"},
    {"id": "CH-C5", "name": "duration_momentum_tlt_vs_shy", "cls": "BOND",
     "cost_bps": COST["BOND"], "fn": duration_momentum_tlt_shy,
     "rule": "Monthly: LONG TLT while TLT's trailing 6-month return is "
             "positive, else LONG SHY",
     "published": "Adrian-Moench-Bollerslev 2017 duration momentum",
     "hub_overlap": "BD-01 duration_momentum (retired, n=118 mean -0.10)"},
    {"id": "CH-C6", "name": "carry_roll_lqd_vs_ief", "cls": "BOND",
     "cost_bps": COST["BOND"], "fn": carry_roll_lqd_ief,
     "rule": "Monthly: LONG LQD while the LQD/IEF ratio is above its own "
             "12-month average, else LONG IEF",
     "published": "carry-and-roll in credit; spread-carry with a trend filter",
     "hub_overlap": "BD-* carry rows (BD-04 tips_breakeven and BD-08 "
                    "carry_roll_down, both retired)"},
]


def run_all(panel, only=None):
    """Execute the registry. Returns {id: {trades, meta}}."""
    res = {}
    for spec in REGISTRY:
        if only and spec["id"] not in only:
            continue
        trades = spec["fn"](panel)
        res[spec["id"]] = {
            "meta": {k: v for k, v in spec.items() if k != "fn"},
            "trades": trades,
        }
    return res


if __name__ == "__main__":
    import panel as P
    pn = P.Panel()
    for r in run_all(pn).values():
        m = r["meta"]
        print("%-6s %-38s n=%-6d" % (m["id"], m["name"], len(r["trades"])))
    print()
    print(overnight_intraday_decomp(pn))
    print(sector_rotation_proxy(pn))
