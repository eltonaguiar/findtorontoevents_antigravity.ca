"""Every pre-registered hypothesis must own exactly one id.

An id is the handle a report, a ledger entry and a verdict all point at. When two
entries share one, a lookup by id silently returns whichever comes first: the second
entry's measurement and verdict vanish from every downstream reader while the JSON
still looks complete. That happened on 2026-12-04 - an FX hypothesis was written as
H-303, an id already owned by another agent's equity entry.

The five pairs that predated this gate (H-243..H-247) were resolved on 2026-12-04
without touching a published id: the 2026-11-23 pre-registration keeps H-243..H-247
(its reports cite them), and the 2026-12-04 Investment Hub bridge copies - which minted
ids without checking the registry - were renamed to IH-01..IH-05, the handles the
Strategy Hub already published for those same five strategies. The allowlist is
therefore empty and any duplicate id at all now fails the gate.
"""
import json
import os
from collections import Counter

REGISTRY = os.environ.get("HYPOTHESIS_REGISTRY") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "reports", "hypothesis_registry.json")

# Freeze, do not bless: no NEW collision may join this set.
KNOWN_COLLISIONS = set()  # empty since 2026-12-04 - see the module docstring


def _hypotheses(doc):
    """The registry's own hypothesis list; fall back to a deep walk if renamed."""
    if isinstance(doc, dict) and isinstance(doc.get("hypotheses"), list):
        return [h for h in doc["hypotheses"] if isinstance(h, dict) and h.get("id")]
    out, stack = [], [doc]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if isinstance(node.get("id"), str) and node["id"].strip():
                out.append(node)
            stack += [v for v in node.values() if isinstance(v, (dict, list))]
        elif isinstance(node, list):
            stack += [v for v in node if isinstance(v, (dict, list))]
    return out


def _load():
    with open(REGISTRY) as fh:
        return _hypotheses(json.load(fh))


def test_registry_exists():
    assert os.path.exists(REGISTRY), "reports/hypothesis_registry.json is missing"


def test_no_new_duplicate_ids():
    ids = [h["id"].strip() for h in _load()]
    dups = {i for i, c in Counter(ids).items() if c > 1}
    new = sorted(dups - KNOWN_COLLISIONS)
    assert not new, (
        "new duplicate hypothesis id(s): %s - an id collision silently drops the later "
        "entry from every id lookup; renumber the new entry instead of reusing an id"
        % ", ".join(new))


def test_known_collisions_still_exist():
    """A stale allowlist would hide a real regression behind a silent pass."""
    ids = Counter(h["id"].strip() for h in _load())
    gone = sorted(i for i in KNOWN_COLLISIONS if ids.get(i, 0) < 2)
    assert not gone, (
        "ids listed in KNOWN_COLLISIONS are no longer duplicated (or vanished): %s - "
        "drop them from the allowlist so it keeps meaning something" % ", ".join(gone))


def test_ids_are_well_formed():
    """Most ids are H-nnn, but the registry carries older schemes too
    (E-ANON-001, F-ANON-001-JPY, R4b, and the long H-20260612-<family>_v2 handles).
    Length is not the gate's business - only that the id is a usable handle:
    non-empty and free of whitespace."""
    bad = [h["id"] for h in _load()
           if not str(h["id"]).strip() or any(c.isspace() for c in str(h["id"]))]
    assert not bad, "unusable hypothesis id(s): %s" % bad[:10]
