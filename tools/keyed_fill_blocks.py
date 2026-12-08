#!/usr/bin/env python3
"""Where should the next keyed fetch spend its quota?

`--fetch-keyed` walks the unpriced ex-members alphabetically, which is arbitrary:
the first 40 names of the alphabet are not the 40 that cost the PIT test the most
visibility. This ranks the same names by the only thing that matters - how many
month-ends they were an index member AND unpriced - and groups them into blocks
(by exit era) so the remaining hole is described, not just counted.

Output is the fetch list, in order, so the next run can be:

    python3 tools/keyed_fill_blocks.py --tickers-out 40
    python3 tools/index_constituents.py --fetch-keyed --tickers "$(...)"

The coverage projection is arithmetic on the membership snapshots, not a promise:
it says how much of the index would be priceable if those names were priced, and
it assumes priced == serves bars, which the keyed source does not always do (an
acquired or bankrupt name can answer with nothing).

    python3 tools/keyed_fill_blocks.py
    python3 tools/keyed_fill_blocks.py --tickers-out 40
    python3 tools/keyed_fill_blocks.py --json

PAPER ONLY.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import os
import statistics
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import index_constituents as ic  # noqa: E402

OUT_JSON = os.path.join(ROOT, "reports", "forward", "keyed_fill_blocks.json")
OUT_MD = os.path.join(ROOT, "reports", "forward", "keyed_fill_blocks.md")
PIT_JSON = os.path.join(ROOT, "reports", "forward", "pit_universe_check.json")


def _month_ends(first, last):
    """Last calendar day of every month in [first, last] - the PIT entry points."""
    out, y, m = [], first.year, first.month
    while (y, m) <= (last.year, last.month):
        out.append(dt.date(y, m, calendar.monthrange(y, m)[1]))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _month_key(d):
    return "%04d-%02d" % (d.year, d.month)


def rank():
    man = ic.load_manifest()
    snaps = ic.load_components()
    if not snaps:
        raise SystemExit("no membership cache - run tools/index_constituents.py --refresh")
    priced = {t for t, r in man.items() if r.get("status") == "OK"}
    current = set(snaps[-1][1])
    ever = {t for _, members in snaps for t in members}
    missing = sorted(t for t in ever if t not in current and t not in priced)

    ends = _month_ends(snaps[0][0], min(snaps[-1][0], dt.date.today()))
    # One weight source for both the report and the fetch queue: if this tool
    # ordered the queue differently from `--fetch-keyed --ranked`, the report would
    # describe a plan the fetcher does not follow.
    ranked_pairs = ic.unpriced_ranked(snapshots=snaps, manifest=man)
    weight = dict(ranked_pairs)
    months = []                        # (month, members, priced, unpriced list)
    for m in ends:
        members = ic.members_on(m, snaps)
        if not members:
            continue
        have = [t for t in members if t in priced]
        gone = [t for t in members if t not in priced]
        months.append({"month": m.isoformat(), "members": len(members),
                       "priced": len(have), "unpriced": sorted(gone)})

    cov = [100.0 * r["priced"] / r["members"] for r in months if r["members"]]
    median = round(statistics.median(cov), 1) if cov else None
    worst = min(months, key=lambda r: r["priced"] / r["members"]) if months else None

    # Blocks: where each unpriced name LEFT the index. A decade is the honest
    # grouping - a 1998 delisting and a 2019 acquisition fail for different
    # reasons (bankruptcy vs takeover) and neither is a bug in the fetcher.
    iv = ic.intervals()
    blocks = defaultdict(lambda: {"tickers": 0, "months": 0, "examples": []})
    for t in missing:
        start, end = iv.get(t, (None, None))
        era = ("current member" if end is None else
               "%ds" % (end.year // 10 * 10) if end.year >= 2000 else "1990s")
        b = blocks[era]
        b["tickers"] += 1
        b["months"] += weight.get(t, 0)
        if len(b["examples"]) < 6:
            b["examples"].append(t)

    ranked = [t for t, _w in ranked_pairs]
    top = ranked[:40]
    # Projection: what the median would be if the top N were priceable.
    proj = {}
    for n in (10, 20, 40):
        add = set(ranked[:n])
        vals = [100.0 * (r["priced"] + sum(1 for t in r["unpriced"] if t in add)) / r["members"]
                for r in months if r["members"]]
        proj[str(n)] = round(statistics.median(vals), 1) if vals else None

    worst_months = sorted(months, key=lambda r: r["priced"] / r["members"])[:5]
    # The PUBLISHED PIT median is the authoritative coverage figure. This tool uses
    # calendar month-ends while the PIT check uses the trading calendar, so its own
    # median can differ by a tenth of a point - and two "median coverage" numbers
    # in one repo is how a reader stops trusting both. Quote the published one.
    published = {}
    if os.path.exists(PIT_JSON):
        try:
            with open(PIT_JSON) as fh:
                ref = (json.load(fh).get("pit") or {}).get("lb21_top1") or {}
            published = {"median_priced_pct": ref.get("median_priced_pct"),
                         "min_priced_pct": ref.get("min_priced_pct"),
                         "source": "reports/forward/pit_universe_check.json (lb21_top1)"}
        except Exception:
            published = {}
    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "priced": len(priced),
        "unpriced_ex_members": len(missing),
        "month_ends": len(months),
        "median_coverage_pct": median,
        "median_coverage_pct_own_basis": median,
        "published": published,
        "worst_month": ({"month": worst["month"],
                         "coverage_pct": round(100.0 * worst["priced"] / worst["members"], 1),
                         "unpriced": len(worst["unpriced"])} if worst else None),
        "median_if_top_n_priced": proj,
        "blocks": {k: dict(v) for k, v in
                   sorted(blocks.items(), key=lambda kv: -kv[1]["months"])},
        "ranked": [{"ticker": t, "unpriced_member_months": weight.get(t, 0)} for t in ranked],
        "worst_months": [{"month": r["month"],
                          "coverage_pct": round(100.0 * r["priced"] / r["members"], 1),
                          "unpriced": len(r["unpriced"])} for r in worst_months],
        "caveat": ("A rank is not a fetch. The keyed source answers some of these "
                   "with no bars (bankrupt tickers, takeovers paid in cash); those "
                   "come back FAILED and the month stays dark."),
    }


def _write(doc, path, text=None):
    if path.endswith(".json"):
        with open(path, "w") as fh:
            json.dump(doc, fh, indent=1)
    else:
        with open(path, "w") as fh:
            fh.write(text)


def render(doc):
    p = doc["median_if_top_n_priced"]
    pub = doc.get("published") or {}
    now = pub.get("median_priced_pct") if pub.get("median_priced_pct") is not None \
        else doc["median_coverage_pct"]
    own = doc["median_coverage_pct"]
    lines = ["# Which unpriced names cost the PIT test the most?", "",
             "Generated %s UTC · %d priced constituents · **%d** unpriced ex-members · "
             "median coverage **%s%%**%s"
             % (doc["generated_at"], doc["priced"], doc["unpriced_ex_members"], now,
                " (published PIT figure)" if pub else ""), "",
             "Weight = month-ends on which the ticker was an index member AND had no "
             "price series. Fetching an alphabetical head spends quota on names that "
             "may never have been in a snapshot the panel scores.", "",
             "Projection basis: this tool's calendar month-ends read **%s%%** now (PIT "
             "reads %s%% on the trading calendar), so the gain column is the reliable "
             "part, not the absolute level." % (own, now), "",
             "| if the top N were priced | projected median | gain |", "|---|---|---|",
             "| N = 10 | %s%% | +%s |" % (p.get("10"), round(p.get("10", 0) - own, 1)),
             "| N = 20 | %s%% | +%s |" % (p.get("20"), round(p.get("20", 0) - own, 1)),
             "| N = 40 | %s%% | +%s |" % (p.get("40"), round(p.get("40", 0) - own, 1)), "",
             "## Blocks (by last index year)", "",
             "| era | tickers | unpriced member-months | examples |", "|---|---|---|---|"]
    for era, b in doc["blocks"].items():
        lines.append("| %s | %d | %d | %s |" % (era, b["tickers"], b["months"],
                                                ", ".join(b["examples"])))
    lines += ["", "## Worst-covered month-ends", "",
              "| month | coverage | unpriced members |", "|---|---|---|"]
    for r in doc["worst_months"]:
        lines.append("| %s | %s%% | %d |" % (r["month"], r["coverage_pct"], r["unpriced"]))
    lines += ["", "## Next fetch order (top 20 by weight)", "",
              "%s" % ", ".join("%s×%d" % (r["ticker"], r["unpriced_member_months"])
                               for r in doc["ranked"][:20]), "",
              "*%s*" % doc["caveat"], "", "PAPER ONLY."]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--tickers-out", type=int, default=None,
                    help="print a comma list of the top N by weight (for --fetch-keyed)")
    ap.add_argument("--write", action="store_true", help="write reports/forward/keyed_fill_blocks.*")
    a = ap.parse_args()

    doc = rank()
    if a.tickers_out:
        print(",".join(r["ticker"] for r in doc["ranked"][:a.tickers_out]))
        return 0
    if a.write:
        _write(doc, OUT_JSON)
        _write(doc, OUT_MD, render(doc))
    print(json.dumps(doc, indent=1) if a.json else render(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
