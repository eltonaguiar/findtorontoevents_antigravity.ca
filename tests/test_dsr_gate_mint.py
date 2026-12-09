#!/usr/bin/env python3
"""evidence.dsr_gate: the denominator the STATUS was decided on travels with the row.

The defect: `evidence.dsr` is minted at the board's own variant count (237 at the
2026-12-08 regen) while the promotion decision binds N=296, and nothing compared
them. KYT-04 and HEN-TAC-CRY-VOLBRK published 0.9519 (a "pass") beside status
OBSERVE because the gate read 0.942198 at N=296.

  A  a passing headline over a failing N=296 gate stamps the disclosure
  B  a row whose gate value clears the hurdle carries no disclosure
  C  a stale disclosure is removed when the ledger moves the headline below the bar
  D  the mint is idempotent (same ledgers -> no second write)
  E  the row-detail payload carries dsr_gate and the page renders it

Run: python -m pytest tests/test_dsr_gate_mint.py -q
"""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


_RNG = random.Random(11)
_NOISE = [_RNG.gauss(0.0, 1.0) for _ in range(240)]


def _nets(drift=0.103, n=240):
    """A fixed ledger whose DSR sits BETWEEN the two denominators (0.954 @237, 0.947 @296)."""
    return [x * 0.5 + drift for x in _NOISE[:n]]


def _row(nets, rid="SYNTH", status="OBSERVE"):
    return {"id": rid, "name": rid, "asset_class": "EQUITY", "status": status,
            "evidence": {"n": len(nets),
                         "mean_net_pct": round(sum(nets) / len(nets), 4),
                         "dsr_trials": 237,
                         "trades": [{"net_pct": v} for v in nets]}}


def _nets_bracketing_hurdle():
    """The fixed ledger, with the bracket asserted so a drift cannot silently pass."""
    nets = _nets()
    ev = _row(nets)["evidence"]
    H.mint_evidence_dsr(ev, 237)
    assert ev["dsr"] >= 0.95, ev["dsr"]
    assert float(ev["dsr_at_n"]["296"]) < 0.95, ev["dsr_at_n"]
    return nets


def test_a_passing_headline_over_a_failing_gate_is_disclosed():
    nets = _nets_bracketing_hurdle()
    row = _row(nets)
    H.mint_evidence_dsr(row["evidence"], 237)
    H.mint_dsr_gate(row["evidence"], row["status"])
    g = row["evidence"]["dsr_gate"]
    assert g["n"] == 296 and g["passes"] is False and g["hurdle"] == 0.95
    assert g["dsr"] == round(float(row["evidence"]["dsr_at_n"]["296"]), 6)
    assert g["dsr"] < 0.95
    assert "OBSERVE" in g["note"] and "N=296" in g["note"]


def test_b_clearing_gate_value_carries_no_disclosure():
    row = _row(_nets(0.30))         # far above the hurdle at every denominator
    H.mint_evidence_dsr(row["evidence"], 237)
    H.mint_dsr_gate(row["evidence"], row["status"])
    assert "dsr_gate" not in row["evidence"]
    assert float(row["evidence"]["dsr_at_n"]["296"]) >= 0.95


def test_c_stale_disclosure_is_removed_when_the_headline_falls():
    nets = _nets_bracketing_hurdle()
    row = _row(nets)
    H.mint_evidence_dsr(row["evidence"], 237)
    H.mint_dsr_gate(row["evidence"], row["status"])
    assert "dsr_gate" in row["evidence"]
    for t in row["evidence"]["trades"]:
        t["net_pct"] = t["net_pct"] - 0.5      # strict enough to drop the headline
    H.remint_dsr_rows([row], reason="unit test ledger restatement")
    if row["evidence"]["dsr"] < 0.95:
        assert "dsr_gate" not in row["evidence"]


def test_d_mint_is_idempotent():
    row = _row(_nets_bracketing_hurdle())
    H.mint_evidence_dsr(row["evidence"], 237)
    first = H.mint_dsr_gate(row["evidence"], row["status"])
    block = json.dumps(row["evidence"]["dsr_gate"], sort_keys=True)
    second = H.mint_dsr_gate(row["evidence"], row["status"])
    assert first is True and second is False
    assert json.dumps(row["evidence"]["dsr_gate"], sort_keys=True) == block


def test_e_detail_payload_and_page_render_the_gate():
    src = open(os.path.join(ROOT, "tools", "strategy_hub.py"), encoding="utf-8").read()
    assert '"dsr_indeterminate", "dsr_gate") if evd.get(k) is not None}' in src
    assert "d.dsr.dsr_gate" in src and "DSR gate" in src
