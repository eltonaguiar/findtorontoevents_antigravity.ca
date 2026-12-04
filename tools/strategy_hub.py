#!/usr/bin/env python3
"""strategy_hub.py — merge every agent's strategy record into one dashboard.

Reads docs/strategy_hub/submissions/*.json (protocol strategy-record/v1),
validates the 9 mandatory fields, computes status from evidence where possible,
flags duplicate registrations instead of hiding them, and renders
docs/strategy_hub/strategies.html + strategies_hub.json.

  python3 tools/strategy_hub.py             # ingest + render
  python3 tools/strategy_hub.py --check     # validate only (exit 2 if bad)
  python3 tools/strategy_hub.py --seed-self # (re)write buffy's submission from
                                            # research/theory_registry_2026_12_03.py

PAPER ONLY. The hub never promotes anything: a status is computed from the
submitted evidence or copied verbatim from a submission that carries it.
"""
from __future__ import annotations

import argparse
import glob
import html
import csv
import datetime as _dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(ROOT, "docs", "strategy_hub")
SUB = os.path.join(HUB, "submissions")
REGISTRY = os.path.join(ROOT, "research", "theory_registry_2026_12_03.py")
BOOK = os.path.join(ROOT, "paper_trading", "theory_lab", "book_state.json")

MANDATORY = ["id", "name", "asset_class", "side", "status", "rule",
             "data_source", "required_n", "falsifier"]
CLASSES = ["CRYPTO", "EQUITY", "ETF", "FOREX", "COMMODITY", "BOND",
           "FUTURES", "PENNY", "MEMECOIN", "OPTIONS", "PREDICTION"]
STATUSES = ["PROVEN", "FORWARD", "CANDIDATE", "ACCUMULATING", "OBSERVE",
            "ELIMINATED", "BLOCKED_ON_DATA"]
COST = {"CRYPTO": 20, "EQUITY": 10, "ETF": 8, "FOREX": 4, "COMMODITY": 12,
        "BOND": 6, "MEMECOIN": 60, "PENNY": 30, "OPTIONS": 25, "FUTURES": 6,
        "PREDICTION": 0}
CLASS_MAP = {"EQUITY_LARGE": "EQUITY", "EQUITY_CHEAP": "PENNY",
             "FUTURES_INDEX": "FUTURES"}
BLOCKED = {"OPTIONS", "FUTURES"}  # no chain / intraday series in the daily panel


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


NOTES = []


def ladder(n, mean, t, pf):
    """Only ever called with real closed-trade evidence."""
    if mean is not None and mean <= 0 and n >= 100:
        return "ELIMINATED"
    if n >= 300 and mean > 0 and t is not None and t >= 3 and (pf or 0) >= 1.3:
        return "PROVEN"
    if n >= 100 and mean > 0 and t is not None and t >= 2 and (pf or 0) >= 1.2:
        return "FORWARD"
    if n >= 30 and mean > 0 and t is not None and t >= 2:
        return "CANDIDATE"
    return "ACCUMULATING"


def load_registry():
    import importlib.util
    spec = importlib.util.spec_from_file_location("reg", REGISTRY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.THEORIES


def lab_rows():
    """The live 5-rule book, with real closed-trade evidence."""
    if not os.path.exists(BOOK):
        return []
    with open(BOOK) as fh:
        state = json.load(fh)
    closed = state.get("closed", [])
    if not closed:
        return []
    groups = {}
    for tr in closed:
        groups.setdefault((tr["cls"], tr["rule"]), []).append(tr)
    rows = []
    for (cls, rule), trs in groups.items():
        vals = [float(t["net_pct"]) for t in trs]
        n = len(vals)
        mean = sum(vals) / n
        var = sum((v - mean) ** 2 for v in vals) / (n - 1) if n > 1 else 0.0
        t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
        wins = sum(v for v in vals if v > 0)
        loss = abs(sum(v for v in vals if v <= 0))
        pf = round(wins / loss, 2) if loss else None
        ac = CLASS_MAP.get(cls, cls)
        rows.append({
            "agent": "buffy", "id": f"LAB-{ac}-{rule}", "name": f"{rule} (live paper book)",
            "asset_class": ac, "side": "LONG", "status": ladder(n, mean, t, pf),
            "rule": f"live book: {rule} on {cls}", "data_source": "yfinance",
            "cost_bps_rt": COST.get(ac, 10), "hold": "see book",
            "required_n": 100,
            "evidence": {"n": n, "mean_net_pct": round(mean, 4),
                         "t": round(t, 2) if t is not None else None, "pf": pf,
                         "window": "live paper book",
                         "trades": [{"symbol": tr.get("sym"),
                                     "side": "LONG" if (tr.get("side") or 1) > 0 else "SHORT",
                                     "signal_ts": tr.get("opened_at"),
                                     "entry_ts": tr.get("opened_at"),
                                     "entry_px": tr.get("entry"),
                                     "exit_ts": tr.get("closed_at"),
                                     "exit_px": tr.get("exit"),
                                     "exit_reason": tr.get("exit_reason"),
                                     "cost_bps_rt": tr.get("cost_bps"),
                                     "gross_pct": tr.get("gross_pct"),
                                     "net_pct": tr.get("net_pct"),
                                     "tier": "LIVE_PAPER"} for tr in trs]},
            "falsifier": "mean net <= 0 at n>=100",
            "paper_book": "paper_trading/theory_lab/book_state.json",
            "last_marked_at": state.get("generated_at"),
            "source_doc": "paper_trading/theory_lab/README.md",
        })
    return rows


def _write_atomic(path, text):
    """Write via a temp file + os.replace so a concurrent reader can never see a
    half-written JSON document. A truncated submission silently removes rows from the
    page; on 2026-12-03 that happened twice because two agents both ran --seed-self."""
    tmp = "%s.tmp.%d" % (path, os.getpid())
    with open(tmp, "w") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _seed_lock(path):
    """Exclusive lock so only one --seed-self writes buffy.json at a time."""
    lock = path + ".lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return None
    os.write(fd, str(os.getpid()).encode())
    return fd


def seed_self():
    os.makedirs(SUB, exist_ok=True)
    rows = []
    if not os.path.exists(REGISTRY):
        # The theory registry was never committed and is absent from disk. Crashing
        # here would take the whole hub down and lose the only surviving copy of the
        # rows, which is the submitted record - so seed from that instead.
        prev = os.path.join(SUB, "buffy.json")
        if os.path.exists(prev):
            with open(prev) as fh:
                rows = json.load(fh).get("strategies") or []
            print("registry missing (%s): seeding from the committed submission (%d rows)"
                  % (os.path.basename(REGISTRY), len(rows)))
    for t in (load_registry() if os.path.exists(REGISTRY) else []):
        ac = CLASS_MAP.get(t["cls"], t["cls"])
        blocked = ac in BLOCKED
        rows.append({
            "agent": "buffy", "id": t["id"], "name": t["name"], "asset_class": ac,
            "side": t["side"], "status": "BLOCKED_ON_DATA" if blocked else "OBSERVE",
            "rule": t["rule"], "data_source": "yfinance" if not blocked else "option-chain/intraday (missing)",
            "cost_bps_rt": COST.get(ac, 10), "hold": t["hold"],
            "required_n": t["req_n"], "falsifier": t["kill"],
            "evidence": {"n": 0, "window": "not yet measured" if not blocked else "no feed"},
            "paper_book": None, "last_marked_at": None,
            "source_doc": "research/theory_registry_2026_12_03.py",
            "bucket": t["cls"],
        })
    rows += lab_rows()
    # load_registry-free seeding starts from the previous submission, so the lab rows
    # were appended again on every run: LAB-EQUITY-SPY200 and LAB-BOND-TLT200 reached
    # 8 copies each. Deduplicate by id, keeping the first (the one already carrying
    # merged ledger evidence), before anything else touches the list.
    _seen = set()
    rows = [r for r in rows if not (r.get("id") in _seen or _seen.add(r.get("id")))]
    led = {}
    lp = os.path.join(ROOT, "research", "theory_lab", "futures_ledger.json")
    if os.path.exists(lp):
        try:
            with open(lp) as fh:
                led = json.load(fh).get("rules", {})
        except Exception:
            led = {}
    for r in rows:
        if r["asset_class"] != "FUTURES":
            continue
        key = r["name"] if r["name"] in led else slug(r["name"])
        if key in led:
            v = led[key]
            r["evidence"] = {"n": len(v["trades"]), "window": v["window"],
                             "universe": v["universe"], "trades": v["trades"]}
            r["status"] = "OBSERVE"
            r["data_source"] = "data/cache/futures_roll (continuous, local)"
            r["code_path"] = "tools/futures_rule_backtest.py"
    # Intraday-measured FUTURES rules (tools/intraday_rule_backtest.py). A row that
    # was BLOCKED_ON_DATA becomes measured only when a real ledger exists for it.
    for _lname, _ldefault in (("intraday_ledger.json", "tools/intraday_rule_backtest.py"),
                             ("observe_ledger.json", "tools/hub_observe_scan.py")):
      il = os.path.join(ROOT, "research", "theory_lab", _lname)
      if os.path.exists(il):
        try:
            with open(il) as fh:
                irules = json.load(fh).get("rules", {})
        except Exception:
            irules = {}
        for key, v in irules.items():
            for r in rows:
                if r["name"] != key:
                    continue
                trs = v.get("trades") or []
                if not trs:
                    continue
                r["evidence"] = {"n": len(trs), "window": v.get("window"),
                                 "universe": v.get("universe"), "trades": trs}
                # A family proxy on a representative basket is measurable but is NOT the
                # row's own rule on the row's own symbols; say so on the row itself.
                if v.get("proxy_universe") or v.get("family"):
                    r["evidence"]["measure_note"] = (
                        "family-proxy BACKTEST: %s on %s; status stays %s because a proxy "
                        "must not advance the ladder" % (v.get("family", "family"),
                                                         ",".join(v.get("universe") or []),
                                                         r["status"]))
                # The drilldown must describe what was MEASURED, not the pre-registered
                # prose - a stop rule that differs from the code is a silent mismatch.
                if v.get("rule"):
                    r["rule"] = v["rule"]
                if v.get("falsifier"):
                    r["falsifier"] = v["falsifier"]
                if v.get("window"):
                    r["window"] = v["window"]
                if v.get("universe"):
                    r["universe"] = v["universe"]
                    r["symbols"] = v["universe"]
                r["status"] = "OBSERVE"
                r["data_source"] = v.get("data_source", r.get("data_source"))
                r["code_path"] = v.get("code_path", "tools/intraday_rule_backtest.py")
    # Buy-and-hold baselines (tools/buyhold_baseline.py). These are ROWS, not just
    # evidence: without them the page can only compare rules with SPY and never
    # answers "should I just buy NVDA and hold?".
    bl = os.path.join(ROOT, "research", "theory_lab", "buyhold_ledger.json")
    if os.path.exists(bl):
        try:
            with open(bl) as fh:
                brules = json.load(fh).get("rules", {})
        except Exception:
            brules = {}
        have = {r["id"] for r in rows}
        for key, v in brules.items():
            trs = v.get("trades") or []
            base = dict(v.get("row") or {})
            if not trs or not base:
                continue
            ev = {"n": len(trs), "window": v.get("window"), "universe": v.get("universe"),
                  "trades": trs,
                  "measure_note": "buy-and-hold baseline: one trade per calendar year, vendor closes, no dividends"}
            if base["id"] in have:
                for r in rows:
                    if r["id"] == base["id"]:
                        r["evidence"] = ev
                        r["horizon"] = "LONG_TERM"
            else:
                base["evidence"] = ev
                base["horizon"] = "LONG_TERM"
                base["code_path"] = v.get("code_path", "tools/buyhold_baseline.py")
                base["data_source"] = v.get("data_source", base.get("data_source"))
                base.setdefault("paper_book", None)
                base.setdefault("last_marked_at", None)
                rows.append(base)
                have.add(base["id"])
    # EQUITY and BOND measured on cached daily bars (tools/equity_bond_measure.py).
    # Without this the per-class strip is empty outside five classes even though
    # the bars were already in the repo; these rows are append-only measurements.
    ebl = os.path.join(ROOT, "research", "theory_lab", "equity_bond_ledger.json")
    if os.path.exists(ebl):
        try:
            with open(ebl) as fh:
                ebrules = json.load(fh).get("rules", {})
        except Exception:
            ebrules = {}
        for name in sorted(ebrules):
            v = ebrules[name]
            trs = v.get("trades") or []
            vals = [float(t["net_pct"]) for t in trs]
            n = len(vals)
            if not n:
                continue
            mean = sum(vals) / n
            var = (sum((x - mean) ** 2 for x in vals) / (n - 1)) if n > 1 else 0.0
            tstat = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
            wins = sum(x for x in vals if x > 0)
            loss = abs(sum(x for x in vals if x <= 0))
            pf = round(wins / loss, 2) if loss else None
            rows.append({
                "agent": "buffy", "id": v.get("id") or name, "name": name,
                "asset_class": v["asset_class"], "side": "LONG",
                "status": ladder(n, mean, tstat, pf),
                "rule": v["rule"], "data_source": v["data_source"],
                "cost_bps_rt": v["cost_bps_rt"], "hold": "until SMA200 exit",
                "required_n": 100, "falsifier": v["falsifier"],
                "evidence": {"n": n, "mean_net_pct": round(mean, 4),
                             "t": round(tstat, 2) if tstat is not None else None,
                             "pf": pf, "window": v["window"],
                             "universe": v["universe"], "trades": trs},
                "code_path": v["code_path"],
                "bucket": v["asset_class"],
                "paper_book": None,
                "last_marked_at": __import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc).isoformat(),
                "source_doc": "research/theory_lab/equity_bond_ledger.json",
            })
    doc = {"agent": "buffy", "generated_at": __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc).isoformat(),
        "protocol": "strategy-record/v1",
        "notes": "112 pre-registered theories + the live 5-rule paper book",
        "strategies": rows}
    path = os.path.join(SUB, "buffy.json")
    fd = _seed_lock(path)
    if fd is None:
        print(f"{path} is locked by another seeder - skipping this run")
        return path
    try:
        _write_atomic(path, json.dumps(doc, indent=2))
        print(f"seeded {path} with {len(rows)} strategies")
    finally:
        os.close(fd)
        try:
            os.unlink(path + ".lock")
        except OSError:
            pass
    return path


