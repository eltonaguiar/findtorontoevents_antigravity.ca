#!/usr/bin/env python3
"""Daily forward tracker for HERMES-N01..N06 (PAPER ONLY — not investment advice).

Replays the six edge-lab strategies (identical logic to
tools/lab_hermes_edge_final.py) to the latest cached daily bar, diffs the live
state against research/hermes_edge_lab/forward_state.json, and:

  * records NEW entries (signal at close t, fill at open t+1) as forward positions
  * records CLOSES of carried/new positions (stop-first intrabar, or time exit)
  * appends closed forward trades to the hermes.json ledgers, tier=PAPER_FORWARD,
    deduped on (symbol, entry_ts, exit_ts)
  * recomputes the six rows' evidence summaries (backtest + forward combined,
    plus an explicit forward-only split: forward_n / forward_mean / forward_t)
  * updates forward_state.json (open positions, unrealized PnL, closed list)
  * writes reports/forward_tracker.log (append) and re-renders the hub page

Idempotent: replay is deterministic and ledger appends are deduped, so the
tracker can be run any number of times per day.

Cron (this host): 14:15 UTC pre-open (state refresh) and 21:30 UTC post-close
(fills of the day, once the day's bar is in the cache).
"""
from __future__ import annotations
import json, math, os, subprocess, datetime
import sys
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

# The panel stores two spellings per instrument (`EURUSD=X_1d.csv` from the data
# cron, `EURUSD_X_1d.csv` from tools that sanitised `=`), and the short one can
# start years later. Resolving by history length is not cosmetic here: this file
# used to build `GC_F_1d.csv` by hand, which is the exact silent-short-read bug
# panel_paths was written to end.
from tools.panel_paths import candidates as panel_candidates  # noqa: E402
from tools.panel_paths import panel_file  # noqa: E402
from tools.cost_readers import (  # noqa: E402
    COST_UNDECLARED, MissingCostError, clear_undeclared, mark_undeclared,
    net_after_cost, resolve_cost,
)

HUB = os.path.join(REPO, "data", "cache", "hub_scan")
SUB = os.path.join(REPO, "docs", "strategy_hub", "submissions")
OUT = os.path.join(REPO, "research", "hermes_edge_lab")
REPORT = os.path.join(REPO, "reports", "forward_tracker.log")
STATE_PATH = os.path.join(OUT, "forward_state.json")
HERMES_PATH = os.path.join(SUB, "hermes.json")
KEYS = ["N01", "N02", "N03", "N04", "N05", "N06", "N07", "N08"]
# Named in a MissingCostError so the message says which file to fix.
HERMES_NAME = "docs/strategy_hub/submissions/hermes.json"

# Every symbol build() replays. The cache is a local artifact: of the 18 needed
# files only 10 unrelated ones are tracked, and NVDA_1d.csv has never existed in
# git — which is why the daily CI job died with FileNotFoundError on NVDA during
# the "Sync pre-registered forward ledger" step (run 47501318303's successor,
# 47501316366, was the first to be red).
CACHE_SYMBOLS = ["NVDA", "MSFT", "AAPL", "SPY", "QQQ",
                 "BTC-USD", "ETH-USD", "SOL-USD", "DOGE-USD",
                 "GC=F", "SI=F", "CL=F", "HG=F", "NG=F",
                 "GLD", "VIX", "VIX3M", "VXX"]


# Panel name -> yfinance ticker, where they differ. yfinance has no "VIX"; the
# index series are ^VIX and ^VIX3M, and without this the fetch silently returned
# no rows and the vol-regime strategies were skipped (run 47531726374).
YF_TICKER = {"VIX": "^VIX", "VIX3M": "^VIX3M"}


def _write_target(sym):
    """Where a freshly downloaded series belongs: the ticker-as-is spelling.

    Writing is the one place a filename must be chosen rather than resolved —
    panel_file() is for reading. The data cron writes the unsanitised name, so
    matching it keeps both paths looking at one file.
    """
    return panel_candidates(sym, HUB)[0]  # panel-filename-ok: download target, ticker as-is


def _present(sym):
    """True when any spelling of this symbol exists (no resolver cache involved)."""
    return any(os.path.isfile(p) for p in panel_candidates(sym, HUB))


