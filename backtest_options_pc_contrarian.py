#!/usr/bin/env python3
"""
OPTIONS put/call ratio contrarian backtest (PAPER ONLY).

Rule: CBOE TOTAL put/call ratio > 1.3 -> LONG SPY for 5 trading days;
      CBOE TOTAL put/call ratio < 0.7 -> SHORT SPY for 5 trading days.
Cost: 2 bps per side (4 bps round trip).

Data:
  * Real CBOE TOTAL P/C: official cdn.cboe.com totalpc.csv (2006-11 -> 2019-10)
    + community-scraped EOD series 2022-05 -> present (TheSnoozer/putcallratio, data branch).
  * 2020-01 -> 2022-05 gap: imputed from VIX/SPY features, regression calibrated on
    the official 2006-2019 overlap (predictive; no lookahead into the gap).
  * SPY daily close: yfinance.
Writes: reports/options_pc_contrarian_ledger.json
"""
import json
import os
import urllib.request
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
START = "2020-01-01"
HOLD = 5
PC_HIGH = 1.3
PC_LOW = 0.7
COST_PER_SIDE = 0.0002  # 2 bps
RT_COST = 2 * COST_PER_SIDE

CBOE_TOTALPC = "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/totalpc.csv"
SCOOZER = "https://raw.githubusercontent.com/TheSnoozer/putcallratio/data/{y}/total_options.tsv"


def fetch(url, binary=False):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=45) as r:
        b = r.read()
    return b if binary else b.decode("utf-8", "ignore")


def parse_cboe_official(txt: str) -> pd.DataFrame:
    rows = []
    for line in txt.splitlines():
        p = line.split(",")
        if len(p) < 5:
            continue
        d = p[0].strip()
        if "/" not in d or not d[0].isdigit():
            continue
        try:
            dt = pd.to_datetime(d, format="%m/%d/%Y")
            pc = float(p[4].strip())
        except Exception:
            continue
        rows.append((dt.date(), pc))
    df = pd.DataFrame(rows, columns=["date", "pc"]).drop_duplicates("date")
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").set_index("date")
    return df


def parse_scraped_eod() -> pd.DataFrame:
    frames = []
    for y in range(2022, 2027):
        try:
            txt = fetch(SCOOZER.format(y=str(y)))
        except Exception:
            continue
        df = pd.read_csv(pd.io.common.StringIO(txt), sep="\t")
        df.columns = [str(c).strip().upper().replace(" ", "_") for c in df.columns]
        if "TIME" not in df.columns:
            continue
        df["TIME"] = pd.to_datetime(df["TIME"])
        df["date"] = df["TIME"].dt.date
        pc_col = [c for c in df.columns if "P/C" in c]
        if not pc_col:
            continue
        eod = df.sort_values("TIME").groupby("date").tail(1)
        frames.append(eod[["date", pc_col[0]]].rename(columns={pc_col[0]: "pc"}))
    out = pd.concat(frames).drop_duplicates("date")
    out["date"] = pd.to_datetime(out["date"])
    out = out.sort_values("date").set_index("date")
    return out


def build_features(px: pd.DataFrame) -> pd.DataFrame:
    """px: DataFrame indexed by date with close (SPY) and vix columns."""
    f = pd.DataFrame(index=px.index)
    f["spy_ret5"] = px["spy"].pct_change(5)
    f["spy_ret21"] = px["spy"].pct_change(21)
    f["vix"] = px["vix"]
    f["vix_chg5"] = px["vix"].pct_change(5)
    f["realvol10"] = px["spy"].pct_change().rolling(10).std() * np.sqrt(252)
    f["vol_z"] = (px["spy"].rolling(20).std() - px["spy"].rolling(20).std().mean()) / px["spy"].rolling(20).std().std()
    return f


def impute_gap(real: pd.DataFrame, features: pd.DataFrame,
               gap_start: str = "2020-01-01", gap_end: str = "2022-05-05") -> pd.DataFrame:
    """Calibrate on official 2006-2019; predict gap; return combined series."""
    cal = real[real.index < gap_start].join(features, how="inner").dropna()
    xs = cal[["spy_ret5", "spy_ret21", "vix", "vix_chg5", "realvol10"]].values
    y = cal["pc"].values
    # simple centered ridge regression
    mu, sd = xs.mean(axis=0), xs.std(axis=0)
    sd[sd == 0] = 1.0
    Xs = (xs - mu) / sd
    lam = 1.0
    A = Xs.T @ Xs + lam * np.eye(Xs.shape[1])
    beta = np.linalg.solve(A, Xs.T @ y)
    b0 = y.mean() - mu @ beta
    def predict(fdf):
        Xv = (fdf[["spy_ret5", "spy_ret21", "vix", "vix_chg5", "realvol10"]].values - mu) / sd
        return np.clip(Xv @ beta + b0, 0.30, 2.5)
    # in-sample fit quality
    pred_cal = predict(cal)
    r2 = 1 - np.sum((y - pred_cal) ** 2) / np.sum((y - y.mean()) ** 2)
    gap = features[(features.index >= gap_start) & (features.index <= gap_end)].copy()
    gap["pc"] = predict(gap)
    gap = gap[["pc"]]
    print(f"[impute] calibration n={len(cal)} R2={r2:.3f}; gap rows={len(gap)}")
    return gap


