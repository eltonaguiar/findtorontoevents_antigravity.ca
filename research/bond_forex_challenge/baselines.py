#!/usr/bin/env python3
"""baselines.py — what a challenger has to beat.

The hub's own leaderboard (class_baseline_leaderboard in strategies_hub.json)
annualises each row and each buy-and-hold baseline over the same window and
prints an "excess pp". Two problems with reading that number naively, both of
which this module fixes:

  1. A LONG rule that enters at the open and exits at the close has, by
     construction, exactly the buy-and-hold return of that symbol over that
     window MINUS cost. So "beats buy-and-hold" cannot mean "the average trade
     is positive"; it has to mean the strategy earns more per calendar day than
     staying invested the whole time.
  2. The hub's baselines are themselves the best-performing rows per share of
     their window (the audit note says so: buying and holding BTC printed a
     bigger raw number than most rows that "beat" it).

So there are two baselines here and a challenger must state which one it beats:

  BASELINE A — same-window hold (paired, per trade):
      hold the SAME symbol over the EXACT entry->exit window of each trade.
      Excess = net strategy return - that. For long open->close rules this is
      identically -cost; a positive A-excess means genuine selection/short edge.

  BASELINE B — calendar buy-and-hold (the honest one):
      hold the class reference symbol continuously across the strategy's whole
      window, same capital, cash when flat. Compare CAGR and run a paired t on
      the daily difference. This is the only test that says "consistently
      outperforms" rather than "the average trade is positive".

Class reference symbols (verified against the panel, 2026-12-04):
    ETF/EQUITY  SPY
    BOND        TLT (and the 50/50 TLT+IEF blend, since the class trades only
                TLT and HYG)
    FOREX       equal-weight long basket of the pairs the challenger trades
                (documented as USD-short, NOT market neutral)
    COMMODITY   GLD
    CRYPTO      BTC-USD
stdlib-only.
"""
from __future__ import annotations

import datetime as dt

CLASS_REF = {
    "ETF": ["SPY"],
    "EQUITY": ["SPY"],
    "BOND": ["TLT"],
    "COMMODITY": ["GLD"],
    "CRYPTO": ["BTC-USD"],
}

# FOREX has no single reference symbol and the panel mixes quote conventions
# (EURUSD=X is USD-per-EUR, USDJPY=X is JPY-per-USD), so an equal-weight basket
# of the pairs would silently mix USD-long and USD-short exposures. The FX
# baseline is therefore defined in CURRENCY-vs-USD space: hold one unit of each
# of the 7 hub currencies against USD, equal weight. That is a real, investable
# benchmark (a currency fund) and it is the coherent counterfactual for the
# USD-neutral challengers. No swap points or forwards exist on this panel, so
# this baseline carries no carry, exactly like the challengers.
FX_CCY = (("EURUSD=X", "USD_PER_BASE"), ("GBPUSD=X", "USD_PER_BASE"),
          ("AUDUSD=X", "USD_PER_BASE"), ("NZDUSD=X", "USD_PER_BASE"),
          ("USDJPY=X", "USD_IS_BASE"), ("USDCAD=X", "USD_IS_BASE"),
          ("USDCHF=X", "USD_IS_BASE"))

TRADING_DAYS_YR = 252.0
DAYS_YR = 365.25


def _cagr(daily, cal):
    """Compound a (date, pct) daily series across cal into an annualised %.

    cal is the session calendar actually spanned; annualisation uses real
    elapsed days so a strategy measured over 10 years is not flattered.
    """
    if not daily:
        return None
    equity = 1.0
    for d, r in daily:
        equity *= (1.0 + r / 100.0)
    if equity <= 0:
        return -100.0
    d0, d1 = daily[0][0], daily[-1][0]
    span = max((d1 - d0).days, 1)
    return (equity ** (DAYS_YR / span) - 1.0) * 100.0


def sessions(panel, symbol, d0, d1):
    s = panel.get(symbol)
    return [d for d in s.dates if d0 <= d <= d1]