def load_daily(sym):
    """Cached daily bars from the spelling that holds the most history, else None.

    Returning None instead of raising keeps one missing file from failing the
    whole ledger sync: a symbol with no data simply cannot contribute trades, and
    every builder skips it. `ensure_cache()` is what normally prevents that.
    """
    path = panel_file(sym, HUB)
    if not path:
        print(f"[WARN] no cached daily bars for {sym} in {HUB} — symbol skipped")
        return None
    df = pd.read_csv(path, parse_dates=["Date"]).set_index("Date").sort_index()
    return df[["open", "high", "low", "close", "volume"]].astype(float)


def ensure_cache(fetch=True):
    """Download any missing daily bars so the ledger can actually be synced.

    yfinance is optional: without it the missing symbols are named and skipped
    rather than crashing, because a partially-populated cache still syncs the
    symbols it does have.
    """
    missing = [s for s in CACHE_SYMBOLS if not _present(s)]
    if not missing or not fetch:
        return missing
    try:
        import yfinance as yf
    except ImportError:
        print(f"[WARN] {len(missing)} symbols have no cache and yfinance is not "
              f"installed: {', '.join(missing)}")
        return missing

    os.makedirs(HUB, exist_ok=True)
    for sym in missing:
        try:
            raw = yf.download(YF_TICKER.get(sym, sym), period="max", interval="1d",
                              auto_adjust=False, progress=False)
        except Exception as exc:
            print(f"[WARN] yfinance download failed for {sym}: {exc}")
            continue
        if raw is None or raw.empty:
            print(f"[WARN] yfinance returned no rows for {sym}")
            continue
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        out = raw.rename(columns=str.lower)
        if not {"open", "high", "low", "close", "volume"} <= set(out.columns):
            print(f"[WARN] yfinance frame for {sym} is missing OHLCV columns")
            continue
        out = out[["open", "high", "low", "close", "volume"]]
        out.index.name = "Date"
        out.to_csv(_write_target(sym))
        print(f"  cached {sym}: {len(out)} daily bars")
    still = [s for s in CACHE_SYMBOLS if not _present(s)]
    if still:
        print(f"[WARN] still missing after fetch: {', '.join(still)}")
    return still

def atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()

def sma(s, n):
    return s.rolling(n).mean()

def rvolf(df, n=20):
    return df["close"].pct_change().rolling(n).std() * math.sqrt(252)

def replay(df, sig, side, cost_bps, hold, atr_mult=None, name="X", stop_pct=None):
    """Same bracket logic as the lab engine; returns (closed_trades, open_pos)."""
    a = atr(df); o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    trades, pos = [], None
    sig_set = set(sig[sig].index)
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and t in sig_set:
            e = float(o.iloc[i])
            stop = None
            if stop_pct is not None:
                stop = e * (1 - stop_pct) if side == "LONG" else e * (1 + stop_pct)
            elif atr_mult and not math.isnan(a.iloc[i - 1]):
                stop = e - atr_mult * a.iloc[i - 1] if side == "LONG" else e + atr_mult * a.iloc[i - 1]
            pos = dict(ei=i, ets=df.index[i], epx=e, stop=stop, side=side)
            continue
        if pos is None:
            continue
        exit_i = reason = px = None
        if pos["stop"] is not None:
            hit = (l.iloc[i] <= pos["stop"]) if pos["side"] == "LONG" else (h.iloc[i] >= pos["stop"])
            if hit:
                # Gap-aware fill: an open through the stop is the fill, not the stop.
                px = (min(float(o.iloc[i]), pos["stop"]) if pos["side"] == "LONG"
                      else max(float(o.iloc[i]), pos["stop"]))
                exit_i, reason = i, "STOP"
        if exit_i is None and i >= pos["ei"] + hold:
            exit_i, reason, px = i, "TIME", float(c.iloc[i])
        if exit_i is not None:
            mult = 1 if pos["side"] == "LONG" else -1
            gross = mult * (px / pos["epx"] - 1) * 100
            tr = dict(symbol=name, side=pos["side"], entry_ts=str(pos["ets"].date()),
                      entry_px=round(pos["epx"], 6), exit_ts=str(df.index[exit_i].date()),
                      exit_px=round(px, 6), exit_reason=reason, cost_bps_rt=cost_bps,
                      tier="BACKTEST", gross_pct=round(gross, 4), net_pct=round(gross - cost_bps / 100, 4))
            if reason == "STOP":
                tr["tp_px"] = None; tr["sl_px"] = round(pos["stop"], 6); tr["tie_break"] = "stop_first"
            trades.append(tr)
            pos = None
    open_pos = None
    if pos is not None:
        i = len(df) - 1
        open_pos = dict(symbol=name, side=pos["side"], entry_ts=str(pos["ets"].date()),
                        entry_px=round(pos["epx"], 6),
                        stop=round(pos["stop"], 6) if pos["stop"] is not None else None,
                        age_days=i - pos["ei"], exit_due_days=hold - (i - pos["ei"]),
                        last_close=round(float(c.iloc[i]), 6),
                        last_date=str(df.index[i].date()))
    return trades, open_pos