def ingest():
    files = sorted(glob.glob(os.path.join(SUB, "*.json")))
    errors, rows, agents = [], [], []
    for p in files:
        try:
            with open(p) as fh:
                d = json.load(fh)
        except Exception as e:
            errors.append(f"{os.path.basename(p)}: unreadable ({e})")
            continue
        if d.get("protocol") != "strategy-record/v1":
            errors.append(f"{os.path.basename(p)}: protocol must be strategy-record/v1")
            continue
        agents.append(d.get("agent") or os.path.basename(p)[:-5])
        for s in d.get("strategies", []):
            missing = [k for k in MANDATORY if s.get(k) in (None, "")]
            if missing:
                errors.append(f"{d.get('agent')}/{s.get('id', '?')}: missing {','.join(missing)}")
                continue
            if s["asset_class"] not in CLASSES:
                errors.append(f"{d.get('agent')}/{s['id']}: bad asset_class {s['asset_class']}")
                continue
            if s["status"] not in STATUSES:
                errors.append(f"{d.get('agent')}/{s['id']}: bad status {s['status']}")
                continue
            ev = s.get("evidence") or {}
            s = dict(s)
            s["agent"] = d.get("agent")
            s["source_file"] = os.path.basename(p)
            s["code_path"] = (s.get("code_path") or s.get("source_doc")
                              or (d.get("code_path") if isinstance(d.get("code_path"), str) else ""))
            rows.append(s)
    # The ledger is the source of truth. If per-trade rows exist, recompute n / mean / t
    # from them and derive the status from the pre-registered ladder - never trust a
    # headline that shipped alongside its own trades, because the two can disagree.
    for s in rows:
        ev = dict(s.get("evidence") or {})
        tr = ev.get("trades")
        if isinstance(tr, list) and tr:
            nets = [float(t["net_pct"]) for t in tr if isinstance(t.get("net_pct"), (int, float))]
            if not nets:
                continue
            n = len(nets)
            mean = sum(nets) / n
            var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
            t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
            headline_mean = ev.get("mean_net_pct")
            headline_n = ev.get("n")
            headline_pf = ev.get("pf")
            # PF = sum(wins) / abs(sum(losses)) — never win-count / loss-sum (units break).
            wins = sum(x for x in nets if x > 0)
            loss = abs(sum(x for x in nets if x <= 0))
            pf = round(wins / loss, 2) if loss else None
            ev["n"], ev["mean_net_pct"] = n, round(mean, 4)
            ev["t"] = round(t, 2) if t is not None else None
            ev["pf"] = pf
            ev["headline"] = {"n": headline_n, "mean_net_pct": headline_mean,
                              "t": ev.get("t") if headline_n == n and headline_mean == round(mean, 4) else None,
                              "pf": headline_pf}
            if isinstance(headline_mean, (int, float)) and abs(headline_mean - mean) > 1e-6:
                ev["ledger_vs_headline"] = round(mean - headline_mean, 4)
            if isinstance(headline_pf, (int, float)) and pf is not None and abs(headline_pf - pf) > 1e-6:
                ev["ledger_vs_headline_pf"] = round(pf - headline_pf, 4)
            s["evidence"] = ev
            _tiers = {tr.get("tier") for tr in tr if tr.get("tier")}
            tier = list(_tiers)[0] if len(_tiers) == 1 else None
            s["status"] = ladder(n, mean, t, pf)
            # FORWARD and PROVEN mean "validated ahead of the data". A bar replay cannot
            # earn those words no matter how good the t-stat is; it caps at CANDIDATE.
            if str(tier).upper() == "BACKTEST" and s["status"] in ("FORWARD", "PROVEN"):
                s["status"] = "CANDIDATE"
                s["status_note"] = "capped: BACKTEST evidence cannot be FORWARD/PROVEN"
            # A family-proxy measurement is evidence about the FAMILY, not about the
            # row's own rule on its own symbols, so it may neither promote nor kill the
            # row. Without this cap the scanner silently eliminated 6 rows and promoted
            # 1 on a proxy - the ladder must only move on the rule's own trades.
            if str(ev.get("measure_note") or "").startswith("family-proxy"):
                s["status"] = "OBSERVE"
                s["status_source"] = "proxy measurement - ladder not applied"
            else:
                s["status_source"] = "computed from ledger"

    # One id must appear once. Keep the copy with the most trades (freshest evidence)
    # and record the collision instead of silently rendering two rows.
    _byid = {}
    _deduped = []
    for s in rows:
        prev = _byid.get(s["id"])
        if prev is None:
            _byid[s["id"]] = s
            _deduped.append(s)
            continue
        keep, drop = (s, prev) if len(((s.get("evidence") or {}).get("trades") or [])) > \
            len(((prev.get("evidence") or {}).get("trades") or [])) else (prev, s)
        NOTES.append("%s: duplicate id %s - kept the copy with n=%s"
                     % (s.get("agent"), s["id"], (keep.get("evidence") or {}).get("n")))
        if keep is s:
            _deduped[_deduped.index(prev)] = s
            _byid[s["id"]] = s
    rows = _deduped

    # duplicate registrations are surfaced, never dropped
    seen = {}
    for s in rows:
        key = (s["asset_class"], slug(s["name"]))
        seen.setdefault(key, []).append(s)
    for key, group in seen.items():
        if len(group) > 1:
            names = ", ".join(sorted({g["agent"] for g in group}))
            for s in group:
                s["duplicate_of"] = [g["id"] for g in group if g["id"] != s["id"]]
                s["cross_agent"] = names
    return rows, errors, agents


def is_alias(s):
    """An alias row declares that two agents are the same desk. It is a fact about the
    fleet, not a strategy: it must not be counted, pooled, or listed as a pick."""
    return bool(s.get("alias_of")) or "alias" in str(s.get("name", "")).lower()


def has_ledger(s):
    """Trackable only if it ships per-trade rows (PROTOCOL.md, Evidence minimum v1.1).

    A submitted n/mean/t triple with no rows behind it is a claim, not evidence: nobody
    can re-derive it, check the entry times, or see whether one trade carried the mean.
    """
    ev = s.get("evidence") or {}
    return isinstance(ev.get("trades"), list) and len(ev["trades"]) > 0


