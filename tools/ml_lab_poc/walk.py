#!/usr/bin/env python3
"""Walk-forward per-asset-class ML contest. Design frozen in PREREG.md."""
import pickle, json, warnings, numpy as np, pandas as pd
from scipy.stats import binomtest
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
warnings.filterwarnings("ignore")

COST = {"STOCKS": 0.0005, "CRYPTO": 0.0010, "FX": 0.0003}
MODELS = {
    "logreg": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=600)),
    "rf": lambda: RandomForestClassifier(n_estimators=80, min_samples_leaf=5, random_state=7),
    "hgb": lambda: HistGradientBoostingClassifier(max_iter=100, learning_rate=0.08, random_state=7),
}
TRAIN, TEST, EMB, THRS = 180, 21, 10, 0.55

def feats(df: pd.DataFrame) -> pd.DataFrame:
    c = df["Close"]
    f = pd.DataFrame(index=df.index)
    for k in (1, 2, 5, 10, 20): f[f"r{k}"] = c.pct_change(k)
    r1 = c.pct_change()
    f["volr"] = r1.rolling(5).std() / r1.rolling(20).std()
    f["d20"] = c / c.rolling(20).mean() - 1
    f["d50"] = c / c.rolling(50).mean() - 1
    up = r1.clip(lower=0).rolling(14).sum(); dn = (-r1.clip(upper=0)).rolling(14).sum()
    f["rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    hi, lo = df["High"].rolling(14).max(), df["Low"].rolling(14).min()
    f["rngp"] = (c - lo) / (hi - lo)
    return f

def run_class(cls, tickers, data, long_short):
    # trades collected out-of-sample across all tickers of the class
    agg = {m: {"ret": [], "hit": []} for m in MODELS}
    folds = {m: 0 for m in MODELS}
    per_model_thr = {}
    for t in tickers:
        print(f"  [{cls}] {t}", flush=True)
        df = data[t].iloc[:-1].copy()  # drop today's partial bar (no-partial rule)
        X, y = feats(df), (df["Close"].shift(-1) > df["Close"]).astype(int)
        X = X.iloc[50:-1]; y = y.loc[X.index]           # feature warmup; last rows have no t+1
        idx = np.arange(len(X))
        start = TRAIN
        while start + EMB + TEST <= len(X):
            tr = idx[: start - EMB] if start - EMB > 0 else np.arange(0, max(0, TRAIN - EMB))
            tr = idx[: max(TRAIN - EMB, 10)] if False else idx[: start - EMB]
            te = idx[start: start + TEST]
            ytr, yte = y.iloc[tr], y.iloc[te]
            if ytr.nunique() < 2:
                start += TEST; continue
            for mname, mk in MODELS.items():
                mdl = mk(); mdl.fit(X.iloc[tr], ytr)
                p = mdl.predict_proba(X.iloc[te])[:, 1]
                closes = df["Close"].iloc[te].values
                for i, pi in enumerate(p):
                    if pi > THRS: d = 1
                    elif long_short and pi < 1 - THRS: d = -1
                    else: d = 0
                    if d == 0: continue
                    yret = (closes[i] / closes[i - 1] - 1) if i > 0 else 0.0
                    net = d * yret - COST[cls]
                    agg[mname]["ret"].append(net); agg[mname]["hit"].append(net > 0)
                folds[mname] += 1
            start += TEST
    res = {}
    for mname in MODELS:
        ret = np.array(agg[mname]["ret"] or [0.0]); hit = agg[mname]["hit"]
        gross_pos = ret[ret > 0].sum(); gross_neg = -ret[ret < 0].sum()
        pf = float(gross_pos / gross_neg) if gross_neg > 0 else float("inf if len(ret) else 0")
        k = int(sum(hit)); n = len(hit)
        p = binomtest(k, n, 0.5).pvalue if n else 1.0
        sharpe = float(ret.mean() / ret.std() * np.sqrt(252 / TEST)) if ret.std() > 0 else 0.0
        res[mname] = {"trades": n, "pf": pf, "hit": round(k / n, 3) if n else None,
                      "p": round(float(p), 4), "sharpe_ann": round(sharpe, 2),
                      "cum": round(float(ret.sum()), 4)}
    return res

def main():
    data = pickle.load(open("C:/Users/zerou/diag/ml_lab/daily.pkl", "rb"))
    PAN = {"STOCKS": (["SPY", "QQQ", "IWM", "NVDA", "AAPL", "MSFT"], False),
           "CRYPTO": (["BTC-USD", "ETH-USD", "SOL-USD"], True),
           "FX": (["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X"], True)}
    out = {}
    for cls, (tks, ls) in PAN.items():
        r = run_class(cls, tks, data, ls)
        ranked = sorted(r.items(), key=lambda kv: (-(kv[1]["pf"] if np.isfinite(kv[1]["pf"]) else 99),
                                                   kv[1]["p"]))
        best = [m for m in r if np.isfinite(r[m]["pf"]) and r[m]["p"] < 0.10 and r[m]["trades"] >= 10]
        best = sorted(best, key=lambda m: -r[m]["pf"])[0] if best else None
        out[cls] = {"ranking": {m: v for m, v in ranked}, "winner": best,
                    "gate": "PF-ranked, binomial p<0.10, trades>=10"}
        print(f"\n=== {cls} (cost {COST[cls]*100:.2f}% RT, long_short={ls}) ===")
        for m, v in ranked:
            mark = "  <== WINNER" if m == best else ""
            pf = f"{v['pf']:.2f}" if np.isfinite(v["pf"]) else "inf"
            print(f"  {m:5} trades={v['trades']:4d} PF={pf:5} hit={v['hit']} p={v['p']} "
                  f"sharpe={v['sharpe_ann']} cum={v['cum']}{mark}")
        if not best: print("  NO WINNER (gate failed) => class stays flat/paper-only signals flagged")
    json.dump(out, open("C:/Users/zerou/diag/ml_lab/walkforward_results.json", "w"), indent=1)
    print("\nsaved walkforward_results.json")

if __name__ == "__main__":
    main()