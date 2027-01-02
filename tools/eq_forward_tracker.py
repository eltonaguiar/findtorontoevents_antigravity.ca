#!/usr/bin/env python3
"""Forward-paper tracker for the two EQUITY hub rows that declare a forward
window and whose rules are fully determined by the daily OHLC panel:

    EQ-04  rule 52w_high_breakout        (AAPL / MSFT / NVDA)
    EQ-05  rule sector_relative_strength (proxy: QQQ vs SPY, monthly)

The CR rows (CR-05 stablecoin supply, CR-09 memecoin lead-lag) and EQ-03
(post-earnings drift needs EPS-surprise data) cannot be replayed from price
alone, so they are deliberately NOT covered here - a bar replay of the wrong
inputs would invent a forward track record.

Design (stdlib only, so CI needs no pandas for the replay itself):

  * Decisions on bar i's close, execution at bar i+1's open (no lookahead).
  * Round-trip cost 10 bps (registry_measure.COST["EQUITY"]); net = gross - cost.
  * Regression gate: the replay must reproduce the hub row's embedded backtest
    ledger (trade count exact, window end within 3 days) BEFORE any forward
    trade is emitted. A rule that cannot be reconstructed is not tracked - the
    tool refuses rather than publishing a mis-reconstructed rule under the
    row's name.
  * A trade is forward only when its ENTRY is strictly after the row's frozen
    forward_start (the date the submitter declared the window). Nothing earlier
    counts; a bar replay can never earn FORWARD/PROVEN on the hub.
  * Observations are appended to reports/forward_observations.jsonl keyed by
    hypothesis_id H-EQ04 / H-EQ05, joined to hub rows through
    docs/strategy_hub/hypothesis_links.json.

Usage::

    python tools/eq_forward_tracker.py --panel data/cache/hub_scan
    python tools/eq_forward_tracker.py --fetch --write   # CI: fill panel, emit

Idempotent: state is rewritten; closed forward trades are appended at most once
each (deduped on hypothesis_id + opened_at + closed_at).
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PANEL = os.path.join(ROOT, "data", "cache", "hub_scan")
HUB_PATH = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
OUT_STATE = os.path.join(ROOT, "research", "theory_lab", "eq_forward_state.json")
OUT_OBS = os.path.join(ROOT, "reports", "forward_observations.jsonl")
COST = 10  # EQUITY bps round trip, identical to registry_measure.COST["EQUITY"]

ROWS = {
    "EQ-04": {"rule": "52w_high_breakout", "hid": "H-EQ04"},
    "EQ-05": {"rule": "sector_relative_strength", "hid": "H-EQ05"},
}
PANEL_SYMS = ["AAPL", "MSFT", "NVDA", "SPY", "QQQ"]


# --------------------------------------------------------------------- data
class Frame:
    """Minimal OHLCV frame: parallel lists, no pandas."""

    __slots__ = ("sym", "dates", "open", "high", "low", "close", "volume", "pos")

    def __init__(self, sym, dates, o, h, l, c, v):
        self.sym, self.dates = sym, dates
        self.open, self.high, self.low, self.close, self.volume = o, h, l, c, v
        self.pos = {d: i for i, d in enumerate(dates)}

    def __len__(self):
        return len(self.dates)

    def searchsorted(self, date):
        """First index whose date >= `date` (pandas Index.searchsorted, side=left)."""
        i = self.pos.get(date)
        if i is not None:
            return i
        lo, hi = 0, len(self.dates)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.dates[mid] < date:
                lo = mid + 1
            else:
                hi = mid
        return lo


def frame(sym, panel):
    p = os.path.join(panel, sym + "_1d.csv")
    if not os.path.isfile(p):
        return None
    rows = []
    with open(p, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            try:
                rows.append((r["Date"][:10], float(r["open"]), float(r["high"]),
                             float(r["low"]), float(r["close"]),
                             float(r.get("volume") or 0.0)))
            except (KeyError, TypeError, ValueError):
                continue
    if not rows:
        return None
    rows.sort(key=lambda x: x[0])
    dedup = {}
    for r in rows:
        dedup[r[0]] = r  # keep last, like drop_duplicates(keep="last")
    rows = [dedup[k] for k in sorted(dedup)]
    return Frame(sym, [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows],
                 [r[3] for r in rows], [r[4] for r in rows], [r[5] for r in rows])


def panel_last_bar(panel):
    """Latest bar date across the panel -- the boundary of known prices.

    Deciding whether a forward trade has a REALISED exit needs the last bar of
    the price data, not the last exit found among the trades: a trade whose
    exit lies past the final bar would otherwise define its own data end and
    count itself closed.
    """
    ends = [f.dates[-1] for f in (frame(s, panel) for s in PANEL_SYMS) if f]
    return max(ends) if ends else None


def ensure_panel(panel, fetch):
    """Fill the panel from yfinance when missing (CI) or on --fetch."""
    missing = [s for s in PANEL_SYMS if not os.path.isfile(os.path.join(panel, s + "_1d.csv"))]
    if not missing and not fetch:
        return
    try:
        import yfinance as yf
    except ImportError:
        raise SystemExit("yfinance not installed and panel incomplete: missing %s" % missing)
    os.makedirs(panel, exist_ok=True)
    for sym in (PANEL_SYMS if fetch else missing):
        df = yf.download(sym, period="max", auto_adjust=False, progress=False, threads=False)
        if df is None or len(df) == 0:
            raise SystemExit("yfinance returned no data for %s" % sym)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        df = df.rename(columns=str.lower)
        out = df[["open", "high", "low", "close", "volume"]].dropna()
        out.index.name = "Date"
        out.to_csv(os.path.join(panel, sym + "_1d.csv"))
        print("fetched %s: %d bars -> %s" % (sym, len(out), panel))


# ---------------------------------------------------------------- indicators
def atr14(f):
    """Wilder ATR(14) via ewm(alpha=1/14, adjust=False) - same as registry_measure."""
    a, out, prev_c = 1.0 / 14.0, [], None
    for i in range(len(f)):
        h, l, c = f.high[i], f.low[i], f.close[i]
        tr = h - l
        if prev_c is not None:
            tr = max(tr, abs(h - prev_c), abs(l - prev_c))
        out.append(tr if not out else (1 - a) * out[-1] + a * tr)
        prev_c = c
    return out


def rolling_max(xs, n):
    out = []
    for i in range(len(xs)):
        out.append(max(xs[i - n + 1:i + 1]) if i >= n - 1 else None)
    return out


def rolling_mean(xs, n):
    out = []
    for i in range(len(xs)):
        out.append(sum(xs[i - n + 1:i + 1]) / n if i >= n - 1 else None)
    return out


def pct_change(xs, n):
    return [None if i < n or xs[i - n] == 0 else xs[i] / xs[i - n] - 1.0
            for i in range(len(xs))]


# ------------------------------------------------------------------ primitives
def mk(sym, i, entry_px, j, exit_px, reason, f, cost_bps):
    gross = (exit_px / entry_px - 1.0) * 100.0
    return {
        "symbol": sym, "side": "LONG",
        "signal_ts": f.dates[i - 1] if i > 0 else f.dates[i],
        "entry_ts": f.dates[i], "entry_px": round(entry_px, 6),
        "exit_ts": f.dates[j], "exit_px": round(exit_px, 6),
        "exit_reason": reason, "cost_bps_rt": cost_bps,
        "gross_pct": round(gross, 4), "net_pct": round(gross - cost_bps / 100.0, 4),
        "tier": "BACKTEST",
    }


def scan(f, sig, cost_bps, stop_mult=None, max_bars=5, warmup=0):
    """Signal on bar i close -> enter bar i+1 open; first stop/time exit wins."""
    a = atr14(f)
    out, i, n = [], warmup, len(f)
    while i < n - 1:
        if not bool(sig[i]):
            i += 1
            continue
        j0 = i + 1
        entry = f.open[j0]
        if not math.isfinite(entry) or entry <= 0:
            i += 1
            continue
        aa = a[i]
        stop = entry - stop_mult * aa if (stop_mult and math.isfinite(aa)) else None
        exit_px = reason = None
        j = j0
        for k in range(j0, min(j0 + max_bars, n)):
            if stop is not None and f.low[k] <= stop:
                # Gap through the stop: the fill is the worse of the stop and
                # the bar's open, exactly as registry_measure.scan does - the
                # ledger this tracker is gated against. Filling at `stop`
                # unconditionally understated every gap-down loss (measured:
                # EQ-04 mean 1.3945% vs the hub's 1.3423%), which is why the
                # regression gate refused to emit.
                op = f.open[k]
                exit_px = min(stop, op) if math.isfinite(op) and op > 0 else stop
                reason, j = "STOP", k
                break
        if exit_px is None:
            j = min(j0 + max_bars - 1, n - 1)
            exit_px, reason = f.close[j], "TIME"
        out.append(mk(f.sym, j0, entry, j, exit_px, reason, f, cost_bps))
        i = j + 1
    return out


def monthly_rebalance(cal, pick, frames, cost_bps, hold_days=21):
    out = []
    frames = {s: d for s, d in frames.items() if d is not None and len(d) > 250}
    if not frames:
        return out
    for i in range(0, len(cal) - hold_days - 2, hold_days):
        sym = pick(i)
        if sym is None or sym not in frames:
            continue
        f = frames[sym]
        pos = f.searchsorted(cal.dates[i])
        if pos >= len(f) - hold_days - 1:
            continue
        j = min(pos + hold_days, len(f) - 1)
        out.append(mk(sym, pos, f.open[pos], j, f.open[j], "REBALANCE", f, cost_bps))
    return out


# ----------------------------------------------------------------------- rules
def r_eq04(panel):
    """52w_high_breakout: close > prior 252d high and volume > 1.5x 50d avg;
    stop 2 ATR, 15 bars. Verbatim from tools/registry_measure.py r_eq04()."""
    out = []
    for s in ["AAPL", "MSFT", "NVDA"]:
        f = frame(s, panel)
        if f is None:
            continue
        hi252 = rolling_max(f.close, 252)
        vol50 = rolling_mean(f.volume, 50)
        sig = [bool(hi252[i - 1] is not None and f.close[i] > hi252[i - 1]
                    and vol50[i] is not None and f.volume[i] > 1.5 * vol50[i])
               for i in range(len(f))]
        out += scan(f, sig, COST, stop_mult=2.0, max_bars=15, warmup=252)
    return out


def r_eq05(panel):
    """sector_relative_strength proxy: monthly long QQQ if its 3m return beats
    SPY's, else SPY. Verbatim from tools/registry_measure.py r_eq05()."""
    cal = frame("SPY", panel)
    qqq = frame("QQQ", panel)
    if cal is None or qqq is None:
        return []
    spy = cal
    s_ret, q_ret = dict(), dict()
    for d, r in zip(spy.dates, pct_change(spy.close, 63)):
        if r is not None:
            s_ret[d] = r
    for d, r in zip(qqq.dates, pct_change(qqq.close, 63)):
        if r is not None:
            q_ret[d] = r
    # registry: r = pd.concat([SPY ret63, QQQ ret63], axis=1).dropna() - the
    # joined calendar is the UNION of both series' dates with both legs defined.
    merged = [d for d in sorted(set(s_ret) | set(q_ret)) if d in s_ret and d in q_ret]

    def pick(i):
        pos = bisect.bisect_left(merged, cal.dates[i]) - 1
        if pos < 0:
            return "SPY"
        d = merged[pos]
        return "QQQ" if q_ret[d] > s_ret[d] else "SPY"

    return monthly_rebalance(cal, pick, {"SPY": spy, "QQQ": qqq}, COST)


