#!/usr/bin/env python3
"""Pre-registered forward runner for the variation-lab shortlist.

The variation lab is in-sample by construction: it shortlists variants over the very
bars they were scored on, so its best t is inflated by selection. The only honest way
to test a shortlist is to fix the rule and the gate in
docs/strategy_hub/preregistrations.json BEFORE the forward bars exist, and then let
this runner append closed trades on every hourly pass.

So this runner counts only entries strictly after each test's forward_start, and it
refuses to run a test whose forward_start precedes its registered_at - a registration
that post-dates the data is not pre-registration, it is the shortlist again.

Run:
  python3 tools/hub_prereg_forward.py                    # write prereg_forward.json
  python3 tools/hub_prereg_forward.py --publish-db       # also upsert the trades
  python3 tools/hub_prereg_forward.py --check            # validate the registry only
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

# Per-class round-trip cost (bps) — matches T4.4 spec (T4.4 flagged forex 4->0.2, options ~0.1->15)
# Sources: registry_measure.py, strategy_hub.py, hub_variation_lab.py cross-validated
COST = {"EQUITY": 10, "ETF": 8, "FOREX": 0.2, "OPTIONS": 15, "CRYPTO": 20}

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import ta_candle_sweep as sweep  # noqa: E402
from hub_variation_lab import COST, bonferroni_t, fetch, metrics, z_fade  # noqa: E402

#: Families this runner can measure. An unknown family is REFUSED rather than skipped:
#: a pre-registered test nobody measures reads on the page as "no trades yet", which
#: is indistinguishable from a rule that is simply waiting for its condition.
IMPLEMENTED_FAMILIES = {"z_fade", "kyt_breakout"}

DEFS = os.path.join(ROOT, "docs", "strategy_hub", "preregistrations.json")
OUT = os.path.join(ROOT, "docs", "strategy_hub", "prereg_forward.json")
CACHE = "/tmp/hub_prereg_cache"
HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
BANNED = os.path.join(ROOT, "docs", "strategy_hub", "strategy_health", "data",
                      "banned_strategies.json")

ELIMINATED_STATUSES = {"ELIMINATED"}


def _hub_status_ladder():
    """Load the hub status ladder (id -> status). Refuses to run without it."""
    if not os.path.exists(HUB):
        raise SystemExit("hub status ladder missing: %s" % HUB)
    with open(HUB) as fh:
        hub = json.load(fh)
    ladder = {}
    for s in hub.get("strategies") or []:
        sid = s.get("id")
        if sid:
            ladder[sid] = s.get("status")
    banned = set()
    if os.path.exists(BANNED):
        with open(BANNED) as fh:
            bd = json.load(fh)
        for b in bd.get("strategies") or bd.get("ids") or (bd if isinstance(bd, list) else []):
            if isinstance(b, str):
                banned.add(b)
            elif isinstance(b, dict) and b.get("id"):
                banned.add(b["id"])
    return ladder, banned


def _canonical_def_hash(test):
    """sha256 over the canonical definition fields — two tests with the same
    rule/params/universe are the same strategy regardless of numeric id."""
    import hashlib
    canon = {
        "family": test.get("family"),
        "params": test.get("params"),
        "universe": test.get("universe"),
        "asset_class": test.get("asset_class"),
    }
    return hashlib.sha256(json.dumps(canon, sort_keys=True).encode()).hexdigest()


def load_defs(path=DEFS):
    """Load and validate the registry; refuse a registration that trails its data."""
    with open(path) as fh:
        d = json.load(fh)
    tests = d.get("tests") or []
    if not tests:
        raise SystemExit("no registered tests in %s" % path)
    seen = set()
    seen_hash = set()
    ladder, banned = _hub_status_ladder()
    for t in tests:
        for k in ("id", "family", "params", "universe", "forward_start",
                  "registered_at", "gate"):
            if not t.get(k):
                raise SystemExit("test %s missing %s" % (t.get("id"), k))
        if t["id"] in seen:
            raise SystemExit("duplicate test id %s" % t["id"])
        seen.add(t["id"])
        # E2: canonical definition-hash — reject two distinct rows that are the
        # same rule under different numeric ids.
        dh = _canonical_def_hash(t)
        if dh in seen_hash:
            raise SystemExit("test %s duplicates another registered definition "
                             "(same rule/params/universe under a different id)"
                             % t["id"])
        seen_hash.add(dh)
        # E1: hub status guard — refuse forward-testing an ELIMINATED/banned id.
        sid = t.get("strategy_id") or t["id"]
        status = ladder.get(sid)
        if status in ELIMINATED_STATUSES or sid in banned:
            raise SystemExit(
                "test %s targets %s (hub status %s) — refusing to forward-test "
                "an ELIMINATED/banned strategy" % (t["id"], sid, status or "banned"))
        # gate_status must be a real ladder value, not a manifest-only invention.
        gs = str(t.get("gate_status") or "").strip().upper()
        if gs and gs not in ("CANDIDATE", "ACCUMULATING", "OBSERVE",
                             "BLOCKED_ON_DATA", "GATE", "RETIRED", "ELIMINATED"):
            raise SystemExit("test %s: gate_status %r is not a hub ladder status"
                             % (t["id"], gs))
        if t["family"] not in IMPLEMENTED_FAMILIES:
            raise SystemExit("test %s: family %s is not implemented here"
                             % (t["id"], t["family"]))
        if t["family"] == "kyt_breakout":
            _check_kyt(t)
        start = pd.Timestamp(str(t["forward_start"])[:10])
        reg = pd.Timestamp(str(t["registered_at"])[:10])
        if start < reg:
            raise SystemExit(
                "test %s: forward_start %s precedes registered_at %s - the clock must "
                "not start before the rule is filed"
                % (t["id"], start.date(), reg.date()))
        for k in ("min_n", "t_min", "pf_min"):
            if t["gate"].get(k) is None:
                raise SystemExit("test %s gate missing %s" % (t["id"], k))
    return d


def _kyt_specs():
    return {s[0]: s for s in sweep.rule_specs()}


def _check_kyt(test):
    """The registered params must be the rule that was measured, not a lookalike."""
    rule = str((test["params"] or {}).get("rule") or "")
    specs = _kyt_specs()
    spec = specs.get(rule)
    if spec is None:
        raise SystemExit("test %s: unknown kyt rule %r (have: %s)"
                         % (test["id"], rule, ", ".join(sorted(specs))))
    _, _, direction, hold, stop = spec
    if int(direction) != 1:
        raise SystemExit("test %s: only the long side of %s is registered"
                         % (test["id"], rule))
    if int(test["params"].get("hold", -1)) != int(hold):
        raise SystemExit("test %s: hold %s != the measured rule's %s"
                         % (test["id"], test["params"].get("hold"), hold))
    if abs(float(test["params"].get("stop_atr", -1)) - float(stop)) > 1e-9:
        raise SystemExit("test %s: stop_atr %s != the measured rule's %s"
                         % (test["id"], test["params"].get("stop_atr"), stop))


def _verdict(n, mean, t, pf, gate, trials):
    """Read the gate that was filed before the data. This never invents a threshold."""
    t_min = max(float(gate["t_min"]), bonferroni_t(trials))
    if n == 0:
        return "INSUFFICIENT_N (0/%d closed forward trades)" % gate["min_n"]
    if n < gate["min_n"]:
        return "INSUFFICIENT_N (%d/%d closed forward trades)" % (n, gate["min_n"])
    fails = []
    if (mean or 0) <= float(gate.get("net_gt", 0)):
        fails.append("net %+.3f%% is not above cost" % (mean or 0))
    if (t or 0) < t_min:
        fails.append("t %s < %.2f" % (t, t_min))
    if (pf or 0) < float(gate["pf_min"]):
        fails.append("PF %s < %.2f" % (pf, gate["pf_min"]))
    return ("FORWARD_FAILED: " + "; ".join(fails) if fails else
            "FORWARD_GATE_PASSED (paper only - a human must review before capital)")


def _kyt_tf(df):
    """Normalise a fetched frame to the column names ta_candle_sweep.indicators wants."""
    d = df.rename(columns=lambda c: str(c).strip().lower())
    missing = [c for c in ("open", "high", "low", "close") if c not in d.columns]
    if missing:
        raise ValueError("missing OHLC columns: %s" % missing)
    if "volume" not in d.columns:
        raise ValueError("no volume column - vol_break cannot be evaluated honestly")
    return d.sort_index()


def kyt_open_positions(d, x, sig, direction, hold, stop_atr, start_i):
    """The leg a live book would hold right now ([] if flat).

    Mirrors ta_candle_sweep.backtest's loop, including busy_until and the intrabar
    stop, so it can never report a leg the simulator would not have taken. This is
    reported only - open legs are never counted as closed trades.
    """
    cal, atr = d.index, x["atr"].values
    s = sig(d, x).fillna(False).values
    o, lo, hi = d["open"].values, d["low"].values, d["high"].values
    busy_until, leg = -1, None
    for i in range(len(cal) - 1):
        if i < start_i or not s[i]:
            continue
        j = i + 1
        if j <= busy_until:
            continue
        a = atr[i]
        if not np.isfinite(a) or a <= 0 or o[j] <= 0:
            continue
        stop = o[j] - direction * stop_atr * a
        exited_i, stopped = j + hold, False
        for k in range(j, min(j + hold, len(cal))):
            if (direction > 0 and lo[k] <= stop) or (direction < 0 and hi[k] >= stop):
                exited_i, stopped = k, True
                break
        busy_until = min(exited_i, len(cal) - 1)
        if stopped or j + hold < len(cal):
            leg = None
        else:
            mark = float(d["close"].values[-1])
            sign = 1.0 if direction > 0 else -1.0
            leg = {"side": "LONG" if direction > 0 else "SHORT",
                   "signal_ts": str(cal[i].date()), "entry_ts": str(cal[j].date()),
                   "entry_px": round(float(o[j]), 6),
                   "stop_px": round(float(stop), 6),
                   "bars_held": int(len(cal) - 1 - j),
                   "mark": round(mark, 6),
                   "mark_date": str(cal[-1].date()),
                   "unrealized_pct": round((mark / float(o[j]) - 1.0) * 100.0 * sign, 4)}
    return [leg] if leg else []


def forward_state(df, lookback, thresh, after):
    """The position this variant would hold now, counting only entries after `after`.

    Same simulation as hub_variation_lab.z_state, but the book starts flat at the
    registration date: a leg opened before the rule was filed is not forward evidence.
    """
    close = df["Close"].astype(float)
    z = (close - close.rolling(lookback).mean()) / close.rolling(lookback).std()
    pos, entry_i = 0, None
    for i in range(lookback, len(df)):
        if df.index[i] <= after:
            continue
        zi = z.iloc[i]
        if pd.isna(zi):
            continue
        if pos == 0:
            if zi <= -thresh:
                pos, entry_i = 1, i
            elif zi >= thresh:
                pos, entry_i = -1, i
        elif (pos == 1 and zi >= 0) or (pos == -1 and zi <= 0):
            pos = 0
    if pos:
        mark = float(close.iloc[-1])
        entry_px = float(close.iloc[entry_i])
        return {"side": "LONG" if pos > 0 else "SHORT",
                "entry_ts": str(df.index[entry_i].date()),
                "entry_px": round(entry_px, 6),
                "z_last": round(float(z.iloc[-1]), 2),
                "mark": round(mark, 6),
                "mark_date": str(df.index[-1].date()),
                "unrealized_pct": round((mark / entry_px - 1.0) * 100.0 * pos, 4)}
    return None


def _cost_bps(test, default):
    """Round-trip cost for a test: explicit registry cost wins, else the per-class
    table, else the family default. Fixes the gaps found in T4.4 (FOREX z_fade
    defaulted to 3.0, no OPTIONS key): a FOREX test now prices at 0.2 bps, an
    OPTIONS one at 15, unless it declares its own cost."""
    for k in ("cost_bps_rt", "cost_bps"):
        x = test.get(k)
        if x is not None:
            return float(x)
    cls = (test.get("asset_class") or "").upper()
    if cls in COST:
        return float(COST[cls])
    return float(default)


def measure(test, cache, trials):
    if test["family"] == "kyt_breakout":
        return measure_kyt(test, cache, trials)
    lb = int(test["params"]["lookback"])
    th = float(test["params"]["threshold"])
    cost = _cost_bps(test, 3.0)
    start = pd.Timestamp(str(test["forward_start"])[:10])
    # z needs lookback bars to exist before the first forward bar is eligible.
    fetch_start = (start - pd.Timedelta(days=int(lb * 1.6) + 30)).strftime("%Y-%m-%d")
    trades, opens, errors = [], [], []
    for sym in test["universe"]:
        try:
            df = fetch(sym, fetch_start, cache)
        except Exception as e:  # a missing symbol must not silently shrink the test
            errors.append("%s: %s" % (sym, e))
            continue
        for x in z_fade(df, lb, th, cost, after=start):
            trades.append(dict(x, symbol=sym, cost_bps_rt=cost))
        st = forward_state(df, lb, th, start)
        if st:
            opens.append(dict(st, symbol=sym))
    m = metrics(trades)
    g = test["gate"]
    t_min = max(float(g["t_min"]), bonferroni_t(trials))
    n = m.get("n") or 0
    mean, t, pf = m.get("mean_net_pct"), m.get("t"), m.get("pf")
    verdict = _verdict(n, mean, t, pf, g, trials)
    return {"id": test["id"], "family": test["family"], "params": test["params"],
            "asset_class": test.get("asset_class"),
            "universe": test["universe"], "rule": test.get("rule"),
            "registered_at": test["registered_at"],
            "forward_start": test["forward_start"], "cost_bps_rt": cost,
            "in_sample": test.get("in_sample"),
            "gate": dict(g, t_min=t_min, trials=trials),
            "n": n, "mean_net_pct": mean, "t": t, "pf": pf,
            "win_pct": m.get("win_pct"), "max_dd_pct": m.get("max_dd_pct"),
            "compounded_pct": m.get("compounded_pct"),
            "first": m.get("first"), "last": m.get("last"),
            "open_positions": opens, "verdict": verdict, "errors": errors,
            "trades": trades}


def measure_kyt(test, cache, trials):
    """Forward read of a KYT breakout rule: the SAME indicator and entry/stop code as
    ta_candle_sweep, restricted to signal bars strictly after forward_start."""
    p = test["params"]
    rule, hold, stop_atr = str(p["rule"]), int(p["hold"]), float(p["stop_atr"])
    cost = _cost_bps(test, 20.0)
    start = pd.Timestamp(str(test["forward_start"])[:10])
    # 520 days of warm-up covers ATR14 / BB20 / DC55 / volume20 with room to spare.
    fetch_start = (start - pd.Timedelta(days=520)).strftime("%Y-%m-%d")
    _, sig, direction, _, _ = _kyt_specs()[rule]
    trades, opens, errors = [], [], []
    for sym in test["universe"]:
        try:
            d = _kyt_tf(fetch(sym, fetch_start, cache, volume=True))
            if len(d) < 260:
                raise ValueError("only %d bars - not enough warm-up" % len(d))
            x = sweep.indicators(d)
            after = d.index[d.index > start]
            start_i = int(d.index.get_indexer([after[0]])[0]) if len(after) else len(d)
            for t in sweep.backtest(d, x, sig, direction, hold, stop_atr, cost, sym,
                                    start=start_i):
                # Normalise to the hub's closed-trade shape (side / exit_reason / tier):
                # sweep speaks direction/exit, and a DB row built from those blanks out.
                trades.append(dict(t, cost_bps_rt=cost,
                                   side="LONG" if direction > 0 else "SHORT",
                                   exit_reason="STOP" if t.get("exit") == "stop" else "TIME",
                                   tier="PAPER_FORWARD"))
            for o in kyt_open_positions(d, x, sig, direction, hold, stop_atr, start_i):
                opens.append(dict(o, symbol=sym))
        except Exception as e:  # a missing symbol must not silently shrink the test
            errors.append("%s: %s" % (sym, e))
    m = metrics(trades)
    g = test["gate"]
    n = m.get("n") or 0
    mean, t, pf = m.get("mean_net_pct"), m.get("t"), m.get("pf")
    return {"id": test["id"], "family": test["family"], "params": p,
            "asset_class": test.get("asset_class"), "universe": test["universe"],
            "rule": test.get("rule"), "registered_at": test["registered_at"],
            "forward_start": test["forward_start"], "cost_bps_rt": cost,
            "in_sample": test.get("in_sample"),
            "gate": dict(g, t_min=max(float(g["t_min"]), bonferroni_t(trials)),
                         trials=trials),
            "n": n, "mean_net_pct": mean, "t": t, "pf": pf,
            "win_pct": m.get("win_pct"), "max_dd_pct": m.get("max_dd_pct"),
            "compounded_pct": m.get("compounded_pct"),
            "first": m.get("first"), "last": m.get("last"),
            "open_positions": opens, "verdict": _verdict(n, mean, t, pf, g, trials),
            "errors": errors, "trades": trades}


def _label(test):
    p = test["params"] or {}
    if test["family"] == "z_fade":
        return "prereg z_fade %s/%s" % (p.get("lookback"), p.get("threshold"))
    return "prereg %s %s" % (test["family"], p.get("rule") or "?")


def publish(entries):
    """Upsert the closed forward trades into MySQL under agent `prereg`."""
    import strategy_hub as hub
    recs = []
    for test, x, i in entries:
        s = {"agent": "prereg", "id": test["id"], "name": _label(test)}
        recs.append(hub._trade_row(s, x, i))
    return hub.publish_db(recs, [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--defs", default=DEFS)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--cache", default=CACHE)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--publish-db", action="store_true")
    args = ap.parse_args()

    d = load_defs(args.defs)
    tests = d["tests"]
    if args.check:
        print("prereg OK: %d test(s) - %s"
              % (len(tests), ", ".join(t["id"] for t in tests)))
        return

    # Bonferroni is per FAMILY: a FOREX z-fade test and a crypto breakout test are not
    # competing variants of one idea, and pooling them would silently raise the gate on
    # a test that is already running.
    trials_by_family = {}
    for t in tests:
        trials_by_family[t["family"]] = trials_by_family.get(t["family"], 0) + 1
    out = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "schema": "strategy-hub-prereg-forward/v1",
           "registered_at": d.get("registered_at"),
           "data": {"source": "yfinance daily bars (via hub_variation_lab.fetch)",
                    "cache": args.cache,
                    "note": "only entries strictly after each test's forward_start are counted"},
           "tests": [], "caveats": []}
    entries = []
    for t in tests:
        r = measure(t, args.cache, trials_by_family[t["family"]])
        trades = r.pop("trades")
        for i, x in enumerate(trades):
            entries.append((r, x, i))
        out["tests"].append(r)
        print("%s %s: n=%d open=%d mean=%s t=%s PF=%s -> %s"
              % (r["id"], r["family"], r["n"], len(r["open_positions"]),
                 r["mean_net_pct"], r["t"], r["pf"], r["verdict"]))
        for e in r["errors"]:
            print("   FETCH FAILED", e)
    fams = sorted({t["family"] for t in tests})
    min_n = max(int(t["gate"]["min_n"]) for t in tests)
    costs = sorted({float(t.get("cost_bps_rt") or 3.0) for t in tests})
    fam_bar = sorted((f, max(max(float(t["gate"]["t_min"]) for t in tests
                                if t["family"] == f),
                             bonferroni_t(trials_by_family[f]))) for f in fams)
    out["caveats"] = [
        "This is the only out-of-sample read on the page: the rule, the universe and the gate were filed before the first forward bar.",
        "An empty row is not a negative result. Up to %d closed forward trades are needed before a gate can say anything; a position that is open now contributes nothing to any number." % min_n,
        "The t gate is Bonferroni-corrected within each family (%s), not across the page: a FOREX z-fade test and a crypto breakout test are not competing variants of one idea." % ", ".join("%s %.2f" % kv for kv in fam_bar),
        "Families: %s. Round-trip cost per test: %s bps. z_fade is a re-implementation of the lab variant; kyt_breakout runs the same indicator and entry/stop code (ta_candle_sweep) that produced its evidence." % (", ".join(fams), ", ".join("%g" % c for c in costs)),
        "Only closed trades are counted, and they are re-derived from bars on every pass, so a vendor bar revision can rewrite a forward trade.",
        "Open positions are marked to market at the last fetched close: each leg carries mark, mark_date and unrealized_pct (gross of exit cost). An open leg contributes nothing to the closed-trade numbers.",
    ]
    tmp = args.out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, args.out)
    print("wrote", args.out)

    if args.publish_db:
        n_tr, n_pk = publish(entries)
        print("published %d closed forward trade(s) under agent 'prereg'" % n_tr)


if __name__ == "__main__":
    main()
