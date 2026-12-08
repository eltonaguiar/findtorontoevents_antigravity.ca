#!/usr/bin/env python3
"""Every exit from the hub's ledger classifier must classify the row it leaves.

Why this exists
---------------
``reclassify_from_trades()`` re-derives a row's status from its own trades. It is
the hub's ONLY ledger classifier: ingest calls it, ``apply_measured_ledgers()``
calls it on the rows it attaches a measured ledger to, and ``main()`` calls it
once more over the whole board after every merge. An exit that leaves it
*without* assigning ``row["status"]`` keeps the status the row arrived with -
typically the submitter's own CANDIDATE - and skips everything after the exit:
the price-reproduction gate (E0.4), the deflated-Sharpe demotion and the status
ladder. That is a verdict nobody measured.

Both exit shapes are policed, because a bare ``return`` skips exactly as much as
a ``continue``. ``reclassify_from_trades`` had three status-less ``continue``s
(degenerate ledger, ``except MissingCostError``, ``if not nets``); all three now
assign a status before leaving.

A second, per-row classifier used to exist: ``recompute_status_from_ledger()``,
called from a post-ingest loop whose guard was ``status_source is None`` and
``evidence.trades``. That loop had zero candidates on every build - ingest and
``apply_measured_ledgers`` both stamp ``status_source`` - and the board-wide
``reclassify_from_trades(rows)`` pass at the end of ``main()`` overwrote any
verdict it could have produced from the same ledger. The function and its loop
were removed rather than kept as an unreachable utility (decision recorded in
``updates/2026-12-08-remove-dead-post-ingest-reladder.md``). The last section of
this file locks that decision in: one post-merge ladder, fed by
``apply_measured_ledgers``, with no second per-row pass.

This module locks the SHAPE in - not with a line window, which is
indentation-blind and happily counts a status assignment in a sibling branch 60
lines up as covering the exit. The check walks the AST: for every ``Continue``
and every ``return`` inside a policed function, the block that contains it (its
own statement list) must contain an assignment to that function's row status
(``s["status"]`` in reclassify_from_trades) *before* the exit.

The behavioural half then proves the exits actually block: a row that declares
no cost, and a row whose trades carry no numeric net_pct, must come out
BLOCKED_ON_DATA with the reason attached to the published evidence, and a
withdrawn row (RETIRED or ELIMINATED) must keep its withdrawal.

Run:
  python -m pytest tests/test_hub_status_exits.py -q
"""
import ast
import json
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
# variable per function is what stops a stray ``ev["status"] =`` (or another
# function's row name) from vouching for an exit that classifies nothing.
POLICED = {
    "reclassify_from_trades": "s",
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
# vouch for the exit (this is how row names get confused between functions).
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


# --------------------------------------------------------------------------
# the removal decision: ONE post-merge ladder, no per-row re-ladder utility
# --------------------------------------------------------------------------
def _module_tree():
    with open(HUB_SRC, encoding="utf-8") as fh:
        return ast.parse(fh.read(), filename=HUB_SRC)


def test_the_post_ingest_re_ladder_utility_is_gone():
    """`recompute_status_from_ledger` had 0 candidates on every build: remove it."""
    tree = _module_tree()
    defs = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    assert "recompute_status_from_ledger" not in defs
    refs = [n for n in ast.walk(tree)
            if (isinstance(n, ast.Name) and n.id == "recompute_status_from_ledger")
            or (isinstance(n, ast.Attribute)
                and n.attr == "recompute_status_from_ledger")]
    assert refs == [], "removed utility still has a reference at line(s) %s" % (
        [n.lineno for n in refs],)


def test_apply_measured_ledgers_reclassifies_the_rows_it_attaches():
    """The measured-ledger merge IS a ladder pass - no second per-row pass needed."""
    fn = _parse_function("apply_measured_ledgers")
    calls = [n for n in ast.walk(fn)
             if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Name)
             and n.func.id == "reclassify_from_trades"]
    assert len(calls) == 1, "expected exactly one reclassify call, found %d" % len(calls)
    call = calls[0]
    assert call.args and isinstance(call.args[0], ast.Name) and call.args[0].id == "attached"
    kw = {k.arg: k.value for k in call.keywords}
    assert isinstance(kw.get("default_tier"), ast.Constant)
    assert kw["default_tier"].value == "BACKTEST"


def test_main_has_exactly_one_ladder_and_it_runs_after_the_measured_ledger_merge():
    """main() has one board-wide reclassify, after apply_measured_ledgers()."""
    main = _parse_function("main")
    seq = []
    for stmt in main.body:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                seq.append((node.func.id, node.lineno))
    names = [n for n, _ in seq]
    assert names.count("apply_measured_ledgers") == 1, names
    assert names.count("reclassify_from_trades") == 1, (
        "main() must have exactly one ladder pass (the final board-wide one); "
        "found %d: %s" % (names.count("reclassify_from_trades"),
                          [ln for n, ln in seq if n == "reclassify_from_trades"]))
    assert (names.index("apply_measured_ledgers")
            < names.index("reclassify_from_trades")), names


def test_a_measured_ledger_attached_at_n0_is_laddered_without_the_removed_utility(tmp_path,
                                                                                  monkeypatch):
    """End-to-end replacement path: attach -> ingest's n=0 -> board-wide ladder.

    ``apply_measured_ledgers`` must take a row that shipped n=0, attach the
    measured ledger, and hand it to ``reclassify_from_trades``; the later
    board-wide pass must then publish a ladder source from that same evidence.
    This is the behaviour the removed re-ladder loop claimed to provide.
    """
    lab = tmp_path / "research" / "theory_lab"
    lab.mkdir(parents=True)
    trades = _varied_trades(40)
    (lab / "futures_ledger.json").write_text(json.dumps({
        "rules": {"T1": {"code_path": "tools/fake.py", "window": "2026-02",
                         "universe": "SPY", "trades": trades,
                         "summary": {"mean_net_pct": 2.9, "t": 20.0, "pf": 99.0}}}
    }), encoding="utf-8")
    monkeypatch.setattr(H, "ROOT", str(tmp_path))

    row = {"id": "T1", "name": "T1", "agent": "zoo", "asset_class": "EQUITY",
           "side": "LONG", "status": "OBSERVE", "cost_bps_rt": 20,
           "data_source": "yahoo", "evidence": {"n": 0}}
    H.apply_measured_ledgers([row])
    assert row["evidence"]["n"] == 40
    # apply_measured_ledgers classified on the attached ledger and stamped the
    # source it used; the board-wide pass then publishes the canonical source.
    assert row["status_source"] == "computed from measured ledger (attached at n=0)"
    assert row["status"] in H.STATUSES
    H.reclassify_from_trades([row])
    assert row["evidence"]["n"] == 40
    assert row["status"] in H.STATUSES
    # Any other source proves the board-wide pass re-read the attached ledger:
    # it overwrites the attachment stamp, a DSR demotion names its own source,
    # and an integrity gate names the gate.
    assert row["status_source"] != "computed from measured ledger (attached at n=0)"
