#!/usr/bin/env python3
"""Every exit from reclassify_from_trades() must classify the row it leaves.

Why this exists
---------------
``reclassify_from_trades()`` re-derives a row's status from its own trades. An
exit that ``continue``s *without* assigning ``s["status"]`` leaves the status the
row arrived with - typically the submitter's own CANDIDATE - and skips everything
after the exit: the price-reproduction gate (E0.4), the deflated-Sharpe demotion
and the status ladder. That is a verdict nobody measured.

Two such exits survived the E0.3 ordering fix (MissingCostError at line 2326 and
``if not nets`` at line 2339); the degenerate-ledger exit got its status in the
same change. All three are classified now, and this module locks the SHAPE in -
not with a line window, which is indentation-blind and happily counts an
``s["status"] =`` in a sibling branch 60 lines up as covering the exit. The check
walks the AST: for every ``Continue`` inside the function, the block that
contains it (its own statement list) must contain an ``s["status"] =`` assignment
*before* the ``continue``.

The behavioural half then proves the two new exits actually block: a row that
declares no cost, and a row whose trades carry no numeric net_pct, must both come
out BLOCKED_ON_DATA with the reason attached to the published evidence - and a
withdrawn row (RETIRED or ELIMINATED) must keep its withdrawal.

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
FUNCTION = "reclassify_from_trades"


# --------------------------------------------------------------------------
# the structural check (AST, block-scoped - no line windows)
# --------------------------------------------------------------------------
def _is_status_assign(node):
    """True for a statement that assigns to ``s["status"]``."""
    targets = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, ast.AnnAssign) and node.value is not None:
        targets = [node.target]
    for tgt in targets:
        if (isinstance(tgt, ast.Subscript)
                and isinstance(tgt.value, ast.Name) and tgt.value.id == "s"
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


def status_less_continues(fn_node):
    """[(lineno, enclosing-block-kind)] for continues with no status assign in-block.

    Walks the function's statement lists. A ``Continue`` is covered only by an
    ``s["status"] = ...`` that sits earlier in the SAME list - an assignment in a
    nested ``if`` body or in a sibling branch does not count, which is the whole
    point: reachability by line distance is not reachability.
    """
    bad = []

    def walk(body, kind):
        assigned = False
        for stmt in body:
            if isinstance(stmt, ast.Continue):
                if not assigned:
                    bad.append((stmt.lineno, kind))
                continue
            if _is_status_assign(stmt):
                assigned = True
            for child_kind, child_body in _child_blocks(stmt):
                walk(child_body, child_kind)

    walk(fn_node.body, "function")
    return bad


def _parse_function(path=HUB_SRC, name=FUNCTION):
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    hits = [n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(hits) == 1, "expected exactly one %s(), found %d" % (name, len(hits))
    return hits[0]


def test_every_continue_in_reclassify_from_trades_classifies_its_row():
    fn = _parse_function()
    bad = status_less_continues(fn)
    assert bad == [], (
        "status-less exit(s) in reclassify_from_trades at line(s) %s: every "
        '`continue` must be preceded by `s["status"] = ...` in its own block, '
        "or the row leaves with the submitted status and skips the price gate, "
        "the DSR demotion and the ladder" % ([ln for ln, _ in bad],))


def test_the_walker_finds_the_continues_it_is_meant_to_police():
    """Guard the guard: a walker that finds nothing would pass vacuously."""
    fn = _parse_function()
    found = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Continue)]
    assert len(found) >= 3, found
    assert len(status_less_continues(fn)) == 0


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


@pytest.mark.parametrize("src,expected", [
    (GOOD, 0),
    (BAD_PLAIN, 1),
    (BAD_SIBLING, 1),
])
def test_walker_rejects_a_sibling_branch_assignment(src, expected):
    fn = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef))
    assert len(status_less_continues(fn)) == expected


# --------------------------------------------------------------------------
# behaviour: the two exits that used to be status-less
# --------------------------------------------------------------------------
def _trade(i=0, **kw):
    t = {"symbol": "SPY", "entry_ts": "2026-01-%02d" % (i + 1), "entry_px": 100.0,
         "gross_pct": 1.0 + 0.1 * i, "net_pct": 0.9 + 0.1 * i}
    t.update(kw)
    return t


def _row(trades, status="CANDIDATE", cost=20):
    row = {"id": "T1", "name": "T1", "agent": "zoo", "asset_class": "EQUITY",
           "side": "LONG", "status": status, "evidence": {"trades": trades}}
    if cost is not None:
        row["cost_bps_rt"] = cost
    return row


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
    trades = []
    for i in range(40):
        trades.append(_trade(i % 19, entry_ts="2026-02-%02d" % (i + 1),
                             gross_pct=2.0 + 0.1 * (i % 19),
                             net_pct=1.9 + 0.1 * (i % 19)))
    rows = [_row(trades)]
    H.reclassify_from_trades(rows)
    s = rows[0]
    assert s["status"] in H.STATUSES
    assert s["status"] not in ("BLOCKED_ON_DATA", "RETIRED")
    assert s["evidence"]["n"] == 40