def build(k):
    """Same builders as tools/build_hermes_submissions.py (identical to the engine)."""
    if k == "N01":
        out = []
        for sym in ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"]:
            df = load_daily(sym)
            if df is None:
                continue
            rv = rvolf(df, 20)
            thr = rv.rolling(252).quantile(0.30)
            sig = (rv < thr) & (df["close"] > sma(df["close"], 100)) & (df["close"] > df["close"].shift(1))
            out.append(replay(df, sig, "LONG", 5, 20, None, name=sym))
        return out
    if k == "N02":
        out = []
        for sym in ["BTC-USD", "ETH-USD", "SOL-USD"]:
            df = load_daily(sym)
            if df is None:
                continue
            sig = df["close"] > sma(df["close"], 50)
            out.append(replay(df, sig, "LONG", 20, 20, 2.0, name=sym))
        return out
    if k == "N03":
        out = []
        for sym in ["GC=F", "SI=F", "CL=F", "HG=F", "NG=F"]:
            df = load_daily(sym)
            if df is None:
                continue
            sig = df["close"] > sma(df["close"], 200)
            out.append(replay(df, sig, "LONG", 10, 60, 3.0, name=sym))
        df = load_daily("GLD")
        if df is None:
            return out
        sig = df["close"] > sma(df["close"], 200)
        out.append(replay(df, sig, "LONG", 10, 60, 3.0, name="GLD"))
        return out
    if k == "N04":
        out = []
        for sym in ["CL=F", "GC=F", "HG=F", "NG=F", "SI=F"]:
            df = load_daily(sym)
            if df is None:
                continue
            sig = df["close"] > df["high"].rolling(20).max().shift(1)
            out.append(replay(df, sig, "LONG", 10, 40, 2.0, name=sym))
        return out
    if k == "N05":
        doge = load_daily("DOGE-USD"); btc = load_daily("BTC-USD")
        if doge is None or btc is None:
            return []
        ratio = doge["close"] / btc["close"].reindex(doge.index).ffill()
        sig = ratio > ratio.rolling(10).max().shift(1)
        return [replay(doge, sig, "LONG", 20, 10, 2.0, name="DOGE-USD")]
    if k == "N06":
        vix, vix3m, vxx = load_daily("VIX"), load_daily("VIX3M"), load_daily("VXX")
        if vix is None or vix3m is None or vxx is None:
            return []
        va = vix["close"].reindex(vxx.index).ffill()
        v3a = vix3m["close"].reindex(vxx.index).ffill()
        return [replay(vxx, va < v3a, "SHORT", 20, 10, None, name="VXX")]
    if k == "N07":
        df = load_daily("SPY")
        if df is None:
            return []
        last = df.groupby(df.index.to_period("M")).apply(lambda x: x.index[-1])
        sig = pd.Series(False, index=df.index)
        sig.loc[list(last)] = True
        return [replay(df, sig, "LONG", 5, 3, None, name="SPY", stop_pct=0.02)]
    if k == "N08":
        # event-calendar panel passer G5: short SPY, signal close of any session
        # with calendar date Sep 15-20, entry next open, 10-session time exit
        # (close of 10th session incl), 3.5% stop (stop-first), 5 bps rt.
        df = load_daily("SPY")
        if df is None:
            return []
        idx = df.index
        sig = pd.Series(False, index=idx)
        sig.loc[(idx.month == 9) & (idx.day >= 15) & (idx.day <= 20)] = True
        return [replay(df, sig, "SHORT", 5, 9, None, name="SPY", stop_pct=0.035)]
    raise ValueError(k)