RULE_FN = {"EQ-04": r_eq04, "EQ-05": r_eq05}


# ---------------------------------------------------------------- hub evidence
def hub_rows():
    with open(HUB_PATH, encoding="utf-8") as fh:
        hub = json.load(fh)
    return {s["id"]: s for s in hub["strategies"]}


def backtest_window_end(row):
    ev = row.get("evidence") or {}
    ends = [t.get("exit_ts") for t in (ev.get("trades") or []) if t.get("exit_ts")]
    if ends:
        return max(ends)
    win = ev.get("window") or ""
    return win.split("..")[-1].strip() if ".." in win else None


def stats(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if not n:
        return {"n": 0, "mean_net_pct": None, "t": None, "pf": None}
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    wins = sum(x for x in nets if x > 0)
    loss = abs(sum(x for x in nets if x <= 0))
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(wins / loss, 2) if loss else None}


def days_between(a, b):
    from datetime import date
    ya, ma, da = (int(x) for x in a.split("-"))
    yb, mb, db = (int(x) for x in b.split("-"))
    return abs((date(ya, ma, da) - date(yb, mb, db)).days)


def backtest_slice(trades, bt_end):
    """The replay trades the hub's backtest ledger contains: exited by `bt_end`.

    Cut on EXIT, not entry. The hub's window ends at the last exit its ledger
    holds, so the ledger is exactly the trades that exited by that date. A cut
    on `entry_ts <= forward_start` disagrees with it whenever a trade enters
    after forward_start but exits before the window end, and the row then fails
    its own gate on every run (the ETF tracker's 2026-12-29 failure, fixed the
    same way in #2881).
    """
    return [t for t in trades if t["exit_ts"] <= bt_end]


