import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import poc_data as D, poc_strategies as S, poc_engine as E

PLAN = [
    ("forex_rsi2_mean_reversion", "FOREX", "fx", "1d", "LONG",
     "RSI(2) < 10 -> long; exit when RSI(2) > 90 or signal flips. Daily mean-reversion on FX pairs."),
    ("forex_zscore_200d_fade", "FOREX", "fx_curated", "1d", "BOTH",
     "Fade |z-score|>1 of price vs 200d SMA: long when z < -1, short when z > 1."),
    ("commodity_momentum", "COMMODITY", "commodity", "1d", "LONG",
     "21d SMA > 63d SMA -> long. Trend-following on commodity futures (GC, SI, CL, NG, HG, ZW, ZC)."),
    ("commodity_rsi_divergence", "COMMODITY", "commodity", "1d", "BOTH",
     "5-bar bullish/bearish RSI(14) divergence vs price: long on bullish divergence, short on bearish. On commodity futures."),
    ("rapid_momentum_filter_mut", "CRYPTO", "crypto", "4h", "LONG",
     "20-bar return > 0 and close > 20-bar SMA -> long. Momentum filter on crypto 4h."),
    ("luxalgo_confluence", "CRYPTO", "crypto", "4h", "BOTH",
     "Confluence: RSI(14)>50 & MACD>0 & close>EMA20>EMA50 -> long; mirror for short. Crypto 4h."),
    ("claude_ml_moderate_mut", "CRYPTO", "crypto", "4h", "BOTH",
     "Regime-gated composite (RSI/MACD) with 200-period SMA regime filter: long above regime with positive composite, short below with negative. Crypto 4h."),
    ("etf_dual_momentum", "ETF", "etf", "1d", "LONG",
     "21d SMA > 126d SMA -> long. Dual momentum on ETFs (SPY, QQQ, GLD, TLT, XLK, IWM, EEM)."),
]

out = {"strategies": []}
for name, asset, uni, interval, side, rule in PLAN:
    strat = getattr(S, name)
    cost = E.COST_BP.get(asset, E.DEFAULT_COST_BP)
    all_records = []
    syms = []
    for sym in D.UNIVERSE.get(uni, []):
        try:
            df = D.load(sym, uni, interval=interval, period="2y")
        except Exception:
            continue
        if len(df) < 250:
            continue
        ts = df["t"].values if "t" in df.columns else None
        tr, fl, rec = E.backtest(df["close"].values, strat(df["close"].values),
                                 cost, open_=df["open"].values, ts=ts)
        for r in rec:
            r["symbol"] = sym
        all_records.extend(rec)
        syms.append(sym)
    closed = [r for r in all_records if r["tier"] == "closed"]
    nets = np.array([r["net_pct"] for r in closed]) if closed else np.array([])
    n = len(nets)
    t = None
    if n >= 2:
        sd = nets.std(ddof=1)
        t = float(nets.mean() / (sd / np.sqrt(n))) if sd > 0 else 0.0
    ent_ts = [r.get("entry_ts") for r in closed if r.get("entry_ts")]
    ext_ts = [r.get("exit_ts") for r in closed if r.get("exit_ts")]
    window = "not derived"
    if ent_ts and ext_ts:
        lo = min(ent_ts)[:10]; hi = max(ext_ts)[:10]
        window = f"{lo} to {hi}"
    entry = {
        "strategy": name,
        "asset_class": asset,
        "universe": list(dict.fromkeys(syms)),
        "window": window,
        "interval": interval,
        "cost_bps_rt": cost,
        "n_total": n,
        "n_closed": n,
        "mean_net_pct": round(float(nets.mean()), 4) if n else None,
        "t": round(float(t), 3) if t is not None else None,
        "winrate_pct": round(float(100.0 * (nets > 0).mean()), 1) if n else None,
        "trades": closed,
    }
    out["strategies"].append(entry)
    print(f"{name}: closed={n} mean={entry['mean_net_pct']} t={entry['t']} window={window}")

with open("poc_trades.json", "w") as f:
    json.dump(out, f, indent=1, default=str)
print("wrote poc_trades.json")
