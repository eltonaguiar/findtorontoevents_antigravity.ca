#!/usr/bin/env python3
"""hub_pick_audit.py — re-derive every Strategy Hub headline from the durable CSV.

Why this exists: strategies.html shows n / mean / t / PF per row, but the page
never shows the trades those numbers came from, and nothing re-computes them.
This tool closes that loop, read-only:

  * it reads docs/strategy_hub/trade_log.csv (the durable per-trade export that
    tools/strategy_hub.py itself writes) and recomputes, per row, the n, mean,
    trade-level t, entry-date clustered t, PF and win rate;
  * it compares those against what strategies_hub.json DECLARES in
    evidence.{n, mean_net_pct, t, pf, t_iid, t_source};
  * it finds exact duplicate trade records (same symbol/entry/exit/side/net),
    which inflate n and shrink the standard error;
  * it checks whether the entry_px/exit_px on an evidence trade actually
    reproduce that trade's gross_pct — if they do not, the number on the page
    cannot be verified from the numbers beside it;
  * it reports which rows have no code file behind them and which rows cite a
    source_doc that does not exist in this repo.

It writes docs/strategy_hub/audit.html (a second tab: overview, sortable
leaderboard, per-strategy pick drilldown with UTC + ET stamps, data-gap
register, provenance) and docs/strategy_hub/audit_summary.json.

It NEVER writes the hub payload, the CSV, or any submission. PAPER ONLY; no
verdict here promotes a row or places a trade.

  python3 tools/hub_pick_audit.py            # render audit.html + audit_summary.json
  python3 tools/hub_pick_audit.py --check    # findings vs baseline, exit 2 if changed
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(ROOT, "docs", "strategy_hub")
CSV_PATH = os.path.join(HUB, "trade_log.csv")
HUB_JSON = os.path.join(HUB, "strategies_hub.json")
OUT_HTML = os.path.join(HUB, "audit.html")
OUT_JSON = os.path.join(HUB, "audit_summary.json")
BASELINE = os.path.join(HUB, "audit_baseline.json")

# A trade is a duplicate of another in the same row when every outcome-bearing
# field matches. trade_id is excluded on purpose: the two FU-01 records that
# differ only in their index ARE the same trade replayed twice.
DUP_FIELDS = ("row_id", "symbol", "entry_utc", "exit_utc", "side",
              "gross_pct", "net_pct", "exit_reason", "hold_days")

# code_link_audit() in tools/strategy_hub.py uses the same rule; copied rather
# than imported so this tool stays stdlib-only and cannot drag in MySQL.
CODE_EXT = (".py", ".pine", ".sh", ".ipynb")

# The ladder is NOT copied. It is imported from the generator, on purpose: the
# status word on a row is produced by ladder()/ladder_of() in tools/strategy_hub.py,
# so a re-check that re-invented the thresholds would be an opinion, not a check.
# An earlier attempt at this did exactly that and reported 30 disagreements that
# were its own arithmetic. If the import fails, the check is declared unavailable
# rather than guessed at.
try:
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import strategy_hub as _hub                                    # noqa: E402
    LADDER_OF = _hub.ladder_of
    LADDER = _hub.ladder
    LADDER_SRC = "tools/strategy_hub.py:ladder_of()"
    LADDER_IMPORT_ERROR = None
except Exception as _exc:                                          # noqa: BLE001
    LADDER_OF = None
    LADDER = None
    LADDER_SRC = None
    LADDER_IMPORT_ERROR = "%s: %s" % (type(_exc).__name__, _exc)

# The states ladder_of() can return. BLOCKED_ON_DATA / GATE / RETIRED are assigned
# outside the ladder (no pipeline, pre-registered and waiting, stale ledger), so a
# ladder recompute disagrees with those by construction and that is not a finding.
LADDER_STATES = ("PROVEN", "FORWARD", "CANDIDATE", "ACCUMULATING", "OBSERVE",
                 "ELIMINATED")
HUB_MANAGED = ("BLOCKED_ON_DATA", "GATE", "RETIRED")

# A rule whose name says "sweep"/"top" was picked by scoring a grid on the same
# window that now scores it. Not a bug in the arithmetic; it is why the biggest t
# on the board is the least believable number on the board.
SWEEP_WORDS = ("sweep", "mega", "grid", "top3", "top5", "best")
BH_IDS = ("BH-SPY", "BH-QQQ", "BH-GLD", "BH-BTC", "BH-NVDA", "BH-MSFT")


def sweep_winner(r):
    """True when the row's own name/agent says it is the winner of a parameter search."""
    hay = " ".join(str(r.get(k) or "") for k in ("id", "name", "rule", "status_note")).lower()
    return next((w for w in SWEEP_WORDS if w in hay), None)


def linkable(cp):
    cp = str(cp or "")
    if not cp:
        return False
    return os.path.isfile(os.path.join(ROOT, cp)) and cp.endswith(CODE_EXT)


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def _sd(xs):
    n = len(xs)
    if n < 2:
        return None
    mu = sum(xs) / n
    var = sum((x - mu) ** 2 for x in xs) / (n - 1)
    return var ** 0.5


def _tstat(xs):
    if len(xs) < 2:
        return None
    mu = sum(xs) / len(xs)
    sd = _sd(xs)
    return mu / ((sd / len(xs) ** 0.5)) if sd else None


def stats(trades):
    """Recompute the hub ladder inputs from trade records.

    Clustering follows clustered_stats() in tools/strategy_hub.py: cluster on the
    ENTRY DATE only, because six FX pairs opened the same day are one bet.
    """
    nets = [t["net_pct"] for t in trades if t["net_pct"] is not None]
    n = len(nets)
    if not n:
        return {"n": 0}
    by_day = {}
    for t in trades:
        if t["net_pct"] is None:
            continue
        by_day.setdefault(str(t["entry_utc"] or "")[:10], []).append(t["net_pct"])
    day_means = [sum(v) / len(v) for v in by_day.values()]
    wins = [x for x in nets if x > 0]
    gross = sum(x for x in wins)
    loss = -sum(x for x in nets if x <= 0)
    r = {"n": n,
         "mean_net_pct": round(sum(nets) / n, 4),
         "t": _tstat(nets),
         "t_clustered": _tstat(day_means),
         "n_clusters": len(day_means),
         "pf": (gross / loss) if loss > 0 else None,
         "win_rate": round(100.0 * len(wins) / n, 1)}
    for k in ("t", "t_clustered", "pf"):
        if isinstance(r.get(k), float):
            r[k] = round(r[k], 3)
    return r


