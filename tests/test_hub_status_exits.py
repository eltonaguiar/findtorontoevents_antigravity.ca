#!/usr/bin/env python3
"""Every exit from the hub's ledger classifiers must classify the row it leaves.

Why this exists
---------------
Two functions re-derive a row's status from its own trades:
``reclassify_from_trades()`` (ingest, and again after applied ledgers) and
``recompute_status_from_ledger()`` (a row that gains a measured ledger after
ingest already laddered it). An exit that leaves either one *without* assigning
``row["status"]`` keeps the status the row arrived with - typically the
submitter's own CANDIDATE - and skips everything after the exit: the
price-reproduction gate (E0.4), the deflated-Sharpe demotion and the status
ladder. That is a verdict nobody measured.

Both exit shapes are policed, because a bare ``return`` skips exactly as much as
a ``continue``. ``reclassify_from_trades`` had three status-less ``continue``s
(degenerate ledger, ``except MissingCostError``, ``if not nets``);
``recompute_status_from_ledger`` had two status-less ``return``s under the same
two guards, one level down - its evidence had already been replaced by a
measured ledger when it returned.

This module locks the SHAPE in - not with a line window, which is
indentation-blind and happily counts a status assignment in a sibling branch 60
lines up as covering the exit. The check walks the AST: for every ``Continue``
and every ``return`` inside a policed function, the block that contains it (its
own statement list) must contain an assignment to that function's row status
(``s["status"]`` in reclassify_from_trades, ``r["status"]`` in
recompute_status_from_ledger) *before* the exit.

The behavioural half then proves the exits actually block: a row that declares
no cost, and a row whose trades carry no numeric net_pct, must come out
BLOCKED_ON_DATA with the reason attached to the published evidence - in either
function - and a withdrawn row (RETIRED or ELIMINATED) must keep its withdrawal.

Run:
  python -m pytest tests/test_hub_status_exits.py -q
"""
import ast
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402

HUB_SRC = os.path.join(ROOT, "tools", "strategy_hub.py")

# function -> the name it assigns the row's status through. Naming the row
# variable per function is what stops a stray ``ev["status"] =`` (or the other
# function's row name) from vouching for an exit that classifies nothing.
POLICED = {
    "reclassify_from_trades": "s",
    "recompute_status_from_ledger": "r",
}


# --------------------------------------------------------------------------
# the structural check (AST, block-scoped - no line windows)
# --------------------------------------------------------------------------
def _is_status_assign(node, row_name):
    """True for a statement that assigns to ``<row_name>["status"]``."""
    targets = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, ast.AnnAssign) and node.value is not None:
        targets = [node.target]
    for tgt in targets:
        if (isinstance(tgt, ast.Subscript)
                and isinstance(tgt.value, ast.Name) and tgt.value.id == row_name
                and isinstance(tgt.slice, ast.Constant)
                and tgt.slice.value == "status"):
            return True
    return False


def _child_blocks(node):
    """Every statement list that forms a nested block under ``node``."""
    blocks = []
    for field in ("body", "orelse", "finalbody"):
        val = getattr(node, field, None)
        if isinstance(val, list) and val and isinstance(val[0], ast.stmt):
            blocks.append((field, val))
    for h in getattr(node, "handlers", None) or []:
        if h.body:
            blocks.append(("except", h.body))
    for c in getattr(node, "cases", None) or []:
        if c.body:
            blocks.append(("case", c.body))
    return blocks


def status_less_exits(fn_node, row_name):
    """[(lineno, enclosing-block-kind, exit-kind)] with no status assign in-block.

    Walks the function's statement lists. A ``continue`` or ``return`` is covered
    only by an ``<row_name>["status"] = ...`` that sits earlier in the SAME list -
    an assignment in a nested ``if`` body or in a sibling branch does not count,
    which is the whole point: reachability by line distance is not reachability.
    """
    bad = []
    exit_kinds = (ast.Continue, ast.Return)

    def walk(body, kind):
        assigned = False
        for stmt in body:
            if isinstance(stmt, exit_kinds):
                if not assigned:
                    bad.append((stmt.lineno, kind,
                                "continue" if isinstance(stmt, ast.Continue) else "return"))
                continue
            if _is_status_assign(stmt, row_name):
                assigned = True
            for child_kind, child_body in _child_blocks(stmt):
                walk(child_body, child_kind)

    walk(fn_node.body, "function")
    return bad