def clustered_t(trades):
    by_day = {}
    for t in trades:
        by_day.setdefault(str(t["entry_ts"])[:10], []).append(float(t["net_pct"]))
    dm = [sum(v) / len(v) for v in by_day.values()]
    n = len(dm)
    if n < 2:
        return None
    mu = sum(dm) / n
    var = sum((x - mu) ** 2 for x in dm) / (n - 1)
    return mu / (math.sqrt(var / n)) if var > 0 else None

def iid_t(trades):
    xs = [float(t["net_pct"]) for t in trades]
    n = len(xs)
    if n < 2:
        return None
    mu = sum(xs) / n
    var = sum((x - mu) ** 2 for x in xs) / (n - 1)
    return mu / (math.sqrt(var / n)) if var > 0 else None

def pf_of(trades):
    w = sum(v["net_pct"] for v in trades if v["net_pct"] > 0)
    lo = abs(sum(v["net_pct"] for v in trades if v["net_pct"] <= 0))
    return round(w / lo, 2) if lo else None

def round_or_none(x):
    return round(x, 2) if x is not None else None

def row_cost_bps(row, source=HERMES_NAME):
    """(cost_bps, provenance) for one row, or MissingCostError -- never a zero.

    The mark and the cost-sensitivity number are both cost-derived, so an
    unpriced row must not contribute a value computed as if trading were free.
    """
    return resolve_cost(row, source=source, row_id=row.get("id"))

