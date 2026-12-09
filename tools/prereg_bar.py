#!/usr/bin/env python3
"""One denominator rule for every forward-test Bonferroni bar in this repo.

    bar(family) = max(bonferroni_t(multiple_testing.family_trials[family]),
                      max filed gate.t_min of that family's registry rows)

The denominator is a DECLARED count in
docs/strategy_hub/kyt_preregistrations.json -> multiple_testing.family_trials. It is
not the number of rows a payload happens to carry. KYT-05R is a superseded
re-registration that still counts in z_fade (registry: 5 trials,
counts_in_bonferroni_denominator: true), so a count over the live rows reads 4 and
publishes bonferroni_t = 2.50 where the registry's floor is 2.58. KYT-06's filed
2.87 dominates either way, but the PR rows that filed 2.24 would read "need 2.50"
instead of "need 2.58" -- a bar that loosens by 0.08 with nothing red.

So `family_trials()` reads the registry and nothing else, and a denominator the
registry cannot supply makes the bar UNKNOWN -- never the row count, never the last
number the page printed. Callers must publish UNKNOWN and exit non-zero; a
renderer that prints 0.00, 2.24 or the previous cycle's number for a missing
denominator has re-introduced the defect under another name.

Every forward-test renderer in this repo imports this module, so
tools/hub_prereg_forward.py (the producer of docs/strategy_hub/prereg_forward.json)
and tools/strategy_hub.py (the page) cannot disagree about the bar. The review
mirror carries its own copy in tools/refresh_forward_tables.py;
tests/test_prereg_bar_parity.py compares the two per family and fails on drift.
"""
from __future__ import annotations

from statistics import NormalDist

UNKNOWN = "UNKNOWN"


def bonferroni_t(trials, alpha=0.05):
    """Two-sided Bonferroni hurdle for a family of `trials` tests.

    Same normal quantile and same two-decimal rounding as
    tools/hub_variation_lab.py, so the runner and the page cannot disagree about
    the number: k=2 -> 2.24, k=4 -> 2.50, k=5 -> 2.58, k=12 -> 2.87, k=20 -> 3.02.
    tests/test_prereg_bar.py pins this equality against hub_variation_lab.
    """
    return round(NormalDist().inv_cdf(1 - alpha / (2.0 * max(1, int(trials)))), 2)


def filed_t_min(gate):
    """A filed gate's own hurdle, accepting both dialects (t_min canonical, min_t legacy).

    Returns None when the row filed no hurdle at all -- never 0.0, which would read
    as "free to pass".
    """
    g = gate or {}
    for key in ("t_min", "min_t"):
        if g.get(key) is not None:
            try:
                return float(g[key])
            except (TypeError, ValueError):
                continue
    return None


def family_trials(registry):
    """multiple_testing.family_trials, which already counts retired trials.

    Empty when the block is absent: an empty mapping is what makes the bar
    UNKNOWN, so this function must not invent a denominator from the rows it can
    see. `retired_trials_counted` is not applied here either -- it is the registry's
    own note explaining why the declared number is larger than the live row count,
    and policy_warnings() reconciles the two.
    """
    mt = (registry or {}).get("multiple_testing") or {}
    trials = mt.get("family_trials") or {}
    return trials if isinstance(trials, dict) else {}


def _record():
    return {"trials": None, "bonferroni": None, "filed": None, "bar": None,
            "status": UNKNOWN, "reason": None}