def _parse_function(name, path=HUB_SRC):
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    hits = [n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(hits) == 1, "expected exactly one %s(), found %d" % (name, len(hits))
    return hits[0]


@pytest.mark.parametrize("name,row_name", sorted(POLICED.items()))
def test_every_exit_in_a_policed_function_classifies_its_row(name, row_name):
    fn = _parse_function(name)
    bad = status_less_exits(fn, row_name)
    assert bad == [], (
        "status-less exit(s) in %s at line(s) %s: every `continue`/`return` must "
        'be preceded by `%s["status"] = ...` in its own block, or the row leaves '
        "with the submitted status and skips the price gate, the DSR demotion "
        "and the ladder" % (name, [(ln, kind) for ln, _, kind in bad], row_name))


@pytest.mark.parametrize("name,row_name,min_continues,min_returns", [
    ("reclassify_from_trades", "s", 3, 0),
    ("recompute_status_from_ledger", "r", 0, 2),
])
def test_the_walker_finds_the_exits_it_is_meant_to_police(name, row_name,
                                                          min_continues, min_returns):
    """Guard the guard: a walker that finds nothing would pass vacuously."""
    fn = _parse_function(name)
    continues = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Continue)]
    returns = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Return)]
    assert len(continues) >= min_continues, continues
    assert len(returns) >= min_returns, returns
    assert status_less_exits(fn, row_name) == []


# Shape tests for the walker itself: identical logic, tiny snippets.
GOOD = """
def f(rows):
    for s in rows:
        if s.get("x"):
            s["status"] = "BLOCKED_ON_DATA"
            continue
"""
BAD_PLAIN = """
def f(rows):
    for s in rows:
        if s.get("x"):
            continue
"""
# The 60-line-window bug in miniature: a status assignment exists, but in a
# DIFFERENT branch, so the row can reach the continue with no status assigned.
BAD_SIBLING = """
def f(rows):
    for s in rows:
        if s.get("x"):
            s["status"] = "OBSERVE"
        if s.get("y"):
            continue
"""
GOOD_RETURN = """
def g(r):
    try:
        r["status"] = "BLOCKED_ON_DATA"
        return
    except ValueError:
        r["status"] = "RETIRED"
        return
"""
BAD_RETURN = """
def g(r):
    try:
        pass
    except ValueError:
        return
"""
# Right shape, wrong row name: an assignment to a different dict must not
# vouch for the exit (this is how `r`/`s` get confused between the functions).
WRONG_ROW_RETURN = """
def g(r):
    try:
        pass
    except ValueError:
        r["evidence"] = {}
        s = r
        return
"""


@pytest.mark.parametrize("src,row_name,expected", [
    (GOOD, "s", 0),
    (BAD_PLAIN, "s", 1),
    (BAD_SIBLING, "s", 1),
    (GOOD_RETURN, "r", 0),
    (BAD_RETURN, "r", 1),
    (WRONG_ROW_RETURN, "r", 1),
])
def test_walker_rules_on_shapes(src, row_name, expected):
    fn = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef))
    assert len(status_less_exits(fn, row_name)) == expected


def test_walker_reports_which_exit_kind_it_saw():
    fn = next(n for n in ast.walk(ast.parse(BAD_RETURN)) if isinstance(n, ast.FunctionDef))
    bad = status_less_exits(fn, "r")
    assert [(kind, block) for _, block, kind in bad] == [("return", "except")]


# --------------------------------------------------------------------------
# behaviour: the exits that used to be status-less
# --------------------------------------------------------------------------
def _trade(i=0, **kw):
    t = {"symbol": "SPY", "entry_ts": "2026-01-%02d" % (i + 1), "entry_px": 100.0,
         "gross_pct": 1.0 + 0.1 * i, "net_pct": 0.9 + 0.1 * i}
    t.update(kw)
    return t


