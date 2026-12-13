"""Convergence gate for the hierarchical Bayes job (issue #2226).

Before this gate the job published posterior tables whose chains had 43 and 433
divergent transitions and one fit with R-hat > 1.01: every table looked alike
once written. These tests pin the accept/reject boundary; they are pure Python
and do not need PyMC, so they run without the Bayes requirements file.
"""

from alpha_engine.validation.hierarchical_sharpe import (
    CONVERGENCE_MAX_RHAT,
    CONVERGENCE_MIN_ESS,
    DEFAULT_CHAINS,
    assess_convergence,
    convergence_diagnostics,
)


GOOD = {"divergences": 0, "max_rhat": 1.002, "min_ess": 412.5}


def test_healthy_fit_passes():
    converged, reasons = assess_convergence(dict(GOOD))
    assert converged is True
    assert reasons == []


def test_divergent_transitions_reject_the_fit():
    converged, reasons = assess_convergence(
        {"divergences": 43, "max_rhat": 1.004, "min_ess": 300.0}
    )
    assert converged is False
    assert any("43 divergent" in r for r in reasons)


def test_rhat_above_threshold_rejects_the_fit():
    converged, reasons = assess_convergence(
        {"divergences": 0, "max_rhat": CONVERGENCE_MAX_RHAT + 0.001, "min_ess": 300.0}
    )
    assert converged is False
    assert any("R-hat" in r for r in reasons)


def test_low_effective_sample_size_rejects_the_fit():
    converged, reasons = assess_convergence(
        {"divergences": 0, "max_rhat": 1.0, "min_ess": CONVERGENCE_MIN_ESS - 1}
    )
    assert converged is False
    assert any("ESS" in r for r in reasons)


def test_unmeasurable_diagnostics_are_rejected_not_assumed_fine():
    converged, reasons = assess_convergence(
        {"divergences": None, "max_rhat": None, "min_ess": None}
    )
    assert converged is False
    assert len(reasons) == 3


def test_nan_rhat_is_rejected():
    converged, reasons = assess_convergence(
        {"divergences": 0, "max_rhat": float("nan"), "min_ess": 300.0}
    )
    assert converged is False
    assert any("unmeasurable" in r for r in reasons)


def test_trace_without_sample_stats_yields_no_measurements():
    class _TraceWithoutStats:
        pass

    diag = convergence_diagnostics(_TraceWithoutStats())
    assert diag["divergences"] is None
    assert diag["max_rhat"] is None
    assert diag["min_ess"] is None
    converged, _ = assess_convergence(diag)
    assert converged is False


def test_default_chain_count_matches_pymc_recommendation():
    assert DEFAULT_CHAINS == 4
