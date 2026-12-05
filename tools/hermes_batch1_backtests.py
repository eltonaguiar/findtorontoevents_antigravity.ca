#!/usr/bin/env python3
"""Hermes batch-1 backtests: crypto funding-rate carry + equity earnings-gap fade.

Generates two trade ledgers and a strategy_hub submission file
(docs/strategy_hub/submissions/hermes-new-batch1.json).

PAPER ONLY. data_kind=BACKTEST for both strategies.
"""
from __future__ import annotations
import json, math, os, sys, time, datetime as dt
from collections import defaultdict
from statistics import mean as _mean

ROOT = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
SUB = os.path.join(ROOT, "docs/strategy_hub/submissions")
FUND_DIR = os.path.join(ROOT, "data/cache/funding_history")
EQ_CACHE = os.path.join(ROOT, "data/cache/equity_earnings")
os.makedirs(EQ_CACHE, exist_ok=True)
os.makedirs(SUB, exist_ok=True)

# ---------------------------------------------------------------- stats helpers
def stats(nets, dates):
    """Compute n, mean, t_iid, t_clustered, PF, Sharpe (trade-horizon), maxDD."""
    n = len(nets)
    if n == 0:
        return {"n": 0, "mean_pct": None, "t_stat": None, "pf": None,
                "sharpe": None, "maxdd_pct": None}
    mu = _mean(nets)
    var = sum((x - mu) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    tstat = mu / math.sqrt(var / n) if n > 1 and var > 0 else None
    wins = sum(x for x in nets if x > 0)
    loss = abs(sum(x for x in nets if x <= 0))
    pf = wins / loss if loss else (None if wins == 0 else math.inf)
    sd = math.sqrt(var) if var > 0 else 0.0
    sharpe = mu / sd if sd > 0 else None
    # max drawdown on cumulative net pct series
    cum, peak, mdd = 0.0, 0.0, 0.0
    for x in nets:
        cum += x
        peak = max(peak, cum)
        mdd = min(mdd, cum - peak)
    # clustered t by entry date (hub convention)
    by_day = defaultdict(list)
    for d, v in zip(dates, nets):
        by_day[str(d)[:10]].append(v)
    dmeans = [_mean(v) for v in by_day.values()]
    k = len(dmeans)
    if k > 1:
        dvar = sum((x - _mean(dmeans)) ** 2 for x in dmeans) / (k - 1)
        dtstat = _mean(dmeans) / math.sqrt(dvar / k) if dvar > 0 else None
    else:
        dtstat = None
    return {"n": n, "mean_pct": round(mu, 4), "t_stat": round(tstat, 3) if tstat else None,
            "t_clustered": round(dtstat, 3) if dtstat else None,
            "pf": round(pf, 2) if isinstance(pf, float) else pf,
            "sharpe": round(sharpe, 3) if sharpe is not None else None,
            "maxdd_pct": round(mdd, 3)}
    # ---------------------------------------------------------- strategy 1: crypto funding carry
def crypto_funding_carry():
    syms = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    THRESH = 0.0003          # 0.03% per 8h funding period
    COST_RT = 0.04           # 2bps per side, 4bps round trip, in %
    FPER = 3                 # exit after 3 funding periods (24h)
    trades = []
    for sym in syms:
        fcsv = os.path.join(FUND_DIR, f"funding_{sym}.csv")
        ocsv = os.path.join(FUND_DIR, f"ohlc_{sym}.csv")
        if not (os.path.exists(fcsv) and os.path.exists(ocsv)):
            print(f"  missing data for {sym}: {fcsv} {ocsv}")
            continue
        # funding per day
        frate = defaultdict(list)
        with open(fcsv) as fh:
            header = fh.readline()
            for line in fh:
                parts = line.strip().split(",")
                if len(parts) < 3:
                    continue
                ts = parts[0].replace("Z", "+00:00")
                try:
                    d = dt.datetime.fromisoformat(ts).date()
                except Exception:
                    continue
                try:
                    frate[d].append(float(parts[2]))
                except Exception:
                    continue
        fday = {d: _mean(v) for d, v in frate.items() if v}
        # daily ohlc
        ohlc = {}
        with open(ocsv) as fh:
            header = fh.readline()
            for line in fh:
                parts = line.strip().split(",")
                if len(parts) < 5:
                    continue
                try:
                    d = dt.date.fromisoformat(parts[0].strip())
                    px = float(parts[4])  # close
                except Exception:
                    continue
                ohlc[d] = px
        days = sorted(set(fday) & set(ohlc))
        # sequential non-overlapping
        i = 0
        while i < len(days):
            d = days[i]
            r = fday[d]
            if r > THRESH and r > 0:
                side = "SHORT"
            elif r < -THRESH:
                side = "LONG"
            else:
                i += 1
                continue
            if i + 1 >= len(days):
                break
            d_exit = days[i + 1]
            p_in, p_out = ohlc[d], ohlc[d_exit]
            if side == "SHORT":
                gross_px = (p_in - p_out) / p_in * 100.0
                gross_fund = FPER * r * 100.0
            else:
                gross_px = (p_out - p_in) / p_in * 100.0
                gross_fund = -FPER * r * 100.0
            gross = gross_px + gross_fund
            net = gross - COST_RT
            trades.append({
                "symbol": sym, "side": side,
                "entry_ts": str(d), "entry_px": p_in,
                "exit_ts": str(d_exit), "exit_px": p_out,
                "exit_reason": "time_exit_24h", "cost_bps_rt": 2,
                "gross_pct": round(gross, 4), "net_pct": round(net, 4),
                "tier": "BACKTEST", "data_kind": "BACKTEST",
            })
            i += 2  # skip exit day for re-entry
    st = stats([t["net_pct"] for t in trades], [t["entry_ts"] for t in trades])
    print("FUNDING CARRY stats:", json.dumps(st))
    print("  trades:", len(trades), "long:", sum(1 for t in trades if t["side"]=="LONG"),
          "short:", sum(1 for t in trades if t["side"]=="SHORT"))
    return trades, st

# -------------------------------------------------- strategy 2: equity earnings-gap fade
TOP50 = ["AAPL","MSFT","NVDA","AMZN","GOOGL","META","AVGO","TSLA","BRK-B","JPM",
         "LLY","V","UNH","XOM","MA","COST","HD","PG","NFLX","WMT","ORCL","JNJ",
         "BAC","CRM","ABBV","CVX","MRK","AMD","KO","PEP","ADBE","TMO","LIN","ACN",
         "MCD","CSCO","IBM","QCOM","GE","ABT","WFC","PM","INTU","TXN","DIS","CAT",
         "RTX","AMAT","VZ","PFE"]

def equity_earnings_gap():
    import yfinance as yf
    GAP = 0.05
    COST_RT = 0.10           # 5bps per side, 10bps RT, %
    HOLD = 5                 # trading days
    trades = []
    failed = []
    today = dt.date.today()
    for sym in TOP50:
        # cached ohlc
        cache_px = os.path.join(EQ_CACHE, f"{sym}_ohlc.json")
        cache_er = os.path.join(EQ_CACHE, f"{sym}_earnings.json")
        if os.path.exists(cache_px):
            with open(cache_px) as fh:
                px = json.load(fh)
        else:
            try:
                df = yf.download(sym, period="8y", interval="1d", progress=False,
                                 auto_adjust=False)
                if getattr(df.columns, "nlevels", 1) > 1:
                    df.columns = [c[0] for c in df.columns]
                px = {str(d)[:10]: [float(r["Open"]), float(r["Close"])]
                      for d, r in df.dropna().iterrows()}
                with open(cache_px, "w") as fh:
                    json.dump(px, fh)
            except Exception as e:
                failed.append((sym, f"ohlc {e}"))
                continue
        if os.path.exists(cache_er):
            with open(cache_er) as fh:
                er = json.load(fh)
        else:
            try:
                t = yf.Ticker(sym)
                ed = t.get_earnings_dates(limit=40)
                er = [str(d)[:10] for d in ed.index]
                with open(cache_er, "w") as fh:
                    json.dump(er, fh)
                time.sleep(0.3)
            except Exception as e:
                failed.append((sym, f"earnings {e}"))
                continue
        dts = sorted(px)
        # earnings strictly in the past, as of today
        er_past = sorted({e for e in er if e < str(today)})
        # index of first trading day strictly after earnings date
        def next_trading_after(e):
            lo, hi = 0, len(dts)
            while lo < hi:
                mid = (lo + hi) // 2
                if dts[mid] <= e:
                    lo = mid + 1
                else:
                    hi = mid
            return lo
        for e in er_past:
            idx = next_trading_after(e)
            if idx <= 0 or idx + HOLD >= len(dts):
                continue
            entry_d = dts[idx]
            prev_d = dts[idx - 1]
            p_open = px[entry_d][0]
            p_prev_close = px[prev_d][1]
            if p_prev_close <= 0:
                continue
            gap = p_open / p_prev_close - 1.0
            if gap > GAP:
                side = "SHORT"
            elif gap < -GAP:
                side = "LONG"
            else:
                continue
            exit_d = dts[idx + HOLD]
            p_exit = px[exit_d][1]
            if side == "SHORT":
                gross = (p_open - p_exit) / p_open * 100.0
            else:
                gross = (p_exit - p_open) / p_open * 100.0
            net = gross - COST_RT
            trades.append({
                "symbol": sym, "side": side,
                "entry_ts": entry_d, "entry_px": round(p_open, 4),
                "exit_ts": exit_d, "exit_px": round(p_exit, 4),
                "exit_reason": f"time_exit_{HOLD}d", "cost_bps_rt": 5,
                "gross_pct": round(gross, 4), "net_pct": round(net, 4),
                "tier": "BACKTEST", "data_kind": "BACKTEST",
            })
    st = stats([t["net_pct"] for t in trades], [t["entry_ts"] for t in trades])
    print("EARNINGS GAP FADE stats:", json.dumps(st))
    print("  trades:", len(trades), "long:", sum(1 for t in trades if t["side"]=="LONG"),
          "short:", sum(1 for t in trades if t["side"]=="SHORT"))
    if failed:
        print("  failed:", failed)
    return trades, st, failed

def build_submission(t_crypto, st_crypto, t_equity, st_equity, failed_eq):
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    strategies = [
        {
            "id": "HERMES-CRYPTO-FUNDING-CARRY",
            "name": "crypto_funding_rate_carry",
            "asset_class": "CRYPTO",
            "side": "BOTH",
            "status": "ACCUMULATING",
            "rule": ("Perp funding-rate carry: when the 8h Binance funding rate > +0.03% "
                     "SHORT the perp (earn funding); when < -0.03% LONG. Exit after 3 funding "
                     "periods (24h). Universe BTC/ETH/SOL USDT perps."),
            "data_source": "binance_funding_history_ohlc_cache",
            "cost_bps_rt": 2,
            "hold": "24h (3 funding periods)",
            "required_n": 100,
            "falsifier": "mean net <= 0 at n>=100, or t < 2 at n>=100",
            "code_path": "tools/hermes_batch1_backtests.py",
            "evidence": {
                "n": st_crypto["n"],
                "mean_net_pct": st_crypto["mean_pct"],
                "t": st_crypto["t_stat"],
                "t_clustered": st_crypto["t_clustered"],
                "pf": st_crypto["pf"],
                "sharpe": st_crypto["sharpe"],
                "maxdd_pct": st_crypto["maxdd_pct"],
                "window": "2019-09-10 to 2026-12-04",
                "interval": "8h funding / 1d price",
                "universe": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
                "cost_bps_rt": 2,
                "data_kind": "BACKTEST",
                "trades": t_crypto,
            },
        },
        {
            "id": "HERMES-EQUITY-EARNINGS-GAP-FADE",
            "name": "equity_earnings_gap_fade",
            "asset_class": "EQUITY",
            "side": "BOTH",
            "status": "ACCUMULATING",
            "rule": ("Post-earnings gap fade on S&P500 mega-caps: on the trading day after an "
                     "earnings report, if open-to-prev-close gap > +5% SHORT at the open; if "
                     "gap < -5% LONG at the open. Exit at close after 5 trading days."),
            "data_source": "yfinance_daily",
            "cost_bps_rt": 5,
            "hold": "5 trading days",
            "required_n": 100,
            "falsifier": "mean net <= 0 at n>=100, or t < 2 at n>=100",
            "code_path": "tools/hermes_batch1_backtests.py",
            "evidence": {
                "n": st_equity["n"],
                "mean_net_pct": st_equity["mean_pct"],
                "t": st_equity["t_stat"],
                "t_clustered": st_equity["t_clustered"],
                "pf": st_equity["pf"],
                "sharpe": st_equity["sharpe"],
                "maxdd_pct": st_equity["maxdd_pct"],
                "window": "2018-12 to 2026-12",
                "interval": "1d",
                "universe": TOP50,
                "cost_bps_rt": 5,
                "data_kind": "BACKTEST",
                "trades": t_equity,
            },
        },
    ]
    doc = {
        "agent": "hermes",
        "generated_at": now,
        "protocol": "strategy-record/v1",
        "worktree": "strategy-exploration-round2",
        "notes": "Hermes batch-1: 2 new PAPER backtests (crypto funding carry, equity earnings-gap fade).",
        "strategies": strategies,
    }
    path = os.path.join(SUB, "hermes-new-batch1.json")
    with open(path, "w") as fh:
        json.dump(doc, fh, indent=2)
    print("wrote", path)
    return path

if __name__ == "__main__":
    print("== crypto funding carry ==")
    t_crypto, st_crypto = crypto_funding_carry()
    print("== equity earnings gap fade ==")
    t_equity, st_equity, failed_eq = equity_earnings_gap()
    path = build_submission(t_crypto, st_crypto, t_equity, st_equity, failed_eq)
    # machine-readable summary for the caller
    print("===RESULT_JSON===")
    print(json.dumps({
        "submission_path": path,
        "results": [
            {"id": "HERMES-CRYPTO-FUNDING-CARRY", "asset_class": "CRYPTO",
             "n": st_crypto["n"], "mean_pct": st_crypto["mean_pct"],
             "t_stat": st_crypto["t_stat"], "pf": st_crypto["pf"],
             "sh Rootpe": st_crypto["sharpe"], "maxdd_pct": st_crypto["maxdd_pct"],
             "verdict": "n<100" if st_crypto["n"] < 100 else "ok"},
            {"id": "HERMES-EQUITY-EARNINGS-GAP-FADE", "asset_class": "EQUITY",
             "n": st_equity["n"], "mean_pct": st_equity["mean_pct"],
             "t_stat": st_equity["t_stat"], "pf": st_equity["pf"],
             "sharpe": st_equity["sharpe"], "maxdd_pct": st_equity["maxdd_pct"],
             "verdict": "n<100" if st_equity["n"] < 100 else "ok"},
        ],
    }))
