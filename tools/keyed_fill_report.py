#!/usr/bin/env python3
"""Progress and verdict movement for the keyed delisting fill.

`--fetch-keyed` adds ex-members to the price cache at roughly the keyed source's
free-tier rate, so coverage climbs over hours rather than in one run. This report
answers the only two questions that matter while that happens:

  1. How much of the point-in-time index can we price now, and how much is left?
  2. Did any published verdict move, or is the gap still the same gap?

The first run records a baseline (`reports/forward/keyed_fill_baseline.json`); every
later run prints the delta against it, so "coverage went up" is a measured
statement rather than a feeling. Both files are written only when the *content*
changes (a timestamp alone must not dirty the tree).

    python3 tools/keyed_fill_report.py
    python3 tools/keyed_fill_report.py --json
    python3 tools/keyed_fill_report.py --reset-baseline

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

from tools import index_constituents as ic  # noqa: E402

PIT_JSON = os.path.join(ROOT, "reports", "forward", "pit_universe_check.json")
OUT_JSON = os.path.join(ROOT, "reports", "forward", "keyed_fill_report.json")
OUT_MD = os.path.join(ROOT, "reports", "forward", "keyed_fill_report.md")
BASELINE = os.path.join(ROOT, "reports", "forward", "keyed_fill_baseline.json")


def _canon(obj, ignore=("generated_at",)):
    if isinstance(obj, dict):
        return {k: _canon(v, ignore) for k, v in obj.items() if k not in ignore}
    if isinstance(obj, (list, tuple)):
        return [_canon(v, ignore) for v in obj]
    return obj


def _write_if_changed(doc, path):
    if os.path.exists(path):
        try:
            with open(path) as fh:
                old = json.load(fh)
            if _canon(old) == _canon(doc):
                return False
        except Exception:
            pass
    with open(path, "w") as fh:
        json.dump(doc, fh, indent=1)
    return True


def snapshot():
    man = ic.load_manifest()
    snaps = ic.load_components()
    priced = {t for t, r in man.items() if r.get("status") == "OK"}
    pending = sorted(t for t, r in man.items() if r.get("status") == "PENDING")
    failed = sorted(t for t, r in man.items() if r.get("status") == "FAILED")
    # FAILED records written before the keyed source existed carry no `source`
    # field, and "no rows (likely delisted)" from that fetcher was wrong often
    # enough (BK, MMC, GPS, TMK) that the count belongs in the report rather
    # than in a footnote.
    stale_failed = ic.stale_failed(man)
    ever = {t for _, members in snaps for t in members}
    current = set(snaps[-1][1])
    missing = sorted(t for t in ever if t not in current and t not in priced)
    renames = ic.load_renames()
    pit = {}
    if os.path.exists(PIT_JSON):
        with open(PIT_JSON) as fh:
            doc = json.load(fh)
        for key, rec in doc.get("pit", {}).items():
            pit[key] = {"t_clustered": rec.get("t_clustered"),
                        "mean_net_pct": rec.get("mean_net_pct"),
                        "n": rec.get("n"), "verdict": rec.get("verdict"),
                        "months": rec.get("months"),
                        "median_priced_pct": rec.get("median_priced_pct"),
                        "min_priced_pct": rec.get("min_priced_pct"),
                        "delisted_missing": rec.get("delisted_missing")}
    # Coverage is quoted from the PUBLISHED PIT report, not recomputed here. An
    # independent median would disagree with the published one (the PIT month-ends
    # start when the price panel does, not in 1996), and two different "median
    # coverage" numbers in one repo is how a reader loses trust in both.
    ref = (pit.get("lb21_top1") or next(iter(pit.values()), {})) if pit else {}
    return {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "priced": len(priced),
            "pending": len(pending),
            "failed": len(failed),
            "failed_stale": len(stale_failed),
            "unpriced_ex_members": len(missing),
            "rename_mappable": len([t for t in missing if t in renames]),
            "rename_attempted": len([t for t, r in man.items()
                                     if r.get("mapped_to") and r.get("status") == "OK"]),
            "coverage_months": ref.get("months"),
            "median_priced_pct": ref.get("median_priced_pct"),
            "min_priced_pct": ref.get("min_priced_pct"),
            "pit": pit,
            "sample_missing": missing[:12]}


def _delta(cur, base):
    if not base:
        return {}
    out = {}
    for k in ("priced", "unpriced_ex_members", "rename_mappable", "rename_attempted",
              "failed_stale", "median_priced_pct", "min_priced_pct"):
        a, b = base.get(k), cur.get(k)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a != b:
            out[k] = round(b - a, 1)
    moved = {}
    for key, rec in cur["pit"].items():
        old = base.get("pit", {}).get(key, {})
        if old.get("verdict") != rec.get("verdict") or old.get("t_clustered") != rec.get("t_clustered"):
            moved[key] = {"verdict": [old.get("verdict"), rec.get("verdict")],
                          "t_clustered": [old.get("t_clustered"), rec.get("t_clustered")]}
    out["verdict_changes"] = moved
    return out


def render(doc, base):
    d = doc.get("delta") or {}
    lines = ["# Keyed delisting fill — progress and verdict movement", "",
             "Generated %s UTC · baseline %s" % (
                 doc["generated_at"], (base or {}).get("generated_at", "recorded now")), "",
             "| metric | now | change vs baseline |", "|---|---|---|"]
    def row(label, key, suffix=""):
        cur = doc.get(key)
        ch = d.get(key)
        lines.append("| %s | %s%s | %s |" % (
            label, cur, suffix,
            ("%+g%s" % (ch, suffix)) if isinstance(ch, (int, float)) else "—"))
    row("priced constituents", "priced")
    row("unpriced ex-members", "unpriced_ex_members")
    row("of those, rename-mappable", "rename_mappable")
    row("priced via a rename", "rename_attempted")
    row("failed on a stale pre-keyed verdict", "failed_stale")
    row("median monthly coverage", "median_priced_pct", "%")
    row("worst month", "min_priced_pct", "%")
    lines += ["", "Manifest state: **%d** priced · **%d** pending · **%d** failed "
              "(a pending record is one the keyed source never answered, usually the "
              "hourly quota; a failed record is an answer that carried no bars, and "
              "**%d** of those failures were issued before the keyed source was ever "
              "asked - `--stale-failed N` requeues them)."
              % (doc["priced"], doc["pending"], doc["failed"],
                 doc.get("failed_stale") or 0), "",
              "## Published verdicts", "",
              "| spec | clustered t | n | mean % | verdict | change |", "|---|---|---|---|---|---|"]
    for key, rec in doc["pit"].items():
        mv = (d.get("verdict_changes") or {}).get(key)
        lines.append("| `%s` | %s | %s | %s | **%s** | %s |" % (
            key, rec["t_clustered"], rec["n"], rec["mean_net_pct"], rec["verdict"],
            ("%s -> %s (t %s -> %s)" % (mv["verdict"][0], mv["verdict"][1],
                                        mv["t_clustered"][0], mv["t_clustered"][1]))
            if mv else "—"))
    changed = [k for k, v in (d.get("verdict_changes") or {}).items()
               if v["verdict"][0] != v["verdict"][1]]
    lines += ["", "## Reading", ""]
    if not base:
        lines.append("* Baseline recorded; later runs measure against it.")
    if changed:
        lines.append("* **VERDICT MOVED:** %s. Re-read the bound and the promotability "
                     "decision before anything else." % ", ".join(
                         "`%s` %s -> %s" % (k, (d["verdict_changes"][k]["verdict"][0]),
                                            d["verdict_changes"][k]["verdict"][1]) for k in changed))
    elif base:
        lines.append("* No verdict moved. Coverage is filling in without changing the "
                     "answer yet — which is the expected direction: the names still "
                     "missing are mostly dead tickers, and pricing them adds losers.")
    lines += ["* Still unpriced examples: %s" % ", ".join(doc["sample_missing"] or ["none"]), "",
              "PAPER ONLY."]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--reset-baseline", action="store_true")
    a = ap.parse_args()

    cur = snapshot()
    base = None
    if os.path.exists(BASELINE) and not a.reset_baseline:
        try:
            with open(BASELINE) as fh:
                base = json.load(fh)
        except Exception:
            base = None
    if base is None:
        _write_if_changed(cur, BASELINE)
        base = cur
    cur["delta"] = _delta(cur, base)

    _write_if_changed(cur, OUT_JSON)
    text = render(cur, base)
    md_path = OUT_MD
    if not os.path.exists(md_path) or open(md_path).read() != text:
        with open(md_path, "w") as fh:
            fh.write(text)
    print(json.dumps(cur, indent=1) if a.json else text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
