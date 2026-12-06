#!/usr/bin/env python3
"""Read-only grounding report for docs/strategy_hub/strategies_hub.json.

The hub can publish a headline statistic that no admissible ledger supports.
`tools/hub_ledger_export.py` already reconciles published stats against
`docs/strategy_hub/trade_log.csv`; this tool answers the narrower question the
hub integrity gate keeps flagging, and it never mutates anything:

  INV-1  UNGROUNDED_N   n>0 but the row ships no per-trade evidence at all
                        and has zero rows in trade_log.csv. The claim has no
                        grounding anywhere in the repo, so the fix is to demote
                        or re-measure it — never to synthesize trades.
  INV-3  SINGLE_CLUSTER n_clusters==1 but a non-zero t is published. One entry
                        date is one bet: the clustered t is undefined and the
                        published number is the trade-level (iid) t, which
                        overstates significance by ~sqrt(trades per date).
  BLOCK  STATUS_AT_RISK a published CANDIDATE/FORWARD/PROVEN whose only
                        significance support is that inadmissible t.

Exit status is 0 for a report and 2 when --check is given and any class is
non-empty, so it can be armed in CI once the tree is clean.

Usage:
    python3 tools/hub_grounding_check.py
    python3 tools/hub_grounding_check.py --check
    python3 tools/hub_grounding_check.py --json reports/hub_grounding.json
"""
import argparse
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB_JSON = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
TRADE_LOG = os.path.join(ROOT, "docs", "strategy_hub", "trade_log.csv")

PROMOTED = ("CANDIDATE", "FORWARD", "PROVEN")


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f


def ledger_counts(path=TRADE_LOG):
    """row_id -> number of durable ledger rows."""
    counts = {}
    if not os.path.isfile(path):
        return counts
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        for rec in csv.DictReader(f):
            rid = rec.get("row_id") or ""
            counts[rid] = counts.get(rid, 0) + 1
    return counts


def classify(hub_path=HUB_JSON, log_path=TRADE_LOG):
    with open(hub_path, encoding="utf-8") as f:
        payload = json.load(f)
    rows = payload.get("strategies") or []
    counts = ledger_counts(log_path)

    out = {"rows": len(rows), "ungrounded_n": [], "single_cluster": [],
           "status_at_risk": [], "ledger_rows": sum(counts.values())}

    for s in rows:
        ev = s.get("evidence") or {}
        rid = str(s.get("id") or s.get("name") or "?")
        n = _num(ev.get("n")) or 0
        t = _num(ev.get("t"))
        embedded = len(ev.get("trades") or [])
        durable = counts.get(rid, 0)

        if n > 0 and embedded == 0 and durable == 0:
            out["ungrounded_n"].append({
                "id": rid, "agent": s.get("agent"), "n": n,
                "mean_net_pct": ev.get("mean_net_pct"),
                "t": t, "pf": ev.get("pf"), "status": s.get("status"),
                "code_path": s.get("code_path"),
            })

        if ev.get("n_clusters") == 1 and t not in (None, 0.0):
            item = {
                "id": rid, "agent": s.get("agent"), "n": n, "t": t,
                "t_iid": ev.get("t_iid"), "mean_net_pct": ev.get("mean_net_pct"),
                "pf": ev.get("pf"), "status": s.get("status"),
                "durable_ledger_rows": durable,
            }
            out["single_cluster"].append(item)
            if str(s.get("status") or "").upper() in PROMOTED:
                out["status_at_risk"].append(item)

    return out


def render(res):
    lines = []
    lines.append("# Hub grounding report")
    lines.append("")
    lines.append("rows: %d · durable ledger rows: %d"
                 % (res["rows"], res["ledger_rows"]))
    lines.append("")
    lines.append("## INV-1 UNGROUNDED_N — %d rows publish n>0 with no trade evidence"
                 % len(res["ungrounded_n"]))
    lines.append("")
    if res["ungrounded_n"]:
        lines.append("| row_id | agent | n | mean | t | pf | status | code_path |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for r in sorted(res["ungrounded_n"], key=lambda x: -x["n"]):
            lines.append("| %s | %s | %d | %s | %s | %s | %s | `%s` |" % (
                r["id"], r["agent"], r["n"], r["mean_net_pct"], r["t"],
                r["pf"], r["status"], r["code_path"]))
    else:
        lines.append("clean")
    lines.append("")
    lines.append("## INV-3 SINGLE_CLUSTER — %d rows publish t on one entry date"
                 % len(res["single_cluster"]))
    lines.append("")
    if res["single_cluster"]:
        lines.append("| row_id | n | mean | t (iid) | clusters | status | durable rows |")
        lines.append("|---|---|---|---|---|---|---|")
        for r in sorted(res["single_cluster"], key=lambda x: -x["n"]):
            lines.append("| %s | %d | %s | %s | 1 | %s | %d |" % (
                r["id"], r["n"], r["mean_net_pct"], r["t"], r["status"],
                r["durable_ledger_rows"]))
    else:
        lines.append("clean")
    lines.append("")
    lines.append("## STATUS_AT_RISK — %d promoted rows rest on an inadmissible t"
                 % len(res["status_at_risk"]))
    lines.append("")
    if res["status_at_risk"]:
        for r in res["status_at_risk"]:
            lines.append("- **%s** %s: status=%s n=%d mean=%s t(iid)=%s on one cluster"
                         % (r["id"], r["agent"], r["status"], r["n"],
                            r["mean_net_pct"], r["t"]))
    else:
        lines.append("clean")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hub", default=HUB_JSON)
    ap.add_argument("--trade-log", default=TRADE_LOG)
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--check", action="store_true",
                    help="exit 2 if any grounding class is non-empty")
    args = ap.parse_args(argv)

    res = classify(args.hub, args.trade_log)
    print(render(res))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
        print("wrote %s" % args.json_out)

    bad = len(res["ungrounded_n"]) + len(res["single_cluster"])
    if args.check and bad:
        print("CANARY FAILED: %d ungrounded-n + %d single-cluster rows publish "
              "statistics no admissible ledger supports" %
              (len(res["ungrounded_n"]), len(res["single_cluster"])))
        return 2
    if args.check:
        print("CANARY PASSED: every published statistic is grounded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
