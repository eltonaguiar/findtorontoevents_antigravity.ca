"""H-02 is pre-registered as a paired-excess test, not an absolute-return claim.

2026-12-02: the 5-day stock book showed net +1.315% (n=157, t=+3.18) but only
+0.372% paired excess vs the equal-weight universe (n=76, t=+0.87, sign-test
p=0.42). Absolute return is beta. This test keeps the forward contract honest:
the hypothesis must be in the registry, a pod must claim it, and audit2 must
show it as awaiting rows (not as a passing cell).
"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HID = "H-2026-12-02-HOURLY-02"
PID = "POD-DEEPSEEK-H02-PAIRED-EXCESS"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_h02_is_pre_registered_with_paired_excess_as_the_primary_metric() -> None:
    doc = _load(REPO / "reports/hypothesis_registry.json")
    row = next(x for x in doc["hypotheses"] if x["id"] == HID)
    assert row["status"] == "PRE_REGISTERED"
    assert row["asset_class"] == "EQUITY"
    assert row["acceptance_criteria"]["primary_metric"] == (
        "paired_excess_return_vs_equal_weight_universe")
    assert row["acceptance_criteria"]["min_forward_positions"] == 50
    assert row["acceptance_criteria"]["kill_after_positions"] == 30
    assert row["acceptance_criteria"]["kill_if_paired_excess_mean_lte"] == 0.0
    assert row["acceptance_criteria"]["cost_round_trip_bp"] == 20
    assert "H-2026-12-02-HOURLY-01" in row["banned_check"]


def test_a_pod_claims_h02_and_does_not_claim_forward_evidence() -> None:
    doc = _load(REPO / "reports/audit3_confirmatory.json")
    pod = next(x for x in doc["pods"] if x["id"] == PID)
    assert pod["hypothesis_id"] == HID
    assert pod["status"] == "unemitted_approved"
    assert pod["asset_classes"] == ["EQUITY"]
    assert pod.get("observe_reason")
    assert pod.get("wiring_plan")


def test_audit2_lists_h02_as_awaiting_rows_not_gate_ready() -> None:
    doc = _load(REPO / "audit_dashboard/data/audit2_forward.json")
    assert HID in doc["hypotheses_without_rows"]
    assert PID in doc["pods_without_rows"]
    assert HID not in doc["by_hypothesis"]
    assert HID not in doc["orphan_hypotheses"]
