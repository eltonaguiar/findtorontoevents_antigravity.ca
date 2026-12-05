#!/usr/bin/env python3
"""leaders.py — re-derive the hub's per-class leaderboard from the trade log.

Read-only, and it reads the FROZEN copy under snapshot/ (see snapshot.py), not
the live docs/strategy_hub/, because the hub regenerates every few minutes.

Uses hub_pick_audit's duplicate key (DUP_FIELDS) so de-duplicated numbers match
what hub_pick_audit prints, and joins asset_class from strategies_hub.json.
cross_check_audit() compares the RAW (duplicate-inclusive) class aggregate
against audit_summary.json's recomputed block, which is also duplicate-inclusive
— that is the like-for-like check; the de-duplicated numbers are our own view.
"""
from __future__ import annotations

import csv
import json

import snapshot
from stats import split_half, top_symbol_share, trade_stats

# Copied from tools/hub_pick_audit.py:DUP_FIELDS — outcome-bearing fields only.
DUP_FIELDS = ("row_id", "symbol", "entry_utc", "exit_utc", "side",
              "gross_pct", "net_pct", "exit_reason", "hold_days")


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load_rows():
    with open(snapshot.path("trade_log.csv"), newline="") as fh:
        raw = list(csv.DictReader(fh))
    hub = json.load(open(snapshot.path("strategies_hub.json")))
    cls_of = {s["id"]: s.get("asset_class") for s in hub["strategies"]}
    rows = []
    for r in raw:
        rows.append({
            "row_id": r["row_id"],
            "class": cls_of.get(r["row_id"], "?"),
            "symbol": r.get("symbol") or "",
            "entry_date": (r.get("entry_utc") or "")[:10],
            "net_pct": _f(r.get("net_pct")),
            "cost_bps_rt": _f(r.get("cost_bps_rt")),
            "dup_key": tuple(r.get(k) or "" for k in DUP_FIELDS),
        })
    return rows, hub


def dedupe(rows):
    """Keep the first record of each duplicate group; return (kept, n_dups)."""
    seen = set()
    kept, dups = [], 0
    for r in rows:
        if r["dup_key"] in seen:
            dups += 1
            continue
        seen.add(r["dup_key"])
        kept.append(r)
    return kept, dups


def per_row_table():
    rows, hub = load_rows()
    kept, total_dups = dedupe(rows)
    all_by_row, kept_by_row = {}, {}
    for r in rows:
        all_by_row.setdefault(r["row_id"], []).append(r)
    for r in kept:
        kept_by_row.setdefault(r["row_id"], []).append(r)

    table = {}
    for rid, trades in kept_by_row.items():
        st = trade_stats(trades)
        dated = [t["entry_date"] for t in trades if t["entry_date"]]
        table[rid] = {
            "id": rid,
            "class": trades[0]["class"],
            "symbols": sorted({t["symbol"] for t in trades if t["symbol"]}),
            "n_symbols": len({t["symbol"] for t in trades if t["symbol"]}),
            "first_entry": min(dated) if dated else None,
            "last_entry": max(dated) if dated else None,
            "cost_bps_rt": sorted({t["cost_bps_rt"] for t in trades
                                   if t["cost_bps_rt"] is not None}),
            "n": st["n"],
            "dups_removed": len(all_by_row[rid]) - len(trades),
            "stats": st,
            "split_half": split_half(trades),
            "top_symbol_month_share_pct": top_symbol_share(trades),
        }
    meta = {
        "manifest": snapshot.manifest(),
        "csv_trades": len(rows),
        "dup_records": total_dups,
        "hub_generated_at": hub.get("generated_at"),
        "hub_closed_trade_count": hub.get("closed_trade_count"),
    }
    return table, meta


def class_rollup():
    """Per-class pooled aggregates, raw (dups in) and de-duplicated."""
    rows, _ = load_rows()
    kept, _ = dedupe(rows)
    out = {}
    for label, pool in (("raw", rows), ("dedup", kept)):
        for r in pool:
            if r["net_pct"] is None:
                continue
            agg = out.setdefault(r["class"], {"raw": [], "dedup": []})
            agg[label].append({"net_pct": r["net_pct"],
                               "entry_date": r["entry_date"],
                               "symbol": r["symbol"]})
    for cls, agg in out.items():
        for label in ("raw", "dedup"):
            tl = agg[label]
            agg[label + "_stats"] = trade_stats(tl)
            agg[label + "_split"] = split_half(tl)
            agg[label + "_symbols"] = sorted({t["symbol"] for t in tl if t["symbol"]})
    return out


def cross_check_audit():
    """Compare our RAW class aggregates against audit_summary recomputed."""
    audit = json.load(open(snapshot.path("audit_summary.json")))
    ours = class_rollup()
    problems = []
    for cls, ref in audit["class_rollup"].items():
        rc = ref["recomputed"]
        if not rc.get("n"):
            continue
        mine = ours.get(cls, {}).get("raw_stats", {})
        for key in ("n", "mean_net_pct", "t_clustered"):
            mv, rv = mine.get(key), rc.get(key)
            if mv is None or rv is None:
                if mv != rv:
                    problems.append("%s.%s mine=%s audit=%s" % (cls, key, mv, rv))
            elif key == "n" and mv != rv:
                problems.append("%s.n %s != %s" % (cls, mv, rv))
            elif key != "n" and abs(mv - rv) > 0.02:
                problems.append("%s.%s %.4f != %.4f" % (cls, key, mv, rv))
    return {"ok": not problems, "problems": problems,
            "audit_generated_at": audit.get("generated_at"),
            "audit_csv_sha256_prefix": (audit.get("csv_sha256") or "")[:16]}


def leaderboard(table, cls, top=5, min_n=40):
    rows = [r for r in table.values() if r["class"] == cls and r["n"] >= min_n]
    rows.sort(key=lambda r: (r["stats"].get("t_clustered") or -99), reverse=True)
    return rows[:top]


if __name__ == "__main__":
    table, meta = per_row_table()
    print(json.dumps({k: v for k, v in meta.items() if k != "manifest"}, indent=1))
    chk = cross_check_audit()
    print("cross-check vs audit_summary (raw/dup-inclusive):",
          "OK" if chk["ok"] else chk)
    roll = class_rollup()
    for cls in ("BOND", "FOREX"):
        raw, dd = roll[cls]["raw_stats"], roll[cls]["dedup_stats"]
        print("%s raw n=%d mean=%.4f t_cl=%.3f | dedup n=%d mean=%.4f t_cl=%.3f "
              "symbols=%s" % (cls, raw["n"], raw["mean_net_pct"],
                              raw["t_clustered"], dd["n"], dd["mean_net_pct"],
                              dd["t_clustered"], roll[cls]["dedup_symbols"]))
    for cls in ("BOND", "FOREX", "ETF", "EQUITY", "FUTURES"):
        print("==== top %s rows (deduped)" % cls)
        for r in leaderboard(table, cls):
            st = r["stats"]
            print("%-16s n=%5d dup=%4d mean=%8.4f t_cl=%6.3f pf=%5.3f wr=%4.1f "
                  "s/m_share=%s %s" %
                  (r["id"], st["n"], r["dups_removed"], st["mean_net_pct"],
                   st["t_clustered"] or 0, st["pf"] or 0, st["win_rate"],
                   r["top_symbol_month_share_pct"], r["symbols"][:6]))
