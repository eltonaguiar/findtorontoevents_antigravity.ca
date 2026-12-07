#!/usr/bin/env python3
"""Audit the repo's other survivor lists for overlap-inflated t-stats.

The frontier loop (`tools/strategy_frontier_loop.py`) counts evidence in
entry-month clusters, because a rule that opens a new position before the
previous one closes does not produce n independent trades. Every other survivor
list in the repo was written before that rule existed, so this tool re-scores
them the same way wherever the per-trade rows are on disk.

An artifact is only re-scorable if it stores trades with `entry_ts` and
`net_pct`. Summary-only lists are reported as UNVERIFIABLE rather than assumed
clean -- that is the honest answer, not a pass.

    python3 tools/audit_survivor_overlap.py            # write report + JSON
    python3 tools/audit_survivor_overlap.py --json     # print JSON only

PAPER ONLY. This tool never writes to the artifacts it audits.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_MD = os.path.join(ROOT, "reports", "survivor_overlap_audit_2026-12-07.md")
OUT_JSON = os.path.join(ROOT, "reports", "survivor_overlap_audit_2026-12-07.json")

# Explicit paths: no broad globs, no worktree copies (AGENTS.md). A survivor list
# that is not in this table is not audited, and the report says so.
ARTIFACTS = [
    {"path": "reports/ta_sweep/results.json", "kind": "cells_with_trades",
     "label": "TA candle sweep (153 cells, 25 survivors)",
     "bar": "IS t>=2, OOS t>=2, OOS n>=20, pooled n>=40 (tools/ta_candle_sweep.py)"},
    {"path": ".bench_scratch/challenge_20261205/data/all_trades.json", "kind": "flat_trades",
     "label": "Strategy challenge 2026-12-05 (all_trades)",
     "bar": "strategy-level ranking; clustered t reported against t>=2"},
    {"path": "research/hermes_edge_lab/lab_final_stats.json", "kind": "already_clustered",
     "label": "Hermes edge lab final stats",
     "bar": "already reports t_iid and t_clustered"},
    {"path": "docs/strategy_hub/submissions", "kind": "hub_submissions",
     "label": "Strategy hub submissions (all agents)",
     "bar": "per-record evidence.t, no per-trade ledger in most records"},
    {"path": "stabilization/validated_winners.json", "kind": "summary_only",
     "label": "stabilization/validated_winners.json (10 winners)",
     "bar": "binomial p-value on trade count; no per-trade rows stored"},
]


def _mean(xs):
    return sum(xs) / len(xs)


def _raw_t(xs):
    n = len(xs)
    if n < 3:
        return None
    m = _mean(xs)
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    if var <= 0:
        return None
    return m / math.sqrt(var / n)


def _clusters(trades):
    groups = {}
    for t in trades:
        ts = str(t.get("entry_ts") or "")
        if len(ts) < 7:
            continue
        val = t.get("net_pct")
        if val is None:
            continue
        groups.setdefault(ts[:7], []).append(float(val))
    return groups


def _clustered_t(trades, min_clusters=6):
    groups = _clusters(trades)
    means = [_mean(v) for v in groups.values()]
    k = len(means)
    if k < min_clusters:
        return None, k
    m = _mean(means)
    var = sum((x - m) ** 2 for x in means) / (k - 1)
    if var <= 0:
        return None, k
    return m / math.sqrt(var / k), k


def _design_effect(t_raw, t_cl):
    if not t_raw or not t_cl or t_cl == 0:
        return None
    return round((t_raw / t_cl) ** 2, 2)


def _trade_summary(trades):
    vals = [float(t["net_pct"]) for t in trades
            if t.get("net_pct") is not None and not (t.get("failed"))]
    t_raw = _raw_t(vals)
    t_cl, k = _clustered_t(trades)
    return {"n": len(vals), "t_raw": round(t_raw, 2) if t_raw is not None else None,
            "t_clustered": round(t_cl, 2) if t_cl is not None else None,
            "clusters": k, "design_effect": _design_effect(t_raw, t_cl)}


def _verdict(rec, bar=2.0):
    if rec["t_clustered"] is None:
        return "UNVERIFIABLE (<6 entry-month clusters)"
    if rec["t_raw"] is None:
        return "UNVERIFIABLE (no trade variance)"
    if rec["t_raw"] >= bar and rec["t_clustered"] < bar:
        return "DIES_ON_CLUSTERING"
    if rec["t_raw"] >= bar:
        return "SURVIVES_BOTH"
    return "BELOW_BAR_BOTH"


def audit_cells_with_trades(doc):
    cells = doc.get("results") or doc.get("cells") or []
    rows, survivors = [], []
    for c in cells:
        trades = c.get("trades") or []
        if not c.get("survivor") and not trades:
            continue
        rec = _trade_summary(trades)
        is_trades = [t for t in trades
                     if str(t.get("entry_ts") or "") <= "2018-12-31"]
        oos_trades = [t for t in trades
                      if str(t.get("entry_ts") or "") >= "2019-01-01"]
        is_cl, is_k = _clustered_t(is_trades)
        oos_cl, oos_k = _clustered_t(oos_trades)
        rec.update({"rule": c.get("rule"), "class": c.get("class"),
                    "hold": c.get("hold"), "stored_t": c.get("t"),
                    "stored_survivor": bool(c.get("survivor")),
                    "oos_n": len(oos_trades),
                    "is_t_clustered": round(is_cl, 2) if is_cl is not None else None,
                    "is_clusters": is_k,
                    "oos_t_clustered": round(oos_cl, 2) if oos_cl is not None else None,
                    "oos_clusters": oos_k})
        # The sweep's own bar, restated on clusters: pooled n>=40, OOS n>=20,
        # IS t>=2, OOS t>=2 -- with both t legs clustered.
        rec["clears_clustered_bar"] = bool(
            rec["n"] >= 40 and rec["oos_n"] >= 20
            and rec["is_t_clustered"] is not None and rec["is_t_clustered"] >= 2
            and rec["oos_t_clustered"] is not None and rec["oos_t_clustered"] >= 2)
        rec["verdict"] = _verdict(rec)
        rows.append(rec)
        if c.get("survivor"):
            survivors.append(rec)
    kept = [r for r in survivors if r["clears_clustered_bar"]]
    return {"kind": "cells_with_trades", "cells_scored": len(rows),
            "survivors_audited": len(survivors),
            "survivors_still_clear": len(kept),
            "survivors_die": len(survivors) - len(kept),
            "rows": survivors}


def audit_flat_trades(trades):
    groups = {}
    for t in trades:
        sid = t.get("strategy_id") or t.get("strategy")
        if not sid:
            continue
        groups.setdefault(sid, []).append(t)
    rows = []
    for sid, ts in sorted(groups.items()):
        rec = _trade_summary(ts)
        rec["strategy_id"] = sid
        rec["verdict"] = _verdict(rec)
        rows.append(rec)
    n = len(rows)
    return {"kind": "flat_trades", "strategies": n,
            "dies_on_clustering": sum(1 for r in rows if r["verdict"] == "DIES_ON_CLUSTERING"),
            "survives_both": sum(1 for r in rows if r["verdict"] == "SURVIVES_BOTH"),
            "rows": rows}


def audit_already_clustered(doc):
    rows = []
    for key, v in doc.items():
        if not isinstance(v, dict):
            continue
        ti, tc = v.get("t_iid"), v.get("t_clustered")
        if ti is None and tc is None:
            continue
        rows.append({"id": key, "tag": v.get("tag"), "n": v.get("n"),
                     "t_iid": ti, "t_clustered": tc, "clusters": v.get("n_clusters"),
                     "design_effect": v.get("design_effect"),
                     "drops_below_2": bool(ti is not None and tc is not None
                                           and ti >= 2 and tc < 2)})
    return {"kind": "already_clustered", "rows": rows,
            "drops_below_2": sum(1 for r in rows if r["drops_below_2"])}


def audit_hub_submissions(dirpath):
    rows, no_ledger = [], 0
    for name in sorted(os.listdir(dirpath)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(dirpath, name)
        try:
            d = json.load(open(path))
        except Exception:
            continue
        for s in d.get("strategies") or []:
            ev = s.get("evidence") or {}
            t = ev.get("t")
            if t is None:
                continue
            has_ledger = bool(s.get("trades") or s.get("ledger") or ev.get("trades"))
            if not has_ledger:
                no_ledger += 1
            rows.append({"file": name, "id": s.get("id"), "n": ev.get("n"), "t": t,
                         "status": s.get("status"), "has_ledger": has_ledger})
    return {"kind": "hub_submissions", "records_with_t": len(rows),
            "records_without_ledger": no_ledger,
            "survivor_status_without_ledger":
                sum(1 for r in rows if r["status"] in ("CANDIDATE", "FORWARD", "PROVEN")
                    and not r["has_ledger"])}


def audit_summary_only(path):
    d = json.load(open(os.path.join(ROOT, path)))
    survivors = d.get("survivors") or {}
    rows = []
    if isinstance(survivors, dict):
        for k, v in survivors.items():
            rows.append({"id": k, "n": v.get("total_trades"),
                         "p_value": v.get("p_value"),
                         "sharpe": v.get("sharpe"),
                         "t": v.get("t"),
                         "method": "binomial p on trade count"})
    return {"kind": "summary_only", "survivors": len(rows),
            "recoverable": 0,
            "verdict": "UNVERIFIABLE: no per-trade rows stored, so no clustered t "
                       "can be computed; the p-value is binomial over trades and "
                       "inherits the same overlap assumption"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    out = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "artifacts": []}
    for spec in ARTIFACTS:
        path = os.path.join(ROOT, spec["path"])
        entry = {"label": spec["label"], "path": spec["path"], "bar": spec["bar"],
                 "kind": spec["kind"]}
        if not os.path.exists(path):
            entry["status"] = "MISSING"
            out["artifacts"].append(entry)
            continue
        try:
            if spec["kind"] == "cells_with_trades":
                res = audit_cells_with_trades(json.load(open(path)))
            elif spec["kind"] == "flat_trades":
                res = audit_flat_trades(json.load(open(path)))
            elif spec["kind"] == "already_clustered":
                res = audit_already_clustered(json.load(open(path)))
            elif spec["kind"] == "hub_submissions":
                res = audit_hub_submissions(path)
            elif spec["kind"] == "summary_only":
                res = audit_summary_only(spec["path"])
            else:
                raise ValueError(spec["kind"])
            entry["status"] = "AUDITED"
            entry.update(res)
        except Exception as e:  # a broken artifact must not hide the others
            entry["status"] = "ERROR"
            entry["error"] = "%s: %s" % (type(e).__name__, e)
        out["artifacts"].append(entry)

    if a.json:
        print(json.dumps(out, indent=1))
        return 0

    lines = ["# Survivor-list overlap audit", "",
             "Generated %s UTC by `tools/audit_survivor_overlap.py`." % out["generated_at"], "",
             "Re-scores every survivor list that stores per-trade rows under the",
             "entry-month clustering rule (`_clustered_t` in",
             "`tools/strategy_frontier_loop.py`). A list with no per-trade rows is",
             "reported as unverifiable, not as clean.", ""]
    for e in out["artifacts"]:
        lines += ["## %s" % e["label"], "",
                  "`%s` — %s" % (e["path"], e["status"]), "",
                  "Bar: %s" % e["bar"], ""]
        if e["status"] == "MISSING":
            lines += ["File is not present on this checkout; nothing to re-score.", ""]
            continue
        if e["status"] == "ERROR":
            lines += ["Could not parse: `%s`" % e["error"], ""]
            continue
        if e["kind"] == "cells_with_trades":
            lines += ["| survivors audited | still clear clustered bar | die on clustering |",
                      "|---|---|---|",
                      "| %d | **%d** | %d |"
                      % (e["survivors_audited"], e["survivors_still_clear"],
                         e["survivors_die"]), ""]
            if e["rows"]:
                lines += ["| rule | class | n | OOS n | stored t | pooled t_cl | OOS t_cl | clusters (OOS) | clears |",
                          "|---|---|---|---|---|---|---|---|---|"]
                for r in e["rows"]:
                    lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                        r["rule"], r["class"], r["n"], r["oos_n"], r["stored_t"],
                        r["t_clustered"], r["oos_t_clustered"], r["oos_clusters"],
                        "YES" if r["clears_clustered_bar"] else "no"))
                lines.append("")
        elif e["kind"] == "flat_trades":
            lines += ["| strategies | die on clustering | survive both |",
                      "|---|---|---|",
                      "| %d | %d | %d |" % (e["strategies"], e["dies_on_clustering"],
                                            e["survives_both"]), ""]
            bad = [r for r in e["rows"] if r["verdict"] == "DIES_ON_CLUSTERING"]
            if bad:
                lines += ["Dropped below t=2 once entry months are the unit:", ""]
                lines += ["- `%s` n=%s raw t=%s clustered t=%s (%s clusters, design effect %s)"
                          % (r["strategy_id"], r["n"], r["t_raw"], r["t_clustered"],
                             r["clusters"], r["design_effect"]) for r in bad]
                lines.append("")
        elif e["kind"] == "already_clustered":
            lines += ["%d rows report both t_iid and t_clustered; **%d** would fall "
                      "below t=2 under the clustered statistic." % (len(e["rows"]),
                                                                    e["drops_below_2"]), ""]
            lines += ["| id | n | t_iid | t_clustered | clusters | design effect |",
                      "|---|---|---|---|---|---|"]
            for r in e["rows"]:
                lines.append("| `%s` | %s | %s | %s | %s | %s |" % (
                    r["id"], r["n"], r["t_iid"], r["t_clustered"], r["clusters"],
                    r["design_effect"]))
            lines.append("")
        elif e["kind"] == "hub_submissions":
            lines += ["%d strategy records carry an `evidence.t`; **%d have no per-trade "
                      "ledger**, so their t cannot be clustered or re-checked. %d of those "
                      "carry a status a reader could mistake for evidence."
                      % (e["records_with_t"], e["records_without_ledger"],
                         e["survivor_status_without_ledger"]), ""]
        elif e["kind"] == "summary_only":
            lines += [e["verdict"], ""]
            lines += ["%d listed survivors, none with stored trades." % e["survivors"], ""]

    with open(OUT_MD, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(OUT_JSON, "w") as fh:
        json.dump(out, fh, indent=1)
    print("\n".join(lines))
    print("wrote %s and %s" % (OUT_MD, OUT_JSON))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
