#!/usr/bin/env python3
"""run_challenge.py — score challengers and hub leaders with the same ruler.

Pipeline, identical for every entry:

  1. de-duplicate  (challengers: symbol/entry/exit/side/gross key. Hub rows use
     the auditor's own DUP_FIELDS key, already applied in leaders.py);
  2. trade_stats   mean net, win rate, PF, clustered t (entry-date clusters);
  3. split_half    median entry-date split, sign stability;
  4. block_bootstrap  seeded calendar-month blocks (seed 20261204, 2000 reps);
  5. top_symbol_month_share  the hub's concentration gate;
  6. 2x cost       same signals re-priced at double the hub's cost;
  7. baselines     BASELINE A same-window hold, BASELINE B calendar buy-and-hold
                   with a paired daily-difference t;
  8. survival_gate the six-part gate from the plan.

Hub leader rows are pushed through the SAME baseline machinery using the
entry_px/exit_px the hub itself recorded in trade_log.csv, so "beats the
leader" is not a comparison of two different accounting conventions.

Read-only. Stdlib only. Writes results.json next to this file.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os

import baselines
import challengers
import leaders
import panel as P
import snapshot
import stats

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results.json")

# Challengers get a duplicate key of their own: the same fill can only be
# produced twice by the same rule on the same symbol and window.
CH_DUP = ("symbol", "entry_date", "exit_date", "side", "gross_pct")


def dedupe_challenger(trades):
    seen, kept, dups = set(), [], 0
    for t in trades:
        k = tuple(str(t.get(f, "")) for f in CH_DUP)
        if k in seen:
            dups += 1
            continue
        seen.add(k)
        kept.append(t)
    return kept, dups


def _base_cost(cls, trades):
    """Round-trip cost used for the 2x test: the row's own recorded cost when
    it has one (hub rows), else the hub cost map (challengers)."""
    costs = sorted({t["cost_bps_rt"] for t in trades
                    if t.get("cost_bps_rt") is not None})
    if costs:
        return costs[len(costs) // 2]
    return challengers.COST.get(cls, 0)


# Above this vol-match leverage multiplier the "same risk" comparison is no
# longer credible: it assumes you can lever an intermittent, thin-sample rule
# 10x-18x and keep the realised vol at the benchmark's. Record the number, but
# do not let it carry a PASS.
MAX_CREDIBLE_LEVERAGE = 5.0


def score(panel, cls, trades, dups_removed=0):
    """Full evidence block for one strategy's trade list.

    PROTOCOL DEVIATION, disclosed: the plan pre-declared the 1x calendar
    buy-and-hold excess as the gate's baseline ruler. After the first run it
    was clear that ruler is structurally impossible for low-exposure rules
    (HERMES-N07 is in the market 17.8% of sessions), so a SECOND ruler was
    added rather than substituted. Both gates are computed and both verdicts
    are printed. The 1x gate stays the primary; the vol-matched gate is
    secondary and additionally requires a credible leverage multiplier.
    """
    st = stats.trade_stats(trades)
    row = {
        "n": st["n"],
        "dups_removed": dups_removed,
        "stats": st,
        "split_half": stats.split_half(trades),
        "bootstrap": stats.block_bootstrap(trades),
        "top_symbol_month_share_pct": stats.top_symbol_share(trades),
    }
    b = row["baselines"] = baselines.evaluate(panel, cls, trades) or {}
    # The gate's "beats class baseline" is BASELINE B (calendar-time hold),
    # because a long-only open->close rule is structurally BASELINE A minus
    # cost: beating A only proves the rule is not unprofitable.
    row["excess_vs_baseline_1x"] = b.get("excess_cagr_pp")
    row["excess_vs_baseline_volmatch"] = b.get("excess_cagr_at_matched_vol_pp")
    lev = b.get("vol_match_leverage")
    row["leverage_credible"] = bool(lev is not None and
                                    lev <= MAX_CREDIBLE_LEVERAGE)
    base_cost = _base_cost(cls, trades)
    c2x = challengers.with_cost(trades, base_cost * 2)
    row["cost_2x"] = {"cost_bps_rt": base_cost * 2,
                      "stats": stats.trade_stats(c2x)}

    # PRIMARY gate - exactly the pre-declared six checks, 1x ruler.
    row["excess_measure"] = "excess_cagr_pp"
    row["excess_vs_baseline"] = row["excess_vs_baseline_1x"]
    checks, ok = stats.survival_gate(row, row["cost_2x"])
    row["gate"] = {"checks": checks, "survives": ok, "ruler": "1x_cagr"}

    # SECONDARY gate - vol-matched ruler, plus a leverage sanity check.
    row["excess_measure"] = "excess_cagr_at_matched_vol_pp"
    row["excess_vs_baseline"] = row["excess_vs_baseline_volmatch"]
    vchecks, vok = stats.survival_gate(row, row["cost_2x"])
    vchecks["leverage_le_%.0fx" % MAX_CREDIBLE_LEVERAGE] = row["leverage_credible"]
    row["gate_volmatch"] = {"checks": vchecks, "survives": vok and
                            row["leverage_credible"], "ruler": "vol_matched_cagr"}
    return row


# ------------------------------------------------------- hub leader pricing --
def _date(s):
    """CSV timestamps are strings; the panel keys everything on datetime.date.

    Normalise once here so hub rows and challenger trades are comparable in
    stats.py (entry-date clusters) and baselines.py (session calendars).
    """
    s = (s or "")[:10]
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def leader_trades(rids):
    """Re-read the frozen CSV and rebuild hub leader trades WITH fills.

    leaders.load_rows() deliberately keeps only the auditor fields; the
    baselines need entry_px/exit_px, which trade_log.csv does carry (23-column
    header, snapshot verified 2026-12-04).
    """
    want = set(rids)
    out = {rid: [] for rid in rids}
    seen = {rid: set() for rid in rids}
    with open(snapshot.path("trade_log.csv"), newline="") as fh:
        for r in csv.DictReader(fh):
            rid = r["row_id"]
            if rid not in want:
                continue
            key = tuple(r.get(k) or "" for k in leaders.DUP_FIELDS)
            if key in seen[rid]:
                continue
            seen[rid].add(key)

            def f(x):
                try:
                    return float(x)
                except (TypeError, ValueError):
                    return None

            out[rid].append({
                "row_id": rid,
                "symbol": r.get("symbol") or "",
                "side": r.get("side") or "LONG",
                "entry_date": _date(r.get("entry_utc")),
                "exit_date": _date(r.get("exit_utc")),
                "gross_pct": f(r.get("gross_pct")),
                "net_pct": f(r.get("net_pct")),
                "cost_bps_rt": f(r.get("cost_bps_rt")),
                "entry_px": f(r.get("entry_px")),
                "exit_px": f(r.get("exit_px")),
                "fill_basis": "hub_recorded",
            })
    return out


def leader_fill_check(panel, trades):
    """Two sanity checks before a hub row is priced on BASELINE A.

    priced_on_panel: does the hub's own entry/exit date exist as a session on
    the hub_scan panel? A row whose dates are not panel sessions cannot be
    compared with a panel buy-and-hold at all, so the count is reported.
    match: do the hub's recorded entry_px/exit_px reproduce its own gross_pct?
    If they do not, BASELINE A for that row is meaningless.
    """
    ok, bad, n, on_panel = 0, 0, 0, 0
    for t in trades:
        try:
            ser = panel.get(t["symbol"]) if t["symbol"] else None
        except (FileNotFoundError, ValueError):
            ser = None
        if ser is not None and t["entry_date"] in ser.ix and t["exit_date"] in ser.ix:
            on_panel += 1
        if not t["entry_px"] or not t["exit_px"] or t["gross_pct"] is None:
            continue
        px = (t["exit_px"] / t["entry_px"] - 1.0) * 100.0
        if t["side"] == "SHORT":
            px = -px
        n += 1
        if abs(px - t["gross_pct"]) <= 0.05:
            ok += 1
        else:
            bad += 1
    return {"priced": n, "match": ok, "mismatch": bad,
            "match_pct": round(100.0 * ok / n, 1) if n else None,
            "dates_on_panel": on_panel, "n_trades": len(trades)}


def main():
    panel = P.Panel()

    # ---- anchors ----------------------------------------------------------
    table, meta = leaders.per_row_table()
    chk = leaders.cross_check_audit()
    roll = leaders.class_rollup()

    # ---- leaders ----------------------------------------------------------
    leader_rows = {}
    for cls in sorted({r["class"] for r in table.values() if r["class"]}):
        lb = leaders.leaderboard(table, cls, top=5, min_n=40)
        if lb:
            leader_rows[cls] = lb
    scored_leaders = {}
    fills = leader_trades({r["id"] for lb in leader_rows.values() for r in lb})
    for cls, lb in leader_rows.items():
        for r in lb:
            trades = fills[r["id"]]
            sc = score(panel, cls, trades)
            sc["fill_check"] = leader_fill_check(panel, trades)
            scored_leaders[r["id"]] = {"class": cls, "meta": r, "score": sc}

    # ---- challengers ------------------------------------------------------
    results = challengers.run_all(panel)
    scored_challengers = {}
    for cid, res in results.items():
        cls = res["meta"]["cls"]
        kept, dups = dedupe_challenger(res["trades"])
        sc = score(panel, cls, kept, dups_removed=dups)
        # Compare against the whole class top-5, not one number. "Beats the
        # leaders" has to survive three different rulers at once, because any
        # single ruler can be gamed: clustered t (statistical strength),
        # vol-matched excess CAGR (does it beat hold when levered to the same
        # risk) and Sharpe (risk-adjusted return).
        lb = leader_rows.get(cls, [])
        ref = None
        if lb:
            scored = [scored_leaders[r["id"]]["score"] for r in lb]
            best_t = max(scored, key=lambda s: s["stats"]["t_clustered"] or -99)
            best_v = max(scored, key=lambda s: s["baselines"].get(
                "excess_cagr_at_matched_vol_pp")
                if s["baselines"].get("excess_cagr_at_matched_vol_pp")
                is not None else -99)
            best_1x = max(scored, key=lambda s: s["baselines"].get(
                "excess_cagr_pp") if s["baselines"].get("excess_cagr_pp")
                is not None else -99)
            st = sc["stats"]
            ct = st["t_clustered"] or 0
            cv = sc["baselines"].get("excess_cagr_at_matched_vol_pp")
            c1 = sc["baselines"].get("excess_cagr_pp")
            cs = sc["baselines"].get("strategy_sharpe")
            ref = {
                "n_leaders": len(lb),
                "leader_ids": [r["id"] for r in lb],
                "best_leader_id_by_t": next(
                    r["id"] for r in lb
                    if scored_leaders[r["id"]]["score"] is best_t),
                "leader_t_clustered": best_t["stats"]["t_clustered"],
                "leader_mean_net_pct": best_t["stats"]["mean_net_pct"],
                "leader_top_symbol_share_pct": best_t["top_symbol_month_share_pct"],
                "leader_best_vol_match_excess_pp": best_v["baselines"].get(
                    "excess_cagr_at_matched_vol_pp"),
                "leader_best_1x_excess_pp": best_1x["baselines"].get(
                    "excess_cagr_pp"),
                "leader_best_sharpe": max(
                    (s["baselines"].get("strategy_sharpe") or -99)
                    for s in scored),
                "challenger_minus_leader_t": round(
                    ct - (best_t["stats"]["t_clustered"] or 0), 3),
                "challenger_minus_leader_1x_excess_pp": (
                    None if c1 is None or best_1x["baselines"].get(
                        "excess_cagr_pp") is None
                    else round(c1 - best_1x["baselines"]["excess_cagr_pp"], 2)),
            }
            ref["beats_leaders_on_t"] = bool(st["n"] >= 40 and ct >
                                             (best_t["stats"]["t_clustered"] or 0))
            ref["beats_leaders_on_vol_matched_excess"] = bool(
                st["n"] >= 40 and cv is not None and
                cv > (best_v["baselines"].get("excess_cagr_at_matched_vol_pp")
                      if best_v["baselines"].get(
                          "excess_cagr_at_matched_vol_pp") is not None else -99))
            ref["beats_leaders_on_1x_excess"] = bool(
                st["n"] >= 40 and c1 is not None and
                c1 > (best_1x["baselines"].get("excess_cagr_pp")
                      if best_1x["baselines"].get("excess_cagr_pp")
                      is not None else -99))
            ref["beats_leaders_on_sharpe"] = bool(
                st["n"] >= 40 and cs is not None and
                cs > ref["leader_best_sharpe"])
            ref["beats_all_leaders_on_all_three"] = bool(
                ref["beats_leaders_on_t"] and
                ref["beats_leaders_on_vol_matched_excess"] and
                ref["beats_leaders_on_sharpe"])
            ref["beats_all_leaders_on_all_four"] = bool(
                ref["beats_all_leaders_on_all_three"] and
                ref["beats_leaders_on_1x_excess"])
        scored_challengers[cid] = {"meta": res["meta"], "vs_leader": ref,
                                   "score": sc}

    payload = {
        "anchors": {
            "taken_at": meta["manifest"].get("taken_at"),
            "hub_generated_at": meta["hub_generated_at"],
            "hub_closed_trade_count": meta["hub_closed_trade_count"],
            "csv_trades": meta["csv_trades"],
            "dup_records": meta["dup_records"],
            "manifest": meta["manifest"],
            "audit_generated_at": chk["audit_generated_at"],
            "audit_csv_sha256_prefix": chk["audit_csv_sha256_prefix"],
            "panel_mtimes": panel.mtimes,
        },
        "audit_cross_check": chk,
        "class_rollup": roll,
        "leaders": leader_rows,
        "leader_scores": scored_leaders,
        "challengers": scored_challengers,
        "descriptive": {
            "overnight_intraday_spy": challengers.overnight_intraday_decomp(panel),
            "sector_rotation": challengers.sector_rotation_proxy(panel),
        },
    }
    with open(OUT, "w") as fh:
        json.dump(payload, fh, indent=1, sort_keys=True, default=str)

    # ---- console table ----------------------------------------------------
    print("audit cross-check vs audit_summary (raw):",
          "OK" if chk["ok"] else chk["problems"])
    print("\n== challengers ==")
    print("%-6s %-36s %-9s %6s %8s %7s %5s %5s %7s %7s %8s %8s %6s %7s %5s %5s" %
          ("id", "name", "class", "n", "mean%", "t_cl", "spl", "boo",
           "shrp", "bshrp", "exc1xpp", "exvmlpp", "lev", "lead_t",
           "G1x", "Gvm"))
    for cid in sorted(scored_challengers):
        c = scored_challengers[cid]
        m, s, st = c["meta"], c["score"], c["score"]["stats"]
        b, vl = s["baselines"], c["vs_leader"] or {}
        sh, bs = s["split_half"], s["bootstrap"]
        print("%-6s %-36s %-9s %6d %8.4f %7s %5s %5s %7s %7s %8s %8s %6s %7s %5s %5s" % (
            m["id"], m["name"], m["cls"], st["n"], st["mean_net_pct"],
            _s(st["t_clustered"]),
            "Y" if sh and sh["sign_stable"] else "n",
            "Y" if bs and bs["lo"] > 0 else ("n" if bs else "--"),
            _s(b.get("strategy_sharpe")), _s(b.get("baseline_sharpe")),
            _s(s["excess_vs_baseline_1x"]), _s(s["excess_vs_baseline_volmatch"]),
            _s(b.get("vol_match_leverage")),
            _s(vl.get("leader_t_clustered")),
            "PASS" if s["gate"]["survives"] else "fail",
            "PASS" if s["gate_volmatch"]["survives"] else "fail"))

    print("\n== hub leaders vs the same baseline ==")
    print("%-14s %-9s %6s %8s %7s %6s %7s %7s %8s %8s" %
          ("id", "class", "n", "mean%", "t_cl", "tim%", "shrp", "bshrp",
           "exc1xpp", "exvmlpp"))
    for rid in sorted(scored_leaders):
        e = scored_leaders[rid]
        st, b = e["score"]["stats"], e["score"]["baselines"]
        print("%-14s %-9s %6d %8.4f %7s %6s %7s %7s %8s %8s" % (
            rid, e["class"], st["n"], st["mean_net_pct"],
            _s(st["t_clustered"]), _s(b.get("time_in_market_pct")),
            _s(b.get("strategy_sharpe")), _s(b.get("baseline_sharpe")),
            _s(b.get("excess_cagr_pp")), _s(b.get("excess_cagr_at_matched_vol_pp"))))
    print("\n== gate detail: PRIMARY (1x ruler) | SECONDARY (vol-matched + leverage) ==")
    for cid in sorted(scored_challengers):
        c = scored_challengers[cid]
        g1 = c["score"]["gate"]["checks"]
        g2 = c["score"]["gate_volmatch"]["checks"]
        vl = c["vs_leader"] or {}
        f1 = [k for k, v in g1.items() if not v]
        f2 = [k for k, v in g2.items() if not v]
        print("%-6s 1x:%-5s %-42s vm:%-5s %-42s beatsLeaderT=%s all3=%s" % (
            cid,
            "PASS" if not f1 else "fail",
            ", ".join(f1) or "all six checks pass",
            "PASS" if not f2 else "fail",
            ", ".join(f2) or "all seven checks pass",
            vl.get("beats_leaders_on_t"),
            vl.get("beats_all_leaders_on_all_three")))
    print("\n== challenger vs class leaders (three rulers) ==")
    print("%-6s %-9s %6s %8s %8s %8s %8s %8s %8s %8s %5s %5s %5s %5s" % (
        "id", "class", "n", "c_t", "ldr_t", "c_exc1x", "ldr_exc1x",
        "c_vml", "ldr_vml", "c_shrp", "ldr_sh", "T", "V", "S"))
    for cid in sorted(scored_challengers):
        c = scored_challengers[cid]
        s, b, vl = c["score"], c["score"]["baselines"], c["vs_leader"] or {}
        print("%-6s %-9s %6d %8s %8s %8s %8s %8s %8s %8s %8s %5s %5s %5s" % (
            c["meta"]["id"], c["meta"]["cls"], s["stats"]["n"],
            _s(s["stats"]["t_clustered"]), _s(vl.get("leader_t_clustered")),
            _s(b.get("excess_cagr_pp")), _s(vl.get("leader_best_1x_excess_pp")),
            _s(b.get("excess_cagr_at_matched_vol_pp")),
            _s(vl.get("leader_best_vol_match_excess_pp")),
            _s(b.get("strategy_sharpe")), _s(vl.get("leader_best_sharpe")),
            "Y" if vl.get("beats_leaders_on_t") else "n",
            "Y" if vl.get("beats_leaders_on_vol_matched_excess") else "n",
            "Y" if vl.get("beats_leaders_on_sharpe") else "n"))
    print("\nwrote %s" % OUT)
    return payload


def _s(x):
    if x is None:
        return "--"
    return "%.3f" % x if isinstance(x, float) else str(x)


if __name__ == "__main__":
    main()
