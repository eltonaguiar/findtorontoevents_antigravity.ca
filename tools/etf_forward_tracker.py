#!/usr/bin/env python3
"""ETF forward-paper tracker for hub rows ET-02/03/04/05/07 (PAPER ONLY).

Replays the five registry ETF rules (identical logic to ``tools/registry_measure.py``)
over the cached daily OHLC panel, partitions trades into a *backtest* segment
(entry within the row's declared backtest window) and a *forward* segment (entry
strictly after the row's ``forward_start`` registration date), and records the
forward segment as PAPER_FORWARD paper trades.

Principles (same honesty contract as ``tools/registry_measure.py``):

  * Decisions on bar i's close, execution at bar i+1's open (no lookahead).
  * Round-trip cost 8 bps for ETF; net = gross - cost.
  * A trade counts as forward only when its ENTRY is strictly after the row's
    forward_start — the date the submitter declared the forward window and froze
    the rule. Nothing before that date is forward evidence; a bar replay can
    never earn FORWARD/PROVEN on the hub.
  * Regression gate: the backtest partition must reproduce the hub's embedded
    evidence (trade count and window end) before any forward trades are emitted.
    If the replay disagrees, the tool REFUSES to write forward trades rather than
    publish a mis-reconstructed rule under the row's name.
  * Forward trades are written to ``research/theory_lab/etf_forward_state.json``
    and, when closed, appended as observations to
    ``reports/forward_observations.jsonl`` keyed by hypothesis_id
    H-ET02/H-ET03/H-ET04/H-ET05/H-ET07 (joined to the hub rows via
    ``docs/strategy_hub/hypothesis_links.json``).

Usage::

    python tools/etf_forward_tracker.py --panel data/cache/etf_fwd \
        --forward-start 2026-12-06
    python tools/etf_forward_tracker.py --fetch --write   # CI: fill panel, emit

Idempotent: the state file is rewritten, and closed forward trades are appended to
``reports/forward_observations.jsonl`` at most once each (deduped on
hypothesis_id + opened_at + closed_at), so a daily run cannot double-count.
The forward-start date is frozen: once a state file exists its ``forward_start``
is reused unless --forward-start or ETF_FORWARD_START overrides it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PANEL = os.path.join(ROOT, "data", "cache", "etf_fwd")
HUB_PATH = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
OUT_STATE = os.path.join(ROOT, "research", "theory_lab", "etf_forward_state.json")
OUT_OBS = os.path.join(ROOT, "reports", "forward_observations.jsonl")
COST = 8  # ETF bps round trip, identical to registry_measure.COST["ETF"]

# The five ETF rows that carry a declared forward window whose rules are fully
# determined by the daily OHLC panel (id -> rule name -> hypothesis link id).
ROWS = {
    "ET-02": {"rule": "sector_momentum_12_1", "hid": "H-ET02"},
    "ET-03": {"rule": "trend_filter_200d", "hid": "H-ET03"},
    "ET-04": {"rule": "three_down_days", "hid": "H-ET04"},
    "ET-05": {"rule": "vol_targeting", "hid": "H-ET05"},
    "ET-07": {"rule": "rsp_spy_rotation", "hid": "H-ET07"},
}
PANEL_SYMS = ["SPY", "QQQ", "IWM", "GLD", "TLT"]


# --------------------------------------------------------------------------- data
def frame(sym: str, panel: str) -> pd.DataFrame | None:
    """Daily OHLCV for `sym` from the local panel (longest history wins)."""
    p = os.path.join(panel, f"{sym}_1d.csv")
    if not os.path.isfile(p):
        return None
    df = pd.read_csv(p, parse_dates=["Date"]).set_index("Date").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    need = ["open", "high", "low", "close", "volume"]
    if not all(c in df.columns for c in need):
        return None
    return df[need].astype(float).dropna()


def panel_last_bar(panel: str) -> str | None:
    """Latest bar date across the panel — the boundary of known prices.

    Deciding whether a forward trade has a REALISED exit needs the last bar of
    the price data, not the last exit found among the trades: a trade whose
    exit lies past the final bar would otherwise define its own data end and
    count itself closed.
    """
    ends = [df.index[-1] for s in PANEL_SYMS
            if (df := frame(s, panel)) is not None and len(df)]
    return max(ends).strftime("%Y-%m-%d") if ends else None


def ensure_panel(panel: str, fetch: bool) -> None:
    """Fill `panel` with daily OHLCV from yfinance (unadjusted, full history).

    The panel is a local artifact (data/cache/etf_fwd is not tracked), so CI
    must build it. auto_adjust=False matches the existing panel: its SPY close
    on 2026-12-04 is 728.080017, byte-identical to hub_scan's, and the replay
    regression gate depends on replaying the same price series that produced the
    hub's ledgers. A fetch that silently adjusts prices would shift every rule.
    """
    missing = [s for s in PANEL_SYMS
               if not os.path.isfile(os.path.join(panel, f"{s}_1d.csv"))]
    if not missing and not fetch:
        return
    try:
        import yfinance as yf
    except ImportError:
        raise SystemExit("yfinance not installed and panel is incomplete: "
                         f"missing {missing}. `pip install yfinance` or pass a "
                         "populated --panel.")
    os.makedirs(panel, exist_ok=True)
    for sym in (PANEL_SYMS if fetch else missing):
        df = yf.download(sym, period="max", auto_adjust=False,
                         progress=False, threads=False)
        if df is None or len(df) == 0:
            raise SystemExit(f"yfinance returned no data for {sym}")
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        df = df.rename(columns=str.lower)
        cols = [c for c in ("open", "high", "low", "close", "volume") if c in df.columns]
        out = df[cols].dropna()
        out.index.name = "Date"
        out.to_csv(os.path.join(panel, f"{sym}_1d.csv"))
        print(f"fetched {sym}: {len(out)} bars -> {panel}")


def resolve_forward_start(cli_value: str) -> str:
    """CLI/env/state precedence — the frozen registration date wins over defaults."""
    env = os.environ.get("ETF_FORWARD_START", "").strip()
    if env:
        return env
    if cli_value:
        return cli_value
    try:
        with open(OUT_STATE, encoding="utf-8") as fh:
            prev = json.load(fh).get("forward_start")
        if prev:
            return str(prev)
    except Exception:
        pass
    return "2026-12-06"


def existing_obs_keys() -> set:
    """(hypothesis_id, opened_at, closed_at) already in the observations file."""
    keys = set()
    if not os.path.exists(OUT_OBS):
        return keys
    with open(OUT_OBS, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except ValueError:
                continue
            keys.add((str(o.get("hypothesis_id")), str(o.get("opened_at")),
                      str(o.get("closed_at"))))
    return keys


def ind(df: pd.DataFrame) -> dict:
    c, v = df["close"], df["volume"]
    return {"sma200": c.rolling(200).mean(), "vol20": v.rolling(20).mean()}


# ------------------------------------------------------------------ primitives
# Identical to tools/registry_measure.py (mk / _sig / scan / hold /
# monthly_rebalance / stats). Copied verbatim so the forward replay is the same
# code that produced the backtest ledgers.
def mk(sym, side, i, entry_px, j, exit_px, reason, df, cost_bps):  # noqa: D103
    gross = (exit_px / entry_px - 1.0) * 100.0 * (1 if side == "LONG" else -1)
    return {
        "symbol": sym, "side": side,
        "signal_ts": str(df.index[i - 1].date()) if i > 0 else str(df.index[i].date()),
        "entry_ts": str(df.index[i].date()), "entry_px": round(float(entry_px), 6),
        "exit_ts": str(df.index[j].date()), "exit_px": round(float(exit_px), 6),
        "exit_reason": reason, "cost_bps_rt": cost_bps,
        "gross_pct": round(gross, 4), "net_pct": round(gross - cost_bps / 100.0, 4),
        "tier": "BACKTEST",
    }


def _sig(s, i):  # noqa: D103
    return bool(s.iloc[i]) if s is not None else False


def scan(df, sym, long_sig, short_sig, cost_bps, stop_mult=None, target_mult=None,
         max_bars=5, exit_long=None, exit_short=None, warmup=0):  # noqa: D103
    out, i, n = [], warmup, len(df)
    while i < n - 1:
        side = 1 if _sig(long_sig, i) else (-1 if _sig(short_sig, i) else 0)
        if not side:
            i += 1
            continue
        j0 = i + 1
        entry = df["open"].iloc[j0]
        if not np.isfinite(entry) or entry <= 0:
            i += 1
            continue
        exit_px = reason = None
        j = j0
        for k in range(j0, min(j0 + max_bars, n)):
            cl = df["close"].iloc[k]
            if side > 0:
                if exit_long is not None and bool(exit_long.iloc[k]):
                    exit_px, reason, j = cl, "EXIT_SIGNAL", k
                    break
            else:
                if exit_short is not None and bool(exit_short.iloc[k]):
                    exit_px, reason, j = cl, "EXIT_SIGNAL", k
                    break
        if exit_px is None:
            j = min(j0 + max_bars - 1, n - 1)
            exit_px, reason = df["close"].iloc[j], "TIME"
        out.append(mk(sym, "LONG" if side > 0 else "SHORT", j0, entry, j, exit_px,
                      reason, df, cost_bps))
        i = j + 1
    return out


def hold(df, sym, exposure, cost_bps, warmup=0, min_hold=1):  # noqa: D103
    out, i, n = [], warmup, len(df)
    e = exposure.fillna(False).astype(bool)
    while i < n - 1:
        if not e.iloc[i]:
            i += 1
            continue
        j0 = i + 1
        entry = df["open"].iloc[j0]
        j = j0
        while j < n - 1 and e.iloc[j]:
            j += 1
        exit_px = df["open"].iloc[min(j + 1, n - 1)] if j < n - 1 else df["close"].iloc[n - 1]
        reason = "FLIP_EXIT" if j < n - 1 else "OPEN_END"
        if j - j0 + 1 >= min_hold:
            out.append(mk(sym, "LONG", j0, entry, min(j + 1, n - 1), exit_px, reason,
                          df, cost_bps))
        i = j + 1
    return out


def monthly_rebalance(cal, pick, symbols, cost_bps, hold_days=21, panel=None):  # noqa: D103
    out = []
    frames = {s: frame(s, panel) for s in symbols}
    frames = {s: d for s, d in frames.items() if d is not None and len(d) > 250}
    if not frames:
        return out
    for i in range(0, len(cal) - hold_days - 2, hold_days):
        sym = pick(i)
        if sym is None or sym not in frames:
            continue
        df = frames[sym]
        date = cal.index[i]
        pos = df.index.searchsorted(date)
        if pos >= len(df) - hold_days - 1:
            continue
        j0, j = pos, min(pos + hold_days, len(df) - 1)
        out.append(mk(sym, "LONG", j0, df["open"].iloc[j0], j, df["open"].iloc[j],
                      "REBALANCE", df, cost_bps))
    return out


def stats(trades):  # noqa: D103
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if n == 0:
        return {"n": 0, "mean_net_pct": None, "t": None, "pf": None}
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    wins = sum(x for x in nets if x > 0)
    loss = abs(sum(x for x in nets if x <= 0))
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(wins / loss, 2) if loss else None}


# ------------------------------------------------------------------------ rules
# The five ETF rules, byte-for-byte as written in tools/registry_measure.py.
def r_et02(panel):
    cal = frame("SPY", panel)
    if cal is None:
        return []
    syms = ["SPY", "QQQ", "GLD", "TLT", "IWM"]
    frames = {s: frame(s, panel) for s in syms}
    if any(v is None for v in frames.values()):
        return []
    r = pd.concat([frames[s]["close"].pct_change(231).shift(21) for s in syms], axis=1).dropna()
    r.columns = syms
    out = []
    for i in range(0, len(cal) - 23, 21):
        pos = r.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            continue
        top = r.iloc[pos].nlargest(3).index
        for s in top:
            df = frames[s]
            p = df.index.searchsorted(cal.index[i])
            if p >= len(df) - 22:
                continue
            out.append(mk(s, "LONG", p, df["open"].iloc[p], p + 21, df["open"].iloc[p + 21],
                          "REBALANCE", df, COST))
    return out


def r_et03(panel):
    df = frame("SPY", panel)
    if df is None:
        return []
    return hold(df, "SPY", df["close"] > ind(df)["sma200"], COST, warmup=201)


def r_et04(panel):
    df = frame("SPY", panel)
    if df is None:
        return []
    down = (df["close"].diff() < 0).astype(int)
    sig = (down.rolling(3).sum() == 3) & (df["close"] > ind(df)["sma200"])
    return scan(df, "SPY", sig, None, COST, max_bars=5, warmup=201)


def r_et05(panel):
    df = frame("SPY", panel)
    if df is None:
        return []
    ret = df["close"].pct_change()
    sd = ret.rolling(20).std() * np.sqrt(252)
    expo = (0.10 / sd).clip(upper=1.5).shift(1).fillna(0)
    pnl = expo * ret - 0.0008 * expo.diff().abs().fillna(0)  # 8bps turnover cost
    out = []
    pnl = pnl.dropna()
    for (y, m), g in pnl.groupby([pnl.index.year, pnl.index.month]):
        if len(g) < 5:
            continue
        comp = float((1 + g).prod() - 1) * 100
        d0, d1 = g.index[0], g.index[-1]
        t = mk("SPY", "LONG", df.index.get_loc(d0), df["open"].iloc[df.index.get_loc(d0)],
               df.index.get_loc(d1), df["open"].iloc[df.index.get_loc(d1)], "MONTH_PNL",
               df, COST)
        t["gross_pct"] = round(comp, 4)
        t["net_pct"] = round(comp - COST / 100.0, 4)
        out.append(t)
    return out


def r_et07(panel):
    cal = frame("SPY", panel)
    iwm = frame("IWM", panel)
    if cal is None or iwm is None:
        return []
    ratio = (iwm["close"] / frame("SPY", panel)["close"]).dropna()
    rise = ratio > ratio.rolling(20).mean()

    def pick(i):
        pos = rise.index.searchsorted(cal.index[i]) - 1
        return "IWM" if pos >= 0 and bool(rise.iloc[pos]) else "SPY"
    return monthly_rebalance(cal, pick, ["IWM", "SPY"], COST, panel=panel)


RULE_FN = {"ET-02": r_et02, "ET-03": r_et03, "ET-04": r_et04,
           "ET-05": r_et05, "ET-07": r_et07}


# ------------------------------------------------------------------ hub evidence
def hub_rows():
    with open(HUB_PATH, encoding="utf-8") as fh:
        hub = json.load(fh)
    return {s["id"]: s for s in hub["strategies"]}


def backtest_window_end(row):
    """The last date covered by the row's embedded backtest evidence."""
    ev = row.get("evidence") or {}
    trades = ev.get("trades") or []
    ends = [t.get("exit_ts") for t in trades if t.get("exit_ts")]
    if ends:
        return max(ends)
    win = ev.get("window") or ""
    if ".." in win:
        return win.split("..")[-1].strip()
    return None