def family_bars(registry):
    """Per-family published hurdle: max(bonferroni_t(trials), max filed t_min).

    `status` is OK only when the denominator came from the registry. When
    multiple_testing (or this family's entry in it) is absent the family is
    UNKNOWN with a reason a reader can act on, and `bar` stays None.
    """
    registry = registry or {}
    trials = family_trials(registry)
    has_mt = bool(registry.get("multiple_testing"))
    out = {}
    for t in registry.get("tests") or []:
        fam = t.get("family")
        if not fam:
            continue
        rec = out.setdefault(fam, _record())
        tm = filed_t_min(t.get("gate"))
        if tm is not None:
            rec["filed"] = tm if rec["filed"] is None else max(rec["filed"], tm)
    for fam, rec in out.items():
        n = trials.get(fam)
        if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            rec["reason"] = ("multiple_testing block absent from registry" if not has_mt
                            else "multiple_testing.family_trials.%s absent from registry" % fam)
            continue
        rec["trials"] = int(n)
        rec["bonferroni"] = bonferroni_t(n)
        floors = [v for v in (rec["bonferroni"], rec["filed"]) if v is not None]
        if not floors:
            rec["reason"] = "no bonferroni denominator and no filed t_min"
            continue
        rec["bar"] = round(max(floors), 2)
        rec["status"] = "OK"
    return out


def as_bar(bars, family=None):
    """Resolve one family's bar record from whatever a caller already holds.

    Accepts the family_bars() mapping, a single record, a bare trial count (the
    legacy `measure(..., trials=N)` path), or None. A bare count is an explicit
    denominator from the caller, not a row count taken off a payload; None is
    UNKNOWN rather than a guess.
    """
    if bars is None:
        return dict(_record(), reason="no Bonferroni denominator supplied")
    if isinstance(bars, bool):
        bars = int(bars)
    if isinstance(bars, int):
        return {"trials": int(bars), "bonferroni": bonferroni_t(bars), "filed": None,
                "bar": bonferroni_t(bars), "status": "OK", "reason": None}
    if not isinstance(bars, dict):
        return dict(_record(), reason="unrecognised bar input %r" % (bars,))
    if "status" in bars:
        return bars
    if family is not None and family in bars and isinstance(bars[family], dict):
        return bars[family]
    if "trials" in bars or "bonferroni" in bars:
        return dict(_record(), **bars)
    return dict(_record(), reason="family %s has no bar record" % family)


def test_bar(test, bars):
    """(hurdle, why-not) for one row: the gate the runner enforces on that test.

    max(own filed t_min, bonferroni_t(family trials)). The family maximum is
    deliberately NOT applied here: KYT-06's filed 2.87 raises the family's
    published bar, not the gate on a test that filed 2.24.

    `bars` is the family_bars() mapping; a single family record or a bare trial
    count is accepted too, so a caller holding an already-resolved denominator and a
    caller holding the registry both go through this one rule.
    """
    fam = test.get("family")
    if isinstance(bars, dict) and fam in bars and isinstance(bars[fam], dict) \
            and "status" in bars[fam]:
        rec = bars[fam]
    elif isinstance(bars, dict) and "status" in bars:
        rec = bars
    elif isinstance(bars, (int, float)) and not isinstance(bars, bool):
        rec = as_bar(bars)
    elif not isinstance(bars, (dict, int, float)):
        rec = as_bar(bars, fam)
    else:
        return None, "family %s is not in the registry" % fam
    if rec.get("status") != "OK":
        return None, rec.get("reason")
    filed = filed_t_min(test.get("gate"))
    floors = [v for v in (filed, rec.get("bonferroni")) if v is not None]
    return (round(max(floors), 2) if floors else None), None


def bar_text(fam, rec):
    """One family's published bar for a caveat, with its denominator stated.

    Same wording as the review mirror's family_bar_text(): two renderers that
    describe the same bar differently are two answers to one question.
    """
    if rec.get("status") != "OK":
        return "%s %s - %s" % (fam, UNKNOWN, rec.get("reason"))
    if rec.get("filed") is not None and rec["filed"] > rec["bonferroni"]:
        return ("%s %.2f at %d filed trials - bonferroni_t(%d) %.2f, and the %.2f filed by the "
                "family's own rows dominates"
                % (fam, rec["bar"], rec["trials"], rec["trials"], rec["bonferroni"], rec["filed"]))
    return ("%s %.2f at %d filed trials - bonferroni_t(%d) %.2f"
            % (fam, rec["bar"], rec["trials"], rec["trials"], rec["bonferroni"]))


_BAR_FIELDS = ("status", "trials", "bonferroni", "filed", "bar")


