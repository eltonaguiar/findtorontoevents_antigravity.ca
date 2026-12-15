"""Five-line ELI5 summary for a field-test mark.

Stdlib only, deterministic, never raises. Returns exactly five lines, each
prefixed with one of WHAT / RULE / EXPECT / WRONG / KILL, in that order:

WHAT  what happened, from the mark
RULE  which rule fired, from the mark or the spec
EXPECT what we expected, from the mark or the spec
WRONG what would prove us wrong, from the mark or the spec
KILL  kill metric/threshold from the spec, or a default

Missing fields degrade to the stated ``unknown`` default.
"""

from __future__ import annotations

UNKNOWN = "unknown"

#: Default kill metric when the spec carries no kill threshold.
DEFAULT_KILL = "unknown"

LABELS = ("WHAT", "RULE", "EXPECT", "WRONG", "KILL")

# Mark/spec keys tried, in order, for each line.
_WHAT_KEYS = ("what", "event", "action")
_RULE_KEYS = ("rule", "rules", "rule_id")
_EXPECT_KEYS = ("expect", "expected", "expectation")
_WRONG_KEYS = ("wrong", "falsify", "falsification")


def _as_dict(value):
    """Coerce to a dict; non-mapping input degrades to {} (never raises)."""
    return value if isinstance(value, dict) else {}


def _first_of(mark, spec, keys, default=UNKNOWN):
    """First non-None value under any of ``keys`` in mark, then spec, else default."""
    for key in keys:
        if key in mark and mark[key] is not None:
            return mark[key]
    for key in keys:
        if key in spec and spec[key] is not None:
            return spec[key]
    return default


def _format(value):
    """Render a mark/spec value as one line of plain text."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, str):
        return value
    if value is None:
        return UNKNOWN
    if isinstance(value, (list, tuple, set)):
        return ", ".join(_format(item) for item in value)
    return str(value)


def generate_eli5(mark, spec=None):
    """Return exactly 5 ELI5 lines for ``mark`` under ``spec``.

    Lines are labelled WHAT, RULE, EXPECT, WRONG, KILL, in that order.
    Missing fields degrade to ``unknown``; nothing here raises.
    """
    mark = _as_dict(mark)
    spec = _as_dict(spec)

    what = _format(_first_of(mark, {}, _WHAT_KEYS))
    rule = _format(_first_of(mark, spec, _RULE_KEYS))
    expect = _format(_first_of(mark, spec, _EXPECT_KEYS))
    wrong = _format(_first_of(mark, spec, _WRONG_KEYS))
    kill = _format(spec.get("kill") if "kill" in spec else DEFAULT_KILL)

    return [
        f"WHAT: {what}",
        f"RULE: {rule}",
        f"EXPECT: {expect}",
        f"WRONG: {wrong}",
        f"KILL: {kill}",
    ]


__all__ = ["generate_eli5", "UNKNOWN", "DEFAULT_KILL", "LABELS"]

if __name__ == "__main__":
    print("\n".join(generate_eli5(
        {"what": "BTC BUY @ 115500", "rule": "keltner_squeeze", "pnl": -0.82},
        {"kill": "pf < 1.0 over 20 trades"},
    )))