def class_performance(rows):
    """Closed-trade evidence pooled per asset class.

    Pooling is fixed-effect across disjoint strategy strata: the mean is n-weighted and
    each strategy's standard error is recovered from its own (mean, t) pair, SE = |mean|/|t|.
    This is deliberately NOT a per-trade t and does not replace the day-clustered t; it
    only stops one thin strategy from making a whole class look stronger than it is.
    A class with no closed trades reports closed_n = 0 and no mean/t rather than a zero.
    """
    out = {}
    for c in CLASSES:
        rs = [s for s in rows if s["asset_class"] == c]
        if not rs:
            continue
        num = den = var = 0.0
        with_ev = 0
        for s in rs:
            ev = s.get("evidence") or {}
            n = ev.get("n") or 0
            m = ev.get("mean_net_pct")
            t = ev.get("t")
            if not n:
                continue
            if not has_ledger(s):
                continue  # aggregate-only claim: excluded from every headline number
            with_ev += 1
            den += n
            if isinstance(m, (int, float)):
                num += n * m
                if isinstance(t, (int, float)) and t:
                    se = abs(m) / abs(t)
                    var += (n * se) ** 2
        pm = (num / den) if den else None
        pt = None
        if den and var:
            se_pool = (var ** 0.5) / den
            if se_pool:
                pt = pm / se_pool
        out[c] = {"strategies": len(rs), "with_closed_evidence": with_ev,
                  "closed_n": int(den),
                  "mean_net_pct": round(pm, 4) if pm is not None else None,
                  "pooled_t": round(pt, 2) if pt is not None else None}
    return out



_SPY = {}


def spy_series():
    """SPY daily closes, cached. The benchmark every row is judged against."""
    if _SPY:
        return _SPY
    for rel in ("data/cache/live_daily/SPY.csv", "data/research_cache/SPY.csv"):
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            continue
        try:
            rr = list(csv.reader(open(p)))
            hdr = [h.strip().lower() for h in rr[0]]
            di = next(i for i, h in enumerate(hdr) if "date" in h or "datetime" in h)
            ci = next(i for i, h in enumerate(hdr) if h == "close")
            for r in rr[1:]:
                try:
                    _SPY[r[di][:10]] = float(r[ci])
                except (ValueError, IndexError):
                    pass
            break
        except (OSError, StopIteration):
            continue
    if not _SPY:
        # A worktree without the gitignored cache would otherwise report every row as
        # "no benchmark" and silently drop the laggards from the page.
        try:
            import yfinance as yf
            df = yf.download("SPY", period="10y", interval="1d", progress=False,
                             auto_adjust=False)
            if getattr(df.columns, "nlevels", 1) > 1:
                df.columns = [c[0] for c in df.columns]
            for ts_, row in df.dropna().iterrows():
                _SPY[str(ts_)[:10]] = float(row["Close"])
        except Exception:
            pass
    return _SPY


def _dts(x):
    s = str(x or "").replace("Z", "+00:00")
    try:
        return _dt.datetime.fromisoformat(s)
    except ValueError:
        try:
            return _dt.datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None


def benchmark_vs_spy(s):
    """Annualised excess over SPY buy-and-hold on the row's OWN trade window.

    Per-trade means hide the question a user actually asks: would holding the index
    have beaten this? Both sides are compounded over the same first-to-last-trade
    dates, so a long-running strategy cannot be flattered by a short index window.
    Rows with fewer than 5 dated trades or under ~6 weeks get no verdict rather
    than a noisy one.
    """
    tr = [x for x in ((s.get("evidence") or {}).get("trades") or [])
          if isinstance(x.get("net_pct"), (int, float))]
    dated = [(_dts(x.get("exit_ts") or x.get("entry_ts")), x["net_pct"]) for x in tr]
    dated = [x for x in dated if x[0]]
    if len(dated) < 5:
        return None
    dated.sort(key=lambda x: x[0])
    spy = spy_series()
    if not spy:
        return None
    a, b = dated[0][0].date().isoformat(), dated[-1][0].date().isoformat()
    ks = [k for k in spy if a <= k <= b]
    yrs = (dated[-1][0] - dated[0][0]).days / 365.25
    if len(ks) < 2 or yrs <= 0.12:
        return None
    eq = 1.0
    for _, pct in dated:
        eq *= (1 + pct / 100.0)
    # A ledger with a sub -100% trade drives compounded equity to zero or below;
    # a fractional power of a negative base is complex, so clamp to a total loss.
    strat = -100.0 if eq <= 0 else (eq ** (1 / yrs) - 1) * 100
    bench = ((spy[ks[-1]] / spy[ks[0]]) ** (1 / yrs) - 1) * 100
    return {"benchmark": "SPY buy-and-hold", "window": "%s to %s" % (a, b),
            "strat_ann_pct": round(strat, 1), "bench_ann_pct": round(bench, 1),
            "excess_ann_pct": round(strat - bench, 1),
            "verdict": "LAGS_BENCHMARK" if strat < bench else "BEATS_BENCHMARK"}



HORIZONS = [("INTRADAY", "intraday", 0, 1), ("SHORT", "1-5d", 1, 5),
            ("SWING", "5-30d", 5, 30), ("POSITION", "1-4mo", 30, 120),
            ("LONG_TERM", ">4mo", 120, 10 ** 9)]


def current_pick_of(s):
    """Open pick from evidence.current_pick or top-level current_pick (schema v1.1)."""
    return ((s.get("evidence") or {}).get("current_pick") or s.get("current_pick"))