def halves(trades):
    """Split a row's own history in two on entry date and re-measure each half.

    This is the cheapest real out-of-sample test available without waiting for
    forward bars: if the edge lives only in one half of the window, the row is a
    regime, not a rule. The hub's oos block does a 60/40 split on a different
    pipeline; this one is computed straight from the exported log so a reader can
    reproduce it from the same rows they can scroll through.
    """
    pts = [(str(t["entry_utc"] or "")[:10], t["net_pct"]) for t in trades
           if t["net_pct"] is not None and t["entry_utc"]]
    if len(pts) < 20:
        return None
    pts.sort()
    mid = pts[len(pts) // 2][0]
    first = [n for d, n in pts if d < mid]
    second = [n for d, n in pts if d >= mid]
    if len(first) < 10 or len(second) < 10:
        return None
    a, b = stats([{"net_pct": x, "entry_utc": d} for d, x in pts if d < mid]), \
        stats([{"net_pct": x, "entry_utc": d} for d, x in pts if d >= mid])
    same = (a["mean_net_pct"] > 0) == (b["mean_net_pct"] > 0)
    return {"cut": mid,
            "first": {"n": a["n"], "mean": a["mean_net_pct"], "t": a["t"]},
            "second": {"n": b["n"], "mean": b["mean_net_pct"], "t": b["t"]},
            "sign_stable": same}


def load_csv():
    with open(CSV_PATH, newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        out.append({"trade_id": r.get("trade_id"), "row_id": r.get("row_id"),
                    "agent": r.get("agent"), "row": r.get("row"),
                    "symbol": r.get("symbol"), "side": r.get("side"),
                    "entry_utc": r.get("entry_utc"), "entry_et": r.get("entry_et"),
                    "exit_utc": r.get("exit_utc"), "exit_et": r.get("exit_et"),
                    "hold_days": _f(r.get("hold_days")),
                    "gross_pct": _f(r.get("gross_pct")),
                    "net_pct": _f(r.get("net_pct")),
                    "cost_bps_rt": _f(r.get("cost_bps_rt")),
                    "exit_reason": r.get("exit_reason"), "tier": r.get("tier"),
                    "stamp_kind": r.get("stamp_kind")})
    return out


def dup_flags(trades):
    """Mark each trade with the number of times its outcome key appears."""
    counts = {}
    for t in trades:
        k = tuple(t.get(k) for k in DUP_FIELDS)
        counts[k] = counts.get(k, 0) + 1
    dups = 0
    for t in trades:
        k = tuple(t.get(k) for k in DUP_FIELDS)
        t["dup_of"] = counts[k]
        if counts[k] > 1:
            dups += 1
    return dups


def price_return_check(hub_rows):
    """Does entry_px/exit_px reproduce gross_pct for this evidence trade?

    A reader who trusts the page has to be able to check the return against the
    prices printed beside it. Where they disagree, the return came from something
    the page does not show (a leg, a bucket, a different fill) and the row is
    unverifiable as displayed.
    """
    per_row, tot, bad, gaps = {}, 0, 0, []
    for s in hub_rows:
        rid = s["id"]
        n_ok = n_bad = 0
        worst = 0.0
        for x in (s.get("evidence") or {}).get("trades") or []:
            ep, xp, g = _f(x.get("entry_px")), _f(x.get("exit_px")), _f(x.get("gross_pct"))
            if ep is None or xp is None or g is None or ep == 0:
                continue
            tot += 1
            short = str(x.get("side") or x.get("direction") or "LONG").upper().startswith("S")
            impl = (xp / ep - 1.0) * (-1.0 if short else 1.0) * 100.0
            if abs(impl - g) > 0.05:
                n_bad += 1
                bad += 1
                gaps.append(abs(impl - g))
                worst = max(worst, abs(impl - g))
            else:
                n_ok += 1
        if n_bad:
            per_row[rid] = {"checked": n_ok + n_bad, "unreconciled": n_bad,
                            "worst_gap_pp": round(worst, 3)}
    gaps.sort()
    spread = {"checked": tot, "unreconciled": bad,
              "median_gap_pp": round(gaps[len(gaps) // 2], 3) if gaps else None,
              "max_gap_pp": round(gaps[-1], 3) if gaps else None}
    return per_row, tot, bad, spread


def ladder_recheck(s, audit_stats=None):
    """The published status word, re-derived from the row's own evidence.

    Three questions, kept apart deliberately:

      1. Does the generator's own ladder, run on the evidence the generator was
         given, produce the word printed on the row? (`recomputed`)
      2. Is the row even eligible for that question? BLOCKED_ON_DATA, GATE and
         RETIRED are assigned OUTSIDE the ladder (no pipeline, pre-registered but
         unrun, ledger gone stale), and a row with n=0 is answered OBSERVE by the
         ladder itself. Calling those disagreements contradictions would be
         noise, so they are counted separately. (`kind`)
      3. Would the row keep its rung if the ladder read this audit's own numbers
         — exact duplicate records removed, clustered t instead of the
         trade-level one? (`on_audit_evidence`) That is the rung an honest board
         would print, and rows that lose a rung there are the honest finding.
    """
    pub = str(s.get("status") or "")
    out = {"published": pub, "recomputed": None, "kind": None,
           "conflict": False, "on_audit_evidence": None, "rung_drop": False,
           "evidence": None}
    if LADDER_OF is None:
        out["kind"] = "unavailable"
        return out
    ev = s.get("evidence") or {}
    n = ev.get("n") or 0
    has_ev = bool(n) and isinstance(ev.get("mean_net_pct"), (int, float))
    out["recomputed"] = LADDER_OF(s)
    out["conflict"] = out["recomputed"] != pub and pub not in HUB_MANAGED
    if pub in HUB_MANAGED:
        out["kind"] = "hub_managed"
    elif not has_ev:
        out["kind"] = "no_evidence"
    else:
        out["kind"] = "evidence"
    out["evidence"] = {
        "n": n, "mean_net_pct": ev.get("mean_net_pct"), "t": ev.get("t"),
        "pf": ev.get("pf"), "t_source": ev.get("t_source"),
        "tier": s.get("tier"), "falsifier_state": s.get("falsifier_state"),
        "forward_n": (ev.get("forward") or {}).get("n"),
        "measure_note": (str(ev.get("measure_note") or ""))[:70] or None,
    }
    if LADDER is not None and audit_stats and audit_stats.get("n"):
        rung = LADDER(audit_stats["n"], audit_stats.get("mean_net_pct"),
                      audit_stats.get("t_clustered"), audit_stats.get("pf"))
        if str(s.get("tier") or "").upper() not in ("PAPER_FORWARD", "LIVE_PAPER") \
                and rung in ("FORWARD", "PROVEN"):
            rung = "CANDIDATE"          # the documented cap, same as ladder_of()
        if str(ev.get("measure_note") or "").startswith("family-proxy"):
            rung = "OBSERVE"
        if str(s.get("falsifier_state") or "") == "TRIGGERED":
            rung = "ELIMINATED"
        out["on_audit_evidence"] = rung
        rank = {st: i for i, st in enumerate(LADDER_STATES)}
        if out["recomputed"] in rank and rung in rank and rank[rung] > rank[out["recomputed"]]:
            out["rung_drop"] = True
    return out


def build():
    csv_rows = load_csv()
    payload = json.load(open(HUB_JSON))
    hub_rows = payload["strategies"]
    audit3 = payload.get("audit3_summary") or {}
    oos = {s["id"]: s.get("oos") for s in hub_rows if s.get("oos")}
    cbl = {x.get("id"): x for x in (payload.get("class_baseline_leaderboard") or [])}
    pr, pr_tot, pr_bad, pr_spread = price_return_check(hub_rows)

    by_row = {}
    for t in csv_rows:
        by_row.setdefault(t["row_id"], []).append(t)

    missing_doc = {}
    for s in hub_rows:
        sd = str(s.get("source_doc") or "")
        if sd and not os.path.exists(os.path.join(ROOT, sd.split(";")[0].strip())):
            missing_doc.setdefault(sd, []).append(s["id"])

    ledger = []
    for s in hub_rows:
        rid = s["id"]
        trs = by_row.get(rid, [])
        dups = dup_flags(trs)
        recomputed = stats(trs)
        uniq = [t for t in trs if (t.get("dup_of") or 1) == 1]
        lad = ladder_recheck(s, stats(uniq) if uniq else None)
        ev = s.get("evidence") or {}
        declared = {"n": ev.get("n"), "mean_net_pct": ev.get("mean_net_pct"),
                    "t": ev.get("t"), "pf": ev.get("pf"),
                    "t_iid": ev.get("t_iid"), "t_source": ev.get("t_source"),
                    "n_clusters": ev.get("n_clusters")}
        # Which statistic the ladder is actually reading.
        basis = "none"
        if isinstance(declared["t"], float) and isinstance(recomputed.get("t"), float):
            if abs(declared["t"] - recomputed["t"]) <= 0.06:
                basis = "trade-level"
            elif isinstance(recomputed.get("t_clustered"), float) and \
                    abs(declared["t"] - recomputed["t_clustered"]) <= 0.06:
                basis = "clustered"
        flags = []
        if dups:
            flags.append("DUPLICATE_TRADES")
        if declared["n"] is not None and declared["n"] != recomputed.get("n"):
            flags.append("N_MISMATCH")
        if rid in pr:
            flags.append("PRICE_RETURN_UNVERIFIED")
        if not linkable(s.get("code_path")):
            flags.append("NO_CODE")
        sd = str(s.get("source_doc") or "")
        if sd and not os.path.exists(os.path.join(ROOT, sd.split(";")[0].strip())):
            flags.append("SOURCE_DOC_MISSING")
        if ev.get("proxy") or any(x.get("proxy") for x in (ev.get("trades") or [])[:3]):
            flags.append("PROXY_FEED")
        if s.get("synthetic_ledger"):
            flags.append("ZERO_VARIANCE_LEDGER")
        if ev.get("tier_note"):
            flags.append("TIER_UNCLEAN")
        if lad["conflict"]:
            flags.append("STATUS_LADDER_CONFLICT")
        if lad["rung_drop"]:
            flags.append("RUNG_DROPS_DEDUP_CLUSTERED")
        span = None
        if trs:
            ent = sorted(x["entry_utc"] for x in trs if x["entry_utc"])
            exi = sorted(x["exit_utc"] for x in trs if x["exit_utc"])
            if ent and exi:
                span = "%s..%s" % (ent[0][:10], exi[-1][:10])
        ledger.append({
            "id": rid, "agent": s.get("agent"), "name": s.get("name"),
            "asset_class": s.get("asset_class"), "status": s.get("status"),
            "status_source": s.get("status_source"),
            "status_note": s.get("status_note"),
            "code_path": s.get("code_path") or "",
            "code_resolves": linkable(s.get("code_path")),
            "source_doc": s.get("source_doc"), "data_source": s.get("data_source"),
            "rule": s.get("rule"), "falsifier": s.get("falsifier"),
            "blocked_reason": s.get("blocked_reason"),
            "declared": declared, "recomputed": recomputed,
            "t_basis": basis, "dup_trades": dups, "csv_trades": len(trs),
            "span": span, "flags": flags, "ladder": lad,
            "audit3": audit3.get(rid), "oos": oos.get(rid),
            "price_check": pr.get(rid),
            "bench": cbl.get(rid),
            "split": halves(trs),
            "sweep": sweep_winner(s),
        })
    ledger.sort(key=lambda r: -((r["recomputed"] or {}).get("n") or 0))

    # Asset-class rollup: the hub reports class_performance pooled by row, which
    # hides that a "class" can be two bond ETFs or three memecoins. Recompute from
    # the per-trade log so the feed gaps are visible at class level.
    cls_of = {s["id"]: (s.get("asset_class") or "(none)") for s in hub_rows}
    by_cls = {}
    for t in csv_rows:
        by_cls.setdefault(cls_of.get(t["row_id"], "(row not in hub)"), []).append(t)
    hub_cls = payload.get("class_performance") or {}
    class_rollup = {}
    for c in sorted(set(list(cls_of.values()) + list(by_cls))):
        trs = by_cls.get(c, [])
        rows_c = [r for r in ledger if r["asset_class"] == c]
        statuses = {}
        for r in rows_c:
            statuses[r["status"]] = statuses.get(r["status"], 0) + 1
        ent = sorted(str(x["entry_utc"] or "")[:10] for x in trs if x["entry_utc"])
        hc = hub_cls.get(c) or {}
        class_rollup[c] = {
            "rows": len(rows_c),
            "statuses": statuses,
            "rows_with_trades": sum(1 for r in rows_c if r["csv_trades"]),
            "trades": len(trs),
            "symbols": len({x["symbol"] for x in trs if x["symbol"]}),
            "intraday": sum(1 for x in trs if x.get("stamp_kind") == "intraday"),
            "first_entry": ent[0] if ent else None,
            "last_entry": ent[-1] if ent else None,
            "dup_trades": sum(1 for x in trs if (x.get("dup_of") or 1) > 1),
            "recomputed": stats(trs),
            "declared": {"strategies": hc.get("strategies"),
                         "with_closed_evidence": hc.get("with_closed_evidence"),
                         "closed_n": hc.get("closed_n"),
                         "mean_net_pct": hc.get("mean_net_pct"),
                         "pooled_t": hc.get("pooled_t")},
            "no_code_rows": sum(1 for r in rows_c if "NO_CODE" in r["flags"]),
            "blocked_rows": [r["id"] for r in rows_c if r["status"] == "BLOCKED_ON_DATA"],
            "dead_rows": [r["id"] for r in rows_c
                          if r["status"] in ("ELIMINATED", "RETIRED")],
        }

    field_counts = {}
    for t in csv_rows:
        for k, v in t.items():
            cell = field_counts.setdefault(k, {"blank": 0, "of": len(csv_rows)})
            if v is None or v == "":
                cell["blank"] += 1

    tiers = {}
    for t in csv_rows:
        tiers[str(t.get("tier") or "(blank)")] = tiers.get(str(t.get("tier") or "(blank)"), 0) + 1

    stamp_kinds = {}
    for t in csv_rows:
        k = str(t.get("stamp_kind") or "(blank)")
        stamp_kinds[k] = stamp_kinds.get(k, 0) + 1

    # Ranked by the statistic that survives clustering, after de-duplicating.
    ranked = []
    for r in ledger:
        rc = r["recomputed"] or {}
        if not rc.get("n"):
            continue
        uniq = [t for t in by_row.get(r["id"], []) if (t.get("dup_of") or 1) == 1]
        ud = stats(uniq)
        ranked.append({"id": r["id"], "name": r["name"], "asset_class": r["asset_class"],
                       "status": r["status"], "n": rc["n"], "dup": r["dup_trades"],
                       "t_clustered": rc.get("t_clustered"),
                       "t_clustered_dedup": ud.get("t_clustered"),
                       "n_dedup": ud.get("n"), "clusters": rc.get("n_clusters"),
                       "mean": rc.get("mean_net_pct"), "pf": rc.get("pf"),
                       "win_rate": rc.get("win_rate"),
                       "audit3": (r.get("audit3") or {}).get("verdict"),
                       "sweep_winner": bool(sweep_winner(r))})
    ranked.sort(key=lambda x: -(x["t_clustered_dedup"] if isinstance(
        x["t_clustered_dedup"], float) else -99))

    summary = {
        "generated_at": payload.get("generated_at"),
        "hub_rows": len(hub_rows),
        "csv_trades": len(csv_rows),
        "open_picks": len(payload.get("open_picks") or []),
        "open_pick_rows": sorted({p.get("row_id") for p in (payload.get("open_picks") or [])}),
        "stamp_kinds": stamp_kinds,
        "class_rollup": class_rollup,
        "ranked": ranked,
        "rows_split_measurable": sum(1 for r in ledger if r["split"]),
        "rows_split_flip": sum(1 for r in ledger
                               if r["split"] and not r["split"]["sign_stable"]),
        "rows_sweep_named": sum(1 for r in ledger if r["sweep"]),
        "baseline_beat": sum(1 for x in (payload.get("class_baseline_leaderboard") or [])
                             if isinstance(x.get("excess_pct"), (int, float)) and x["excess_pct"] > 0),
        "baseline_board_rows": len(payload.get("class_baseline_leaderboard") or []),
        "csv_sha256": hashlib.sha256(open(CSV_PATH, "rb").read()).hexdigest()[:16],
        "hub_json_sha256": hashlib.sha256(open(HUB_JSON, "rb").read()).hexdigest()[:16],
        "rows_with_trades": len(by_row),
        "duplicate_trades": sum(1 for t in csv_rows if t.get("dup_of", 1) > 1),
        "rows_with_duplicates": sum(1 for r in ledger if r["dup_trades"]),
        "price_checked": pr_tot, "price_unreconciled": pr_bad,
        "price_spread": pr_spread,
        "rows_price_unverified": len(pr),
        "top_dup_rows": sorted(
            [{"id": r["id"], "name": r["name"], "dup": r["dup_trades"],
              "trades": r["csv_trades"],
              "pct": round(100.0 * r["dup_trades"] / r["csv_trades"], 1)}
             for r in ledger if r["dup_trades"]],
            key=lambda x: -x["dup"])[:6],
        "top_price_rows": sorted(
            [{"id": rid, **v} for rid, v in pr.items()],
            key=lambda x: -x["unreconciled"])[:6],
        "rows_no_code": sum(1 for r in ledger if "NO_CODE" in r["flags"]),
        "source_doc_missing": {k: v for k, v in missing_doc.items()},
        "rows_missing_source_doc": sum(len(v) for v in missing_doc.values()),
        "proxy_rows": sorted({rid for r in ledger if "PROXY_FEED" in r["flags"]
                              for rid in [r["id"]]}),
        "tiers_in_csv": tiers,
        "field_blanks": field_counts,
        "t_basis_counts": {},
        "status_counts": payload.get("status_counts"),
        "audit3_verdicts": {},
        "ladder": {
            "source": LADDER_SRC,
            "import_error": LADDER_IMPORT_ERROR,
            "rows_evidence": sum(1 for r in ledger if r["ladder"]["kind"] == "evidence"),
            "rows_no_evidence": sum(1 for r in ledger if r["ladder"]["kind"] == "no_evidence"),
            "rows_hub_managed": sum(1 for r in ledger if r["ladder"]["kind"] == "hub_managed"),
            "rows_status_conflict": sum(1 for r in ledger if r["ladder"]["conflict"]),
            "rows_rung_drop": sum(1 for r in ledger if r["ladder"]["rung_drop"]),
            "recomputed_counts": {},
            "conflicts": [
                {"id": r["id"], "name": r["name"], "asset_class": r["asset_class"],
                 "published": r["ladder"]["published"],
                 "recomputed": r["ladder"]["recomputed"],
                 "on_audit_evidence": r["ladder"]["on_audit_evidence"],
                 "status_source": r["status_source"],
                 "status_note": r["status_note"],
                 "evidence": r["ladder"]["evidence"]}
                for r in ledger if r["ladder"]["conflict"]],
            "rung_drops": [
                {"id": r["id"], "name": r["name"], "asset_class": r["asset_class"],
                 "published": r["ladder"]["published"],
                 "recomputed": r["ladder"]["recomputed"],
                 "on_audit_evidence": r["ladder"]["on_audit_evidence"],
                 "n": r["csv_trades"], "dup": r["dup_trades"],
                 "t": (r["recomputed"] or {}).get("t"),
                 "t_clustered": (r["recomputed"] or {}).get("t_clustered")}
                for r in ledger if r["ladder"]["rung_drop"]],
        },
    }
    for r in ledger:
        summary["t_basis_counts"][r["t_basis"]] = summary["t_basis_counts"].get(r["t_basis"], 0) + 1
        v = (r.get("audit3") or {}).get("verdict")
        if v:
            summary["audit3_verdicts"][v] = summary["audit3_verdicts"].get(v, 0) + 1
        rc = r["ladder"]["recomputed"]
        if rc:
            lk = summary["ladder"]["recomputed_counts"]
            lk[rc] = lk.get(rc, 0) + 1
    return ledger, summary, csv_rows, payload


def signature(summary):
    """What --check compares: the finding set, not the noise."""
    lad = summary.get("ladder") or {}
    return {"duplicate_trades": summary["duplicate_trades"],
            "rows_with_duplicates": summary["rows_with_duplicates"],
            "price_unreconciled": summary["price_unreconciled"],
            "rows_price_unverified": summary["rows_price_unverified"],
            "rows_no_code": summary["rows_no_code"],
            "rows_missing_source_doc": summary["rows_missing_source_doc"],
            "rows_status_conflict": lad.get("rows_status_conflict"),
            "rows_rung_drop": lad.get("rows_rung_drop")}


def render(ledger, summary, payload):
    rows_json = json.dumps(ledger, separators=(",", ":"), ensure_ascii=False)
    summ_json = json.dumps(summary, separators=(",", ":"))
    tpl = HTML_TEMPLATE
    out = (tpl.replace("@@GENERATED@@", html.escape(str(summary["generated_at"] or "")))
              .replace("@@ROWSJSON@@", rows_json)
              .replace("@@SUMMJSON@@", summ_json))
    return out


HTML_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Strategy Hub — pick audit</title>
<style>
:root{--ink:#14161a;--mut:#5b6470;--rule:#d3d8de;--bg:#fbfbfa;--card:#fff;
--bad:#a3251d;--ok:#1f6b3a;--warn:#8a6208;--accent:#22406b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:13px/1.45 "IBM Plex Sans","Helvetica Neue",Arial,sans-serif;
font-variant-numeric:tabular-nums}
a{color:var(--accent)}
header{border-bottom:2px solid var(--ink);padding:10px 16px;background:var(--card);
display:flex;flex-wrap:wrap;gap:14px;align-items:baseline}
h1{font-size:17px;margin:0;letter-spacing:.02em}
.sub{color:var(--mut);font-size:12px}
nav{display:flex;gap:2px;flex-wrap:wrap;border-bottom:1px solid var(--rule);
background:var(--card);padding:0 12px}
nav button{appearance:none;border:0;background:none;padding:9px 12px;cursor:pointer;
font:inherit;color:var(--mut);border-bottom:2px solid transparent}
nav button.on{color:var(--ink);border-bottom-color:var(--ink);font-weight:600}
main{padding:14px 16px 60px;max-width:1500px}
section{display:none}
section.on{display:block}
h2{font-size:14px;margin:18px 0 6px;letter-spacing:.02em}
h2:first-child{margin-top:0}
p.lead{max-width:78ch;color:var(--ink)}
.note{color:var(--mut);font-size:12px;max-width:82ch}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{padding:4px 7px;border-bottom:1px solid var(--rule);text-align:right;white-space:nowrap}
th:first-child,td:first-child,th.l,td.l{text-align:left}
th{position:sticky;top:0;background:var(--card);cursor:pointer;font-weight:600;
border-bottom:2px solid var(--ink);z-index:2}
tbody tr:hover{background:#f1f3f6}
td.name{max-width:340px;overflow:hidden;text-overflow:ellipsis}
.wrap td{white-space:normal}
.bad{color:var(--bad)}.ok{color:var(--ok)}.warn{color:var(--warn)}
.tag{display:inline-block;border:1px solid var(--rule);border-radius:2px;padding:0 4px;
font-size:11px;color:var(--mut);margin-right:3px}
.tag.b{border-color:var(--bad);color:var(--bad)}
.tag.w{border-color:var(--warn);color:var(--warn)}
.tag.g{border-color:var(--ok);color:var(--ok)}
.cards{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0 4px}
.card{border:1px solid var(--rule);background:var(--card);padding:8px 10px;min-width:150px}
.card b{display:block;font-size:20px;font-weight:600}
.card span{color:var(--mut);font-size:11.5px;display:block}
.bar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:8px 0}
input,select{font:inherit;padding:4px 6px;border:1px solid var(--rule);background:#fff}
input[type=search]{min-width:230px}
.det{border:1px solid var(--rule);background:var(--card);padding:10px;margin:10px 0}
.kv{display:grid;grid-template-columns:190px 1fr;gap:2px 10px}
.kv div:nth-child(odd){color:var(--mut)}
.pager{margin:6px 0;display:flex;gap:8px;align-items:center}
.mono{font-family:"IBM Plex Mono",ui-monospace,Menlo,Consolas,monospace;font-size:12px}
.small{font-size:11.5px;color:var(--mut)}
hr{border:0;border-top:1px solid var(--rule);margin:14px 0}
.dup{background:#fdeceb}
</style></head><body>
<header>
<h1>Pick audit — every hub number, re-derived from the trade log</h1>
<div class="sub">generated from hub <span class="mono">generated_at @@GENERATED@@</span>
 &nbsp;·&nbsp; read-only companion to <a href="strategies.html">strategies.html</a>
 &nbsp;·&nbsp; PAPER ONLY</div>
</header>
<nav>
<button data-t="overview" class="on">Overview</button>
<button data-t="verdict">How good?</button>
<button data-t="board">Leaderboard</button>
<button data-t="drill">Pick drilldown</button>
<button data-t="feeds">Class feeds</button>
<button data-t="bench">Vs buy&hold</button>
<button data-t="gaps">Data gaps</button>
<button data-t="prov">Provenance</button>
</nav>
<main>

<section id="overview" class="on">
<p class="lead">Every number on the hub is a claim about trades. This page pulls the
trades back out of <span class="mono">docs/strategy_hub/trade_log.csv</span>, recomputes the
headline for each row, and prints both side by side. Where they disagree, the row is marked.</p>
<div class="cards" id="ovCards"></div>
<h2>What the re-computation found</h2>
<div id="ovFindings" class="wrap"></div>
<h2>How to read a row</h2>
<div class="note wrap">
<p><b>n</b> is a count of <i>trade records</i>, not of independent bets. The clustered t
groups by entry date: six FX pairs opened the same morning are one bet, and the
design effect (n / clusters) says how many records one episode was worth. A big
trade-level t with a small clustered t is a portfolio, not a signal.</p>
<p><b>tier</b> says how the trade was produced. <span class="mono">BACKTEST</span> means a
bar replay on a cached daily panel — no fills, no slippage beyond a flat bps charge,
no quote at the moment of decision. Nothing on this board is PROVEN; the strongest
rows are CANDIDATE, and several of those are the winner of a parameter sweep, which
means the parameters were chosen with the same data that scores them.</p>
<p><b>Forward evidence is thin.</b> <span id="ovClock"></span> Until a rule runs
forward, "profitable" is a backtest statement.</p>
</div>
</section>

<section id="verdict">
<p class="lead">The straight answer to "how good are these": nothing on this board is
proven. The honest ranking below re-measures each row after removing duplicate records
and clustering trades by entry date, then splits each row's own history in half to see
whether the sign of the edge survives. A row that only works in one half is a regime.</p>
<div class="cards" id="vCards"></div>
<h2>Ranked by clustered t after de-duplicating</h2>
<p class="note">t clustered is the t-statistic on entry-date cluster means, so six FX
pairs opened the same morning count as one observation. t dedup is the same statistic
with exact duplicate records removed — the number the board should be quoting.</p>
<table id="vtab"><thead><tr><th class="l">#</th><th class="l">row</th><th class="l">strategy</th>
<th class="l">class</th><th class="l">status</th><th class="l">ladder</th><th class="l">on clean</th>
<th>n</th><th>dup</th><th>clusters</th>
<th>mean %</th><th>t clu</th><th>t dedup</th><th>PF</th><th>WR %</th>
<th>1st half %</th><th>2nd half %</th><th class="l">stable?</th><th class="l">sweep?</th>
<th class="l">audit3</th></tr></thead><tbody></tbody></table>
<h2>Does each row's status word match its own evidence?</h2>
<p class="note">The hub assigns a status with <span class="mono">ladder()/ladder_of()</span> in
<span class="mono">tools/strategy_hub.py</span>. This page imports that same function and runs it
on each row's declared evidence, then runs it again on this audit's own numbers (duplicate
records removed, clustered t). BLOCKED_ON_DATA, GATE and RETIRED are set outside the ladder and
are counted separately, not as contradictions.</p>
<div class="cards" id="vLadderCards"></div>
<div id="vLadder" class="wrap"></div>
<h2>What would have to be true before any of this is called profitable</h2>
<div class="note wrap"><ul>
<li id="vForward"></li>
<li id="vCosts"></li>
<li id="vSelection"></li>
<li id="vWindow"></li>
</ul></div>
</section>

<section id="board">
<div class="bar">
<input type="search" id="q" placeholder="filter: id, name, agent, class…">
<select id="fClass"></select><select id="fStatus"></select><select id="fFlag">
<option value="">any flag</option>
<option value="DUPLICATE_TRADES">duplicate trades</option>
<option value="PRICE_RETURN_UNVERIFIED">price↔return unverified</option>
<option value="NO_CODE">no code file</option>
<option value="SOURCE_DOC_MISSING">source_doc missing</option>
<option value="PROXY_FEED">proxy feed</option>
<option value="ZERO_VARIANCE_LEDGER">zero-variance ledger</option>
<option value="STATUS_LADDER_CONFLICT">status ≠ ladder</option>
<option value="RUNG_DROPS_DEDUP_CLUSTERED">rung drops on clean numbers</option>
</select>
<span class="small" id="boardCount"></span>
<span class="small">click a row for its picks · click a header to sort</span>
</div>
<p class="note"><b>status</b> is the word the hub prints. <b>ladder</b> is what the hub's own
<span class="mono">ladder_of()</span> returns when it is handed that row's own declared evidence —
the same function the generator uses, not a re-implementation of its thresholds. A row whose
status was assigned outside the ladder (BLOCKED_ON_DATA, GATE, RETIRED) is excluded from the
mismatch count, because the ladder was never asked about it.
<b>on clean</b> re-runs the ladder on this page's own arithmetic: duplicate records removed and
the entry-date clustered t in place of the trade-level t.</p>
<table id="btab"><thead><tr>
<th class="l">row</th><th class="l">strategy</th><th class="l">class</th><th class="l">status</th>
<th class="l">ladder</th><th class="l">on clean</th>
<th>n csv</th><th>n decl</th><th>dup</th><th>clusters</th>
<th>mean %</th><th>t</th><th>t clu</th><th>t decl</th><th>basis</th><th>PF</th><th>WR %</th>
<th>audit3</th><th class="l">flags</th></tr></thead><tbody></tbody></table>
</section>

<section id="drill">
<div class="bar">
<select id="dSel"></select>
<input type="search" id="dQ" placeholder="symbol / side / exit_reason">
<select id="dSide"><option value="">both sides</option><option>LONG</option><option>SHORT</option></select>
<span class="small" id="dMeta"></span></div>
<div id="dHead"></div>
<div class="pager" id="dPager1"></div>
<table id="dtab"><thead><tr>
<th class="l">trade_id</th><th class="l">symbol</th><th class="l">side</th>
<th class="l">open UTC</th><th class="l">open ET</th>
<th class="l">close UTC</th><th class="l">close ET</th>
<th>hold d</th><th>gross %</th><th>net %</th><th>cost bps</th><th class="l">exit</th>
<th class="l">tier</th></tr></thead><tbody></tbody></table>
<div class="pager" id="dPager2"></div>
</section>

<section id="feeds">
<h2>Is each asset class actually being fed?</h2>
<p class="note">A class with rows but no trade records has rules and no data pipeline.
The hub's own class_performance block pools rows and hides how thin the underlying
universe is, so this table is rebuilt from the per-trade log: symbols counted per class,
the date range actually covered, and how many records carry a real clock time.</p>
<div class="cards" id="fCards"></div>
<table id="ftab"><thead><tr><th class="l">class</th><th>rows</th><th>rows w/ trades</th>
<th>trades</th><th>symbols</th><th>intraday</th><th class="l">first entry</th>
<th class="l">last entry</th><th>mean %</th><th>t clu</th><th>dup</th>
<th class="l">blocked rows</th><th class="l">statuses</th></tr></thead><tbody></tbody></table>
<h2>Reading the feed gaps</h2>
<div id="fRead" class="wrap"></div>
</section>

<section id="bench">
<p class="lead">The challenge question: does any strategy beat just buying the index and
sitting on it? The hub already runs that comparison — <span class="mono">class_baseline_leaderboard</span>
annualises each row and each buy-and-hold baseline over the same window. This tab re-lists
it with the audit caveats attached, and names which of those wins are on evidence thin
enough to be noise.</p>
<div class="cards" id="bCards"></div>
<table id="btab2"><thead><tr><th class="l">row</th><th class="l">strategy</th><th class="l">class</th>
<th class="l">baseline</th><th>row ann %</th><th>baseline ann %</th><th>excess pp</th>
<th>n</th><th>t</th><th class="l">horizon</th><th class="l">flag</th><th class="l">audit caveats</th></tr></thead><tbody></tbody></table>
<div id="bNote" class="wrap"></div>
</section>

<section id="gaps">
<h2>Rows with no code file behind them</h2>
<p class="note">A row is auditable only if someone can open the code that made the trades.
These rows declare no <span class="mono">code_path</span> that resolves to a file in this repo.</p>
<div id="gCode" class="wrap"></div>
<h2>Rows whose spec sheet is not in the repo</h2>
<div id="gDoc" class="wrap"></div>
<h2>Trades whose printed prices cannot reproduce their printed return</h2>
<div id="gPrice" class="wrap"></div>
<h2>Field completeness in trade_log.csv</h2>
<table id="gFields" class="wrap"><thead><tr><th class="l">field</th><th>blank</th><th>of</th><th>%</th></tr></thead><tbody></tbody></table>
<h2>tier values actually present in the trade log</h2>
<div id="gTiers" class="small"></div>
</section>

<section id="prov">
<h2>Where each number came from</h2>
<div class="note wrap"><p>The chain for a row is: an agent's submission JSON
(<span class="mono">docs/strategy_hub/submissions/<agent>.json</span>) → the engine named
by <span class="mono">code_path</span> → the ledger that engine wrote
(<span class="mono">research/theory_lab/*.json</span>) → the merged payload
(<span class="mono">strategies_hub.json</span>) and the per-trade export
(<span class="mono">trade_log.csv</span>) → this page. Each link can be opened; a link that
does not resolve is listed under Data gaps instead of being hidden.</p></div>
<div id="pFiles" class="wrap"></div>
<h2>What this page does not prove</h2>
<div class="note wrap"><ul>
<li>It proves arithmetic, not edge. Recomputing n, t and PF from the exported rows
shows a row is internally consistent; it cannot show the rows are real trades, that
the prices were obtainable, or that the rule would have survived slippage.</li>
<li>It inherits the hub's cost model: a flat bps per class. No market impact, no
borrow, no funding, no spread by session.</li>
<li>It cannot see inside the engines. Where a rule computes a return from a portfolio
bucket rather than a pair of prices, the drilldown says so rather than pretending.</li>
</ul></div>
</section>
</main>
<script>
const LEDGER=@@ROWSJSON@@, SUMM=@@SUMMJSON@@;
const $=s=>document.querySelector(s);
const esc=s=>String(s==null?"":s).replace(/[&<>"]/g,c=>"&#"+c.charCodeAt(0)+";");
const num=(v,d=2)=>v==null||isNaN(v)?"—":Number(v).toFixed(d);
const sgn=(v,d=3)=>v==null||isNaN(v)?"—":(v>0?"+":"")+Number(v).toFixed(d);
const cls=v=>v==null||isNaN(v)?"":(v>0?"ok":(v<0?"bad":""));
const PAGE=200;
let page=0, sortKey="n_csv", sortDir=-1, dRows=[];

// ---- tabs
function tab(t){document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("on",b.dataset.t===t));
document.querySelectorAll("main section").forEach(s=>s.classList.toggle("on",s.id===t));
location.hash=t;}
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>tab(b.dataset.t));
if(location.hash&&["overview","verdict","board","drill","feeds","bench","gaps","prov"].includes(location.hash.slice(1)))tab(location.hash.slice(1));

// ---- overview
function kpi(label,val,sub,kind){return `<div class="card"><b class="${kind||''}">${val}</b><span>${esc(label)}</span>${sub?`<span>${esc(sub)}</span>`:""}</div>`;}
(function(){
 const S=SUMM;
 $("#ovCards").innerHTML=[
  kpi("strategy rows on the board",S.hub_rows),
  kpi("closed trade records",S.csv_trades.toLocaleString(),S.rows_with_trades+" rows carry trades"),
  kpi("records that duplicate another",S.duplicate_trades,S.rows_with_duplicates+" rows affected","bad"),
  kpi("records whose prices cannot reproduce the return",S.price_unreconciled,"of "+S.price_checked.toLocaleString()+" checked","warn"),
  kpi("rows with no code file",S.rows_no_code,"cannot be opened and re-run","warn"),
  kpi("rows citing a spec that is not in the repo",S.rows_missing_source_doc,"","bad"),
  kpi("records with a real clock time",(S.stamp_kinds.intraday||0).toLocaleString(),(S.stamp_kinds.date_only||0).toLocaleString()+" more are date-only bars","warn"),
  kpi("open picks right now",S.open_picks,S.open_pick_rows.join(", ")||"nothing is live","warn"),
  kpi("rows whose printed status the hub ladder would not print",(S.ladder||{}).rows_status_conflict,(S.ladder||{}).rows_hub_managed+" more are set outside the ladder","warn")
 ].join("");
 $("#ovClock").textContent=(S.stamp_kinds.intraday||0).toLocaleString()+" of "+S.csv_trades.toLocaleString()+
  " trade records carry a real clock time; "+(S.stamp_kinds.date_only||0).toLocaleString()+
  " are daily bars stamped at the session open. "+S.open_picks+" pick"+(S.open_picks===1?" is":"s are")+" open right now ("+S.open_pick_rows.join(", ")+").";
 const dupList=S.top_dup_rows.map(d=>`${d.id} (${d.dup.toLocaleString()} of ${d.trades.toLocaleString()} = ${d.pct}% )`).join("; ");
 const prList=S.top_price_rows.map(d=>`${d.id} (${d.unreconciled} of ${d.checked})`).join("; ");
 const docKeys=Object.keys(S.source_doc_missing||{});
 const statusTxt=Object.entries(S.status_counts||{}).map(([k,v])=>`${v} ${k}`).join(", ");
 $("#ovFindings").innerHTML=`<table class="wrap"><tbody>
 <tr><td class="l"><b>Duplicate records inflate n and shrink the error bars</b></td>
 <td class="l">${S.duplicate_trades.toLocaleString()} of ${S.csv_trades.toLocaleString()} records are an exact repeat of another record in the same row (same symbol, entry, exit, side, gross, net, reason, hold). ${S.rows_with_duplicates} rows are affected: ${esc(dupList)}. A duplicated record does not add information, but it does divide the standard error by &radic;2.</td></tr>
 <tr><td class="l"><b>Prices and returns disagree</b></td>
 <td class="l">${S.price_unreconciled} evidence trades print entry_px/exit_px that do not reproduce their own gross_pct (off by more than 0.05pp; median gap ${num(S.price_spread.median_gap_pp)}pp, worst ${num(S.price_spread.max_gap_pp,1)}pp). Rows affected: ${esc(prList)}. Where a "trade" is a bucket leg rather than a pair of fills, the return cannot be verified from the prices beside it — the page should say so instead of showing both numbers.</td></tr>
 <tr><td class="l"><b>Only ${S.rows_with_trades} of ${S.hub_rows} rows have trades at all</b></td>
 <td class="l">The other ${S.hub_rows-S.rows_with_trades} carry a rule and no evidence. Status mix across the board: ${esc(statusTxt)}.</td></tr>
 <tr><td class="l"><b>Spec sheets that are not in the repo</b></td>
 <td class="l">${S.rows_missing_source_doc} rows name ${docKeys.map(d=>`<span class="mono">${esc(d)}</span>`).join(", ")} as their source_doc. That file is not on disk and not in git, so the written rule cannot be read; the engine that produced the trades is present and is what actually has to be read.</td></tr>
 <tr><td class="l"><b>Backtest, not forward</b></td>
 <td class="l">tier values found in the trade log: ${esc(Object.entries(S.tiers_in_csv).map(([k,v])=>k+" ("+v.toLocaleString()+")").join(", "))}. ${S.rows_sweep_named} row names advertise a parameter sweep, which means the parameters were chosen on the same data that scores them.</td></tr>
 <tr><td class="l"><b>Half the winners flip sign on their own history</b></td>
 <td class="l">Splitting each row's trades in two on entry date, ${S.rows_split_flip} of the ${S.rows_split_measurable} measurable rows have the opposite average in the second half as in the first. That is a regime, not an edge.</td></tr>
 </tbody></table>`;
})();

// ---- how good?
(function(){
 const S=SUMM, R=S.ranked||[];
 const cand=R.filter(r=>r.status==="CANDIDATE").length;
 const best=R.filter(r=>typeof r.t_clustered_dedup==="number")[0]||{};
 const flips=(S.ranked||[]).filter(r=>{const l=LEDGER.find(x=>x.id===r.id);return l&&l.split&&!l.split.sign_stable;});
 $("#vCards").innerHTML=[
  kpi("rows with any closed evidence",S.rows_with_trades,S.csv_trades.toLocaleString()+" records behind them"),
  kpi("rows at CANDIDATE",cand,"the highest rung anyone reached"),
  kpi("rows at PROVEN or FORWARD",(S.status_counts||{}).PROVEN||0,(S.status_counts||{}).PROVEN?"":"nobody has cleared the forward bar","warn"),
  kpi("best clustered t after de-dup",num(best.t_clustered_dedup,best.t_clustered_dedup==null?2:2),best.id+" "+(best.asset_class||""),"warn"),
  kpi("open paper picks",S.open_picks,S.open_pick_rows.join(", "),"warn")
 ].join("");
 $("#vtab tbody").innerHTML=R.map((r,i)=>{const l=LEDGER.find(x=>x.id===r.id)||{}, sp=l.split||{};
  const st=sp.sign_stable==null?"—":(sp.sign_stable?"yes":"NO");
  return `<tr data-id="${esc(r.id)}"><td class="l">${i+1}</td><td class="l mono">${esc(r.id)}</td>
  <td class="l name" title="${esc(r.name)}">${esc(r.name)}</td><td class="l">${esc(r.asset_class)}</td>
  <td class="l">${esc(r.status)}</td>${ladCell(l)}<td>${r.n}</td><td class="${r.dup?"bad":""}">${r.dup||""}</td>
  <td>${r.clusters==null?"—":r.clusters}</td>
  <td class="${cls(r.mean)}">${sgn(r.mean)}</td><td>${num(r.t_clustered)}</td>
  <td class="${cls(r.t_clustered_dedup)}">${num(r.t_clustered_dedup)}</td>
  <td>${num(r.pf)}</td><td>${num(r.win_rate,1)}</td>
  <td class="${cls((sp.first||{}).mean)}">${sgn((sp.first||{}).mean)}</td>
  <td class="${cls((sp.second||{}).mean)}">${sgn((sp.second||{}).mean)}</td>
  <td class="l ${st==="NO"?"bad":""}">${st}</td>
  <td class="l">${r.sweep_winner?'<span class="tag w">swept</span>':""}</td>
  <td class="l">${esc(r.audit3||"—")}</td></tr>`;}).join("");
 document.querySelectorAll("#vtab tbody tr").forEach(tr=>tr.onclick=()=>{openDrill(tr.dataset.id);tab("drill");});
 const LD=S.ladder||{};
 $("#vLadderCards").innerHTML=[
  kpi("rows the ladder can be asked about",LD.rows_evidence,LD.rows_no_evidence+" carry no evidence, "+LD.rows_hub_managed+" are set outside the ladder"),
  kpi("status ≠ ladder on the row's own evidence",LD.rows_status_conflict,LD.source||LD.import_error||"","warn"),
  kpi("rows that lose a rung on clean numbers",LD.rows_rung_drop,"duplicates removed, clustered t instead of trade-level","bad")
 ].join("");
 const cf=LD.conflicts||[], rd=LD.rung_drops||[];
 $("#vLadder").innerHTML=
  (cf.length?`<h3 class="small">The ladder, run on the row's own declared evidence, disagrees with the printed status on ${cf.length} row(s)</h3>
  <table class="wrap"><thead><tr><th class="l">row</th><th class="l">strategy</th><th class="l">class</th><th class="l">published</th><th class="l">ladder says</th><th class="l">on clean numbers</th><th>n</th><th>mean %</th><th>t</th><th>PF</th><th class="l">why the hub says what it says</th></tr></thead><tbody>`+
   cf.map(x=>`<tr data-id="${esc(x.id)}"><td class="l mono">${esc(x.id)}</td><td class="l name" title="${esc(x.name)}">${esc(x.name)}</td>
   <td class="l">${esc(x.asset_class)}</td><td class="l"><b>${esc(x.published)}</b></td><td class="l bad">${esc(x.recomputed||"—")}</td>
   <td class="l">${esc(x.on_audit_evidence||"—")}</td><td>${x.evidence?x.evidence.n:"—"}</td>
   <td class="${cls(x.evidence&&x.evidence.mean_net_pct)}">${sgn(x.evidence&&x.evidence.mean_net_pct)}</td>
   <td>${num(x.evidence&&x.evidence.t)}</td><td>${num(x.evidence&&x.evidence.pf)}</td>
   <td class="l small">${esc(x.status_note||x.status_source||"—")}</td></tr>`).join("")+
   `</tbody></table><p class="note">Every one of these is the hub being <i>stricter</i> than the arithmetic: the ladder would say ACCUMULATING, and the hub has stamped ELIMINATED or RETIRED on top of it, on an out-of-sample split or on staleness. That is a defensible choice, but the page has to say which authority printed the word — otherwise a reader comparing the two tables sees a contradiction where there is a policy.</p>`
   :`<p class="note">No row's printed status disagrees with the ladder on its own evidence.</p>`)
  +(rd.length?`<h3 class="small">${rd.length} row(s) drop a rung when the ladder reads the audit's numbers instead of the declared ones</h3>
  <table class="wrap"><thead><tr><th class="l">row</th><th class="l">strategy</th><th class="l">class</th><th class="l">status</th><th class="l">ladder (declared)</th><th class="l">ladder (dedup + clustered)</th><th>n csv</th><th>dup</th><th>t</th><th>t clustered</th></tr></thead><tbody>`+
   rd.map(x=>`<tr data-id="${esc(x.id)}"><td class="l mono">${esc(x.id)}</td><td class="l name" title="${esc(x.name)}">${esc(x.name)}</td>
   <td class="l">${esc(x.asset_class)}</td><td class="l">${esc(x.published)}</td><td class="l">${esc(x.recomputed||"—")}</td>
   <td class="l bad">${esc(x.on_audit_evidence||"—")}</td><td>${x.n}</td><td class="bad">${x.dup}</td>
   <td>${num(x.t)}</td><td class="${cls(x.t_clustered)}">${num(x.t_clustered)}</td></tr>`).join("")+
   `</tbody></table><p class="note">These are not the hub's arithmetic being wrong. They are the cost of two habits: replaying the same trade twice, and quoting a t computed across all records rather than across entry dates. Both make the evidence look about one rung better than it is.</p>`:"");
 document.querySelectorAll("#vLadder tbody tr").forEach(tr=>tr.onclick=()=>{openDrill(tr.dataset.id);tab("drill");});
 const openTxt=S.open_picks===0?"Not one pick was open when this page was generated.":
  S.open_picks+" paper pick"+(S.open_picks===1?" is":"s are")+" open ("+S.open_pick_rows.join(", ")+"). Every closed record in the log is a bar replay, not a pick that was opened, held and closed after the board existed.";
 $("#vForward").innerHTML="<b>Forward evidence.</b> "+esc(openTxt)+" A row becomes believable when it has been run blind: parameters fixed in advance, then trades opened and closed on data nobody had seen. The hub's ladder needs n&ge;100 and clustered t&ge;2 at FORWARD and n&ge;300, t&ge;3, PF&ge;1.3 at PROVEN. Nobody is there.";
 $("#vCosts").innerHTML="<b>Costs.</b> Every class is charged one flat round-trip figure in bps, and the entries are next-bar-open replays on cached daily panels. No spread by session, no borrow on shorts, no funding on perpetuals, no market impact on thin penny or meme names. On the classes with the biggest reported means, the flat charge is smaller than the number it is subtracted from.";
 $("#vSelection").innerHTML="<b>Selection.</b> "+S.rows_sweep_named+" row names advertise a sweep (names containing sweep/mega/grid/top). Their headline t is the maximum over a parameter grid scored on the same window, so the expected bias is upward by construction; the honest number is the one measured on a holdout the grid never touched.";
 $("#vWindow").innerHTML="<b>Window.</b> Rows are compared over wildly different spans — "+esc(Object.entries(S.class_rollup).map(([c,v])=>c+" "+(v.first_entry||"—")).join(", "))+" — and the leaderboard's annualised figures come from windows as short as a couple of years. A single regime explains most of the spread between rows.";
})();

// ---- leaderboard
const CLASSES=[...new Set(LEDGER.map(r=>r.asset_class))].sort();
const STATUSES=["PROVEN","FORWARD","CANDIDATE","ACCUMULATING","OBSERVE","ELIMINATED","BLOCKED_ON_DATA","GATE","RETIRED"];
$("#fClass").innerHTML='<option value="">all classes</option>'+CLASSES.map(c=>`<option>${c}</option>`).join("");
$("#fStatus").innerHTML='<option value="">all statuses</option>'+STATUSES.map(c=>`<option>${c}</option>`).join("");
function flagTags(f){const m={DUPLICATE_TRADES:["dup","b"],PRICE_RETURN_UNVERIFIED:["price≠return","w"],NO_CODE:["no code","w"],SOURCE_DOC_MISSING:["spec absent","w"],PROXY_FEED:["proxy","w"],ZERO_VARIANCE_LEDGER:["zero-variance","b"],TIER_UNCLEAN:["tier unclear",""],STATUS_LADDER_CONFLICT:["status≠ladder","b"],RUNG_DROPS_DEDUP_CLUSTERED:["rung drops","w"]};
 return f.map(x=>`<span class="tag ${m[x]?m[x][1]:""}">${m[x]?m[x][0]:x}</span>`).join("");}
function ladCell(r){const L=r.ladder||{};
 if(L.kind==="unavailable")return '<span class="small warn">ladder not importable</span>';
 const same=L.recomputed===L.published;
 const drop=L.on_audit_evidence&&L.on_audit_evidence!==L.recomputed;
 return `<td class="l ${same?"":"bad"}" title="${esc(L.published)} published / ${esc(L.recomputed||"—")} from the hub ladder on declared evidence${L.on_audit_evidence?(" / "+L.on_audit_evidence+" on dedup+clustered"):""}${L.kind==="hub_managed"?" / status set outside the ladder":""}">${esc(L.recomputed||"—")}${same?"":' <span class="tag b">≠</span>'}</td>`+
   `<td class="l ${drop?"warn":""}">${esc(L.on_audit_evidence||"—")}</td>`;}
function view(){
 const q=$("#q").value.toLowerCase(), fc=$("#fClass").value, fs=$("#fStatus").value, ff=$("#fFlag").value;
 let rows=LEDGER.filter(r=>{
  if(fc&&r.asset_class!==fc)return false;
  if(fs&&r.status!==fs)return false;
  if(ff&&!r.flags.includes(ff))return false;
  if(q&&!(r.id+" "+r.name+" "+r.agent+" "+r.asset_class).toLowerCase().includes(q))return false;
  return true;});
 const key=r=>({row:r.id,name:r.name,cls:r.asset_class,status:r.status,
  ladder:(r.ladder||{}).recomputed,onclean:(r.ladder||{}).on_audit_evidence,
  n_csv:r.csv_trades,n_decl:r.declared.n,dup:r.dup_trades,clu:(r.recomputed||{}).n_clusters||null,
  mean:(r.recomputed||{}).mean_net_pct,t:(r.recomputed||{}).t,tcl:(r.recomputed||{}).t_clustered,
  tdecl:r.declared.t,basis:r.t_basis,pf:(r.recomputed||{}).pf,wr:(r.recomputed||{}).win_rate,
  audit3:(r.audit3||{}).verdict,flags:r.flags.length})[sortKey];
 rows.sort((a,b)=>{const A=key(a),B=key(b);
  if(typeof A==="string"||typeof B==="string"){if(A==null&&B==null)return 0;if(A==null)return 1;if(B==null)return -1;return sortDir*String(A).localeCompare(String(B));}
  const an=A==null?-Infinity:A,bn=B==null?-Infinity:B;return sortDir*(an-bn);});
 $("#boardCount").textContent=rows.length+" rows";
 $("#btab tbody").innerHTML=rows.map(r=>{const rc=r.recomputed||{};
  return `<tr data-id="${esc(r.id)}">
  <td class="l mono">${esc(r.id)}</td><td class="l name" title="${esc(r.name)}">${esc(r.name)}</td>
  <td class="l">${esc(r.asset_class)}</td><td class="l">${esc(r.status)}</td>
  ${ladCell(r)}
  <td>${r.csv_trades||"—"}</td><td>${r.declared.n==null?"—":r.declared.n}</td>
  <td class="${r.dup_trades?"bad":""}">${r.dup_trades||""}</td>
  <td>${rc.n_clusters==null?"—":rc.n_clusters}</td>
  <td class="${cls(rc.mean_net_pct)}">${sgn(rc.mean_net_pct)}</td>
  <td>${num(rc.t)}</td><td>${num(rc.t_clustered)}</td>
  <td>${num(r.declared.t)}</td><td class="l small">${esc(r.t_basis)}</td>
  <td>${num(rc.pf)}</td><td>${num(rc.win_rate,1)}</td>
  <td>${esc((r.audit3||{}).verdict||"—")}</td><td class="l">${flagTags(r.flags)}</td></tr>`;}).join("");
 document.querySelectorAll("#btab tbody tr").forEach(tr=>tr.onclick=()=>{openDrill(tr.dataset.id);tab("drill");});
}
document.querySelectorAll("#btab thead th").forEach((th,i)=>{const keys=["row","name","cls","status","ladder","onclean","n_csv","n_decl","dup","clu","mean","t","tcl","tdecl","basis","pf","wr","audit3","flags"];
 th.onclick=()=>{if(sortKey===keys[i])sortDir*=-1;else{sortKey=keys[i];sortDir=-1;}view();};});
["q","fClass","fStatus","fFlag"].forEach(id=>{$("#"+id).addEventListener("input",view);});

// ---- drilldown
$("#dSel").innerHTML='<option value="">choose a row…</option>'+LEDGER.map(r=>`<option value="${esc(r.id)}">${esc(r.id)} — ${esc(r.name)} (${r.csv_trades} trades)</option>`).join("");
let CSV=null;
async function loadCsv(){if(CSV)return CSV;
 const txt=await (await fetch("trade_log.csv")).text();
 const lines=txt.split(/\r?\n/);const head=lines[0].split(",");
 const parse=line=>{const out=[];let cur="",q=false;
  for(let i=0;i<line.length;i++){const c=line[i];
   if(c==='"'){if(q&&line[i+1]==='"'){cur+='"';i++;}else q=!q;continue;}
   if(c===","&&!q){out.push(cur);cur="";continue;}cur+=c;}
  out.push(cur);return out;};
 CSV=lines.slice(1).filter(l=>l.length).map(l=>{const v=parse(l);const o={};head.forEach((h,i)=>o[h]=v[i]);return o;});
 return CSV;}
function statBox(r){
 const rc=r.recomputed||{}, d=r.declared||{}, sp=r.split||{}, b=r.bench||{};
 const rows=[["trade records in CSV",r.csv_trades],["duplicate records",r.dup_trades],
  ["distinct entry-date clusters",rc.n_clusters],
  ["declared n",d.n],["mean net %",sgn(rc.mean_net_pct)],["declared mean %",sgn(d.mean_net_pct)],
  ["trade-level t",num(rc.t)],["clustered t",num(rc.t_clustered)],["declared t",num(d.t)],
  ["declared t basis",d.t_source||"—"],["design effect n/clusters",rc.n_clusters?(r.csv_trades/rc.n_clusters).toFixed(2):"—"],
  ["PF",num(rc.pf)],["win rate %",num(rc.win_rate,1)],
  ["window (csv)",r.span||"—"],
  ["status as published",(r.ladder||{}).published],
  ["the hub's own ladder on this evidence",(r.ladder||{}).recomputed],
  ["ladder on this page's numbers (dedup + clustered t)",(r.ladder||{}).on_audit_evidence||"—"],
  ["audit3",((r.audit3||{}).verdict||"")+" "+(((r.audit3||{}).gates_passed)!=null?((r.audit3.gates_passed+"/"+r.audit3.total_gates)+" gates"):"")],
  ["oos verdict",(r.oos||{}).verdict||"—"]];
 const half=sp.cut?`first half to ${esc(sp.cut)}: ${sgn((sp.first||{}).mean)}% (t ${num((sp.first||{}).t)}) &nbsp;|&nbsp; second half: <b class="${cls((sp.second||{}).mean)}">${sgn((sp.second||{}).mean)}%</b> (t ${num((sp.second||{}).t)}) — sign ${sp.sign_stable?"stable":"<span class=\"bad\">FLIPPED</span>"}`
  : "too few trades to split and re-measure";
 const vs=Object.keys(b).length?`${esc(b.baseline||"?")} (${esc(b.baseline_symbol||"")}) — row ${num(b.row_ann_pct,1)}%/yr vs baseline ${num(b.baseline_ann_pct,1)}%/yr = excess <b class="${cls(b.excess_pct)}">${sgn(b.excess_pct,1)} pp</b> ${b.flag?("· hub flag "+esc(b.flag)):""}`
  : "the hub has not put a buy-and-hold baseline next to this row";
 return `<div class="det">
  <div class="kv">${rows.map(x=>`<div>${esc(x[0])}</div><div>${esc(x[1]==null?"—":x[1])}</div>`).join("")}</div>
  <hr><div class="kv"><div>rule</div><div>${esc(r.rule||"—")}</div>
  <div>falsifier</div><div>${esc(r.falsifier||"—")}</div>
  <div>engine</div><div>${r.code_resolves?`<a href="https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/blob/main/${esc(r.code_path)}">${esc(r.code_path)}</a>`:`<span class="bad">no code file (${esc(r.code_path||"none")})</span>`}</div>
  <div>spec</div><div>${esc(r.source_doc||"—")}</div>
  <div>data</div><div>${esc(r.data_source||"—")}</div>
  <div>blocked</div><div>${esc(r.blocked_reason||"—")}</div>
  <div>split-half</div><div>${half}</div>
  <div>vs buy&hold</div><div>${vs}</div>
  ${r.sweep?`<div>sweep?</div><div class="warn">row name advertises a parameter search ("${esc(r.sweep)}") — parameters chosen on the scoring window</div>`:""}</div>
  ${(r.price_check)?`<p class="small bad">${r.price_check.unreconciled} of ${r.price_check.checked} trades: the prices printed in the payload cannot reproduce the printed return (worst gap ${num(r.price_check.worst_gap_pp)}pp).</p>`:""}
 </div>`;
}
async function openDrill(id){
 await loadCsv();
 $("#dSel").value=id;
 const r=LEDGER.find(x=>x.id===id); if(!r)return;
 $("#dHead").innerHTML=statBox(r);
 dRows=CSV.filter(t=>t.row_id===id);
 page=0;renderDrill();}
function renderDrill(){
 const q=$("#dQ").value.toLowerCase(), side=$("#dSide").value;
 let rows=dRows.filter(t=>(!side||t.side===side)&&(!q||(t.symbol+" "+t.side+" "+t.exit_reason).toLowerCase().includes(q)));
 rows.sort((a,b)=>(b.exit_utc||"").localeCompare(a.exit_utc||""));
 const seen={};rows.forEach(t=>{const k=[t.row_id,t.symbol,t.entry_utc,t.exit_utc,t.side,t.gross_pct,t.net_pct,t.exit_reason,t.hold_days].join("|");seen[k]=(seen[k]||0)+1;t._dup=seen[k];});
 const shown=rows.slice(page*PAGE,page*PAGE+PAGE);
 $("#dtab tbody").innerHTML=shown.map(t=>{const dup=seen[[t.row_id,t.symbol,t.entry_utc,t.exit_utc,t.side,t.gross_pct,t.net_pct,t.exit_reason,t.hold_days].join("|")]>1;
  return `<tr class="${dup?"dup":""}"><td class="l mono">${esc(t.trade_id)}</td><td class="l">${esc(t.symbol)}</td>
  <td class="l ${t.side==="SHORT"?"bad":""}">${esc(t.side||"—")}</td>
  <td class="l">${esc(t.entry_utc)}</td><td class="l">${esc(t.entry_et)}</td>
  <td class="l">${esc(t.exit_utc)}</td><td class="l">${esc(t.exit_et)}</td>
  <td>${esc(t.hold_days)}</td>
  <td class="${cls(parseFloat(t.gross_pct))}">${esc(t.gross_pct)}</td>
  <td class="${cls(parseFloat(t.net_pct))}">${esc(t.net_pct)}</td>
  <td>${esc(t.cost_bps_rt)}</td><td class="l">${esc(t.exit_reason||"—")}${dup?" <span class='tag b'>duplicate</span>":""}</td>
  <td class="l">${esc(t.tier||"—")}</td></tr>`;}).join("");
 const tot=rows.length, pages=Math.ceil(tot/PAGE);
 const bar=`<button ${page?"":"disabled"} id="prev">‹ prev</button><span class="small">page ${pages?Math.min(page+1,pages):0} of ${pages} · ${tot.toLocaleString()} records (newest exit first)</span><button ${page+1<pages?"":"disabled"} id="next">next ›</button>`;
 $("#dPager1").innerHTML=bar;$("#dPager2").innerHTML=bar;
 ["prev","next"].forEach(id=>{const el=document.getElementById(id);if(el)el.onclick=()=>{page+=id==="next"?1:-1;renderDrill();};});
 $("#dMeta").textContent=LEDGER.find(x=>x.id===$("#dSel").value)?("agent "+LEDGER.find(x=>x.id===$("#dSel").value).agent):"";
}
$("#dSel").onchange=e=>openDrill(e.target.value);
["dQ","dSide"].forEach(id=>$("#"+id).addEventListener("input",()=>{page=0;renderDrill();}));

// ---- class feeds
(function(){
 const CR=SUMM.class_rollup||{}, keys=Object.keys(CR).sort((a,b)=>(CR[a].trades-CR[b].trades));
 const empty=keys.filter(k=>!CR[k].trades);
 $("#fCards").innerHTML=[
  kpi("classes on the board",keys.length),
  kpi("classes with no trade records at all",empty.length,empty.join(", ")||"none","bad"),
  kpi("classes whose pooled mean is negative",keys.filter(k=>{const d=CR[k].declared||{};return typeof d.mean_net_pct==="number"&&d.mean_net_pct<0;}).map(k=>k).join(", "),"","bad"),
  kpi("records with a real clock time",(SUMM.stamp_kinds.intraday||0).toLocaleString(),"the rest are daily bars","warn")
 ].join("");
 $("#ftab tbody").innerHTML=keys.map(c=>{const v=CR[c], rc=v.recomputed||{}, d=v.declared||{};
  return `<tr><td class="l"><b>${esc(c)}</b></td><td>${v.rows}</td>
  <td class="${v.rows_with_trades?"":"bad"}">${v.rows_with_trades}</td>
  <td>${v.trades.toLocaleString()}</td><td>${v.symbols}</td>
  <td>${v.intraday.toLocaleString()}</td><td class="l">${esc(v.first_entry||"—")}</td>
  <td class="l">${esc(v.last_entry||"—")}</td>
  <td class="${cls(rc.mean_net_pct)}">${sgn(rc.mean_net_pct)}</td>
  <td>${num(rc.t_clustered)}</td><td class="${v.dup_trades?"bad":""}">${v.dup_trades.toLocaleString()}</td>
  <td class="l small">${v.blocked_rows.length?v.blocked_rows.length+" blocked":""}</td>
  <td class="l small">${esc(Object.entries(v.statuses).map(([k,x])=>x+" "+k).join(", "))}</td></tr>`;}).join("");
 const pen=CR.PENNY||{}, mem=CR.MEMECOIN||{}, opt=CR.OPTIONS||{}, bond=CR.BOND||{}, fx=CR.FOREX||{};
 $("#fRead").innerHTML=`<table class="wrap"><tbody>
 <tr><td class="l"><b>PENNY is not being fed</b></td><td class="l">${pen.rows||0} rows, ${pen.trades||0} trade records, ${pen.symbols||0} symbols. Every row is BLOCKED_ON_DATA or a GATE. The board shows the class as if it were in play; it is a list of intentions. Nothing here can be audited because there is nothing to audit — a penny universe (screen, survivorship-free tickers, volume ladder) has to exist before a single number can be printed.</td></tr>
 <tr><td class="l"><b>MEMECOIN is fed, barely</b></td><td class="l">${mem.rows||0} rows but ${mem.trades||0} records across ${mem.symbols||0} symbols over ${(mem.first_entry||"—")}..${(mem.last_entry||"—")}. Pooled mean ${(mem.declared||{}).mean_net_pct}%, pooled t ${(mem.declared||{}).pooled_t}. Three tickers is not an asset class test; it is three anecdotes. ${mem.blocked_rows||0} of its rows are blocked and there are ${Object.entries(mem.statuses||{}).filter(([k])=>k==="GATE").map(([,x])=>x).join("")||0} GATE rows.</td></tr>
 <tr><td class="l"><b>OPTIONS is fed by proxy at best</b></td><td class="l">${opt.rows||0} rows, ${opt.trades||0} records, ${opt.symbols||0} symbols, ${(opt.blocked_rows||[]).length} blocked. Options P/L is not a spot percentage: without strike, expiry, premium and IV there is no way to audit a vol trade, and a spot-move proxy is not an options strategy.</td></tr>
 <tr><td class="l"><b>BOND and FOREX were eliminated on two-asset universes</b></td><td class="l">BOND: ${bond.rows||0} rows, ${bond.trades||0} records, but only ${bond.symbols||0} symbols — the class is measured on two bond ETFs. FOREX: ${fx.rows||0} rows, ${(fx.trades||0).toLocaleString()} records, ${fx.symbols||0} symbols, pooled mean ${(fx.declared||{}).mean_net_pct}%. "Eliminated" here means "did not work on this tiny panel", not "does not work". Both classes were retired early, and the hub itself keeps ${(bond.statuses||{}).ACCUMULATING||0}+${(fx.statuses||{}).ACCUMULATING||0} rows accumulating.</td></tr>
 <tr><td class="l"><b>FUTURES has the most records and the least signal</b></td><td class="l">${(CR.FUTURES||{}).trades||0} records over just ${(CR.FUTURES||{}).symbols||0} symbols — one row (FU-01) is 15,166 records of a single contract family, ${(CR.FUTURES||{}).dup_trades||0} of which are duplicates. Volume of records is not evidence.</td></tr>
 </tbody></table>`;
})();

// ---- vs buy & hold
(function(){
 const rows=LEDGER.filter(r=>r.bench).map(r=>r.bench)
  .sort((a,b)=>(b.excess_pct||0)-(a.excess_pct||0));
 const thin=rows.filter(x=>x.n<100||x.flag), neg=rows.filter(x=>(x.excess_pct||0)<=0);
 $("#bCards").innerHTML=[
  kpi("rows the hub ranked against a baseline",rows.length),
  kpi("rows that beat buy-and-hold on excess",rows.filter(x=>(x.excess_pct||0)>0).length,"","ok"),
  kpi("rows flagged thin by the hub itself",thin.length,"n<100 or a hub flag","warn"),
  kpi("rows that did NOT beat buy-and-hold",neg.length,"","bad")
 ].join("");
 $("#btab2 tbody").innerHTML=rows.map(x=>{const l=LEDGER.find(r=>r.id===x.id)||{};
  const cav=[];
  if(x.n<100)cav.push("n="+x.n);
  if(x.flag)cav.push(esc(x.flag));
  if(l.split&&!l.split.sign_stable)cav.push("half flips sign");
  if(l.sweep)cav.push("swept params");
  if(l.dup_trades)cav.push(l.dup_trades+" dup records");
  if((l.flags||[]).includes("PRICE_RETURN_UNVERIFIED"))cav.push("prices unverifiable");
  if((l.flags||[]).includes("NO_CODE"))cav.push("no code file");
  return `<tr data-id="${esc(x.id)}"><td class="l mono">${esc(x.id)}</td>
  <td class="l name" title="${esc(x.name)}">${esc(x.name)}</td><td class="l">${esc(x.class)}</td>
  <td class="l small">${esc(x.baseline||"")} (${esc(x.baseline_symbol||"")})</td>
  <td>${num(x.row_ann_pct,1)}</td><td>${num(x.baseline_ann_pct,1)}</td>
  <td class="${cls(x.excess_pct)}">${sgn(x.excess_pct,1)}</td>
  <td>${x.n}</td><td>${num(x.t)}</td><td class="l small">${esc(x.horizon||"")}</td>
  <td class="l small">${esc(x.flag||"")}</td><td class="l small bad">${cav.join(" · ")||"—"}</td></tr>`;}).join("");
 document.querySelectorAll("#btab2 tbody tr").forEach(tr=>tr.onclick=()=>{openDrill(tr.dataset.id);tab("drill");});
 const b=rows[0]||{}, bh=LEDGER.filter(r=>/^BH-/.test(r.id)).map(r=>({id:r.id,name:r.name,cls:r.asset_class,
   mean:(r.recomputed||{}).mean_net_pct,t:(r.recomputed||{}).t}));
 $("#bNote").innerHTML=`<p class="note">The hub's own leaderboard puts the best excess at <b>${esc(b.id)} ${sgn(b.excess_pct,1)} pp/yr</b> over ${esc(b.baseline||"")}. Two things to keep in mind. First, the baselines themselves are the best-performing rows per share of their window: ${bh.map(x=>x.id+" "+x.cls+" ("+sgn(x.mean,1)+"% per period, t "+num(x.t)+")").join("; ")}. Buying and holding BTC printed a bigger raw number than most of the strategies that "beat" it. Second, the excess is measured on the same window that produced the parameters, and ${thin.length} of ${rows.length} rows carry a thin-evidence flag. A strategy that consistently outperforms the baseline has to do it on a window the strategy never saw — which is exactly what the open-pick clock is for, and there is only ${SUMM.open_picks} pick open.</p>`;
})();

// ---- gaps
(function(){
 const no=LEDGER.filter(r=>!r.code_resolves);
 $("#gCode").innerHTML=`<table class="wrap"><thead><tr><th class="l">row</th><th class="l">strategy</th><th class="l">class</th><th class="l">status</th><th class="l">why there are no trades</th><th class="l">named code</th></tr></thead><tbody>`+
  no.map(r=>`<tr><td class="l mono">${esc(r.id)}</td><td class="l">${esc(r.name)}</td><td class="l">${esc(r.asset_class)}</td>
  <td class="l">${esc(r.status)}</td><td class="l">${esc(r.blocked_reason||"—")}</td>
  <td class="l mono small">${esc(r.code_path||"none")}</td></tr>`).join("")+"</tbody></table>";
 const docs=Object.entries(SUMM.source_doc_missing||{});
 $("#gDoc").innerHTML=docs.map(([d,ids])=>`<p class="note"><span class="mono">${esc(d)}</span> — cited by <b>${ids.length}</b> rows:
  <span class="mono small">${esc(ids.join(", "))}</span></p>`).join("")||"<p class='note'>none</p>";
 const pr=LEDGER.filter(r=>r.price_check).sort((a,b)=>b.price_check.unreconciled-a.price_check.unreconciled);
 $("#gPrice").innerHTML=`<table><thead><tr><th class="l">row</th><th class="l">strategy</th><th>checked</th><th>unreconciled</th><th>%</th></tr></thead><tbody>`+
  pr.map(r=>`<tr><td class="l mono">${esc(r.id)}</td><td class="l">${esc(r.name)}</td><td>${r.price_check.checked}</td>
  <td class="bad">${r.price_check.unreconciled}</td><td>${(100*r.price_check.unreconciled/r.price_check.checked).toFixed(1)}</td></tr>`).join("")+"</tbody></table>";
 const fb=Object.entries(SUMM.field_blanks||{}).sort((a,b)=>b[1].blank-a[1].blank);
 $("#gFields tbody").innerHTML=fb.map(([k,v])=>`<tr><td class="l mono">${esc(k)}</td><td class="${v.blank?"warn":""}">${v.blank.toLocaleString()}</td><td>${(v.of||SUMM.csv_trades).toLocaleString()}</td><td>${(100*v.blank/(v.of||SUMM.csv_trades)).toFixed(1)}</td></tr>`).join("");
 $("#gTiers").innerHTML=Object.entries(SUMM.tiers_in_csv||{}).map(([k,v])=>`<span class="tag">${esc(k)}: ${v.toLocaleString()}</span>`).join(" ");
})();

// ---- provenance
$("#pFiles").innerHTML=`<table class="wrap"><tbody>
<tr><td class="l">trade log</td><td class="l mono">docs/strategy_hub/trade_log.csv</td><td>${SUMM.csv_trades.toLocaleString()} records</td><td class="l mono small">sha256 ${SUMM.csv_sha256}</td></tr>
<tr><td class="l">hub payload</td><td class="l mono">docs/strategy_hub/strategies_hub.json</td><td>${SUMM.hub_rows} rows</td><td class="l mono small">sha256 ${SUMM.hub_json_sha256}</td></tr>
<tr><td class="l">generator</td><td class="l mono"><a href="https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/blob/main/tools/hub_pick_audit.py">tools/hub_pick_audit.py</a></td><td>this page</td><td class="l small">re-run: <span class="mono">python3 tools/hub_pick_audit.py</span></td></tr>
<tr><td class="l">machine findings</td><td class="l mono"><a href="audit_summary.json">audit_summary.json</a></td><td>counts for CI</td><td class="l small">gate: <span class="mono">--check</span></td></tr>
<tr><td class="l">main hub</td><td class="l mono"><a href="strategies.html">strategies.html</a></td><td>the page this audits</td><td class="l small">hub generated_at ${esc(SUMM.generated_at)}</td></tr>
</tbody></table>`;

view();
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="compare findings with audit_baseline.json; exit 2 if changed")
    ap.add_argument("--write-baseline", action="store_true",
                    help="store the current findings as the baseline")
    a = ap.parse_args()

    ledger, summary, _csv, payload = build()

    print("recomputed %d rows from %s trade records (%s)"
          % (len(ledger), format(summary["csv_trades"], ","), summary["csv_sha256"]))
    print("duplicate trade records: %d in %d row(s)"
          % (summary["duplicate_trades"], summary["rows_with_duplicates"]))
    print("price<->return unreconcilable: %d of %d checked, in %d row(s)"
          % (summary["price_unreconciled"], summary["price_checked"],
             summary["rows_price_unverified"]))
    print("rows with no code file: %d | rows citing a missing spec: %d"
          % (summary["rows_no_code"], summary["rows_missing_source_doc"]))
    print("declared t basis: " + ", ".join("%s=%d" % (k, v)
          for k, v in sorted(summary["t_basis_counts"].items())))
    lad = summary["ladder"]
    if lad["import_error"]:
        print("LADDER RE-CHECK UNAVAILABLE: %s" % lad["import_error"])
    else:
        print("status vs %s: %d rows with evidence, %d disagree, %d lose a rung on "
              "de-duped/clustered numbers (%d rows are BLOCKED/GATE/RETIRED, %d have no evidence)"
              % (lad["source"], lad["rows_evidence"], lad["rows_status_conflict"],
                 lad["rows_rung_drop"], lad["rows_hub_managed"], lad["rows_no_evidence"]))

    if a.write_baseline:
        with open(BASELINE, "w") as fh:
            json.dump({"taken_at": summary["generated_at"],
                       "signature": signature(summary)}, fh, indent=2)
        print("baseline written: %s" % BASELINE)
        return 0

    if not a.check:
        with open(OUT_JSON, "w") as fh:
            json.dump(summary, fh, indent=2, sort_keys=True)
        page = render(ledger, summary, payload)
        tmp = OUT_HTML + ".tmp"
        with open(tmp, "w") as fh:
            fh.write(page)
        os.replace(tmp, OUT_HTML)
        print("wrote %s (%d bytes) and %s" % (OUT_HTML, len(page), OUT_JSON))
        return 0

    sig = signature(summary)
    if not os.path.exists(BASELINE):
        print("no baseline; run with --write-baseline first")
        return 0
    base = json.load(open(BASELINE)).get("signature", {})
    diff = {k: (base.get(k), v) for k, v in sig.items() if base.get(k) != v}
    if diff:
        print("AUDIT FINDINGS CHANGED vs baseline:")
        for k, (b, n) in sorted(diff.items()):
            print("  %s: %s -> %s" % (k, b, n))
        return 2
    print("findings match the baseline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
