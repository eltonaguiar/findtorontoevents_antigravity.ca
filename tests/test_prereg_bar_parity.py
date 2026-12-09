#!/usr/bin/env python3
"""Cross-repo parity: the FTE runner and the review renderer must publish one bar.

Both renderers read a denominator out of the same registry
(docs/strategy_hub/kyt_preregistrations.json -> multiple_testing.family_trials) and
both publish a bar per family. They are separate code in separate repositories, so
nothing but a test keeps them equal -- and they were NOT equal on 2026-12-08: the
review page printed z_fade 2.24 (two trials), the FTE producer counted 4 live rows
(2.50), and the registry's declared 5 (2.58, floor raised to 2.87 by KYT-06) was the
answer both should have published.

Cases
  A agrees          -- for every family, the review renderer's family_bars() equals
                       this repo's prereg_bar.family_bars() on the SAME registry
  B pages agree     -- the bars published on disk by both repos (FTE's
                       prereg_forward.json, the review's strategies.html) are equal
  C catches rows    -- the comparator FAILS a row-counted denominator (2.50 vs 2.87)
  D catches unknown -- the comparator FAILS UNKNOWN vs a published number
  E catches missing -- the comparator FAILS a family one renderer dropped

The comparison runs only when a review checkout (ANTIGRAVITY_REVIEW_ROOT, a sibling
checkout, or a published page over HTTP) is reachable; cases C-E always run, so the
comparator itself is never untested. A skipped case says why.
"""
from __future__ import annotations

import glob
import importlib.util
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import prereg_bar as pb  # noqa: E402

KPR = os.path.join(ROOT, "docs", "strategy_hub", "kyt_preregistrations.json")
ARTIFACT = os.path.join(ROOT, "docs", "strategy_hub", "prereg_forward.json")
REVIEW_RAW = ("https://raw.githubusercontent.com/eltonaguiar/"
              "antigravity_review_Nov192026/main/docs/strategies.html")
REVIEW_TOOL = os.path.join("tools", "refresh_forward_tables.py")


class Skipped(Exception):
    """No second renderer reachable on this host. Named, never silently passing."""


def _skip(reason):
    """Skip under pytest, and as a named skip in the standalone runner.

    A case that cannot see the second repo must never pass silently: under pytest the
    reason is in the report, and the standalone runner prints it as a skip line.
    """
    try:
        import pytest
    except ImportError:
        raise Skipped(reason)
    pytest.skip(reason)


def registry():
    with open(KPR, encoding="utf-8") as fh:
        return json.load(fh)


def review_roots():
    """Checkouts of the review repo that actually carry the renderer."""
    cands = []
    env = os.environ.get("ANTIGRAVITY_REVIEW_ROOT")
    if env:
        cands.append(env)
    parent = os.path.dirname(ROOT)
    for name in ("antigravity_review", "antigravity_review_Nov192026"):
        cands.append(os.path.join(parent, name))
    home = os.path.expanduser("~")
    cands += sorted(glob.glob(os.path.join(home, "antigravity_review*")))
    cands += sorted(glob.glob(os.path.join(home, "wt-review*")))
    out = []
    for c in cands:
        if c and os.path.exists(os.path.join(c, REVIEW_TOOL)) and c not in out:
            out.append(c)
    return out