def _varied_trades(n=40):
    """n trades spread over n entry dates with values that actually vary."""
    return [_trade(i % 19, entry_ts="2026-02-%02d" % (i + 1),
                   gross_pct=2.0 + 0.1 * (i % 19),
                   net_pct=1.9 + 0.1 * (i % 19)) for i in range(n)]


def _row(trades, status="CANDIDATE", cost=20):
    row = {"id": "T1", "name": "T1", "agent": "zoo", "asset_class": "EQUITY",
           "side": "LONG", "status": status, "evidence": {"trades": trades}}
    if cost is not None:
        row["cost_bps_rt"] = cost
    return row


# --- reclassify_from_trades -------------------------------------------------
def test_undeclared_cost_blocks_and_publishes_the_reason():
    """No declared cost -> BLOCKED_ON_DATA, with the reason on the row."""
    rows = [_row([_trade(i) for i in range(3)], cost=None)]
    H.reclassify_from_trades(rows)
    s = rows[0]
    assert s["status"] == "BLOCKED_ON_DATA"
    assert s["status_before_cost_undeclared"] == "CANDIDATE"
    assert s["status_source"] == "cost basis undeclared"
    assert "cost_bps_rt" in s["status_note"]
    ev = s["evidence"]
    assert ev[H.COST_UNDECLARED] is True
    assert "cost_bps_rt" in ev["cost_undeclared_reason"]


def test_a_withdrawn_row_keeps_retired_when_its_cost_is_undeclared():
    """RETIRED outranks a gate: the reason is recorded, the withdrawal is not undone."""
    rows = [_row([_trade(i) for i in range(3)], status="RETIRED", cost=None)]
    H.reclassify_from_trades(rows)
    s = rows[0]
    assert s["status"] == "RETIRED"
    assert "status_before_cost_undeclared" not in s
    assert s["evidence"]["cost_undeclared_reason"]


def test_an_eliminated_row_keeps_eliminated_when_its_cost_is_undeclared():
    """ELIMINATED is a withdrawal too: the gate may not re-describe it."""
    rows = [_row([_trade(i) for i in range(3)], status="ELIMINATED", cost=None)]
    H.reclassify_from_trades(rows)
    s = rows[0]
    assert s["status"] == "ELIMINATED"
    assert "status_before_cost_undeclared" not in s
    assert s["evidence"]["cost_undeclared_reason"]


def test_a_later_pass_honours_status_submitted_on_the_undeclared_cost_exit():
    """Second pass: `status` has been rewritten, `status_submitted` still carries it."""
    rows = [_row([_trade(i) for i in range(3)], status="CANDIDATE", cost=None)]
    rows[0]["status_submitted"] = "RETIRED"
    H.reclassify_from_trades(rows)
    assert rows[0]["status"] == "RETIRED"


def test_a_later_pass_honours_status_submitted_on_the_no_net_pct_exit():
    trades = [{"symbol": "SPY", "entry_ts": "2026-01-%02d" % (i + 1),
               "entry_px": 100.0} for i in range(3)]
    rows = [_row(trades, status="CANDIDATE")]
    rows[0]["status_submitted"] = "ELIMINATED"
    H.reclassify_from_trades(rows)
    assert rows[0]["status"] == "ELIMINATED"


def test_trades_without_a_numeric_net_pct_block():
    """Trades exist but carry no number: nothing to measure, so no verdict."""
    trades = [{"symbol": "SPY", "entry_ts": "2026-01-%02d" % (i + 1),
               "entry_px": 100.0} for i in range(3)]
    rows = [_row(trades)]
    H.reclassify_from_trades(rows)
    s = rows[0]
    assert s["status"] == "BLOCKED_ON_DATA"
    assert s["status_before_no_net_pct"] == "CANDIDATE"
    assert s["status_source"] == "trades carry no numeric net_pct"
    assert "none carries a numeric net_pct" in s["status_note"]
    # the restatement could not measure the applied cost either: that is recorded
    assert s["evidence"]["cost_status"] == "not_restatable_from_ledger"
    assert s["evidence"]["trades"]