def backtest_slice(trades, bt_end):
    """The replay trades the hub's backtest ledger contains: exited by `bt_end`.

    Cut on EXIT, not entry. The hub's window ends at the last exit its ledger
    holds, so the ledger is exactly the trades that exited by that date. A cut
    on `entry_ts <= forward_start` disagrees with it whenever a trade enters
    after forward_start but exits before the window end - ET-03's last trade,
    entered and exited on the window's final bar - and the row then fails its
    own gate on every run.
    """
    return [t for t in trades if t["exit_ts"] <= bt_end]


def main():  # noqa: D103
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default=DEFAULT_PANEL)
    ap.add_argument("--forward-start", default=None,
                    help="Rows declared their forward window on this date; entries "
                         "strictly after it are forward evidence. Default: env "
                         "ETF_FORWARD_START, else the state file's frozen date, "
                         "else 2026-12-06.")
    ap.add_argument("--fetch", action="store_true",
                    help="(Re)download the panel from yfinance before replaying.")
    ap.add_argument("--ids", default=",".join(ROWS))
    ap.add_argument("--write", action="store_true",
                    help="Write state + observations. Default: verify/report only.")
    args = ap.parse_args()

    ensure_panel(args.panel, args.fetch)
    forward_start = resolve_forward_start(args.forward_start)
    try:
        panel_disp = os.path.relpath(os.path.abspath(args.panel), ROOT).replace(os.sep, "/")
    except ValueError:
        panel_disp = args.panel
    hub = hub_rows()
    # Boundary of known prices, fixed for every row in this run.
    data_end = panel_last_bar(args.panel)
    if not data_end:
        print(f"[error] panel has no usable bars: {args.panel}")
        return 2
    state = {"schema": "etf-forward-state/v1", "generated_at": None,
             "forward_start": forward_start, "panel": panel_disp, "rows": {}}
    print(f"forward_start={forward_start} (frozen) | panel={panel_disp}")
    obs_lines = []

    ok_all = True
    for rid in [x.strip() for x in args.ids.split(",") if x.strip()]:
        if rid not in ROWS:
            print(f"[skip] unknown id {rid}")
            continue
        row = hub.get(rid)
        if not row:
            print(f"[error] row {rid} not in hub")
            ok_all = False
            continue
        ev = row.get("evidence") or {}
        bt_end = backtest_window_end(row)
        if not bt_end:
            print(f"[error] {rid}: no backtest window end in hub evidence")
            ok_all = False
            continue

        trades = RULE_FN[rid](args.panel)
        if not trades:
            print(f"[error] {rid}: replay produced no trades")
            ok_all = False
            continue
        # Regression gate: replay must reproduce the hub's BACKTEST (n + window
        # end), judged on the trades the hub ledger holds (exited by its end).
        bt = backtest_slice(trades, bt_end)
        if not bt:
            print(f"[error] {rid}: no replay trades exited by the hub backtest end {bt_end}")
            ok_all = False
            continue
        hub_n = ev.get("n") or 0
        # The closed/open split below must NOT reuse this slice's last exit: it
        # can precede a forward trade that exited later, and splitting on it files
        # that trade as still-open, so the ledger never closes one. Split on the
        # panel's last bar (data_end) instead.
        bt_replay_end = sorted(t["exit_ts"] for t in bt)[-1]
        n_ok = len(bt) == hub_n
        end_ok = abs((pd.Timestamp(bt_replay_end) - pd.Timestamp(bt_end)).days) <= 3
        if not (n_ok and end_ok):
            print(f"[REGRESSION-FAIL] {rid}: replay n={len(bt)} vs hub n={hub_n}; "
                  f"replay end={bt_replay_end} vs hub end={bt_end}. "
                  f"Refusing forward emit.")
            ok_all = False
            continue

        # Forward trades are "closed" when they exited before the end of the
        # replayed data, i.e. the exit price is known and realised.
        replay_end = data_end
        fs = pd.Timestamp(forward_start)
        fwd = [t for t in trades if pd.Timestamp(t["entry_ts"]) > fs]
        closed = [t for t in fwd if pd.Timestamp(t["exit_ts"]) <= pd.Timestamp(replay_end)]
        open_pos = [t for t in fwd if t not in closed]

        for t in closed:
            obs = {
                "hypothesis_id": ROWS[rid]["hid"],
                "asset_class": "ETF",
                "side": t["side"],
                "entry_px": float(t["entry_px"]),
                "exit_px": float(t["exit_px"]),
                "opened_at": t["entry_ts"] + "T00:00:00+00:00",
                "closed_at": t["exit_ts"] + "T00:00:00+00:00",
                "slippage_bps": t["cost_bps_rt"],
                "fees": 0.0,
                "funding": 0.0,
                "exit_reason": t["exit_reason"],
                "net_pct": t["net_pct"],
                "tier": "PAPER_FORWARD",
            }
            obs_lines.append(obs)

        state["rows"][rid] = {
            "rule": ROWS[rid]["rule"],
            "hypothesis_id": ROWS[rid]["hid"],
            "backtest_window_end": bt_end,
            "backtest_n": len(bt),
            "backtest_stats": stats(bt),
            "forward_start": forward_start,
            "forward_trades": len(fwd),
            "forward_closed": len(closed),
            "forward_open": len(open_pos),
            "closed_forward_trades": closed,
            "open_positions": open_pos,
        }
        print(f"{rid}: replay n={len(bt)} (hub {hub_n}) end={bt_replay_end} "
              f"(hub {bt_end}) OK | data_end={data_end} fwd_raw={len(fwd)} "
              f"closed={len(closed)} open={len(open_pos)}")

    state["generated_at"] = pd.Timestamp.now("UTC").isoformat()
    if not args.write:
        print("\n[DRY-RUN] no files written. Re-run with --write to emit state/observations.")
        return 0 if ok_all else 1

    os.makedirs(os.path.dirname(OUT_STATE), exist_ok=True)
    with open(OUT_STATE, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=1)
    print(f"wrote {OUT_STATE}")

    seen = existing_obs_keys()
    fresh = []
    for o in obs_lines:
        k = (str(o.get("hypothesis_id")), str(o.get("opened_at")), str(o.get("closed_at")))
        if k in seen:
            continue
        seen.add(k)
        fresh.append(o)
    if fresh:
        with open(OUT_OBS, "a", encoding="utf-8") as fh:
            for o in fresh:
                fh.write(json.dumps(o) + "\n")
        print(f"appended {len(fresh)} new forward observation(s) to {OUT_OBS} "
              f"({len(obs_lines) - len(fresh)} already present, skipped)")
    else:
        print(f"no new closed forward trades to append "
              f"(closed in replay: {len(obs_lines)}, all already recorded)")

    if not ok_all:
        print("\n[NOTE] one or more rows failed the regression gate; those rows "
              "were skipped and no forward trades emitted for them.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
