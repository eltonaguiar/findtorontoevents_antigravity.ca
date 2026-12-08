#!/usr/bin/env python3
"""Acceptance tests for tools/pbo_gate.py -- the hub's PBO promotion gate.

Run: python tests/test_pbo_gate.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pbo_gate  # noqa: E402


def write(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)
    return p


def artifact(d, s1_ranks, degenerate=False, pbo=None, s2_rank=0.8):
    mpath = os.path.join(d, "docs", "strategy_hub", "matrix.csv")
    os.makedirs(os.path.dirname(mpath), exist_ok=True)
    with open(mpath, "w", encoding="utf-8") as fh:
        fh.write("t,A,B\n" + "\n".join("%d,0.1,0.2" % i for i in range(40)))
    sha = hashlib.sha256(open(mpath, "rb").read()).hexdigest()
    splits = []
    for r in s1_ranks:
        splits.append({"ranks_oos": {"A": (1.0 if r >= 0.5 else 0.0) if degenerate else r,
                                     "B": s2_rank}})
    sel = ["A"] * len(s1_ranks)
    if pbo is None:
        pbo = sum(1 for r in s1_ranks if r < 0.5) / float(len(s1_ranks))
    art = {"schema": "pbo-cscv/v1", "method": "CSCV", "threshold": 0.05,
           "n_splits": len(s1_ranks), "config_ids": ["A", "B"],
           "selected_by_split": sel, "pbo": pbo,
           "matrix": {"path": "docs/strategy_hub/matrix.csv", "sha256": sha,
                      "rows": 40, "cols": 2},
           "splits": splits}
    return write(os.path.join(d, "docs", "strategy_hub", "pbo_cscv.json"), art)


GOOD = [0.62, 0.71, 0.55, 0.83, 0.68, 0.74, 0.59, 0.90]


def rows():
    return [{"id": "A", "status": "CANDIDATE"}, {"id": "B", "status": "CANDIDATE"},
            {"id": "C", "status": "ELIMINATED"}]


def cases():
    out = []

    # `apply(artifact=None)` does not mean "no artifact" — it means "load the
    # default one", and docs/strategy_hub/pbo_cscv.json is committed. So this
    # case was silently asserting against the REAL artifact and had been red on
    # main since the file landed. Force the no-artifact path it names.
    _orig_load_valid = pbo_gate.load_valid
    try:
        pbo_gate.load_valid = lambda *a, **k: (None, ["pbo artifact unavailable"])
        _rows, dem, errs = pbo_gate.apply([{"id": "A", "status": "CANDIDATE"}], artifact=None)
    finally:
        pbo_gate.load_valid = _orig_load_valid
    # No artifact: an unanswered gate is a failed gate.
    out.append(("no PBO artifact caps CANDIDATE at OBSERVE",
                len(dem) == 1 and _rows[0]["status"] == "OBSERVE" and errs))

    with tempfile.TemporaryDirectory() as d:
        p = artifact(d, GOOD)
        art, errs = pbo_gate.load_valid(p)
        r = rows()
        r, dem, errs2 = pbo_gate.apply(r, artifact=art)
        out.append(("valid PBO artifact keeps a passing CANDIDATE",
                    art is not None and r[0]["status"] == "CANDIDATE" and "A" not in dem))

    with tempfile.TemporaryDirectory() as d:
        p = artifact(d, [0.4, 0.3, 0.7, 0.8, 0.6, 0.55, 0.9, 0.75])
        art, errs = pbo_gate.load_valid(p)
        r = rows()
        r, dem, _ = pbo_gate.apply(r, artifact=art)
        out.append(("row PBO 0.25 > 0.05 caps the row",
                    art is not None and r[0]["status"] == "OBSERVE"))

    with tempfile.TemporaryDirectory() as d:
        p = artifact(d, GOOD, degenerate=True, pbo=0.0)
        art, errs = pbo_gate.load_valid(p)
        out.append(("binary PBO verdict is failed validation",
                    art is None and any("degenerate" in e for e in errs)))

    with tempfile.TemporaryDirectory() as d:
        p = artifact(d, GOOD)
        art = json.load(open(p))
        art["matrix"]["sha256"] = "0" * 64
        write(p, art)
        got, errs = pbo_gate.load_valid(p)
        out.append(("matrix hash mismatch is failed validation", got is None))

    with tempfile.TemporaryDirectory() as d:
        p = artifact(d, GOOD)
        art = json.load(open(p))
        art["threshold"] = 0.5   # threshold chosen after seeing the result
        write(p, art)
        got, errs = pbo_gate.load_valid(p)
        out.append(("post-hoc PBO threshold is rejected", got is None))

    with tempfile.TemporaryDirectory() as d:
        p = artifact(d, GOOD, s2_rank=0.8)
        art, _ = pbo_gate.load_valid(p)
        r = rows()
        r, dem, _ = pbo_gate.apply(r, dsr_by_id={"A": 0.90, "B": 0.99}, artifact=art)
        out.append(("DSR below 0.95 caps even with a passing PBO",
                    r[0]["status"] == "OBSERVE" and r[1]["status"] == "CANDIDATE"))
    return out


if __name__ == "__main__":
    ok = True
    for name, passed in cases():
        print("%-56s %s" % (name, "PASS" if passed else "FAIL"))
        ok = ok and passed
    sys.exit(0 if ok else 1)