def compare_bars(left, right, left_name="left", right_name="right"):
    """Per-family disagreements between two family_bars() maps.

    Returns one tuple per differing field: (family, field, left_value, right_value).
    Two renderers publishing different bars for one family are two answers to one
    question, and one of them is wrong -- this is how the review mirror's 2.24 sat
    beside the runner's 2.58 with nothing red. The cross-repo parity test is the
    caller; a renderer that drops a family entirely is a disagreement too.
    """
    out = []
    for fam in sorted(set(left) | set(right)):
        a, b = left.get(fam), right.get(fam)
        if a is None or b is None:
            out.append((fam, "family", "%s" % (left_name if a else None),
                        "%s" % (right_name if b else None)))
            continue
        for field in _BAR_FIELDS:
            va, vb = a.get(field), b.get(field)
            if va != vb:
                out.append((fam, field, va, vb))
        if a.get("status") == b.get("status") == "OK" and bar_text(fam, a) != bar_text(fam, b):
            out.append((fam, "bar_text", bar_text(fam, a), bar_text(fam, b)))
    return out


def unknown_families(tests, bars):
    """Families whose published bar could not be computed, with the reason."""
    out = []
    for fam in sorted({t.get("family") for t in tests if t.get("family")}):
        rec = bars.get(fam) if isinstance(bars, dict) else None
        if rec is None:
            out.append((fam, "family not in registry"))
        elif rec.get("status") != "OK":
            out.append((fam, rec.get("reason")))
    return out


def policy_warnings(registry):
    """Registry arithmetic this module depends on, named when it does not hold.

    A denominator is a judgement about how many hypotheses were filed. It may be
    larger than the live row count -- KYT-05R is retired and still counts -- but it
    may never be smaller, and every extra trial must be accounted for by
    multiple_testing.retired_trials_counted. Otherwise a row can vanish (or a
    denominator can be quietly edited) and the bar moves with no stated reason.
    """
    registry = registry or {}
    out = []
    if not registry.get("multiple_testing"):
        out.append("registry has no multiple_testing block: every family's bar is UNKNOWN")
    for e in registry.get("superseded_entries") or []:
        if (e.get("counts_as_new_trial") is True
                and e.get("counts_in_bonferroni_denominator") is not True):
            out.append("%s carries counts_as_new_trial but counts_in_bonferroni_denominator is %r"
                       % (e.get("id"), e.get("counts_in_bonferroni_denominator")))

    tests = registry.get("tests") or []
    live = {}
    for t in tests:
        fam = t.get("family")
        if fam:
            live[fam] = live.get(fam, 0) + 1
    live_ids = {t.get("id") for t in tests}
    retired = {}
    for rid, fam in ((registry.get("multiple_testing") or {})
                     .get("retired_trials_counted") or {}).items():
        if rid in live_ids:
            continue
        retired[fam] = retired.get(fam, 0) + 1
    declared = family_trials(registry)
    for fam, n in sorted(declared.items()):
        rows = live.get(fam, 0)
        extra = retired.get(fam, 0)
        if rows == 0 and extra == 0:
            out.append("multiple_testing.family_trials.%s declares %s trial(s) but the registry "
                       "has no test rows for that family" % (fam, n))
        elif isinstance(n, int) and not isinstance(n, bool):
            if n < rows:
                out.append("multiple_testing.family_trials.%s declares %d but the registry has %d "
                           "live test row(s): a denominator smaller than the rows it covers is a "
                           "loosened bar" % (fam, n, rows))
            elif n > rows + extra:
                out.append("multiple_testing.family_trials.%s declares %d but only %d live + %d "
                           "declared retired trial(s) account for it: name the retired trial in "
                           "multiple_testing.retired_trials_counted" % (fam, n, rows, extra))
    for fam, rows in sorted(live.items()):
        if fam not in declared:
            out.append("family %s has %d live test row(s) but no multiple_testing.family_trials "
                       "entry: its bar is UNKNOWN" % (fam, rows))
    return out
