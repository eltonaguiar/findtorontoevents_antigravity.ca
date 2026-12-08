#!/usr/bin/env python3
"""Say what each yfinance-era FAILED record actually is.

`no rows (likely delisted)` was written for 276 ex-members by a fetcher that has
since been retired, and four of the heaviest of those (BK, MMC, GPS, TMK) turned
out to be priced fine once the vendor was asked under the right symbol. So the
record is a claim about the OLD fetcher, not about the company, and it has to be
classified before another hour of quota is spent on it.

Evidence used here is local and free: the membership table (when the name was in
the index), the rename table (same-entity change vs acquisition), the vendor alias
table, the symbol's own form (a dot means a class share), bankruptcy suffixes, and
the manifest's current verdict. A name is labelled `unexplained` only when none of
those apply - those are the ones that need one keyed request to settle, and they
are listed in member-month order so the next batch starts where it pays most.

    python3 tools/classify_stale_failures.py
    python3 tools/classify_stale_failures.py --json

PAPER ONLY - a classification is not a price.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import index_constituents as ic  # noqa: E402

OUT_JSON = os.path.join(ROOT, "reports", "forward", "stale_failed_classification.json")
OUT_MD = os.path.join(ROOT, "reports", "forward", "stale_failed_classification.md")

# A trailing Q is the vendor convention for a bankrupt/reorganised listing
# (ABKFQ, FLMIQ, GAPTQ). It is not proof of anything by itself, but it is the
# single strongest local signal that the series end is real.
BANKRUPT_SUFFIXES = ("Q",)


def classify(sym, rec, iv, renames, rename_rows, aliases, current):
    """One record -> (bucket, why). Order matters: the first fact that explains wins."""
    start, end = iv.get(sym, (None, None))
    window = "%s..%s" % (start or "?", end or "open")
    if (rec or {}).get("status") == "OK":
        return "priced", "cached now (%s bars)" % (rec.get("rows") or "?")
    if sym in aliases:
        return ("vendor_alias", "same series is filed as %s by the vendor" % aliases[sym])
    row = rename_rows.get(sym)
    if row and row.get("same_entity"):
        return ("renamed_same_entity",
                "same company changed ticker to %s on %s" % (row.get("to"), row.get("changed")))
    if row and row.get("to"):
        return ("acquired_or_merged",
                "taken over by %s on %s - holders did not keep this line"
                % (row.get("to"), row.get("changed")))
    if sym.endswith(BANKRUPT_SUFFIXES) and len(sym) > 3:
        return "bankrupt_or_liquidated", "vendor bankruptcy suffix, membership %s" % window
    if "." in sym:
        return ("class_share_form",
                "dotted class share (%s) - the vendor may index it as %s"
                % (sym, sym.replace(".", "-")))
    if end is None and sym in current:
        return ("still_a_member",
                "no removal on record and it is in the latest snapshot - the FAILED "
                "verdict contradicts membership")
    if end and end.year < 2000:
        return ("long_dead", "left the index in %s, before most vendors' coverage" % end.year)
    return ("unexplained", "no local signal; needs one keyed request (window %s)" % window)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    man = ic.load_manifest()
    iv = ic.intervals()
    renames = ic.load_renames()
    rename_rows = ic.load_rename_rows()
    aliases = ic.load_tiingo_aliases()
    snaps = ic.load_components()
    current = set(snaps[-1][1]) if snaps else set()
    weight = {t: w for t, w in ic.unpriced_ranked(snapshots=snaps, manifest=man)}

    stale = ic.stale_failed(man)
    rows = []
    for sym in stale:
        rec = man.get(sym) or {}
        bucket, why = classify(sym, rec, iv, renames, rename_rows, aliases, current)
        start, end = iv.get(sym, (None, None))
        rows.append({"ticker": sym, "bucket": bucket, "why": why,
                     "member_months": weight.get(sym),
                     "window": [start.isoformat() if start else None,
                                end.isoformat() if end else None]})
    rows.sort(key=lambda r: (-(r["member_months"] or 0), r["ticker"]))
    counts = Counter(r["bucket"] for r in rows)

    doc = {"generated_at": ic.dt.datetime.now(ic.dt.timezone.utc).isoformat(timespec="seconds"),
           "stale_failed": len(rows),
           "buckets": dict(counts.most_common()),
           "headline": (
               "The stale set is not 'delisted names'. %d are explained by a rename or "
               "an acquisition, %d by a bankruptcy suffix, %d are dotted class shares, "
               "%d still appear as index members, and only %d have no local explanation."
               % (counts.get("renamed_same_entity", 0) + counts.get("acquired_or_merged", 0),
                  counts.get("bankrupt_or_liquidated", 0), counts.get("class_share_form", 0),
                  counts.get("still_a_member", 0), counts.get("unexplained", 0))),
           "next_keyed_batch": [r["ticker"] for r in rows
                                if r["bucket"] in ("unexplained", "still_a_member",
                                                   "class_share_form")
                                and r["ticker"] not in ic.settled_failed(man)][:20],
           "records": rows}

    with open(OUT_JSON, "w") as fh:
        json.dump(doc, fh, indent=1)

    lines = ["# What the yfinance-era FAILED records really are", "",
             "Generated %s UTC · **%d** records carry no `source` field, i.e. the verdict "
             "was issued before the keyed source was ever asked." % (
                 doc["generated_at"], len(rows)), "", doc["headline"], "",
             "| bucket | records | what it means |", "|---|---|---|"]
    meaning = {
        "renamed_same_entity": "same company, new ticker - price from the new symbol, clipped at the change date",
        "acquired_or_merged": "taken over - the line really did end; cash-out, not a data gap",
        "bankrupt_or_liquidated": "vendor bankruptcy suffix; the series end is real",
        "class_share_form": "dotted class share; the vendor may index it under a dash",
        "still_a_member": "removal missing from the membership record - verdict contradicts it",
        "long_dead": "left the index before 2000",
        "vendor_alias": "vendor files the same series under another symbol",
        "unexplained": "no local explanation - one keyed request decides",
        "priced": "already priced",
    }
    for b, n in counts.most_common():
        lines.append("| `%s` | %d | %s |" % (b, n, meaning.get(b, "")))
    lines += ["", "## Largest blocks first", "",
              "| ticker | member-months | bucket | membership | why |", "|---|---|---|---|---|"]
    for r in rows[:40]:
        lines.append("| `%s` | %s | `%s` | %s..%s | %s |" % (
            r["ticker"], r["member_months"] if r["member_months"] is not None else "-",
            r["bucket"], r["window"][0] or "?", r["window"][1] or "open", r["why"]))
    lines += ["", "*Full list of %d records in `reports/forward/stale_failed_classification.json`.*"
              % len(rows), "",
              "## Next keyed batch (only names a request can actually settle)", "",
              ", ".join(doc["next_keyed_batch"]) or "none", "",
              "*A rename or acquisition is not a fetch: those are decided by the tables, "
              "not by another request. Sending them to the vendor would spend quota to "
              "re-learn what the local evidence already says.*", "",
              "PAPER ONLY."]
    with open(OUT_MD, "w") as fh:
        fh.write("\n".join(lines) + "\n")

    print(json.dumps(doc, indent=1) if a.json else "\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
