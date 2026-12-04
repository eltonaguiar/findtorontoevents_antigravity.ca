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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import pandas as pd  # noqa: E402

from hub_variation_lab import bonferroni_t, fetch, metrics, z_fade  # noqa: E402

DEFS = os.path.join(ROOT, "docs", "strategy_hub", "preregistrations.json")
OUT = os.path.join(ROOT, "docs", "strategy_hub", "prereg_forward.json")
CACHE = "/tmp/hub_prereg_cache"


def load_defs(path=DEFS):
    """Load and validate the registry; refuse a registration that trails its data."""
    with open(path) as fh:
        d = json.load(fh)
    tests = d.get("tests") or []
    if not tests:
        raise SystemExit("no registered tests in %s" % path)
    seen = set()
    for t in tests:
        for k in ("id", "family", "params", "universe", "forward_start",
                  "registered_at", "gate"):
            if not t.get(k):
                raise SystemExit("test %s missing %s" % (t.get("id"), k))
        if t["id"] in seen:
            raise SystemExit("duplicate test id %s" % t["id"])
        seen.add(t["id"])
        if t["family"] != "z_fade":
            raise SystemExit("test %s: family %s is not implemented here"
                             % (t["id"], t["family"]))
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
        return {"side": "LONG" if pos > 0 else "SHORT",
                "entry_ts": str(df.index[entry_i].date()),
                "entry_px": round(float(close.iloc[entry_i]), 6),
                "z_last": round(float(z.iloc[-1]), 2)}
    return None


def measure(test, cache, trials):
    lb = int(test["params"]["lookback"])
    th = float(test["params"]["threshold"])
    cost = float(test.get("cost_bps_rt") or 3.0)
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
    if n == 0:
        verdict = "INSUFFICIENT_N (0/%d closed forward trades)" % g["min_n"]
    elif n < g["min_n"]:
        verdict = "INSUFFICIENT_N (%d/%d closed forward trades)" % (n, g["min_n"])
    else:
        fails = []
        if (mean or 0) <= float(g.get("net_gt", 0)):
            fails.append("net %+.3f%% is not above cost" % (mean or 0))
        if (t or 0) < t_min:
            fails.append("t %s < %.2f" % (t, t_min))
        if (pf or 0) < float(g["pf_min"]):
            fails.append("PF %s < %.2f" % (pf, g["pf_min"]))
        verdict = ("FORWARD_FAILED: " + "; ".join(fails) if fails else
                   "FORWARD_GATE_PASSED (paper only - a human must review before capital)")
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


def publish(entries):
    """Upsert the closed forward trades into MySQL under agent `prereg`."""
    import strategy_hub as hub
    recs = []
    for test, x, i in entries:
        s = {"agent": "prereg", "id": test["id"],
             "name": "prereg %s %s/%s" % (test["family"],
                                          test["params"].get("lookback"),
                                          test["params"].get("threshold"))}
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

    trials = max(1, len(tests))
    out = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "schema": "strategy-hub-prereg-forward/v1",
           "registered_at": d.get("registered_at"),
           "data": {"source": "yfinance daily bars (via hub_variation_lab.fetch)",
                    "cache": args.cache,
                    "note": "only entries strictly after each test's forward_start are counted"},
           "tests": [], "caveats": []}
    entries = []
    for t in tests:
        r = measure(t, args.cache, trials)
        trades = r.pop("trades")
        for i, x in enumerate(trades):
            entries.append((r, x, i))
        out["tests"].append(r)
        print("%s %s: n=%d open=%d mean=%s t=%s PF=%s -> %s"
              % (r["id"], r["family"], r["n"], len(r["open_positions"]),
                 r["mean_net_pct"], r["t"], r["pf"], r["verdict"]))
        for e in r["errors"]:
            print("   FETCH FAILED", e)
    out["caveats"] = [
        "This is the only out-of-sample read on the page: the rule, the universe and the gate were filed before the first forward bar.",
        "An empty row is not a negative result. %d closed forward trades are needed before the gate can say anything; a new position that is open now contributes nothing to any number." % tests[0]["gate"]["min_n"],
        "Two tests of one family: the t gate is Bonferroni-corrected for the pair (%.2f), and at most one may be promoted." % max(float(tests[0]["gate"]["t_min"]), bonferroni_t(trials)),
        "Daily-bar bars from yfinance, 3 bps round-trip. This is a re-implementation, not the original HERMES-02 engine.",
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
