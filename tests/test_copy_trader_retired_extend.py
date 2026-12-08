"""Guard the retired-source block pattern in copy_trader_intel/main.py.

The bug that motivated this test (t_a16ec512): the scanner did

    all_picks.extend(bx_picks)

with no `bx_picks` assignment, no scraper call, and no scraper_results entry.
It compiled, collected, and "worked" until the default scan path reached the
line, then raised NameError on every run.

This test parses the module instead of executing it, and asserts that every
`<x>.extend(<name>)` has `<name>` bound either at module level/local scope or
by an enclosing `for` target.

PITFALL: an AST is required. A naive `for Y in` regex misses tuple unpacking
(`for a, Y in ...`), which binds Y exactly like `for Y in ...` does. The last
test in this file pins that difference so the check is never "simplified" back
to a regex.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MAIN_PATH = REPO_ROOT / "copy_trader_intel" / "main.py"


def _target_names(target: ast.AST) -> set[str]:
    """Names bound by an assignment / for / with target (tuple unpacking included)."""
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        names: set[str] = set()
        for element in target.elts:
            names |= _target_names(element)
        return names
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    return set()


def _module_bound_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                names |= _target_names(target)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            names |= _target_names(node.target)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            names |= _target_names(node.target)
        elif isinstance(node, ast.With):
            for item in node.items:
                if item.optional_vars is not None:
                    names |= _target_names(item.optional_vars)
        elif isinstance(node, ast.Try):
            for handler in node.handlers:
                if handler.name:
                    names.add(handler.name)
    return names


class _ExtendScanner(ast.NodeVisitor):
    """Collect `.extend(name)` calls whose `name` is not bound in scope."""

    def __init__(self, module_bound: set[str]):
        self.module_bound = set(module_bound)
        self.bound: set[str] = set(module_bound)
        self.unbound: list[tuple[int, str]] = []

    def _scope(self, extra: set[str]):
        saved = self.bound
        self.bound = saved | extra
        return saved

    def _restore(self, saved: set[str]) -> None:
        self.bound = saved

    def visit_FunctionDef(self, node: ast.FunctionDef):
        args = node.args
        params = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
        if args.vararg:
            params.add(args.vararg.arg)
        if args.kwarg:
            params.add(args.kwarg.arg)
        saved = self._scope(params)
        for statement in node.body:
            self.visit(statement)
        self._restore(saved)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_For(self, node: ast.For):
        self.visit(node.iter)
        saved = self._scope(_target_names(node.target))
        for statement in node.body:
            self.visit(statement)
        self._restore(saved)
        for statement in node.orelse:
            self.visit(statement)

    visit_AsyncFor = visit_For

    def visit_Assign(self, node: ast.Assign):
        self.visit(node.value)
        for target in node.targets:
            self.bound |= _target_names(target)

    def visit_AnnAssign(self, node: ast.AnnAssign):
        if node.value is not None:
            self.visit(node.value)
        self.bound |= _target_names(node.target)

    def visit_Call(self, node: ast.Call):
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "extend"
            and node.args
            and isinstance(node.args[0], ast.Name)
        ):
            name = node.args[0].id
            if name not in self.bound:
                self.unbound.append((node.lineno, name))
        self.generic_visit(node)


def unbound_extend_args(source: str) -> list[tuple[int, str]]:
    tree = ast.parse(source)
    scanner = _ExtendScanner(_module_bound_names(tree))
    for statement in tree.body:
        scanner.visit(statement)
    return scanner.unbound


def test_every_extend_in_copy_trader_main_has_a_bound_argument():
    source = MAIN_PATH.read_text(encoding="utf-8")
    unbound = unbound_extend_args(source)
    assert unbound == [], (
        "copy_trader_intel/main.py extends a name that is never bound: "
        f"{unbound}. Bind it (assign the scraper result) or delete the retired block."
    )


def test_scanner_flags_the_historic_bx_picks_shape():
    source = (
        "def scan():\n"
        "    all_picks = []\n"
        "    all_picks.extend(bx_picks)\n"
    )
    assert unbound_extend_args(source) == [(3, "bx_picks")]


def test_scanner_accepts_module_level_and_local_assignments():
    source = (
        "seed = []\n"
        "def scan():\n"
        "    picks = run_scraper()\n"
        "    seed.extend(picks)\n"
    )
    assert unbound_extend_args(source) == []


def test_scanner_accepts_tuple_unpacking_from_a_for_loop():
    source = (
        "def scan(pairs):\n"
        "    all_picks = []\n"
        "    for exchange, bx_picks in pairs:\n"
        "        all_picks.extend(bx_picks)\n"
    )
    assert unbound_extend_args(source) == []


def test_naive_for_regex_would_miss_tuple_unpacking():
    # This is the pitfall the gate must not fall into: the regex below is the
    # obvious "find the binding" check and it does NOT see `for a, Y in ...`.
    tuple_source = "for exchange, bx_picks in pairs:\n"
    plain_source = "for bx_picks in pairs:\n"
    naive = re.compile(r"for\s+bx_picks\s+in\b")
    assert naive.search(plain_source)
    assert naive.search(tuple_source) is None
    # ...and the AST scanner still treats the tuple-bound name as bound (test above).
