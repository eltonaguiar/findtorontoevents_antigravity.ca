"""Process-wide scan health registry.

Records swallowed strategy exceptions and total market-data outages so the
scanner can fail honestly at the end of a run instead of exiting 0 after
printing errors.

Why a ``sys`` attribute instead of module globals: alpha_engine modules are
imported under two names in this repo -- top-level (``scanner``) when
alpha_engine/ is on sys.path, and package-qualified (``alpha_engine.scanner``)
from the repo root. Those are two module objects with two independent globals;
a ``sys`` attribute is shared by both.

Regression context (2026-12-10): alpha-engine-fast run 48523286219 concluded
SUCCESS while its log contained "All premiumIndex endpoints failed" and 26
distinct swallowed strategy exceptions.
"""
from __future__ import annotations

import sys
from typing import Any

_STATE_ATTR = "_alpha_engine_scan_health"


def _state() -> dict[str, Any]:
    state = getattr(sys, _STATE_ATTR, None)
    if not isinstance(state, dict):
        state = {}
        setattr(sys, _STATE_ATTR, state)
    state.setdefault("strategy_failures", {})
    state.setdefault("data_outages", [])
    state.setdefault("attempted", set())
    return state


def reset() -> None:
    """Clear the registry (tests, or a fresh scan in a long-lived process)."""
    setattr(
        sys,
        _STATE_ATTR,
        {"strategy_failures": {}, "data_outages": [], "attempted": set()},
    )


def record_strategy_attempt(name: str) -> None:
    _state()["attempted"].add(str(name))


def record_strategy_failure(name: str, error: BaseException | str) -> None:
    state = _state()
    name = str(name)
    state["attempted"].add(name)
    detail = (
        f"{type(error).__name__}: {error}"
        if isinstance(error, BaseException)
        else str(error)
    )
    state["strategy_failures"][name] = detail


def record_data_outage(source: str) -> None:
    source = str(source)
    state = _state()
    if source not in state["data_outages"]:
        state["data_outages"].append(source)


def strategy_failures() -> dict[str, str]:
    return dict(_state()["strategy_failures"])


def strategies_attempted() -> int:
    return len(_state()["attempted"])


def data_outages() -> list[str]:
    return list(_state()["data_outages"])


def failure_annotation(limit: int = 10) -> str | None:
    """One GitHub Actions annotation summarising all strategy failures."""
    failures = sorted(_state()["strategy_failures"])
    if not failures:
        return None
    attempted = strategies_attempted()
    scope = f" of {attempted}" if attempted else ""
    shown = ", ".join(failures[:limit])
    more = f" (+{len(failures) - limit} more)" if len(failures) > limit else ""
    return (
        f"::error::{len(failures)}{scope} strategies failed: {shown}{more} "
        "-- see per-strategy errors above"
    )


def exit_code(majority_threshold: float = 0.5) -> int:
    """1 when the run must not be reported green, else 0.

    A total data outage is always fatal. Individual strategy errors are not,
    unless a majority of attempted strategies failed -- at that point the scan
    output cannot be trusted.
    """
    state = _state()
    if state["data_outages"]:
        return 1
    failed = len(state["strategy_failures"])
    attempted = len(state["attempted"])
    if failed and attempted and failed / attempted >= majority_threshold:
        return 1
    return 0