def resolve_forward_start(cli_value):
    env = os.environ.get("EQ_FORWARD_START", "").strip()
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


def existing_obs_keys():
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default=DEFAULT_PANEL)
    ap.add_argument("--forward-start", default=None)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--ids", default=",".join(ROWS))
    ap.add_argument("--write", action="store_true")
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
        print("[error] panel has no usable bars: %s" % args.panel)
        return 2
    state = {"schema": "eq-forward-state/v1", "generated_at": None,
             "forward_start": forward_start, "panel": panel_disp, "rows": {}}
    print("forward_start=%s (frozen) | panel=%s" % (forward_start, panel_disp))
    obs_lines, ok_all = [], True

    for rid in [x.strip() for x in args.ids.split(",") if x.strip()]:
        if rid not in ROWS:
            print("[skip] unknown id %s" % rid)
            continue
        row = hub.get(rid)
        if not row:
            print("[error] row %s not in hub" % rid)
            ok_all = False
            continue
        ev = row.get("evidence") or {}
        bt_end = backtest_window_end(row)
        if not bt_end:
            print("[error] %s: no backtest window end in hub evidence" % rid)
            ok_all = False
            continue
        trades = RULE_FN[rid](args.panel)
        if not trades:
            print("[error] %s: replay produced no trades" % rid)
            ok_all = False
            continue
        # Regression gate must judge the BACKTEST slice only, and that slice is
        # the hub ledger: the trades that exited by its window end (see
        # backtest_slice). Judging the full replay makes the first
        # post-forward_start trade raise the count above the frozen hub n, so the
        # gate refuses to emit the very trade that is the forward evidence.
        bt = backtest_slice(trades, bt_end)
        if not bt:
            print("[error] %s: no replay trades exited by the hub backtest end %s" % (rid, bt_end))
            ok_all = False
            continue
        hub_n = ev.get("n") or 0
        # The closed/open split further down must NOT reuse that slice's last
        # exit: it can precede a forward trade that exited later, and splitting
        # on it files that trade as still-open, so the ledger never closes one.
        # Split on the panel's last bar (data_end) instead.
        bt_replay_end = sorted(t["exit_ts"] for t in bt)[-1]
        rs = stats(bt)
        n_ok = len(bt) == hub_n
        end_ok = days_between(bt_replay_end, bt_end) <= 3
        # Statistic gate: count and window alone can match while the rule is
        # mis-reconstructed (wrong lookback/exit). Require the replay's mean and
        # profit factor to agree with the hub ledger too.
        hub_mean = ev.get("mean_net_pct")
        hub_pf = ev.get("pf")
        mean_ok = (hub_mean is None or rs["mean_net_pct"] is None
                   or abs(rs["mean_net_pct"] - float(hub_mean)) <= 0.05)
        pf_ok = (hub_pf is None or rs["pf"] is None
                 or abs(rs["pf"] - float(hub_pf)) <= 0.05)
        if not (n_ok and end_ok and mean_ok and pf_ok):
            print("[REGRESSION-FAIL] %s: replay n=%d vs hub n=%d; end=%s vs %s; "
                  "mean=%s vs %s; pf=%s vs %s. Refusing forward emit."
                  % (rid, len(bt), hub_n, bt_replay_end, bt_end,
                     rs["mean_net_pct"], hub_mean, rs["pf"], hub_pf))
            ok_all = False
            continue
        # Forward trades are "closed" when they exited before the end of the
        # replayed data, i.e. the exit price is known and realised.
        replay_end = data_end
        fwd = [t for t in trades if t["entry_ts"] > forward_start]
        closed = [t for t in fwd if t["exit_ts"] <= replay_end]
        open_pos = [t for t in fwd if t["exit_ts"] > replay_end]
        for t in closed:
            obs_lines.append({
                "hypothesis_id": ROWS[rid]["hid"],
                "asset_class": "EQUITY",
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
            })
        state["rows"][rid] = {
            "rule": ROWS[rid]["rule"], "hypothesis_id": ROWS[rid]["hid"],
            "backtest_window_end": bt_end, "backtest_n": len(bt),
            "backtest_stats": rs, "forward_start": forward_start,
            "forward_trades": len(fwd), "forward_closed": len(closed),
            "forward_open": len(open_pos),
            "closed_forward_trades": closed, "open_positions": open_pos,
        }
        print("%s: replay n=%d (hub %d) end=%s (hub %s) OK | data_end=%s "
              "fwd_raw=%d closed=%d open=%d"
              % (rid, len(bt), hub_n, bt_replay_end, bt_end, data_end,
                 len(fwd), len(closed), len(open_pos)))

    state["generated_at"] = None
    if not args.write:
        print("\n[DRY-RUN] no files written. Re-run with --write to emit state/observations.")
        return 0 if ok_all else 1
    from datetime import datetime, timezone
    state["generated_at"] = datetime.now(timezone.utc).isoformat()
    os.makedirs(os.path.dirname(OUT_STATE), exist_ok=True)
    with open(OUT_STATE, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=1)
    print("wrote %s" % OUT_STATE)
    seen = existing_obs_keys()
    fresh = []
    for o in obs_lines:
        k = (str(o["hypothesis_id"]), str(o["opened_at"]), str(o["closed_at"]))
        if k in seen:
            continue
        seen.add(k)
        fresh.append(o)
    if fresh:
        os.makedirs(os.path.dirname(OUT_OBS), exist_ok=True)
        with open(OUT_OBS, "a", encoding="utf-8") as fh:
            for o in fresh:
                fh.write(json.dumps(o) + "\n")
        print("appended %d new forward observation(s) (%d already present)"
              % (len(fresh), len(obs_lines) - len(fresh)))
    else:
        print("no new closed forward trades to append (closed in replay: %d)" % len(obs_lines))
    if not ok_all:
        print("\n[NOTE] one or more rows failed the regression gate; skipped, no forward emit.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