def load_review_module(root):
    path = os.path.join(root, REVIEW_TOOL)
    spec = importlib.util.spec_from_file_location("review_forward_tables_parity", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BAR_RE = re.compile(r"(z_fade|kyt_breakout)\s+(UNKNOWN|\d+\.\d\d)"
                    r"(?:\s+at\s+(\d+)\s+filed trials)?")


def published_bars(text):
    """Per-family bars as PUBLISHED in a caveat sentence: {fam: (bar_text, trials)}."""
    out = {}
    for fam, bar, trials in BAR_RE.findall(text or ""):
        out[fam] = (bar, int(trials) if trials else None)
    return out


def _artifact_bars():
    with open(ARTIFACT, encoding="utf-8") as fh:
        doc = json.load(fh)
    if doc.get("family_bars"):
        return {f: ("%.2f" % r["bar"]) if r.get("bar") is not None else pb.UNKNOWN
                for f, r in doc["family_bars"].items()}
    text = " ".join(c for c in doc.get("caveats") or []
                    if "Bonferroni-corrected within each family" in c)
    got = published_bars(text)
    return {f: v[0] for f, v in got.items()}


def _review_page_text():
    for root in review_roots():
        page = os.path.join(root, "docs", "strategies.html")
        if os.path.exists(page):
            with open(page, encoding="utf-8", errors="replace") as fh:
                return fh.read(), page
    try:
        req = urllib.request.Request(REVIEW_RAW, headers={"User-Agent": "hermes-prereg-parity"})
        with urllib.request.urlopen(req, timeout=30) as fh:
            return fh.read().decode("utf-8", "replace"), REVIEW_RAW
    except Exception as exc:                      # noqa: BLE001
        _skip("no review checkout carrying %s and no published page (%s); "
              "set ANTIGRAVITY_REVIEW_ROOT" % (REVIEW_TOOL, exc))


# --------------------------------------------------------------------------
# A
# --------------------------------------------------------------------------
def test_review_renderer_agrees_per_family():
    roots = review_roots()
    if not roots:
        _skip("no review checkout carrying %s; set ANTIGRAVITY_REVIEW_ROOT" % REVIEW_TOOL)
    reg = registry()
    ours = pb.family_bars(reg)
    for root in roots:
        theirs = load_review_module(root).family_bars(reg)
        diff = pb.compare_bars(ours, theirs, "fte", "review:" + os.path.basename(root))
        assert not diff, ("the two renderers disagree about the published bar: %s" % diff)
        assert theirs["z_fade"]["bar"] == 2.87 and theirs["kyt_breakout"]["bar"] == 3.02, theirs


# --------------------------------------------------------------------------
# B
# --------------------------------------------------------------------------
def test_published_pages_agree_per_family():
    ours = _artifact_bars()
    assert ours.get("z_fade") == "2.87", ("docs/strategy_hub/prereg_forward.json publishes "
                                          "%r for z_fade; re-run tools/hub_prereg_forward.py"
                                          % (ours.get("z_fade"),))
    assert ours.get("kyt_breakout") == "3.02", ours
    text, where = _review_page_text()
    theirs = {f: v[0] for f, v in published_bars(text).items()}
    assert theirs, "no family bar found in %s" % where
    for fam, bar in ours.items():
        assert theirs.get(fam) == bar, (
            "%s publishes %s for %s, this repo publishes %s -- one renderer is wrong"
            % (where, theirs.get(fam), fam, bar))


# --------------------------------------------------------------------------
# C
# --------------------------------------------------------------------------
def _row_counted_bars(reg):
    """The defect, re-implemented: denominator = live rows in the payload."""
    counted = {}
    for t in reg.get("tests") or []:
        fam = t.get("family")
        counted[fam] = counted.get(fam, 0) + 1
    bars = {}
    for fam, n in counted.items():
        filed = max([pb.filed_t_min(t.get("gate")) or 0.0
                     for t in reg.get("tests") or [] if t.get("family") == fam] or [0.0])
        bonf = pb.bonferroni_t(n)
        bars[fam] = {"trials": n, "bonferroni": bonf, "filed": filed,
                     "bar": round(max(bonf, filed), 2), "status": "OK", "reason": None}
    return bars


def test_comparator_catches_a_row_counted_denominator():
    """The defect in one assertion: same registry, same code shape, 5 trials vs 4."""
    reg = registry()
    ours = pb.family_bars(reg)
    counted = _row_counted_bars(reg)
    assert counted["z_fade"]["trials"] == 4 and counted["z_fade"]["bonferroni"] == 2.50, counted

    diff = pb.compare_bars(ours, counted, "registry", "row-count")
    assert diff, "the comparator accepted a row-counted denominator"
    fields = {(f, field): (a, b) for f, field, a, b in diff}
    assert fields[("z_fade", "trials")] == (5, 4), diff
    assert fields[("z_fade", "bonferroni")] == (2.58, 2.50), diff
    assert not [d for d in diff if d[0] != "z_fade"], diff   # kyt_breakout really is 4
    # The family bar itself stays 2.87 either way (KYT-06 filed 2.87), which is exactly
    # why the row count is dangerous: the headline looks right while the ROW gate moves.
    assert ("z_fade", "bar") not in fields, diff
    pr = [t for t in reg["tests"] if t["id"].startswith("PR-2026-12-03")][0]
    assert pb.test_bar(pr, ours)[0] == 2.58, "the registry's floor for a PR row is 2.58"
    assert pb.test_bar(pr, counted)[0] == 2.50, "a row-counted denominator loosens it to 2.50"


# --------------------------------------------------------------------------
# D
# --------------------------------------------------------------------------
def test_comparator_catches_unknown_against_a_published_number():
    reg = registry()
    broken = json.loads(json.dumps(reg))
    del broken["multiple_testing"]["family_trials"]["z_fade"]
    ours = pb.family_bars(reg)
    theirs = pb.family_bars(broken)
    diff = pb.compare_bars(ours, theirs, "ok", "unknown")
    assert diff, "the comparator accepted UNKNOWN beside 2.87"
    fields = {(f, field) for f, field, _a, _b in diff}
    assert ("z_fade", "status") in fields and ("z_fade", "bar") in fields, diff


# --------------------------------------------------------------------------
# E
# --------------------------------------------------------------------------
def test_comparator_catches_a_dropped_family():
    reg = registry()
    ours = pb.family_bars(reg)
    theirs = dict(ours)
    theirs.pop("kyt_breakout")
    diff = pb.compare_bars(ours, theirs, "fte", "review")
    assert any(f == "kyt_breakout" and field == "family" for f, field, _a, _b in diff), diff


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed, skipped = 0, 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-56s %s" % (name, exc))
        except KeyboardInterrupt:
            raise
        except BaseException as exc:                  # noqa: BLE001  (pytest's Skipped
            if type(exc).__name__ in ("Skipped", "OutcomeException") or isinstance(exc, Skipped):
                skipped += 1                 # is a BaseException outside a pytest run)
                print("skip %-56s %s" % (name, exc))
            else:
                failed += 1
                print("ERR  %-56s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed, %d skipped" % (len(cases) - failed - skipped, len(cases), skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