def horizon_of(s):
    """Holding horizon, recomputed from the trades when they exist.

    The declared `hold` field is a promise; the trade timestamps are what happened.
    When at least three dated trades exist the measured median wins and the source
    says so, because "1-3d" declared but 21 days held is a different strategy.
    """
    tr = [x for x in ((s.get("evidence") or {}).get("trades") or [])
          if isinstance(x.get("net_pct"), (int, float))]
    holds = []
    for x in tr:
        a, b = _dts(x.get("entry_ts") or x.get("signal_ts")), _dts(x.get("exit_ts") or x.get("entry_ts"))
        if a and b:
            holds.append((b - a).total_seconds() / 86400.0)
    med = None
    src = "declared"
    if len(holds) >= 3:
        holds.sort()
        med = holds[len(holds) // 2]
        src = "trades"
    elif s.get("horizon") in [h[0] for h in HORIZONS]:
        h = [x for x in HORIZONS if x[0] == s["horizon"]][0]
        return {"code": h[0], "label": h[1], "median_hold_days": None, "source": "declared"}
    else:
        hold = str(s.get("hold") or "").lower()
        m = re.search(r"(\d+)\s*-\s*(\d+)\s*([dm])", hold)
        if m:
            days = (float(m.group(1)) + float(m.group(2))) / 2 * (1 if m.group(3) == "d" else 30)
            med = days
        elif re.search(r"\bmonth|\bmo\b", hold):
            med = 45.0
        elif re.search(r"\byear", hold):
            med = 400.0
        elif re.search(r"\b\d+\s*h", hold):
            med = 0.2
        if med is None:
            return {"code": None, "label": "undeclared", "median_hold_days": None, "source": "none"}
    for code, label, lo, hi in HORIZONS:
        if lo <= med < hi:
            return {"code": code, "label": label, "median_hold_days": round(med, 1), "source": src}
    return {"code": None, "label": "undeclared", "median_hold_days": None, "source": "none"}


def symbol_stats(trades):
    """Per-symbol math behind a row's headline mean.

    A pooled mean of +0.39% over 86 trades hides that 3 symbols carry almost all of
    the t-stat. This is the breakdown that lets someone check it: n, mean, t, win
    rate, median hold and the first/last date each symbol traded.
    """
    by = {}
    for t_ in trades:
        s = t_.get("symbol") or "?"
        b = by.setdefault(s, {"symbol": s, "nets": [], "holds": [], "first": None,
                              "last": None, "long": 0, "short": 0})
        if isinstance(t_.get("net_pct"), (int, float)):
            b["nets"].append(t_["net_pct"])
        a, c = _dts(t_.get("entry_ts") or t_.get("signal_ts")), _dts(t_.get("exit_ts") or t_.get("entry_ts"))
        if a and c:
            b["holds"].append((c - a).total_seconds() / 86400.0)
            b["first"] = b["first"] or a
            b["last"] = c
        b["long" if str(t_.get("side")).upper() == "LONG" else "short"] += 1
    out = []
    for s, b in by.items():
        nets = b["nets"]
        if not nets:
            continue
        m = sum(nets) / len(nets)
        sd = (sum((x - m) ** 2 for x in nets) / (len(nets) - 1)) ** 0.5 if len(nets) > 1 else 0.0
        holds = sorted(b["holds"])
        out.append({"symbol": s, "n": len(nets), "mean_pct": round(m, 4),
                    "t": round(m / (sd / len(nets) ** 0.5), 2) if sd else None,
                    "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / len(nets), 1),
                    "med_hold_d": round(holds[len(holds) // 2], 1) if holds else None,
                    "first": b["first"].date().isoformat() if b["first"] else None,
                    "last": b["last"].date().isoformat() if b["last"] else None,
                    "long": b["long"], "short": b["short"]})
    out.sort(key=lambda x: -x["n"])
    return out


def span_stats(trades):
    """Calendar span and trade rate: what the return % is actually per."""
    ds = [( _dts(x.get("entry_ts") or x.get("signal_ts")), _dts(x.get("exit_ts") or x.get("entry_ts")))
          for x in trades]
    ds = [(a, b) for a, b in ds if a]
    if len(ds) < 2:
        return {}
    first = min(a for a, _ in ds)
    last = max((b or a) for a, b in ds)
    days = max(1, (last - first).days)
    holds = sorted((b - a).total_seconds() / 86400.0 for a, b in ds if b)
    n = sum(1 for x in trades if isinstance(x.get("net_pct"), (int, float)))
    return {"first": first.date().isoformat(), "last": last.date().isoformat(),
            "days": days, "years": round(days / 365.25, 2),
            "n": n, "trades_per_year": round(n / (days / 365.25), 1) if days else None,
            "median_hold_days": round(holds[len(holds) // 2], 1) if holds else None,
            "mean_hold_days": round(sum(holds) / len(holds), 1) if holds else None}


def _fmt_px(v, digits=2):
    """Human price for OPEN table — avoid float dump like 739.6300048828125."""
    if v is None or v == "":
        return "-"
    try:
        return ("%." + str(digits) + "f") % float(v)
    except (TypeError, ValueError):
        return str(v)


def _fmt_pct(v, digits=3):
    if v is None or v == "":
        return "-"
    try:
        return ("%+." + str(digits) + "f") % float(v)
    except (TypeError, ValueError):
        return str(v)


def _stamp(x):
    """(UTC, America/New_York) strings for one timestamp, or (None, None).

    Audit needs the clock, not just a date: entry and exit in both UTC and ET, with
    the zone abbreviation, so an 04:00 UTC fill is visibly 23:00 EST the day before.
    """
    d = _dts(x)
    if not d:
        return (None, None)
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)
    utc = d.astimezone(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
    try:
        from zoneinfo import ZoneInfo
        et = d.astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M %Z")
    except Exception:
        et = d.strftime("%Y-%m-%d %H:%M UTC")
    return (utc, et)


def _trade_row(s, x, idx=0):
    """One closed trade, normalised for display and for trade_log.csv."""
    eu, ee = _stamp(x.get("entry_ts") or x.get("signal_ts"))
    xu, xe = _stamp(x.get("exit_ts"))
    a = _dts(x.get("entry_ts") or x.get("signal_ts"))
    b = _dts(x.get("exit_ts"))
    return {
        "trade_id": "%s:%s:%d" % (s.get("agent"), s.get("id"), idx),
        "agent": s.get("agent"), "row_id": s.get("id"), "row": s.get("name"),
        "symbol": x.get("symbol"), "side": x.get("side"),
        "entry_utc": eu, "entry_et": ee, "exit_utc": xu, "exit_et": xe,
        "hold_days": round((b - a).total_seconds() / 86400.0, 2) if (a and b) else None,
        "gross_pct": x.get("gross_pct"), "net_pct": x.get("net_pct"),
        "cost_bps_rt": x.get("cost_bps_rt"), "exit_reason": x.get("exit_reason"),
        "tier": x.get("tier"), "tp": x.get("tp"), "sl": x.get("sl"),
    }


def trade_records(rows):
    recs = []
    for s in rows:
        for i, x in enumerate((s.get("evidence") or {}).get("trades") or []):
            recs.append(_trade_row(s, x, i))
    recs.sort(key=lambda r: (r["exit_utc"] or "", r["entry_utc"] or ""), reverse=True)
    return recs


TRADE_LOG_COLS = ["trade_id", "agent", "row_id", "row", "symbol", "side",
                  "entry_utc", "entry_et", "exit_utc", "exit_et", "hold_days",
                  "gross_pct", "net_pct", "cost_bps_rt", "exit_reason", "tier", "tp", "sl"]


def write_trade_log(recs):
    """Durable, auditable export: every closed trade with UTC and ET stamps."""
    path = os.path.join(HUB, "trade_log.csv")
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=TRADE_LOG_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(recs)
    return path


CLASS_BASELINE = {"CRYPTO": "BH-BTC", "EQUITY": "BH-SPY", "ETF": "BH-SPY",
                  "COMMODITY": "BH-GLD", "MEMECOIN": "BH-BTC"}


def class_leaderboard(rows):
    """Every row against the buy-and-hold baseline of its OWN class.

    SPY is the right yardstick for an equity rule and the wrong one for a crypto
    rule, so a single SPY column understates a crypto row and overstates a bond row.
    This compares each row with the baseline a holder of that class could actually
    have bought, and says which baseline was used.
    """
    by_id = {r["id"]: r for r in rows}
    out = []
    for r in rows:
        if r["id"].startswith("BH-"):
            continue  # a baseline is the yardstick, not a competitor
        bid = CLASS_BASELINE.get(r["asset_class"])
        base = by_id.get(bid) if bid else None
        if not base:
            continue
        rs = (r.get("benchmark") or {}).get("strat_ann_pct")
        bs = (base.get("benchmark") or {}).get("strat_ann_pct")
        if rs is None or bs is None:
            continue
        out.append({"id": r["id"], "name": r["name"], "class": r["asset_class"],
                    "baseline": base["name"], "baseline_symbol": base["name"].replace("buyhold_", "").upper(),
                    "row_ann_pct": rs, "baseline_ann_pct": bs,
                    "excess_pct": round(rs - bs, 1),
                    "horizon": (r.get("horizon") or {}).get("label"),
                    "status": r["status"],
                    "flag": ("IMPLAUSIBLE" if rs > 200 else
                             "SHORT_WINDOW" if rs > 60 else "")})
    out.sort(key=lambda x: -x["excess_pct"])
    return out


def render(rows, errors, agents):
    os.makedirs(HUB, exist_ok=True)
    aliases = [s for s in rows if is_alias(s)]
    rows = [s for s in rows if not is_alias(s)]
    counts = {}
    for s in rows:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    # Benchmark every row BEFORE the payload snapshot, otherwise the page shows the
    # verdict while strategies_hub.json - the machine-readable artifact - omits it.
    for _s in rows:
        _s["benchmark"] = benchmark_vs_spy(_s)
        _s["horizon"] = horizon_of(_s)
    _recs = trade_records(rows)
    payload = {
        "protocol": "strategy-record/v1",
        "generated_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(),
        "agents": agents, "count": len(rows), "status_counts": counts,
        "validation_errors": errors, "dedupe_notes": NOTES, "money_ready": False,
        "disclaimer": "PAPER ONLY - no orders, no capital, not investment advice",
        "class_performance": class_performance(rows),
        "class_baseline_leaderboard": class_leaderboard(rows),
        # Prefer evidence.current_pick; also accept top-level current_pick (schema v1.1).
        "open_picks": [{"agent": s["agent"], "row_id": s["id"], "row": s["name"], **p}
                       for s in rows for p in [current_pick_of(s)]
                       if p],
        "recent_closed": _recs[:40], "closed_trade_count": len(_recs),
        "strategies": rows,
    }
    _write_atomic(os.path.join(HUB, "strategies_hub.json"), json.dumps(payload, indent=2))
    write_trade_log(_recs)

    trs = []
    for s in sorted(rows, key=lambda r: (CLASSES.index(r["asset_class"]),
                                         STATUSES.index(r["status"]), r["name"])):
        ev = s.get("evidence") or {}
        n = ev.get("n", 0)
        t = ev.get("t")
        mean = ev.get("mean_net_pct")
        dup = f'<span class="dup" title="{html.escape(s.get("cross_agent",""))}">DUP</span>' if s.get("duplicate_of") else ""
        cp = str(s.get("code_path") or "")
        if cp and os.path.exists(os.path.join(ROOT, cp)):
            code_cell = "<a href='/code/%s' target='_blank'>%s</a>" % (
                html.escape(cp), html.escape(os.path.basename(cp)))
        elif cp:
            code_cell = "<span class='ext' title='%s'>%s</span>" % (
                html.escape(cp), html.escape(os.path.basename(cp.replace("\\", "/"))))
        else:
            code_cell = "<span class='ext'>not supplied</span>"
        _tr = (s.get("evidence") or {}).get("trades") or []
        _tiers = {t.get("tier") for t in _tr if t.get("tier")}
        _tier = _tiers.pop() if len(_tiers) == 1 else ("MIXED" if _tiers else "")
        _valid = {"BACKTEST", "PAPER_FORWARD", "LIVE_PAPER"}
        if _tier and str(_tier).upper() in _valid:
            _label = str(_tier).upper()
        elif _tier:
            _label = "tier unstated (%s)" % html.escape(str(_tier)[:14])
        else:
            _label = "tier unstated"
        s["tier"] = _label
        prov = ("LEDGER &middot; " + _label) if has_ledger(s) else (
            "NOT TRACKABLE" if n else "&mdash;")
        # A kill from a backtest is a weaker verdict than a kill from forward paper.
        # They must not render identically.
        st_disp = s["status"]
        if s["status"] == "ELIMINATED" and _label == "BACKTEST":
            st_disp = "ELIMINATED (BACKTEST)"
        elif s["status"] == "ELIMINATED" and _label == "PAPER_FORWARD":
            st_disp = "ELIMINATED (FORWARD)"
        _bench = benchmark_vs_spy(s)
        s["benchmark"] = _bench
        pcls = "p-led" if has_ledger(s) else ("p-not" if n else "p-none")
        # "Beats SPY" must not be printed for a rule that loses money just because
        # the index fell further in the same window - that is a smaller loss, not an edge.
        _hz = s.get("horizon") or {}
        hzcell = ("<span class='hz'>%s</span><br><span class='hzsub'>%s</span>"
                  % (html.escape(_hz.get("label") or "undeclared"),
                     html.escape(_hz.get("source") or ""))) if _hz else "-"
        lag_html = ("" if not _bench else
                    ("<br><span class='lag'>LOSES %+.1f%%/yr</span>" % _bench["strat_ann_pct"]
                     if _bench["strat_ann_pct"] <= 0 else
                     "<br><span class='lag'>LAGS SPY %+.1f%%/yr</span>" % _bench["excess_ann_pct"]
                     if _bench["verdict"] == "LAGS_BENCHMARK" else
                     "<br><span class='beat'>beats SPY %+.1f%%/yr</span>" % _bench["excess_ann_pct"]))
        evd = s.get("evidence") or {}
        # PF fallback if ingest did not recompute (should be rare). Sum of wins /
        # abs(sum of losses) — never win-count (that produced PF 0.28 on a 2.15 book).
        if evd.get("pf") is None and _tr:
            _nets = [x["net_pct"] for x in _tr if isinstance(x.get("net_pct"), (int, float))]
            _g = sum(x for x in _nets if x > 0)
            _l = abs(sum(x for x in _nets if x <= 0))
            if _l:
                evd["pf"] = round(_g / _l, 2)
        detail = {
            "id": s["id"], "name": s["name"], "agent": s["agent"],
            "class": s["asset_class"], "status": s["status"], "tier": _label,
            "side": s["side"], "rule": s["rule"], "falsifier": s["falsifier"],
            "hold": s.get("hold"), "cost_bps_rt": s.get("cost_bps_rt"), "horizon": _hz,
            "required_n": s.get("required_n"), "data_source": s.get("data_source"),
            "window": evd.get("window"), "universe": evd.get("universe"),
            "symbols": sorted({x.get("symbol") for x in (evd.get("trades") or []) if x.get("symbol")})[:15],
            "open_pick": (evd.get("current_pick") or s.get("current_pick")),
            "status_source": s.get("status_source"), "source_file": s.get("source_file"),
            "last_trades": [_trade_row(s, x) for x in (evd.get("trades") or [])[-5:]],
            "code_path": s.get("code_path"), "source_doc": s.get("source_doc"),
            "benchmark": _bench,
            "by_symbol": symbol_stats(evd.get("trades") or []),
            "span": span_stats(evd.get("trades") or []),
        }
        trs.append(
            "<tr class='row' data-cls='{cls}' data-agent='{ag}' data-status='{st}' data-trackable='{tk}'"
            " data-hz='{hz}'"
            " data-n='{nv}' data-mean='{meanv}' data-t='{tv}' data-pf='{pfv}' data-rank='{rk}' data-name='{namea}' data-detail='{detail}'>"
            "<td>{cls}</td><td>{ag}</td><td><b>{name}</b> {dup}<br><span class='rule'>{rule}</span></td>"
            "<td>{side}</td><td>{hzcell}</td><td class='st s-{st}'>{stdisp}{lag}</td><td class='prov {pcls}'>{prov}</td>"
            "<td class='num'>{n}</td><td class='num'>{mean}</td><td class='num'>{t}</td><td class='num'>{pf}</td>"
            "<td>{src}</td><td class='code'>{code}</td><td class='fals'>{fals}</td></tr>".format(
                cls=s["asset_class"], ag=html.escape(str(s["agent"])), st=s["status"],
                name=html.escape(s["name"]), dup=dup, rule=html.escape(s["rule"][:170]),
                side=s["side"], prov=prov, pcls=pcls, stdisp=st_disp, lag=lag_html, hzcell=hzcell, hz=(_hz.get("code") or ""),
                tk=1 if has_ledger(s) else 0, n=n if n is not None else "",
                nv=n if n is not None else 0, meanv=mean if isinstance(mean, (int, float)) else "",
                tv=t if t is not None else "",
                pfv=evd.get("pf") if isinstance(evd.get("pf"), (int, float)) else "",
                rk=STATUSES.index(s["status"]),
                namea=html.escape(s["name"], quote=True),
                detail=html.escape(json.dumps(detail), quote=True),
                mean=f"{mean:+.3f}" if isinstance(mean, (int, float)) else "-",
                t=t if t is not None else "-",
                pf=("%0.2f" % evd["pf"]) if isinstance(evd.get("pf"), (int, float)) else "-",
                src=html.escape(str(s["data_source"])[:40]), code=code_cell,
                fals=html.escape(str(s["falsifier"])[:120])))

    perf = class_performance(rows)
    excluded = sum(1 for s in rows
                   if ((s.get("evidence") or {}).get("n") or 0) > 0 and not has_ledger(s))
    cards = []
    for c, d in perf.items():
        m = d["mean_net_pct"]
        t = d["pooled_t"]
        tone = "pos" if (m or 0) > 0 else ("neg" if (m or 0) < 0 else "flat")
        cards.append(
            "<div class='card' data-cls='%s'><div class='cname'>%s</div>"
            "<div class='cbig %s'>%s</div>"
            "<div class='csub'>closed n <b>%d</b> &middot; pooled t <b>%s</b></div>"
            "<div class='csub2'>%d/%d strategies with closed trades</div></div>" % (
                c, c, tone, ("%+.2f%%" % m) if m is not None else "&mdash;",
                d["closed_n"], ("%.2f" % t) if t is not None else "&mdash;",
                d["with_closed_evidence"], d["strategies"]))
    strip_html = "".join(cards)
    lb = payload["class_baseline_leaderboard"]
    def _lbrow(x):
        tone = "beat" if x["excess_pct"] > 0 else "lag"
        return ("<tr><td>%s</td><td>%s</td><td>%s</td><td class='num'>%+.1f%%</td>"
                "<td class='num'>%s</td><td class='num %s'>%+.1f%%</td><td>%s%s</td></tr>"
                % (html.escape(x["class"]), html.escape(x["name"][:34]),
                   html.escape(x["baseline"]), x["row_ann_pct"],
                   ("%+.1f%%" % x["baseline_ann_pct"]), tone, x["excess_pct"],
                   html.escape(str(x.get("horizon") or "-")),
                   (" <span class='lbtab-flag'>" + x["flag"] + "</span>") if x.get("flag") else ""))
    lb_html = ("<h3>Each row against buying and holding its own class</h3>"
               "<div class='meta'>SPY is the wrong yardstick for crypto and the wrong one for bonds. "
               "This compares each row with the class baseline a holder could actually buy "
               "(ETF/EQUITY&rarr;SPY, CRYPTO&rarr;BTC, COMMODITY&rarr;GLD); classes with no baseline "
               "are omitted rather than guessed.</div>"
               "<table class='lbtab'><tr><th>class</th><th>row</th><th>baseline</th>"
               "<th>row ann.</th><th>baseline ann.</th><th>excess</th><th>horizon</th></tr>"
               + "".join(_lbrow(x) for x in lb[:8])
               + ("" if len(lb) <= 8 else
                  "<tr><td colspan='7' class='meta'>... and the worst 4 of %d</td></tr>" % len(lb)
                  + "".join(_lbrow(x) for x in lb[-4:]))
               + "</table>") if lb else ""

    excl_html = ("" if not excluded else
                 "<b>%d</b> row(s) report n&gt;0 with no per-trade ledger and are excluded "
                 "from these numbers (see Evidence minimum v1.1)." % excluded)
    if aliases:
        excl_html += (" &nbsp; <b>%d alias declaration(s)</b> not counted: %s." % (
            len(aliases), ", ".join("%s &rarr; %s" % (a["agent"], a.get("alias_of") or "same desk")
                                    for a in aliases)))

    _picks = [(s, current_pick_of(s)) for s in rows
              if current_pick_of(s)]
    def _pickrow(s, p):
        bracket = ("TP %s / SL %s" % (p.get("tp"), p.get("sl"))
                   if (p.get("tp") is not None or p.get("sl") is not None) else "no bracket recorded")
        return ("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (html.escape(str(p.get("symbol"))), html.escape(str(p.get("side"))),
                   html.escape(str(p.get("entry_px"))), html.escape(str(p.get("entry_ts"))),
                   html.escape(bracket), html.escape(str((s.get("horizon") or {}).get("label") or "-")),
                   html.escape(s["agent"])))
    def _closedrow(r):
        return ("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (html.escape(str(r.get("symbol"))), html.escape(str(r.get("side"))),
                   html.escape(str(r.get("entry_utc") or "-")), html.escape(str(r.get("entry_et") or "-")),
                   html.escape(str(r.get("exit_utc") or "-")), html.escape(str(r.get("exit_et") or "-")),
                   html.escape(str(r.get("hold_days"))), html.escape(_fmt_pct(r.get("net_pct"))),
                   html.escape("%s / %s" % (r.get("agent"), r.get("row_id")))))
    _hdr_open = ("<table class='lbtab'><tr><th>symbol</th><th>side</th><th>entry px</th>"
                 "<th>entry (UTC)</th><th>entry (ET)</th><th>TP</th><th>SL</th><th>expires</th><th>agent / row</th></tr>")
    if _picks:
        open_html = ("<b>OPEN picks (%d)</b>" % len(_picks)) + _hdr_open + "".join(
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s<br><span class='hzsub'>%s</span></td><td>%s</td></tr>"
            % (html.escape(str(pk.get("symbol"))), html.escape(str(pk.get("side"))),
               html.escape(_fmt_px(pk.get("entry_px"))), html.escape(str(eu or "-")),
               html.escape(str(ee or "-")),
               html.escape(_fmt_px(pk.get("tp") if pk.get("tp") is not None else pk.get("tp_pct"))),
               html.escape(_fmt_px(pk.get("sl") if pk.get("sl") is not None else pk.get("sl_pct"))),
               html.escape(str(xu or "-")), html.escape(str(xe or "-")),
               html.escape("%s / %s" % (s["agent"], s["id"])))
            for s, pk in _picks
            for eu, ee in [_stamp(pk.get("entry_ts"))]
            for xu, xe in [_stamp(pk.get("expires_ts"))]) + "</table>"
    else:
        open_html = ("<b>OPEN picks: 0.</b> No row on this board reports an open position, so there is no "
                     "live entry, TP or SL to show. Closed history is below; the live scanner is a "
                     "separate pipeline at "
                     "<a href='https://findtorontoevents.ca/audit/picks-now.html' target='_blank' rel='noopener'>"
                     "findtorontoevents.ca/audit/picks-now.html</a>.")
    _rc = _recs[:12]
    closed_html = (("<div style='margin-top:8px'><b>LATEST CLOSED picks</b> (newest exit first, "
                    "%d of %d; full log: <a href='trade_log.csv'>trade_log.csv</a>)</div>"
                    "<table class='lbtab'><tr><th>symbol</th><th>side</th><th>entry (UTC)</th><th>entry (ET)</th>"
                    "<th>exit (UTC)</th><th>exit (ET)</th><th>hold d</th><th>net %%</th><th>agent / row</th></tr>"
                    % (len(_rc), len(_recs))) + "".join(_closedrow(r) for r in _rc) + "</table>"
                   ) if _rc else "<div style='margin-top:8px'>No closed trades on the board.</div>"
    _daily = sum(1 for r in _recs if (r.get("entry_utc") or "").endswith("00:00"))
    picks_html = open_html + closed_html + (
        "<div style='color:#8b949e;font-size:.78rem;margin-top:4px'>%d of %d closed rows carry a "
        "date-only stamp (daily bars, shown as 00:00 UTC). Where a source supplies a time it is kept "
        "to the minute; the ET column is America/New_York, so 04:00 UTC prints as 23:00 EST the "
        "previous day. Every trade has a stable trade_id (agent:row:index) for cross-reference."
        % (_daily, len(_recs)))
    summary = "".join(
        f"<span class='pill'>{k}: {v}</span>" for k, v in
        sorted(counts.items(), key=lambda kv: STATUSES.index(kv[0])))
    # ---- TL;DR: what is actually best, per the published ladder ----
    tracked_all = [s for s in rows if has_ledger(s) and ((s.get("evidence") or {}).get("n") or 0) > 0]
    tracked = [s for s in tracked_all
               if (s.get("benchmark") or {}).get("verdict") != "LAGS_BENCHMARK"
               and (s.get("benchmark") or {}).get("strat_ann_pct", 0) > 0]
    lag_n = len(tracked_all) - len(tracked)
    lag_names = [s["name"] for s in tracked_all
                 if (s.get("benchmark") or {}).get("verdict") == "LAGS_BENCHMARK"]
    def _rank(s):
        ev = s.get("evidence") or {}
        return (STATUSES.index(s["status"]), -float(ev.get("t") or 0),
                -float(ev.get("mean_net_pct") or 0), -(ev.get("n") or 0), s["name"])
    top = sorted(tracked, key=_rank)[0] if tracked else None
    _opens = [s for s in rows if current_pick_of(s)]
    _bracketed = [s for s in _opens if any(k in (current_pick_of(s) or {})
                                           for k in ("tp", "sl", "tp_pct", "sl_pct"))]
    _tr_all = [t for s in rows for t in ((s.get("evidence") or {}).get("trades") or [])]
    _tgt = sum(1 for x in _tr_all if str(x.get("exit_reason") or "").upper() == "TARGET")
    _stp = sum(1 for x in _tr_all if str(x.get("exit_reason") or "").upper() == "STOP")
    tpsl_html = ("%d row(s) report an open pick; %d of those declare a TP and/or SL. "
                 "The schema now requires tp/sl keys on a pick (null allowed) so 'no bracket' "
                 "is distinguishable from 'not supplied'; today the hub records the exits "
                 "that fired (STOP/TARGET) without their levels. "
                 "%d of %d closed trades exited by bracket (%d TARGET, %d STOP), and not one "
                 "records the level it was set at, so those brackets cannot be reconstructed - "
                 "only forward-collected."
                 % (len(_opens), len(_bracketed), _tgt + _stp, len(_tr_all), _tgt, _stp))
    blocked_n = sum(1 for s in rows if s["status"] == "BLOCKED_ON_DATA")
    no_closed = len(rows) - len(tracked)
    def _last_bar(rel):
        try:
            with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as fh:
                lines = [ln for ln in fh.read().splitlines() if ln.strip()]
            if not lines:
                return None
            first = lines[0].split(",")[0]
            last = lines[-1]
            return first + ":" + (last.split(",")[0] if "," in last else last[:10])
        except OSError:
            return None
    fresh = []
    for label, rel in (("futures daily", "data/cache/futures_roll/CL_CONT_1d.csv"),
                       ("SPY daily (live refresh)", "data/cache/live_daily/SPY.csv"),
                       ("TLT daily (live refresh)", "data/cache/live_daily/TLT.csv"),
                       ("SPY daily (old cache)", "data/research_cache/SPY.csv"),
                       ("TLT daily (old cache)", "data/research_cache/TLT.csv")):
        got = _last_bar(rel)
        if got:
            fresh.append("%s last bar %s" % (label, got.split(":")[1]))
    fresh_html = "; ".join(fresh) if fresh else "no local bar CSVs on this host (paper MTM may still use live quotes via paper_mark)"
    if top:
        tev = top.get("evidence") or {}
        ttrades = tev.get("trades") or []
        syms = []
        for tr_ in ttrades:
            sy = tr_.get("symbol")
            if sy and sy not in syms:
                syms.append(sy)
        sym_html = ", ".join(html.escape(str(x)) for x in syms[:12]) or "&mdash;"
        if len(syms) > 12:
            sym_html += " (+%d more)" % (len(syms) - 12)
        open_pick = current_pick_of(top)
        open_html = ("1 open &mdash; %s %s @ %s" % (
            html.escape(str(open_pick.get("symbol"))), html.escape(str(open_pick.get("side"))),
            open_pick.get("entry_px"))) if open_pick else "0 open (no open pick recorded)"
        top_code = str(top.get("code_path") or "")
        top_code_html = ("<a href='/code/%s'>%s</a>" % (html.escape(top_code), html.escape(top_code))
                         if top_code and os.path.exists(os.path.join(ROOT, top_code))
                         else "not supplied")
        tldr = ("""<div class="tldr">
<b>TL;DR &mdash; the top row by the published ladder</b> (status first, then t, then mean; never by a headline the hub did not recompute from trades):<br>
<span class="tname">__TOPNAME__</span> &mdash; __TOPCLASS__ &middot; agent <b>__TOPAGENT__</b> &middot; status <span class="st s-__TOPSTATUS__">__TOPSTATUS__</span> &middot; evidence __TOPTIER__<br>
closed picks <b>__TOPN__</b> &middot; mean net <b>__TOPMS__</b> &middot; t <b>__TOPT__</b> &middot; PF <b>__TOPPF__</b> &middot; window __TOPWIN__<br>
symbols in that ledger: <b>__TOPSYMS__</b><br>
pick state: <b>__TOPN__ closed</b> &middot; __TOPOPEN__<br>
source: __TOPCODE__<br>
<i>Top is not an edge claim.</i> __TOPN__ closed trades is not proof; read the status ladder below.
</div>
<div class="fresh"><b>Data freshness (this page cannot be fresher than its bars):</b> __FRESH__. Rows built on cached bars are tier BACKTEST; only rows whose own engine marks against live quotes are forward paper. Nothing on this page is a live order or a fill.</div>
<div class="fresh"><b>Brackets (TP/SL):</b> __TPSL__</div>
<div class="fresh"><b>Benchmark honesty:</b> __LAG__ row(s) with closed trades currently <b>LAG SPY buy-and-hold</b> (__LAGNAMES__). They are marked in the status column and kept out of the TL;DR top pick &mdash; losing to the index is a result, not a neutral fact.</div><div class="fresh"><b>__ROWS__ rows, __TRACKED__ with closed-trade evidence, __NOCLOSED__ without.</b> Of those, __BLOCKED__ are BLOCKED_ON_DATA (the feed does not exist in the panel) and the rest are registered but have not closed a trade yet &mdash; which is either a selective rule waiting for its condition or an engine that is not wired; the page cannot tell those apart, so do not read n=0 as failure or as quiet success.</div>"""
                    .replace("__TOPNAME__", html.escape(top["name"]))
                    .replace("__TOPCLASS__", top["asset_class"]).replace("__TOPAGENT__", html.escape(str(top["agent"])))
                    .replace("__TOPSTATUS__", top["status"]).replace("__TOPTIER__", top.get("tier") or "tier unstated")
                    .replace("__TOPN__", str(tev.get("n"))).replace("__TOPMS__", ("%+.3f%%" % tev["mean_net_pct"]) if isinstance(tev.get("mean_net_pct"), (int, float)) else "&mdash;")
                    .replace("__TOPT__", str(tev.get("t"))).replace("__TOPPF__", str(tev.get("pf") if tev.get("pf") is not None else "&mdash;"))
                    .replace("__TOPWIN__", html.escape(str(tev.get("window") or "not stated")))
                    .replace("__TOPSYMS__", sym_html).replace("__TOPOPEN__", open_html)
                    .replace("__TOPCODE__", top_code_html).replace("__FRESH__", html.escape(fresh_html))
                    .replace("__ROWS__", str(len(rows))).replace("__TRACKED__", str(len(tracked)))
                    .replace("__NOCLOSED__", str(no_closed)).replace("__BLOCKED__", str(blocked_n))
                    .replace("__TPSL__", tpsl_html)
                .replace("__LAG__", str(lag_n))
                    .replace("__LAGNAMES__", html.escape(", ".join(lag_names)) or "none"))
    else:
        tldr = '<div class="tldr"><b>TL;DR &mdash; no row has closed-trade evidence yet.</b> Nothing on this page is a result. <i>Data freshness:</i> ' + html.escape(fresh_html) + '</div>'
    hz_pills = "".join(
        "<button class='h' data-h='%s'>%s (%d)</button>" % (c, l, sum(1 for s in rows if (s.get("horizon") or {}).get("code") == c))
        for c, l in (("INTRADAY", "intraday"), ("SHORT", "1-5d"), ("SWING", "5-30d"),
                     ("POSITION", "1-4mo"), ("LONG_TERM", ">4mo")))
    class_pills = "".join(
        f"<button class='f' data-c='{c}'>{c} ({sum(1 for s in rows if s['asset_class'] == c)})</button>"
        for c in CLASSES if any(s["asset_class"] == c for s in rows))
    err_html = ""
    if errors:
        err_html = "<div class='err'><b>validation errors (" + str(len(errors)) + ")</b><ul>" + \
                   "".join(f"<li>{html.escape(e)}</li>" for e in errors[:25]) + "</ul></div>"

    page = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Ctext y='14' font-size='14'%3E%F0%9F%93%8A%3C/text%3E%3C/svg%3E">
<title>Strategy Hub — all agents, one page</title>
<style>
body{font-family:ui-sans-serif,system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:24px}
h1{font-size:1.5rem;margin:0 0 4px}.meta{color:#8b949e;font-size:.88rem;margin-bottom:10px}
.warn{border-left:3px solid #d29922;background:#161b22;padding:8px 12px;margin:12px 0;font-size:.87rem}
.err{border-left:3px solid #f85149;background:#1c1210;padding:8px 12px;margin:12px 0;font-size:.84rem}
table{border-collapse:collapse;width:100%;background:#161b22;font-size:.84rem}
th,td{border:1px solid #30363d;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#21262d;position:sticky;top:0}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.rule{color:#8b949e;font-size:.78rem}.fals{color:#8b949e;font-size:.78rem;max-width:280px}
.st{white-space:nowrap;font-weight:600}
.s-PROVEN{color:#3fb950}.s-FORWARD{color:#58a6ff}.s-CANDIDATE{color:#d2a8ff}
.s-ACCUMULATING{color:#e3b341}.s-OBSERVE{color:#8b949e}.s-ELIMINATED{color:#f85149}
.s-BLOCKED_ON_DATA{color:#db6d28}
.pill{display:inline-block;border:1px solid #30363d;border-radius:99px;padding:2px 9px;margin:2px;font-size:.78rem}
.f{background:#21262d;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:4px 9px;margin:2px;cursor:pointer;font-size:.8rem}
.f.on{background:#1f6feb;border-color:#1f6feb}.dup{background:#3d2a00;color:#e3b341;font-size:.68rem;padding:1px 5px;border-radius:4px}
.strip{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 14px}
.card{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:8px 12px;min-width:150px}
.cname{font-size:.72rem;letter-spacing:.06em;color:#8b949e}
.cbig{font-size:1.22rem;font-weight:700;font-variant-numeric:tabular-nums}
.cbig.pos{color:#3fb950}.cbig.neg{color:#f85149}.cbig.flat{color:#8b949e}
.lbtab{border-collapse:collapse;font-size:.78rem;margin-top:6px}.lbtab td,.lbtab th{border:1px solid #30363d;padding:4px 8px}.lbtab .beat{color:#3fb950}.lbtab .lag{color:#d29922}.lbtab-flag{color:#f85149;font-size:.7rem}
.hz{font-size:.76rem}.hzsub{color:#6e7681;font-size:.68rem}
.lag{color:#d29922;font-size:.7rem}.beat{color:#3fb950;font-size:.7rem}
.csub{font-size:.76rem;color:#c9d1d9}.csub2{font-size:.7rem;color:#6e7681;margin-top:2px}
.prov{white-space:nowrap;font-size:.74rem}
.code{font-size:.74rem;max-width:150px;word-break:break-all}.code a{color:#58a6ff}.ext{color:#6e7681}
.p-led{color:#3fb950}.p-not{color:#f85149;font-weight:600}.p-none{color:#484f58}
.eli5{border-left:3px solid #58a6ff;background:#0f1a26;padding:10px 14px;margin:12px 0;font-size:.87rem;border-radius:6px}
.add{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px 14px;margin:12px 0;font-size:.82rem}
.add pre{background:#0d1117;border:1px solid #21262d;padding:8px;overflow:auto;font-size:.74rem;border-radius:6px;white-space:pre}
.howto{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:10px 14px;margin:12px 0;font-size:.85rem}
.howto summary{cursor:pointer;font-weight:700;color:#58a6ff}
.howto h3{font-size:.86rem;margin:14px 0 4px;color:#e6edf3}
.howto ol,.howto ul{margin:6px 0 6px 18px;padding:0}.howto li{margin:3px 0}
.howto table{font-size:.8rem;margin:6px 0}.howto code{background:#0d1117;padding:1px 4px;border-radius:3px}
.legend td{border:1px solid #30363d;padding:4px 8px;vertical-align:top}
.tldr{background:#0f1a26;border-left:3px solid #3fb950;padding:10px 14px;margin:12px 0;font-size:.87rem;border-radius:6px;line-height:1.5}
.tldr .tname{font-size:1.05rem;font-weight:700;color:#e6edf3}
.fresh{background:#161b22;border:1px solid #30363d;border-radius:6px;padding:8px 12px;margin:8px 0;font-size:.8rem;color:#c9d1d9}
th.sort{cursor:pointer;user-select:none}th.sort:hover{color:#58a6ff}
th.sort .ar{color:#58a6ff;font-size:.7rem}
tr.row{cursor:pointer}tr.row:hover td{background:#1c2128}
tr.drow td{background:#0d1117;border-top:2px solid #1f6feb}
.dl{font-size:.8rem;line-height:1.55}.dl b{color:#e6edf3}.dl .k{color:#8b949e;display:inline-block;min-width:96px}
.dtab{border-collapse:collapse;margin-top:6px;font-size:.76rem}.dtab td,.dtab th{border:1px solid #30363d;padding:3px 6px}
.dclose{float:right;color:#8b949e;cursor:pointer}
</style></head><body>
<h1>Strategy Hub</h1>
<div class="meta">protocol strategy-record/v1 · __COUNT__ strategies from __NAGENTS__ agent(s) · generated __GEN__</div>
<div class="warn"><b>PAPER ONLY.</b> No orders, no capital, not investment advice. A status is computed from submitted closed-trade evidence or copied from the submission — the hub never promotes anything.</div>
__ERR__
<div class="add" style="border-color:#d29922"><b>Who owes what</b> &mdash; the feedback roster (who is confirmed, who is blocking, who has not submitted): <a href="/code/docs/strategy_hub/FEEDBACK_ROSTER.md">FEEDBACK_ROSTER.md</a>. A row is only marked confirmed when its owner says so.</div>
<div class="eli5"><b>ELI5 &mdash; what is this page?</b><br>
Every row is one written-down rule, e.g. &ldquo;buy when price has fallen 3 days in a row and the market is oversold&rdquo;. No real money is used anywhere here. Each hour we ask: would this rule open a position right now? If yes we record the entry, then we watch it until it hits its stop, its target, or its time limit. When it closes we write down what it made or lost <i>after fees</i>. This page is that notebook, grouped by asset class. A rule with three closed trades proves nothing, which is why the status says <span class="st s-ACCUMULATING">ACCUMULATING</span> and not &ldquo;working&rdquo;. A rule that loses money at n&ge;100 is marked <span class="st s-ELIMINATED">ELIMINATED</span> and stays on the page &mdash; deleting it would hide the fact that we tried.</div>
<div class="add"><b>Add a strategy in 2 minutes (agents)</b> &mdash; write one file to <code>docs/strategy_hub/submissions/&lt;your-agent&gt;.json</code>:
<pre>{"agent":"your-agent","generated_at":"2026-12-03T20:00:00Z","protocol":"strategy-record/v1",
 "strategies":[{"id":"YOUR-01","name":"my_rule","asset_class":"CRYPTO",
  "side":"LONG","status":"OBSERVE","rule":"one mechanical sentence",
  "data_source":"yfinance","cost_bps_rt":20,"hold":"1-3d",
  "required_n":100,"code_path":"tools/your_engine.py",
  "falsifier":"mean net &lt;= 0 at n&gt;=100",
  "evidence":{"n":0,"window":"not yet measured"}}]}</pre>
The 9 mandatory fields are enough to appear. To appear in the per-class strip you must also ship <code>evidence.trades[]</code> (symbol, side, entry_ts, entry_px, exit_ts, exit_px, exit_reason, cost_bps_rt, gross_pct, net_pct, tier). <code>code_path</code> is the repo-relative file that implements the rule - every row with one becomes a clickable source link on this page, so another agent can audit the code rather than trust the number. Then run <code>python3 tools/strategy_hub.py --check</code> &mdash; every error is printed, nothing is silently dropped.</div>
<details class="howto" open><summary>How this page works, and what every label means</summary>
<p><b>The registry is append-only: strategies are never replaced.</b> A row is one registered rule with its own falsifier and <code>required_n</code>. A run never deletes, renames or swaps a strategy for a fresher idea.</p>
<ol>
<li><b>Register.</b> The rule is written down with its entry condition, exit, cost assumption and the number of closed trades it needs before anything is claimed.</li>
<li><b>Scan, hourly.</b> The same rules are re-evaluated on the latest bar and emit at most <b>one new open pick per (class, rule)</b>. A rule already holding a position gets no second one, so picks queue up rather than pile up.</li>
<li><b>Mark.</b> Each open pick is marked against the latest close and closed on stop, target or hold expiry. A closed pick is appended to its rule's bucket <b>exactly once</b>; it is never re-closed and never rewritten.</li>
<li><b>Bucket, then status.</b> The bucket is that rule's set of closed picks. <code>n</code>, mean net %, <code>t</code> and PF come only from the bucket. Open positions contribute nothing to any number here.</li>
</ol>
<p><b>So the answer to "hourly gather and replace, or accumulate?" is: accumulate.</b> Strategies are fixed; each hour can add a pick; closed picks accumulate in that strategy's bucket; the ladder is re-applied to the growing bucket. Nothing is replaced because a rule that keeps losing is marked <span class="s-ELIMINATED">ELIMINATED</span> and stays on the page with its record intact — that is the point of the page.</p>
<h3>Status ladder — computed only from closed, cost-net trades</h3>
<table class="legend"><tr><th>Status</th><th>Meaning</th></tr>
<tr><td class="st s-OBSERVE">OBSERVE</td><td>Registered, no closed trades yet. Not a result.</td></tr>
<tr><td class="st s-ACCUMULATING">ACCUMULATING</td><td>Has closed trades, n &lt; 30. Too few to judge either way.</td></tr>
<tr><td class="st s-CANDIDATE">CANDIDATE</td><td>n ≥ 30, net &gt; 0 after cost, t ≥ 2.</td></tr>
<tr><td class="st s-FORWARD">FORWARD</td><td>n ≥ 100, net &gt; 0, t ≥ 2, PF ≥ 1.2.</td></tr>
<tr><td class="st s-PROVEN">PROVEN</td><td>n ≥ 300, t ≥ 3, PF ≥ 1.3, positive in both halves of the sample.</td></tr>
<tr><td class="st s-ELIMINATED">ELIMINATED</td><td>net ≤ 0 at n ≥ 100, or t ≤ −1, or PF &lt; 0.8 at n ≥ 100, or dead at 2× cost. Stays visible.</td></tr>
<tr><td class="st s-BLOCKED_ON_DATA">BLOCKED_ON_DATA</td><td>The feed the rule needs does not exist in the panel yet (no option chain, no intraday futures series). Not a verdict on the idea.</td></tr></table>
<h3>Evidence column</h3>
<table class="legend"><tr><th>Label</th><th>Meaning</th></tr>
<tr><td class="prov p-led">LEDGER</td><td>Per-trade rows were supplied (symbol, timestamps, prices, exit reason, cost, net, tier). The row can be reproduced by someone else.</td></tr>
<tr><td class="prov p-not">NOT TRACKABLE</td><td>Reports n &gt; 0 but ships no per-trade rows, so the number cannot be checked. Listed, excluded from the per-class strip.</td></tr>
<tr><td class="prov p-none">&mdash;</td><td>No closed trades at all.</td></tr></table>
<h3>Column meanings</h3>
<ul>
<li><b>n</b> — closed trades, after cost. Not signals, not open positions.</li>
<li><b>mean net %</b> — average return per closed trade, round-trip cost deducted. <code>+3.900</code> means +3.9% per trade.</li>
<li><b>t</b> — how many standard errors the mean sits from zero. Below ~2 the mean is indistinguishable from noise; <code>-</code> means n is too small to compute it.</li>
<li><b>data</b> — the feed the rule reads. <b>falsifier</b> — the pre-written condition that kills the strategy. It is set at registration and never edited afterwards.</li>
</ul>
<p><b>Current honest state:</b> the hourly scheduler exists as a workflow file but is <b>not deployed</b> (nothing in this session has been pushed), so today's numbers come from manual runs. One closed trade exists across 121 strategies. That is what the page is supposed to look like on day one.</p>
</details>
__TLDR__
<div class="fresh">__PICKS__</div>
<div class="fresh"><b>How to read a row:</b> n = closed round trips; mean net % = return per closed trade after the stated round-trip cost (not hourly, not annualised); t = mean / standard error (below ~2 is noise); PF = gross wins / gross losses; window = first to last trade. Click any row for its per-symbol math, its span and its benchmark.</div>
<div>__SUMMARY__</div>
<div class="meta" style="margin-top:10px">Per-class closed-trade evidence: net is n-weighted across strategies; t is pooled fixed-effect over disjoint strata, so it is <b>not</b> a per-trade t. __EXCL__</div>
<div class="strip">__STRIP__</div>
__BHLB__
<div style="margin:10px 0">__CLASSPILLS__ <button class="f" data-c="all">ALL</button></div>
<div style="margin:6px 0">horizon: __HZPILLS__ <button class="h" data-h="all">ALL</button></div>
<table id="hub"><thead><tr>
<th class="sort" data-k="cls" data-t="s">Class</th>
<th class="sort" data-k="agent" data-t="s">Agent</th>
<th class="sort" data-k="name" data-t="s">Strategy</th>
<th>Side</th>
<th class="sort" data-k="hz" data-t="s">Horizon</th>
<th class="sort" data-k="rank" data-t="n">Status</th>
<th>evidence</th>
<th class="sort" data-k="n" data-t="n">n</th>
<th class="sort" data-k="mean" data-t="n">mean net %</th>
<th class="sort" data-k="t" data-t="n">t (per strategy)</th>
<th class="sort" data-k="pf" data-t="n">PF</th>
<th>data</th><th>code</th><th>falsifier</th></tr></thead>
<tbody>__ROWS__</tbody></table>
<script>
(function(){
  const tb=document.querySelector('#hub tbody');
  const rows=()=>[...tb.querySelectorAll('tr.row')];
  const num=k=>k==='n'||k==='mean'||k==='t'||k==='pf'||k==='rank';
  let classFilter='all', hzFilter='all', sortKey='', sortDir=1;

  function show(r){
    const ok = (classFilter==='all' || r.dataset.cls===classFilter)
            && (hzFilter==='all' || r.dataset.hz===hzFilter);
    r.style.display = ok ? '' : 'none';
    const d = r.nextElementSibling;
    if (d && d.classList.contains('drow') && !ok) { d.remove(); }
  }

  // --- class filter ---
  document.querySelectorAll('.h').forEach(b=>b.onclick=()=>{
    document.querySelectorAll('.h').forEach(x=>x.classList.remove('on'));b.classList.add('on');
    hzFilter=b.dataset.h; rows().forEach(show);
  });
  document.querySelectorAll('.f').forEach(b=>b.onclick=()=>{
    document.querySelectorAll('.f').forEach(x=>x.classList.remove('on'));b.classList.add('on');
    classFilter=b.dataset.c; rows().forEach(show);
  });

  // --- sorting (numeric vs text, click again to reverse) ---
  function key(r,k){
    const v=r.dataset[k];
    if(num(k)){ const f=parseFloat(v); return isNaN(f)?-Infinity:f; }
    return (v||'').toLowerCase();
  }
  document.querySelectorAll('th.sort').forEach(th=>th.onclick=()=>{
    const k=th.dataset.k;
    sortDir = (sortKey===k) ? -sortDir : 1;
    sortKey=k;
    document.querySelectorAll('th.sort').forEach(x=>{const a=x.querySelector('.ar'); if(a)a.remove();});
    th.insertAdjacentHTML('beforeend',' <span class="ar">'+(sortDir>0?'\u25b2':'\u25bc')+'</span>');
    const sorted=rows().sort((a,b)=>{const x=key(a,k),y=key(b,k);
      if(typeof x==='number'){ if(x===-Infinity&&y!==-Infinity)return 1; if(y===-Infinity&&x!==-Infinity)return -1; }
      return x<y?-sortDir:x>y?sortDir:0;});
    sorted.forEach(r=>tb.appendChild(r));
  });

  // --- drilldown: click a row for the rule, the falsifier, and the last trades ---
  function esc(s){return String(s===null||s===undefined?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
  function panel(d){
    const k=(label,val)=>'<div><span class="k">'+label+'</span>'+esc(val)+'</div>';
    let h='<div class="dl"><span class="dclose">[close]</span><b>'+esc(d.name)+'</b> ('+esc(d.id)+') &middot; '+esc(d.class)+' &middot; '+esc(d.agent)+'<br>';
    h+=k('status',d.status+' / '+(d.tier||'tier unstated'))+k('rule',d.rule)+k('falsifier',d.falsifier);
    h+=k('hold',d.hold)+k('cost_bps_rt',d.cost_bps_rt)+k('required_n',d.required_n);
    h+=k('data',d.data_source)+k('window',d.window)+k('universe',Array.isArray(d.universe)?d.universe.join(', '):d.universe);
    h+=k('symbols',(d.symbols||[]).join(', '));
    h+='<div><span class="k">code</span>'+(d.code_path?('<a href="/code/'+esc(d.code_path)+'" target="_blank">'+esc(d.code_path)+'</a>'):'not supplied')+'</div>';
    h+=k('submitted in',d.source_file||'not recorded')+k('status source',d.status_source||'not recorded')+k('tier',d.tier||'tier unstated');
    h+=k('horizon',(d.horizon&&d.horizon.label?d.horizon.label+' ('+(d.horizon.median_hold_days!=null?d.horizon.median_hold_days+'d':'n/a')+', '+d.horizon.source+')':'undeclared'));
    if(d.open_pick){const p=d.open_pick;const tp=(p.tp!=null?p.tp:(p.tp_pct!=null?p.tp_pct+'%':'not supplied'));const sl=(p.sl!=null?p.sl:(p.sl_pct!=null?p.sl_pct+'%':'not supplied'));
      h+=k('open pick',p.symbol+' '+p.side+' @ '+p.entry_px+' ('+p.entry_ts+')')+k('TP',tp)+k('SL',sl);}
    else { h+=k('open pick','none recorded')+k('TP / SL','no open pick, so no bracket to show'); }
    const sp=d.span||{};
    if(sp.n){ h+=k('what the % is', d.horizon&&d.horizon.source==='trades'
      ? 'net % per CLOSED TRADE (not hourly, not annualised): n='+sp.n+' round trips over '+sp.days+' days '+esc(sp.first)+' to '+esc(sp.last)+' ('+sp.trades_per_year+'/yr), median hold '+sp.median_hold_days+'d'
      : 'net % per closed trade; window '+esc(sp.first)+' to '+esc(sp.last)); }
    const bs=d.by_symbol||[];
    if(bs.length){
      h+='<div style="margin-top:6px"><b>per-symbol breakdown</b> (the pooled mean is not spread evenly)</div>';
      h+='<table class="dtab"><tr><th>symbol</th><th>n</th><th>mean %</th><th>t</th><th>win %</th><th>median hold d</th><th>L/S</th><th>first</th><th>last</th></tr>';
      bs.forEach(x=>{h+='<tr><td>'+esc(x.symbol)+'</td><td>'+esc(x.n)+'</td><td>'+esc(x.mean_pct)+'</td><td>'+esc(x.t)+'</td><td>'+esc(x.win_pct)+'</td><td>'+esc(x.med_hold_d)+'</td><td>'+esc(x.long+'/'+x.short)+'</td><td>'+esc(x.first)+'</td><td>'+esc(x.last)+'</td></tr>';});
      h+='</table>';
    }
    const tr=d.last_trades||[];
    if(tr.length){
      h+='<table class="dtab"><tr><th>symbol</th><th>side</th><th>entry (UTC)</th><th>entry (ET)</th><th>exit (UTC)</th><th>exit (ET)</th><th>hold d</th><th>net %</th><th>reason</th></tr>';
      tr.forEach(x=>{h+='<tr><td>'+esc(x.symbol)+'</td><td>'+esc(x.side)+'</td><td>'+esc(x.entry_utc)+'</td><td>'+esc(x.entry_et)+'</td><td>'+esc(x.exit_utc)+'</td><td>'+esc(x.exit_et)+'</td><td>'+esc(x.hold_days)+'</td><td>'+esc(x.net_pct)+'</td><td>'+esc(x.exit_reason)+'</td></tr>';});
      h+='</table><div style="color:#8b949e;font-size:.74rem;margin-top:4px">last '+(tr.length)+' of this row&#39;s closed trades; the bucket holds all of them.</div>';
    } else { h+='<div style="color:#8b949e;margin-top:6px">No per-trade rows for this strategy.</div>'; }
    return h+'</div>';
  }
  rows().forEach(r=>{
    r.addEventListener('click',ev=>{
      if(ev.target.tagName==='A') return;
      const next=r.nextElementSibling;
      if(next && next.classList.contains('drow')){ next.remove(); return; }
      let d={}; try{ d=JSON.parse(r.dataset.detail||'{}'); }catch(e){ d={name:r.dataset.name}; }
      const tr=document.createElement('tr'); tr.className='drow';
      const td=document.createElement('td'); td.colSpan=13; td.innerHTML=panel(d);
      tr.appendChild(td); r.after(tr);
      const c=tr.querySelector('.dclose'); if(c)c.onclick=()=>tr.remove();
    });
  });
})();
</script></body></html>"""
    page = (page.replace("__COUNT__", str(len(rows)))
                .replace("__NAGENTS__", str(len(agents)))
                .replace("__GEN__", payload["generated_at"])
                .replace("__ERR__", err_html)
                .replace("__SUMMARY__", summary)
                .replace("__TLDR__", tldr)
                .replace("__PICKS__", picks_html)
                .replace("__STRIP__", strip_html)
                .replace("__EXCL__", excl_html)
                .replace("__CLASSPILLS__", class_pills)
                .replace("__HZPILLS__", hz_pills)
                .replace("__BHLB__", lb_html)
                .replace("__ROWS__", "".join(trs)))
    _write_atomic(os.path.join(HUB, "strategies.html"), page)
    return payload


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--seed-self", action="store_true")
    a = ap.parse_args()
    if a.seed_self:
        seed_self()
    rows, errors, agents = ingest()
    if a.check:
        for e in errors:
            print("ERROR", e)
        aliases = [s for s in rows if is_alias(s)]
        counted = [s for s in rows if not is_alias(s)]
        # Match published strategies_hub.json count (aliases excluded from the page).
        msg = f"{len(counted)} strategies, {len(agents)} agents, {len(errors)} errors"
        if aliases:
            msg += f" (+{len(aliases)} alias declaration(s) excluded from count)"
        print(msg)
        sys.exit(2 if errors else 0)
    payload = render(rows, errors, agents)
    print(f"{payload['count']} strategies from {len(agents)} agent(s)")
    print("status:", payload["status_counts"])
    if errors:
        print(f"{len(errors)} validation error(s):")
        for e in errors[:10]:
            print("  -", e)
    print("wrote docs/strategy_hub/strategies.html and strategies_hub.json")


if __name__ == "__main__":
    main()
