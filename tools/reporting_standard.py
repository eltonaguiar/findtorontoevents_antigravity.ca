#!/usr/bin/env python3
"""The one headline-number format for fleet reports (OVERALL Section 4, R2 + R4).

Adopted 2026-12-15:
  * headline PF = the audit3 canonical NET PF, and every number states its
    population, its cost model and its split;
  * the cost model reports BOTH the uniform 5 bps round trip and 2x measured
    cost (measured per class: crypto 9.97bp, FOREX 7.533bp, commodity 6.32bp);
  * DSR gates on benchmark EXCESS returns (R4), never raw returns;
  * a PF claim without population/cost/split is refused, not printed.

Usage:
  from tools.reporting_standard import headline_pf, cost_model, dsr_gate
  headline_pf("CRYPTO", 1.028, population="ledger n=3999", split="60/40 purged", measured_bp=9.97)
  cost_model(measured_bp=9.97)   # {'uniform_5bp': 5.0, 'measured': 9.97, 'twice_measured': 19.94}
  dsr_gate(0.123, on="excess vs SPY")  # 'FAIL'
"""
from __future__ import annotations

import sys

UNIFORM_COST_BP = 5.0
DSR_THRESHOLD = 0.95
MEASURED_COST_BP = {"CRYPTO": 9.97, "FOREX": 7.533, "COMMODITY": 6.32}


class UnlabeledPFClaim(ValueError):
    """A PF number arrived without population, cost and split."""


def cost_model(measured_bp=None, asset_class=None):
    """Both cost figures every report must show: uniform 5bp RT and 2x measured."""
    if measured_bp is None and asset_class:
        measured_bp = MEASURED_COST_BP.get(str(asset_class).upper())
    out = {"uniform_5bp": UNIFORM_COST_BP, "measured": measured_bp,
           "twice_measured": None if measured_bp is None else round(2 * float(measured_bp), 3)}
    return out


def _cost_text(cost):
    text = f"5bp RT uniform"
    if cost.get("measured") is not None:
        text += f" | measured {cost['measured']}bp | 2x measured {cost['twice_measured']}bp"
    return text


def headline_pf(asset_class, pf, population, split, measured_bp=None, n=None):
    """Format one headline PF line. Refuses unlabeled claims."""
    if not population or not split:
        raise UnlabeledPFClaim(
            f"{asset_class}: PF {pf} needs population and split - R2 forbids bare PF numbers")
    cost = cost_model(measured_bp=measured_bp, asset_class=asset_class)
    pop = population if n is None else f"{population} n={n}"
    return (f"{str(asset_class).upper()} PF {float(pf):.3f} "
            f"[population: {pop}; cost: {_cost_text(cost)}; split: {split}]")


def dsr_gate(dsr, on="excess vs benchmark", threshold=DSR_THRESHOLD):
    """PASS / 'TO DISCUSS' / FAIL for an excess-return DSR (R4: never raw)."""
    if "excess" not in str(on).lower():
        raise ValueError(f"DSR must be computed on EXCESS returns (R4), got on={on!r}")
    value = float(dsr)
    if value >= threshold:
        return "PASS"
    if value >= threshold * 0.9:
        return "TO DISCUSS"
    return "FAIL"


def main(argv=None):
    print(headline_pf("ETF", 0.768, population="OOS ledger", split="60/40 purged", measured_bp=None, n=212))
    print(headline_pf("CRYPTO", 1.028, population="ledger", split="60/40 purged", measured_bp=9.97, n=3999))
    print("cost:", cost_model(asset_class="FOREX"))
    print("DSR excess 0.123 ->", dsr_gate(0.123, on="excess vs SPY"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