def bh_daily(panel, symbol, d0, d1):
    """Adjusted close-to-close daily % returns of one symbol in [d0, d1]."""
    s = panel.get(symbol)
    out = []
    prev = None
    for i, d in enumerate(s.dates):
        if d < d0:
            prev = s.adj[i]
            continue
        if d > d1:
            break
        if prev:
            out.append((d, (s.adj[i] / prev - 1.0) * 100.0))
        prev = s.adj[i]
    return out


def blend_daily(series_list):
    """Equal-weight average of aligned (date, pct) series."""
    acc, cnt = {}, {}
    for ser in series_list:
        for d, r in ser:
            acc[d] = acc.get(d, 0.0) + r
            cnt[d] = cnt.get(d, 0) + 1
    return [(d, acc[d] / cnt[d]) for d in sorted(acc)]


def fx_currency_hold_daily(panel, d0, d1):
    """FOREX baseline - equal-weight hold of the 7 hub CURRENCIES against USD.

    Each pair is first converted to currency-vs-USD terms: a USD_PER_BASE quote
    (EURUSD=X) already IS the price of one unit of the foreign currency in USD,
    so that currency's daily return is v/prev-1; a USD_IS_BASE quote (USDJPY=X)
    is foreign-per-USD, so holding the foreign currency is the reciprocal and
    its return is prev/v-1. FX has no dividends or splits on this panel, so the
    raw close is used. Equal weight across the 7 currencies.

    This is the coherent counterfactual for a USD-neutral FX book: a basket of
    the raw pairs would mix USD-long and USD-short exposures and would move with
    the dollar index rather than with any currency the strategy can hold. It is
    a real investable benchmark (an unhedged currency fund), and like the
    challengers it carries no carry, because the panel has no swap points or
    forwards.
    """
    parts = []
    for pair, conv in FX_CCY:
        try:
            s = panel.get(pair)
        except (FileNotFoundError, ValueError):
            continue
        ser, prev = [], None
        for i, d in enumerate(s.dates):
            v = s.c[i]
            if d < d0:
                prev = v
                continue
            if d > d1:
                break
            if prev and v:
                r = (v / prev - 1.0) if conv == "USD_PER_BASE" else (prev / v - 1.0)
                ser.append((d, r * 100.0))
            prev = v
        if ser:
            parts.append(ser)
    if not parts:
        return None, None, None
    name = "FXCCY:" + "+".join("%s(%s)" % (p, "ccy" if c == "USD_PER_BASE" else "usd")
                               for p, c in FX_CCY)
    return blend_daily(parts), name, FX_CCY[0][0]


def baseline_daily(panel, cls, symbols, d0, d1):
    """Per-class hold benchmark. Returns (daily_series, name, calendar_symbol).

    FOREX -> the currency-vs-USD hold basket (see fx_currency_hold_daily): this
    class has no single reference symbol and the panel mixes quote conventions,
    so a pair basket is not a coherent benchmark. Otherwise the CLASS_REF
    symbol(s), falling back to an equal-weight basket of the challenger's own
    symbols when the class declares no reference.
    """
    if cls == "FOREX":
        return fx_currency_hold_daily(panel, d0, d1)
    refs = CLASS_REF.get(cls)
    if not refs:
        refs = [s for s in symbols if s]
    if not refs:
        return None, None, None
    parts = [bh_daily(panel, s, d0, d1) for s in refs]
    parts = [p for p in parts if p]
    if not parts:
        return None, None, None
    return blend_daily(parts), "+".join(refs), refs[0]