def main():
    now = datetime.datetime.now(datetime.timezone.utc)
    stamp = now.strftime("%Y-%m-%d %H:%M UTC")
    # The cache is not in git, so a fresh clone/runner starts with almost none of
    # it. Populate first, then let any still-missing symbol skip itself.
    ensure_cache()
    with open(STATE_PATH) as f:
        state = json.load(f)
    with open(HERMES_PATH) as f:
        doc = json.load(f)
    rows = {s["id"]: s for s in doc["strategies"]}
    baseline = state.get("as_of")  # the date the forward window started

    log = []
    new_entries, new_closes, anomalies = [], [], []
    data_fresh = {}

    for k in KEYS:
        closed, opens = [], []
        for trades_list, open_pos in build(k):
            closed.extend(trades_list)
            if open_pos:
                opens.append(open_pos)
        for o in opens:
            data_fresh[o["symbol"]] = o.get("last_date")
        # freshness from every symbol the strategy trades (not just open ones)
        meta_syms = {"N01": ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"],
                     "N02": ["BTC-USD", "ETH-USD", "SOL-USD"],
                     "N03": ["GC=F", "SI=F", "CL=F", "HG=F", "NG=F", "GLD"],
                     "N04": ["CL=F", "GC=F", "HG=F", "NG=F", "SI=F"],
                     "N05": ["DOGE-USD"], "N06": ["VXX"], "N07": ["SPY"], "N08": ["SPY"]}[k]
        for sym in meta_syms:
            d = sym.replace("=F", "_F")
            try:
                last = pd.read_csv(os.path.join(HUB, f"{d}_1d.csv"), usecols=["Date"], parse_dates=["Date"])["Date"].max()
                data_fresh[sym] = max(data_fresh.get(sym, str(last.date())), str(last.date()))
            except FileNotFoundError:
                data_fresh[sym] = None

        st = state["state"][k]
        st_open = {(o["symbol"], o["entry_ts"]) for o in st.get("open_positions", [])}
        st_closed_keys = {(t["symbol"], t["entry_ts"], t["exit_ts"]) for t in st.get("closed_forward_trades", [])}
        row = rows[f"HERMES-{k}"]
        ledger = row["evidence"].setdefault("trades", [])
        ledger_keys = {(t.get("symbol"), t.get("entry_ts"), t.get("exit_ts")) for t in ledger
                       if isinstance(t, dict)}

        replay_open = {(o["symbol"], o["entry_ts"]): o for o in opens}

        # 1) CLOSURES: in replay-closed, entered before/during forward window, not yet in ledger
        for tr in closed:
            key = (tr["symbol"], tr["entry_ts"], tr["exit_ts"])
            in_forward = (tr["symbol"], tr["entry_ts"]) in st_open or tr["entry_ts"] > baseline
            if in_forward and key not in ledger_keys and key not in st_closed_keys:
                tr2 = dict(tr)
                tr2["tier"] = "PAPER_FORWARD"
                tr2["forward"] = True
                tr2["recorded_by"] = "tools/forward_tracker.py"
                tr2["recorded_at"] = stamp
                ledger.append(tr2)
                st.setdefault("closed_forward_trades", []).append(tr2)
                new_closes.append((k, tr2))

        # 2) NEW ENTRIES: replay-open, not tracked yet
        for (sym, ets), o in sorted(replay_open.items()):
            if (sym, ets) in st_open:
                continue
            # same-day round trip already handled in (1); skip if it closed
            if any(t["symbol"] == sym and t["entry_ts"] == ets for t in st.get("closed_forward_trades", [])):
                continue
            o2 = dict(o)
            o2["forward_entry"] = True
            o2["opened_at"] = stamp
            st.setdefault("open_positions", []).append(o2)
            new_entries.append((k, o2))

        # 3) STALE: tracked open, gone from replay with no recorded close -> data gap
        for key in st_open:
            if key not in replay_open and not any(
                    t["symbol"] == key[0] and t["entry_ts"] == key[1]
                    for t in st.get("closed_forward_trades", [])):
                anomalies.append(f"{k}: {key[0]} entered {key[1]} no longer open in replay and no close found (data gap?)")

        # 4) refresh open-position marks (last px, unrealized)
        # Cost is a declaration, not an assumption: an unpriced row gets a gross
        # mark and COST_UNDECLARED, never a net mark that assumes free trading.
        try:
            cost, _cost_source = row_cost_bps(row)
            cost_error = None
        except MissingCostError as exc:
            cost, _cost_source, cost_error = None, None, exc
        for o in st.get("open_positions", []):
            ro = replay_open.get((o["symbol"], o["entry_ts"]))
            if ro:
                o.update(last_close=ro["last_close"], last_date=ro["last_date"],
                         age_days=ro["age_days"], exit_due_days=ro["exit_due_days"],
                         stop=ro["stop"])
            mult = 1 if o["side"] == "LONG" else -1
            gross = round(mult * (o["last_close"] / o["entry_px"] - 1) * 100, 4)
            o["unrealized_pct_gross"] = gross
            if cost is None:
                o["unrealized_pct_net"] = None
                mark_undeclared(o, cost_error)
            else:
                o["unrealized_pct_net"] = round(net_after_cost(
                    gross, cost, row_id=row.get("id"), source=HERMES_NAME), 4)
                clear_undeclared(o)

        # 5) recompute row evidence (backtest + forward combined + forward split)
        ev = row["evidence"]
        nets = [t["net_pct"] for t in ledger if isinstance(t.get("net_pct"), (int, float))]
        n = len(nets)
        fwd = [t for t in ledger if t.get("forward")]
        fnets = [t["net_pct"] for t in fwd if isinstance(t.get("net_pct"), (int, float))]
        oos = [t for t in ledger if str(t.get("entry_ts", "")) >= "2019-01-01" and isinstance(t.get("net_pct"), (int, float))]
        oosn = [t["net_pct"] for t in oos]
        ev["n"] = n
        ev["mean_net_pct"] = round(sum(nets) / n, 4) if n else None
        ev["t"] = round_or_none(clustered_t([t for t in ledger if isinstance(t.get("net_pct"), (int, float))]))
        ev["t_iid"] = round_or_none(iid_t([t for t in ledger if isinstance(t.get("net_pct"), (int, float))]))
        ev["pf"] = pf_of([t for t in ledger if isinstance(t.get("net_pct"), (int, float))])
        ev["win_rate"] = round(100 * sum(1 for x in nets if x > 0) / n, 1) if n else None
        with_ts = [t for t in ledger if t.get("entry_ts") and t.get("exit_ts")]
        ev["window"] = f"{min(t['entry_ts'] for t in with_ts)} to {max(t['exit_ts'] for t in with_ts)}" if with_ts else ev.get("window")
        ev["oos_n"] = len(oosn)
        ev["oos_mean_net_pct"] = round(sum(oosn) / len(oosn), 4) if oosn else None
        ev["oos_t_clustered"] = round_or_none(clustered_t([t for t in ledger if isinstance(t.get("net_pct"), (int, float)) and str(t.get("entry_ts", "")) >= "2019-01-01"]))
        if cost is None:
            mark_undeclared(ev, cost_error)
            ev["cost_sensitivity"] = {"t_at_2x_cost": None, "cost_status": COST_UNDECLARED,
                                      "cost_undeclared_reason": str(cost_error)}
            anomalies.append("%s: %s - net marks and cost sensitivity withheld (not zero)"
                             % (row.get("id"), cost_error))
        else:
            clear_undeclared(ev)
            nets2 = [net_after_cost(x, cost, row_id=row.get("id"), source=HERMES_NAME)
                     for x in nets]
            ev["cost_sensitivity"] = {"t_at_2x_cost": round_or_none(iid_t([dict(net_pct=x) for x in nets2]))}
        ev["forward_n"] = len(fnets)
        ev["forward_mean_net_pct"] = round(sum(fnets) / len(fnets), 4) if fnets else None
        ev["forward_t_clustered"] = round_or_none(clustered_t([t for t in ledger if t.get("forward") and isinstance(t.get("net_pct"), (int, float))]))
        ev.setdefault("notes", "")
        if "forward tracker" not in str(ev.get("notes", "")):
            ev["notes"] = (str(ev.get("notes", "")).rstrip() +
                           " Forward-paper trades appended by tools/forward_tracker.py (tier PAPER_FORWARD); "
                           "forward_n/forward_mean/forward_t split the paper window from the backtest.").strip()

    # ---------------- persist ----------------
    with open(HERMES_PATH, "w") as f:
        json.dump(doc, f, indent=1)
    state["as_of_data"] = now.strftime("%Y-%m-%d")
    state["last_updated"] = stamp
    state["data_freshness"] = data_fresh
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=1)

    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "a") as f:
        f.write(f"\n=== {stamp} === baseline {baseline}\n")
        if new_entries:
            f.write("NEW ENTRIES:\n")
            for k, o in new_entries:
                f.write(f"  {k} {o['side']} {o['symbol']} entry {o['entry_ts']} px {o['entry_px']} stop {o['stop']}\n")
        else:
            f.write("new entries: none\n")
        if new_closes:
            f.write("CLOSES:\n")
            for k, t in new_closes:
                f.write(f"  {k} {t['side']} {t['symbol']} {t['entry_ts']}->{t['exit_ts']} "
                        f"{t['exit_reason']} px {t['entry_px']}->{t['exit_px']} net {t['net_pct']}%\n")
        else:
            f.write("closes: none\n")
        if anomalies:
            f.write("ANOMALIES:\n")
            for a in anomalies:
                f.write(f"  {a}\n")
        nopen = sum(len(state["state"][k].get("open_positions", [])) for k in KEYS)
        f.write(f"open positions now: {nopen}\n")
        for k in KEYS:
            ev = rows[f"HERMES-{k}"]["evidence"]
            f.write(f"  {k}: n={ev['n']} (fwd {ev.get('forward_n', 0)}) mean={ev['mean_net_pct']} "
                    f"t_cl={ev['t']} pf={ev['pf']} | fwd mean={ev.get('forward_mean_net_pct')} "
                    f"fwd t_cl={ev.get('forward_t_clustered')}\n")

    # re-render the hub so the page shows the updated ledger + forward book
    r = subprocess.run(["python3", os.path.join(REPO, "tools", "strategy_hub.py")],
                       capture_output=True, text=True, timeout=600)
    tail = (r.stdout or "").strip().splitlines()[-3:]
    for k in KEYS:
        ev = rows[f"HERMES-{k}"]["evidence"]
        print(f"{k}: n={ev['n']} (fwd {ev.get('forward_n', 0)}) mean={ev['mean_net_pct']} "
              f"t_cl={ev['t']} pf={ev['pf']} | fwd mean={ev.get('forward_mean_net_pct')} "
              f"fwd t_cl={ev.get('forward_t_clustered')}")
    print(f"open: {nopen}  new entries: {len(new_entries)}  closes: {len(new_closes)}  anomalies: {len(anomalies)}")
    print("hub re-render:", " | ".join(tail))

if __name__ == "__main__":
    main()
