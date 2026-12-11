#!/usr/bin/env python3
"""Forward clock for the pre-registered frontier survivors (H-316..H-322).

The registry entries freeze a forward test; this tool resolves it. It runs each
registered spec through the SAME code that produced the search evidence
(`strategy_frontier_loop.run_spec`), keeps only trades that OPENED after the
pre-registration date and had already CLOSED by the as-of date, and scores them
with the frozen gate:

    PASS  n>=24 forward trades, mean>0, raw t>=2.69 AND clustered t>=2.69
    KILL  mean<=0 at n>=24, or clustered t<2.69 at >=24 clusters, or PF<0.8
    UNTESTED  anything underpowered -- never a pass

The pre-registration window is excluded by construction, so this can only ever
see forward evidence. `--simulate-history` exists solely to prove the resolver
produces trades; it is labelled SIMULATION everywhere it appears and must not be
cited as forward evidence.

State: reports/forward/frontier_clock.json (current) and
       reports/forward/frontier_clock_log.jsonl (append-only, one row per run)

    python3 tools/forward_clock_frontier.py
    python3 tools/forward_clock_frontier.py --as-of 2026-12-07

PAPER ONLY.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.strategy_frontier_loop import (  # noqa: E402
    _clustered_bootstrap_ci, _clustered_t, _split, run_spec, stats,
)

REGISTRY = os.path.join(ROOT, "reports", "hypothesis_registry.json")
SURVIVORS = os.path.join(ROOT, "reports", "frontier", "survivors.json")
OUT_DIR = os.path.join(ROOT, "reports", "forward")
PIT_JSON = os.path.join(OUT_DIR, "pit_universe_check.json")
OUT_JSON = os.path.join(OUT_DIR, "frontier_clock.json")
OUT_MD = os.path.join(OUT_DIR, "frontier_clock.md")
OUT_LOG = os.path.join(OUT_DIR, "frontier_clock_log.jsonl")

# Frozen at registration (2026-12-07). A trade must OPEN on or after this date to
# count as forward evidence; the search that found these specs used data before it.
FORWARD_START = "2026-12-08"
FORWARD_START_SIM = "2020-01-01"
GATE_T = 2.69
MIN_TRADES = 24
MIN_CLUSTERS = 24
PF_FLOOR = 0.8


def load_registered():
    """Registry entries that carry a frontier spec id, keyed by spec id."""
    with open(REGISTRY) as fh:
        doc = json.load(fh)
    out = {}
    for e in doc.get("hypotheses") or []:
        sid = e.get("surviving_spec_id")
        if sid:
            out[sid] = e
    return out


def load_specs():
    with open(SURVIVORS) as fh:
        return {r["id"]: r["spec"] for r in json.load(fh)}


def pit_status(spec):
    """Point-in-time universe verdict for a spec, from the separate check.

    The fixed three-name universe was chosen in 2026, so a forward PASS on it is
    not promotable unless the same rule also survives on the names that were
    eligible at each entry date (`tools/pit_universe_check.py`). A single-instrument
    spec has no universe to check and is not blocked by this.
    """
    if spec.get("family") != "xs_momentum":
        return "N/A_SINGLE_INSTRUMENT", True
    key = "lb%s_top%s" % (spec.get("lookback"), spec.get("top_k"))
    if not os.path.exists(PIT_JSON):
        return "MISSING", False
    try:
        with open(PIT_JSON) as fh:
            pit = json.load(fh).get("pit") or {}
    except Exception:
        return "MISSING", False
    verdict = (pit.get(key) or {}).get("verdict")
    if verdict == "HOLDS_ON_PIT_UNIVERSE":
        # Still not clean: the panel holds only symbols that still exist, so
        # delisting bias is untouched. Promotable, but never "clean".
        return "PIT_HOLDS_DELISTING_BIAS_REMAINS", True
    if verdict == "UNIVERSE_DEPENDENT":
        return "UNIVERSE_DEPENDENT", False
    return verdict or "MISSING", False


def forward_trades(spec, start, as_of):
    """Trades that opened on/after `start` and closed on/before `as_of`."""
    try:
        trades = run_spec(spec)
    except Exception as e:  # a broken spec must not take the other clocks down
        return None, "%s: %s" % (type(e).__name__, e)
    keep = [t for t in trades
            if str(t.get("entry_ts") or "") >= start and str(t.get("exit_ts") or "") <= as_of]
    return keep, None


def verdict(rec):
    n = rec["n"]
    if n < MIN_TRADES:
        return "UNTESTED", "only %d of %d forward trades" % (n, MIN_TRADES)
    if rec["mean_net_pct"] is None or rec["mean_net_pct"] <= 0:
        return "KILL", "forward mean net <= 0 at n=%d" % n
    if rec["t_clustered"] is None or rec["clusters"] < MIN_CLUSTERS:
        return "UNTESTED", "%d of %d entry-month clusters" % (rec["clusters"], MIN_CLUSTERS)
    if rec["t_clustered"] < GATE_T:
        return "KILL", "clustered t %.2f < %.2f at %d clusters" % (
            rec["t_clustered"], GATE_T, rec["clusters"])
    if rec["t_raw"] is None or rec["t_raw"] < GATE_T:
        return "KILL", "raw t %s < %.2f" % (rec["t_raw"], GATE_T)
    if rec["pf"] is not None and rec["pf"] < PF_FLOOR:
        return "KILL", "PF %.2f < %.2f" % (rec["pf"], PF_FLOOR)
    return "PASS", "forward gate cleared"


def score(spec, start, as_of):
    trades, err = forward_trades(spec, start, as_of)
    if err:
        return {"error": err, "n": 0, "clusters": 0, "verdict": "ERROR",
                "reason": err}
    so = stats(trades)
    t_cl, k = _clustered_t(trades)
    ci = _clustered_bootstrap_ci(trades)
    rec = {"n": so["n"], "mean_net_pct": so["mean_net_pct"], "t_raw": so["t"],
           "pf": so["pf"], "wr": so["wr"],
           "t_clustered": round(t_cl, 2) if t_cl is not None else None,
           "clusters": k, "clustered_ci95": ci}
    v, why = verdict(rec)
    rec["verdict"], rec["reason"] = v, why
    return rec


def build(as_of, simulate=False):
    start = FORWARD_START_SIM if simulate else FORWARD_START
    reg = load_registered()
    specs = load_specs()
    rows = []
    for sid, entry in sorted(reg.items(), key=lambda kv: kv[1]["id"]):
        spec = specs.get(sid)
        if spec is None:
            rows.append({"hypothesis": entry["id"], "spec_id": sid,
                         "family": entry["family"], "verdict": "MISSING_SPEC",
                         "reason": "spec id not present in reports/frontier/survivors.json"})
            continue
        rec = score(spec, start, as_of)
        uni, promotable = pit_status(spec)
        rec.update({"hypothesis": entry["id"], "spec_id": sid,
                    "family": entry["family"],
                    "universe_check": uni,
                    "promotion_allowed": bool(promotable and rec["verdict"] == "PASS"),
                    "progress": "%d/%d trades, %d/%d clusters"
                                % (rec.get("n") or 0, MIN_TRADES,
                                   rec.get("clusters") or 0, MIN_CLUSTERS)})
        rows.append(rec)
    mode = "SIMULATION (historical replay, NOT forward evidence)" if simulate else "FORWARD"
    return {"as_of": as_of, "forward_start": start, "mode": mode,
            "gate_t": GATE_T, "min_trades": MIN_TRADES,
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "rows": rows}


def render(doc):
    counts = {}
    for r in doc["rows"]:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    lines = ["# Frontier forward clock", "",
             "As of **%s** · mode: **%s** · gate: raw and clustered t ≥ %.2f, "
             "≥%d trades, ≥%d entry-month clusters."
             % (doc["as_of"], doc["mode"], doc["gate_t"], doc["min_trades"],
                MIN_CLUSTERS), "",
             "Counts: " + ", ".join("%d %s" % (v, k) for k, v in sorted(counts.items())),
             "",
             "| hypothesis | family | forward n | mean | raw t | clustered t | clusters | verdict | universe | promotable |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in doc["rows"]:
        lines.append("| %s | `%s` | %s | %s | %s | %s | %s | **%s** — %s | %s | %s |" % (
            r["hypothesis"], r["family"], r.get("n", 0), r.get("mean_net_pct"),
            r.get("t_raw"), r.get("t_clustered"), r.get("clusters"),
            r["verdict"], r.get("reason", ""), r.get("universe_check", "—"),
            "yes" if r.get("promotion_allowed") else "no"))
    lines += ["",
              "The pre-registration window ends at %s; trades that opened before it are "
              "excluded, so this table cannot contain backtest evidence."
              % doc["forward_start"],
              "A PASS is promotable only when `universe` is not `MISSING` or "
              "`UNIVERSE_DEPENDENT`; the PIT check in "
              "`reports/forward/pit_universe_check.md` is what decides that.",
              "", "PAPER ONLY. No capital, no orders."]
    return "\n".join(lines) + "\n"


def _changed(doc, path, ignore=("generated_at",)):
    """True when `doc` differs from the file on disk, ignoring the run timestamp.

    The scheduled tick rewrote these reports every day even when no forward
    trade had appeared, because `generated_at` moved. Writing only on a real
    change keeps the working tree meaningful and is the alternative to having a
    bot auto-commit timestamp noise.
    """
    if not os.path.exists(path):
        return True
    try:
        with open(path) as fh:
            old = json.load(fh)
    except Exception:
        return True
    if not isinstance(old, dict):
        return True
    return _canon(doc, ignore) != _canon(old, ignore)


def _canon(obj, ignore=()):
    """JSON-shaped copy of `obj`: tuples become lists, ignored keys drop out.

    Fresh documents carry tuples (`clustered_ci95`), files carry lists, so a plain
    `==` reports a change on every single run and the gate never fires.
    """
    if isinstance(obj, dict):
        return {k: _canon(v, ignore) for k, v in obj.items() if k not in ignore}
    if isinstance(obj, (list, tuple)):
        return [_canon(v, ignore) for v in obj]
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of", default=str(dt.date.today()))
    ap.add_argument("--simulate-history", action="store_true",
                    help="replay history to prove the resolver works; NOT evidence")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)

    doc = build(a.as_of, simulate=a.simulate_history)
    text = render(doc)
    if a.json:
        print(json.dumps(doc, indent=1))
    else:
        print(text)
    if _changed(doc, OUT_JSON):
        with open(OUT_JSON, "w") as fh:
            json.dump(doc, fh, indent=1)
        with open(OUT_MD, "w") as fh:
            fh.write(text)
    # Append-only log, idempotent on (as_of, mode).
    seen = set()
    if os.path.exists(OUT_LOG):
        with open(OUT_LOG) as fh:
            for line in fh:
                try:
                    old = json.loads(line)
                except Exception:
                    continue
                seen.add((old.get("as_of"), old.get("mode")))
    key = (doc["as_of"], doc["mode"])
    if key not in seen:
        with open(OUT_LOG, "a") as fh:
            fh.write(json.dumps({"as_of": doc["as_of"], "mode": doc["mode"],
                                 "rows": doc["rows"]}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