def strategy_daily(trades, cal):
    """Daily % series for a set of trades: 1 unit of capital per signal, equal
    weight across whatever is simultaneously open, flat = 0 (cash).

    A trade entered at the open of entry_date and exited at the close of
    exit_date accrues its net return evenly across the sessions in between
    (inclusive), which is the only allocation that does not pretend we knew the
    exit in advance.
    """
    idx = {d: i for i, d in enumerate(cal)}
    acc, cnt = {}, {}
    used = 0
    for t in trades:
        e, x = t.get("entry_date"), t.get("exit_date")
        if not e or not x or e not in idx or x not in idx:
            continue
        if t.get("net_pct") is None:
            continue
        days = cal[idx[e]:idx[x] + 1]
        if not days:
            continue
        per = t["net_pct"] / len(days)
        used += 1
        for d in days:
            acc[d] = acc.get(d, 0.0) + per
            cnt[d] = cnt.get(d, 0) + 1
    if not used:
        return None, 0
    out = [(d, acc[d] / cnt[d]) for d in cal if cnt.get(d)]
    active = len(out)
    return [(d, (acc[d] / cnt[d]) if cnt.get(d) else 0.0) for d in cal], active


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def _sd(xs):
    n = len(xs)
    if n < 2:
        return None
    mu = sum(xs) / n
    return (sum((x - mu) ** 2 for x in xs) / (n - 1)) ** 0.5


def paired_diff(strat, base):
    """Paired daily difference stats: does the strategy beat hold EVERY day?"""
    bmap = dict(base)
    diffs = [(d, r - bmap[d]) for d, r in strat if d in bmap]
    if len(diffs) < 20:
        return None
    xs = [x for _, x in diffs]
    mu = _mean(xs)
    sd = _sd(xs)
    return {
        "n_days": len(xs),
        "mean_daily_diff_pp": round(mu, 5),
        "t_diff": round(mu / (sd / len(xs) ** 0.5), 3) if sd else None,
        "days_beaten_pct": round(100.0 * sum(1 for x in xs if x > 0) / len(xs), 1),
    }


def same_window_bh(panel, trades):
    """BASELINE A — the no-signal counterfactual on identical windows.

    Returns the list of per-trade excesses (net_pct - hold-same-window gross).
    """
    out = []
    for t in trades:
        s = t.get("symbol")
        e, x = t.get("entry_date"), t.get("exit_date")
        if t.get("net_pct") is None or not s or not e or not x:
            continue
        try:
            ser = panel.get(s)
        except (FileNotFoundError, ValueError):
            continue
        if e not in ser.ix or x not in ser.ix:
            continue
        # Prefer the challenger's own recorded fills so BASELINE A prices the
        # identical window on the identical basis (open->open for a monthly
        # trend rule, open->close for an event rule), rather than assuming one.
        if t.get("entry_px") and t.get("exit_px"):
            hold = (t["exit_px"] / t["entry_px"] - 1.0) * 100.0
        else:
            i0, i1 = ser.ix[e], ser.ix[x]
            if not ser.o[i0] or not ser.adj[i1]:
                continue
            hold = (ser.adj[i1] / ser.o[i0] - 1.0) * 100.0
        ex = t["net_pct"] - (hold if t.get("side", "LONG") == "LONG" else -hold)
        out.append(ex)
    return out


def _vol(daily):
    xs = [r for _, r in daily]
    sd = _sd(xs)
    return sd * TRADING_DAYS_YR ** 0.5 if sd else None


def _sharpe(daily):
    xs = [r for _, r in daily]
    mu, sd = _mean(xs), _sd(xs)
    if mu is None or not sd:
        return None
    return mu / sd * TRADING_DAYS_YR ** 0.5


def _max_drawdown(daily):
    peak, worst = 1.0, 0.0
    eq = 1.0
    for _, r in daily:
        eq *= (1.0 + r / 100.0)
        peak = max(peak, eq)
        if peak > 0:
            worst = min(worst, eq / peak - 1.0)
    return worst * 100.0


def _scaled_cagr(daily, k):
    """CAGR of the same daily series with every return multiplied by k."""
    return _cagr([(d, r * k) for d, r in daily], [d for d, _ in daily])