def test_a_withdrawn_row_keeps_retired_when_its_trades_carry_no_net_pct():
    trades = [{"symbol": "SPY", "entry_ts": "2026-01-%02d" % (i + 1),
               "entry_px": 100.0} for i in range(3)]
    rows = [_row(trades, status="RETIRED")]
    H.reclassify_from_trades(rows)
    assert rows[0]["status"] == "RETIRED"
    assert "status_before_no_net_pct" not in rows[0]


def test_a_measurable_row_still_gets_a_ladder_status():
    """The new exits must not swallow good rows: 40 trades still reach the ladder."""
    rows = [_row(_varied_trades(40))]
    H.reclassify_from_trades(rows)
    s = rows[0]
    assert s["status"] in H.STATUSES
    assert s["status"] not in ("BLOCKED_ON_DATA", "RETIRED")
    assert s["evidence"]["n"] == 40


# --- recompute_status_from_ledger -------------------------------------------
NO_NET = [{"symbol": "SPY", "entry_ts": "2026-01-%02d" % (i + 1), "entry_px": 100.0}
          for i in range(3)]


def test_recompute_blocks_on_undeclared_cost():
    """The post-ingest re-ladder must not keep the status it arrived with."""
    r = _row([_trade(i) for i in range(3)], cost=None)
    ev_before = r["evidence"]
    H.recompute_status_from_ledger(r)
    assert r["status"] == "BLOCKED_ON_DATA"
    assert r["status_before_cost_undeclared"] == "CANDIDATE"
    assert r["status_source"] == "cost basis undeclared"
    assert "cost_bps_rt" in r["status_note"]
    # `ev = r.get("evidence")` is a reference, not a copy: the reason is already
    # on the row through the same dict, and this exit must not swap in a copy.
    assert r["evidence"] is ev_before
    assert r["evidence"][H.COST_UNDECLARED] is True
    assert "cost_bps_rt" in r["evidence"]["cost_undeclared_reason"]


def test_recompute_blocks_when_trades_carry_no_numeric_net_pct():
    r = _row(list(NO_NET))
    H.recompute_status_from_ledger(r)
    assert r["status"] == "BLOCKED_ON_DATA"
    assert r["status_before_no_net_pct"] == "CANDIDATE"
    assert r["status_source"] == "trades carry no numeric net_pct"
    assert "none carries a numeric net_pct" in r["status_note"]
    # nothing was measured, so no statistic may be published from the ledger
    assert r["evidence"].get("n") is None


def test_recompute_attaches_the_reason_when_the_row_shipped_no_evidence():
    """`ev` is a fresh dict here, so the exit has to attach it itself."""
    r = _row([_trade(0)], cost=None)
    r.pop("evidence")
    H.recompute_status_from_ledger(r)
    assert r["status"] == "BLOCKED_ON_DATA"
    assert r["evidence"][H.COST_UNDECLARED] is True
    assert r["evidence"]["cost_undeclared_reason"]


def test_recompute_keeps_a_retired_row_retired():
    r = _row([_trade(i) for i in range(3)], status="RETIRED", cost=None)
    H.recompute_status_from_ledger(r)
    assert r["status"] == "RETIRED"
    assert "status_before_cost_undeclared" not in r
    assert r["evidence"]["cost_undeclared_reason"]


def test_recompute_honours_status_submitted_retired():
    r = _row([_trade(i) for i in range(3)], cost=None)
    r["status_submitted"] = "RETIRED"
    H.recompute_status_from_ledger(r)
    assert r["status"] == "RETIRED"


def test_recompute_keeps_a_withdrawn_row_when_trades_carry_no_net_pct():
    r = _row(list(NO_NET), status="ELIMINATED")
    H.recompute_status_from_ledger(r)
    assert r["status"] == "ELIMINATED"
    assert "status_before_no_net_pct" not in r


def test_recompute_still_ladders_a_measurable_row():
    r = _row(_varied_trades(40))
    H.recompute_status_from_ledger(r)
    assert r["status"] in H.STATUSES
    assert r["status"] not in ("BLOCKED_ON_DATA", "RETIRED")
    assert r["status_source"] == "computed from ledger (attached after ingest)"
    assert r["evidence"]["n"] == 40
