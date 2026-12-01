"""The gatekeeper's leakage mask must cover every forward-performance feature.

Context: `strat_fwd_pf` sat unmasked until 2026-12-01 and scored AUC 0.787 within FOREX on its own,
inflating that per-class gate. These tests exist so the next feature in the same family cannot be added
to FEATURE_NAMES without someone deciding whether it belongs in the mask.

See research/GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.md.
"""
from __future__ import annotations

import pytest

from ml_gatekeeper.gatekeeper import FEATURE_NAMES, _LEAKAGE_FEATURE_INDICES


FORWARD_OUTCOME_FEATURES = (
    "forward_wr",       # realised win rate of the pick's forward window
    "strat_fwd_wr",     # strategy forward win rate
    "strat_fwd_pf",     # strategy forward profit factor - added to the mask 2026-12-01
    "eb_forward_wr",    # elite-bot forward win rate
)


@pytest.mark.parametrize("name", FORWARD_OUTCOME_FEATURES)
def test_forward_outcome_features_are_masked(name: str) -> None:
    assert name in FEATURE_NAMES, f"{name} is no longer a feature; update this test"
    idx = FEATURE_NAMES.index(name)
    assert idx in _LEAKAGE_FEATURE_INDICES, (
        f"{name} (index {idx}) is a forward-looking outcome but is not in "
        f"_LEAKAGE_FEATURE_INDICES {_LEAKAGE_FEATURE_INDICES}; masking it is the difference between "
        f"a pick-quality filter and a lookup table"
    )


def test_composite_score_is_masked() -> None:
    """ml_composite_score is Method C, which is 40% weighted on the strategy's forward win rate.

    alpha_engine/elite_scorer.py builds it as "Forward WR (40% weight, 0-40 points) - DOMINANT
    FACTOR" over _get_strategy_forward_wr(), so the column is a forward outcome by construction.
    """
    idx = FEATURE_NAMES.index("ml_composite_score")
    assert idx in _LEAKAGE_FEATURE_INDICES, (
        "ml_composite_score embeds a forward win rate and must be masked"
    )


def test_leakage_indices_are_in_range() -> None:
    assert all(0 <= i < len(FEATURE_NAMES) for i in _LEAKAGE_FEATURE_INDICES)


def test_leakage_indices_are_unique() -> None:
    assert len(set(_LEAKAGE_FEATURE_INDICES)) == len(_LEAKAGE_FEATURE_INDICES)


def test_mask_is_non_empty() -> None:
    assert _LEAKAGE_FEATURE_INDICES, "an empty mask silently disables ML_GATE_DROP_LEAKAGE"