def evaluate(panel, cls, trades):
    """Full baseline block for one challenger result."""
    dated = sorted([t["entry_date"] for t in trades if t.get("entry_date")] +
                   [t["exit_date"] for t in trades if t.get("exit_date")])
    if not dated:
        return None
    d0, d1 = dated[0], dated[-1]
    syms = sorted({t["symbol"] for t in trades if t.get("symbol")})

    ref_daily, ref_name, cal_sym = baseline_daily(panel, cls, syms, d0, d1)
    res = {"window": [d0.isoformat(), d1.isoformat()],
           "n_symbols": len(syms), "symbols": syms[:12],
           "baseline_ref": ref_name,
           "baseline_kind": ("currency_vs_usd_hold" if cls == "FOREX"
                             else "buy_and_hold")}

    cal = sessions(panel, cal_sym, d0, d1) if cal_sym else None
    if not cal:
        # fall back to the challenger's own symbol calendar
        for s in syms:
            cal = sessions(panel, s, d0, d1)
            if cal:
                break
    if not cal:
        return res

    s_daily, active = strategy_daily(trades, cal)
    res["sessions"] = len(cal)
    res["time_in_market_pct"] = round(100.0 * active / len(cal), 1)
    if s_daily:
        res["strategy_cagr_pct"] = round(_cagr(s_daily, cal), 2)
        res["strategy_vol_pct"] = round(_vol(s_daily), 2)
        res["strategy_sharpe"] = round(_sharpe(s_daily), 3)
        res["strategy_max_dd_pct"] = round(_max_drawdown(s_daily), 2)
    if ref_daily:
        bmap = {d: r for d, r in ref_daily}
        base_aligned = [(d, bmap[d]) for d in cal if d in bmap]
        res["baseline_cagr_pct"] = round(_cagr(base_aligned, cal), 2)
        res["baseline_vol_pct"] = round(_vol(base_aligned), 2)
        res["baseline_sharpe"] = round(_sharpe(base_aligned), 3)
        res["baseline_max_dd_pct"] = round(_max_drawdown(base_aligned), 2)
        res["excess_cagr_pp"] = round(res["strategy_cagr_pct"] -
                                      res["baseline_cagr_pct"], 2)
        res["excess_sharpe"] = round(res["strategy_sharpe"] -
                                     res["baseline_sharpe"], 3)
        res["paired_daily"] = paired_diff(s_daily, ref_daily)
        # VOL-MATCHED comparison. A rule that is only in the market 18% of the
        # time cannot beat a 100%-invested index on raw 1x CAGR and that is not
        # evidence of failure; the honest question is what it prints when the
        # investor levers it to the SAME realised volatility as the benchmark
        # (and, symmetrically, what the benchmark prints if de-levered to the
        # strategy's volatility). Both directions are reported.
        sv, bv = _vol(s_daily), _vol(base_aligned)
        if sv and bv:
            k_up = bv / sv
            res["vol_match_leverage"] = round(k_up, 3)
            res["strategy_cagr_at_baseline_vol_pct"] = round(
                _scaled_cagr(s_daily, k_up), 2)
            res["excess_cagr_at_matched_vol_pp"] = round(
                res["strategy_cagr_at_baseline_vol_pct"] -
                res["baseline_cagr_pct"], 2)
            k_dn = sv / bv
            res["baseline_cagr_at_strategy_vol_pct"] = round(
                _scaled_cagr(base_aligned, k_dn), 2)
            res["excess_cagr_at_strategy_vol_pp"] = round(
                res["strategy_cagr_pct"] -
                res["baseline_cagr_at_strategy_vol_pct"], 2)

    ex = same_window_bh(panel, trades)
    if ex:
        mu = _mean(ex)
        sd = _sd(ex)
        t = None if not sd else mu / (sd / len(ex) ** 0.5)
        # A near-zero dispersion of the per-trade excess means every trade's
        # excess is the same constant - for a long open->close rule that
        # constant is exactly -cost, i.e. the structural identity from the
        # module docstring. A |t| in the six figures is then arithmetic noise
        # and must not be read as evidence, so flag it instead of hiding it.
        res["same_window_excess"] = {
            "n": len(ex),
            "mean_pp": round(mu, 4),
            "t": round(t, 3) if t is not None else None,
            "degenerate_zero_dispersion": bool(t is not None and abs(t) > 1000),
        }
    return res


if __name__ == "__main__":
    import json
    import panel as P

    pn = P.Panel()
    print(json.dumps(evaluate(pn, "ETF", []), indent=2))