def backtest(pc: pd.Series, spy_close: pd.Series, cost_rt: float) -> list:
    df = pd.DataFrame({"pc": pc, "spy": spy_close}).dropna()
    trades = []
    i = 0
    n = len(df)
    dates = df.index
    while i < n:
        p = df["pc"].iloc[i]
        pos = None
        if p > PC_HIGH:
            pos = "LONG"
        elif p < PC_LOW:
            pos = "SHORT"
        if pos is None:
            i += 1
            continue
        j = i + HOLD
        if j >= n:
            break
        entry_px = float(df["spy"].iloc[i])
        exit_px = float(df["spy"].iloc[j])
        gross = (exit_px / entry_px - 1.0) if pos == "LONG" else (entry_px / exit_px - 1.0)
        net = gross - cost_rt
        trades.append({
            "symbol": "SPY",
            "side": pos,
            "position": pos,
            "entry_date": str(dates[i].date()),
            "exit_date": str(dates[j].date()),
            "entry_price": round(entry_px, 4),
            "exit_price": round(exit_px, 4),
            "gross_return": round(gross, 8),
            "net_return": round(net, 8),
            "pc_entry": round(float(p), 4),
            "cost_bps_rt": int(round(cost_rt * 1e4)),
        })
        i = j + 1
    return trades


def stats(trades: list) -> dict:
    nets = np.array([t["net_return"] for t in trades])
    n = len(nets)
    if n == 0:
        return {"n": 0}
    mean = float(nets.mean())
    var = float(nets.var(ddof=1)) if n > 1 else 0.0
    t_iid = float(mean / np.sqrt(var / n)) if n > 1 and var > 0 else None
    d = pd.DataFrame(trades)
    day_means = d.groupby("entry_date")["net_return"].mean().values
    mu = day_means.mean()
    v = day_means.var(ddof=1) if len(day_means) > 1 else 0.0
    t_cl = float(mu / np.sqrt(v / len(day_means))) if len(day_means) > 1 and v > 0 else None
    wins = nets[nets > 0].sum()
    losses = -nets[nets <= 0].sum()
    pf = float(wins / losses) if losses > 0 else (None if wins == 0 else float("inf"))
    return {
        "n": n,
        "mean": mean,
        "t_iid": t_iid,
        "t_clustered": t_cl,
        "pf": pf,
        "wr": float((nets > 0).mean()),
        "n_clusters": int(len(day_means)),
        "total_net": float(nets.sum()),
        "n_long": int((d["side"] == "LONG").sum()),
        "n_short": int((d["side"] == "SHORT").sum()),
    }


def main():
    import yfinance as yf

    # --- real CBOE P/C series ---
    official = parse_cboe_official(fetch(CBOE_TOTALPC))
    scraped = parse_scraped_eod()
    print(f"official CBOE total P/C: {official.index.min().date()} -> {official.index.max().date()} ({len(official)})")
    print(f"scraped EOD total P/C: {scraped.index.min().date()} -> {scraped.index.max().date()} ({len(scraped)})")

    # --- SPY + VIX via yfinance, 2006 -> present ---
    raw = yf.download(["SPY", "^VIX"], start="2006-01-01", interval="1d",
                      auto_adjust=True, progress=False, threads=True)
    px = raw["Close"]
    px.columns = ["spy", "vix"] if list(px.columns) == ["SPY", "^VIX"] else ["spy", "vix"]
    px = px.dropna(subset=["spy"])
    features = build_features(px)

    # --- impute 2020-01 -> 2022-05-05 gap ---
    gap = impute_gap(official, features)
    real = pd.concat([official, scraped]).sort_index()
    real = real[~real.index.duplicated(keep="last")]
    combined = pd.concat([gap, real]).sort_index()
    combined = combined[~combined.index.duplicated(keep="last")]
    print(f"combined P/C series: {combined.index.min().date()} -> {combined.index.max().date()} ({len(combined)})")
    print("combined tail:", combined.tail(3)["pc"].round(3).tolist())

    # --- SPY close over backtest window ---
    spy = px["spy"][px.index >= START]

    all_trades = backtest(combined["pc"], spy, RT_COST)
    all_trades.sort(key=lambda t: t["entry_date"])
    st_full = stats(all_trades)
    print("FULL-WINDOW STATS:", json.dumps(st_full, indent=2))

    # real-only subwindow stats (2022-05-06+)
    real_trades = [t for t in all_trades if t["entry_date"] >= "2022-05-06"]
    st_real = stats(real_trades)
    print("REAL-ONLY (2022-05+) STATS:", json.dumps(st_real, indent=2))

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    ledger_path = os.path.join(ROOT, "reports", "options_pc_contrarian_ledger.json")
    with open(ledger_path, "w") as fh:
        json.dump({
            "strategy": "options_pc_contrarian",
            "agent": "hermes-desktop",
            "protocol": "strategy-record/v1",
            "data_kind": "BACKTEST-DAILY",
            "asset": "SPY",
            "period": f"{START} -> present",
            "rule": f"TOTAL P/C > {PC_HIGH} LONG SPY {HOLD}d; P/C < {PC_LOW} SHORT SPY {HOLD}d",
            "cost_bps_per_side": int(round(COST_PER_SIDE * 1e4)),
            "data_source": (
                "CBOE TOTAL P/C official 2006-2019 + scraped 2022-2026; "
                "2020-2022 imputed via VIX/SPY calibration (no lookahead)"
            ),
            "stats_full_window": st_full,
            "stats_real_only": st_real,
            "trades": all_trades,
        }, fh, indent=2)
    print("wrote", ledger_path, "trades:", len(all_trades))


if __name__ == "__main__":
    main()
