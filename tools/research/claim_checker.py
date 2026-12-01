#!/usr/bin/env python3
"""Flag numbers in research docs that appear in no artifact.

WHY THIS EXISTS
---------------
Two outside reviews cited a HAR-3 per-class R² table (0.218 / 0.471 / 0.364 / 0.407 / 0.424) that exists
in no file in this repository. Both reviews cited the *same* absent numbers, which is the signature of a
shared upstream artefact rather than independent corroboration. Finding that took manual grepping.

This automates the grep. It is deliberately a triage tool, not a gate: most flagged numbers are legitimate
(computed inline, rounded differently, or belonging to a cited external paper). The point is to make the
unverifiable ones cheap to find instead of expensive.

METHOD
  1. Extract "distinctive" numbers from each research/*.md - at least 4 decimal places, or a 3-significant-
     figure decimal like 0.407. Short integers are ignored: they are dates, counts, and years.
  2. For each, search every research/*.json, research/*.md (other than the source) and data artefact
     directory for the same digit string.
  3. Report numbers found in NO other file. A number that appears only where it is asserted has no
     traceable origin.

KNOWN LIMITS
  - A number computed inline and quoted once (e.g. a derived ratio) will be flagged. That is expected.
  - Rounding differences (0.407 vs 0.4071) count as a miss.
  - It cannot tell a fabricated number from an uncommitted computation. It tells you where to look.

Usage
  python3 tools/research/claim_checker.py            # summary
  python3 tools/research/claim_checker.py --verbose  # per-file listings
  python3 tools/research/claim_checker.py --file research/X.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RESEARCH = REPO / "research"
EXTRA_DIRS = [REPO / "reports", REPO / "updates", REPO / "data"]

NUM = re.compile(r"(?<![\w.])(\d{1,4}\.\d{3,6})(?![\w.])")

# Words that carry the meaning of a claim. If a number appears elsewhere but never next to any of the
# same words, it is not supported - it is a different number that happens to share its digits.
METRIC_WORDS = {
    "sharpe", "r2", "auc", "qlike", "mdd", "dsr", "pbo", "ic", "hit", "drawdown", "vol",
    "return", "alpha", "beta", "corr", "tstat", "fwer", "pvalue", "accuracy", "precision",
    "recall", "winrate", "turnover", "premium", "spread", "gamma", "vega", "theta", "delta",
}
STOP = {"the", "and", "for", "with", "that", "this", "from", "was", "are", "has", "had", "not",
        "but", "its", "all", "any", "can", "our", "per", "vs", "by", "on", "in", "of", "to",
        "is", "it", "as", "at", "be", "or", "an", "a"}


def context_tokens(text: str, start: int, end: int, width: int = 90) -> set[str]:
    """Distinctive words around a number occurrence."""
    lo, hi = max(0, start - width), min(len(text), end + width)
    words = re.findall(r"[a-z][a-z0-9]{2,}", text[lo:hi].lower())
    return {w for w in words if w not in STOP and not w.isdigit()}


def collect_numbers(paths) -> dict[str, list[tuple[str, set[str]]]]:
    """map number-string -> list of (file, context tokens)"""
    where: dict[str, list[tuple[str, set[str]]]] = defaultdict(list)
    for p in paths:
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        rel = str(p.relative_to(REPO))
        for m in NUM.finditer(text):
            where[m.group(1)].append((rel, context_tokens(text, m.start(), m.end())))
    return where


def is_supported(number: str, src: str, src_tokens: set[str], where) -> bool:
    """Supported if another file uses this number alongside at least one of the same distinctive words."""
    for other, other_tokens in where.get(number, []):
        if other == src:
            continue
        shared = (src_tokens & other_tokens)
        if shared & METRIC_WORDS or any(len(t) >= 6 for t in shared):
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--file", help="check a single research markdown file")
    ap.add_argument("--exclude", action="append", default=[],
                    help="substring of a corpus path to leave out; use for docs that QUOTE external "
                         "claims, since quoting a number makes it look supported")
    args = ap.parse_args()

    md_files = [Path(args.file).resolve()] if args.file else sorted(RESEARCH.glob("*.md"))
    corpus = sorted(RESEARCH.glob("*.md")) + sorted(RESEARCH.glob("*.json"))
    for d in EXTRA_DIRS:
        if d.exists():
            corpus += list(d.rglob("*.md")) + list(d.rglob("*.json"))
    corpus = [p for p in corpus if p.is_file()]
    if args.exclude:
        corpus = [p for p in corpus if not any(x in str(p) for x in args.exclude)]

    where = collect_numbers(corpus)

    total_flagged = 0
    per_file: dict[str, list[str]] = {}
    for md in md_files:
        try:
            text = md.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        orphans = []
        for m in NUM.finditer(text):
            num = m.group(1)
            toks = context_tokens(text, m.start(), m.end())
            if not is_supported(num, str(md.relative_to(REPO)), toks, where):
                orphans.append(num)
        orphans = sorted(set(orphans))
        if orphans:
            per_file[str(md.relative_to(REPO))] = orphans
            total_flagged += len(orphans)

    summary = {
        "files_scanned": len(md_files),
        "corpus_files": len(corpus),
        "files_with_orphan_numbers": len(per_file),
        "orphan_numbers_total": total_flagged,
        "note": "orphan = appears in exactly one file (usually the one asserting it). Triage, not verdict.",
    }
    print(json.dumps(summary, indent=1))

    if args.verbose or args.file:
        for f, nums in sorted(per_file.items(), key=lambda kv: -len(kv[1]))[:25]:
            print(f"\n{f}  ({len(nums)} orphan numbers)")
            print("  " + ", ".join(nums[:20]))
    else:
        top = sorted(per_file.items(), key=lambda kv: -len(kv[1]))[:8]
        print("\ntop files by orphan count:")
        for f, nums in top:
            print(f"  {len(nums):4d}  {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
