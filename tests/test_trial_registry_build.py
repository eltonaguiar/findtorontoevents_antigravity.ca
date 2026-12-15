#!/usr/bin/env python3
"""R6 registry invariants: canonical taxonomy only; every row has agent/hypothesis/family/N/DSR/verdict/source."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
d = json.load(open(os.path.join(ROOT, "docs", "TRIAL_REGISTRY.json"), encoding="utf-8"))


def test_rows_have_fields_and_taxonomy():
    allow = set(d["taxonomy"])
    for r in d["rows"]:
        for k in ("agent", "hypothesis", "family", "n", "dsr", "verdict", "source"):
            assert k in r and str(r[k]).strip(), (k, r)
        assert r["verdict"] in allow, r["verdict"]
    assert d["counts"]["total_rows"] == len(d["rows"])
    assert d["counts"]["ledger_tested_cells"] == 65
    assert d["counts"]["edge_rounds_rows"] == 835


if __name__ == "__main__":
    test_rows_have_fields_and_taxonomy()
    print("PASS trial registry invariants")
