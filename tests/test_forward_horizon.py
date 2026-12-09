#!/usr/bin/env python3
"""The filed horizon: one derivation, frozen, and the date the evidence kill fires at.

`docs/FORWARD_CLAIM_RULES.md` names an evidence kill "at the fixed horizon". Until
2026-12-08 no test filed one, so the rule was unevaluable on every surface: the only
date any page could print was `progress.eta_date`, extrapolated from REALIZED pace --
a stalling test postpones its own deadline every time it stalls.

These cases pin the derivation, the clamp, and the freeze:

  A reproduces     -- every block in the live registry re-derives from its own filed
                      in-sample evidence (the state the repo must stay in)
  B missing        -- a test with no block is named, not published
  C moved          -- editing in_sample after filing is a defect, not a new deadline
  D default_cap    -- a test filing no in-sample span gets the cap, with no invented
                      implied figure and no invented rate
  E clamp          -- a fast rule is floored (MIN_DAYS) and a slow one capped (MAX_DAYS)
  F state          -- PRE_HORIZON / EVIDENCE_KILL / N_MET at the boundary day
  G kill verdict   -- the published wording is one string, produced in one place
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import forward_horizon as FH  # noqa: E402

LIVE = os.path.join(ROOT, "docs", "strategy_hub", "kyt_preregistrations.json")


def _test(tid="T-1", n=60, first="2025-09-01", last="2026-10-06", min_n=100,
          forward_start="2026-12-03"):
    t = {"id": tid, "forward_start": forward_start,
         "gate": {"min_closed_trades": min_n}}
    if n is not None:
        t["in_sample"] = {"n": n, "first": first, "last": last}
    else:
        t["in_sample"] = {"basis": "no span filed"}
    return t


def test_a_live_registry_blocks_reproduce():
    defs = json.load(open(LIVE, encoding="utf-8"))
    assert FH.check(defs) == [], "a filed horizon no longer reproduces from its evidence"
    for t in defs["tests"]:
        assert (t.get("horizon") or {}).get("end_date"), "%s files no horizon" % t["id"]


def test_b_missing_block_is_named():
    defs = {"tests": [dict(_test("T-1"))]}
    problems = FH.check(defs)
    assert len(problems) == 1 and "no horizon block" in problems[0] and "T-1" in problems[0]


def test_c_moved_horizon_does_not_reproduce():
    t = _test()
    t["horizon"] = FH.derive(t, declared_at="2026-12-08T00:00:00Z")
    assert t["horizon"]["horizon_days"] == 667
    t["in_sample"]["n"] = 30            # slower filed rate -> implied 1334 days
    problems = FH.check({"tests": [t]})
    assert any("does not reproduce" in p and "T-1" in p for p in problems), problems


def test_d_default_cap_never_invents_a_rate():
    t = _test(n=None)
    h = FH.derive(t)
    assert h["method"] == "default_cap"
    assert h["horizon_days"] == FH.MAX_DAYS
    assert h["implied_days"] is None and h["span_days"] is None


def test_e_clamp_floors_a_fast_rule():
    fast = _test(n=1000, first="2026-09-01", last="2026-10-06")   # ~35 days, huge rate
    h = FH.derive(fast)
    assert h["horizon_days"] == FH.MIN_DAYS and h["method"] == "rate_derived"
    slow = _test(n=15, first="2020-01-01", last="2026-10-06")
    hs = FH.derive(slow)
    assert hs["horizon_days"] == FH.MAX_DAYS and hs["method"] == "rate_derived_capped"


def test_f_state_at_the_boundary():
    h = {"end_date": "2027-01-01", "min_closed_trades": 100}
    assert FH.state(h, "2026-12-31", 0) == "PRE_HORIZON"
    assert FH.state(h, "2027-01-01", 99) == "EVIDENCE_KILL"
    assert FH.state(h, "2027-01-01", 100) == "N_MET"
    assert FH.state(h, "2030-01-01", 150) == "N_MET"
    assert FH.state({}, "2027-01-01", 0) == "UNKNOWN"


def test_g_kill_verdict_names_the_date_and_the_rule():
    h = {"end_date": "2031-10-15", "min_closed_trades": 100}
    v = FH.kill_verdict(h, 0)
    assert v.startswith("FORWARD_EVIDENCE_KILL") and "2031-10-15" in v \
        and "remain research-only" in v
