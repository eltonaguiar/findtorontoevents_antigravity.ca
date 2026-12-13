"""Convergence gate for the hierarchical Bayes job (issue #2226).

Before this gate the job published posterior tables whose chains had 43 and 433
divergent transitions and one fit with R-hat > 1.01: every table looked alike
once written. These tests pin the accept/reject boundary; they are pure Python
and do not need PyMC, so they run without the Bayes requirements file.
"""

import pytest

from alpha_engine.validation.hierarchical_sharpe import (
    CONVERGENCE_MAX_RHAT,
    CONVERGENCE_MIN_ESS,
    DEFAULT_CHAINS,
    DEFAULT_PARAMETRIZATION,
    PARAMETRIZATIONS,
    assess_convergence,
    build_hierarchical_model,
    convergence_diagnostics,
)


# Two assets with plenty of trades: enough for a model, small enough to build
# a graph without sampling.
TWO_ASSETS = {
    "AAA": {"n": 40, "mean": 0.31, "var": 4.0},
    "BBB": {"n": 25, "mean": -0.12, "var": 9.0},
}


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


# ---------------------------------------------------------------------------
# Parametrization (issue #2229)
# ---------------------------------------------------------------------------
# The gate from #2226 rejects badly mixed fits, but with the centred model
# 4/6 live strategies still diverged at chains=4 / target_accept=0.99. The
# funnel in tau_global is the cause, so the model is sampled non-centre'd.
# These tests pin the graph shape: a revert to `mu_asset ~ Normal(mu_global,
# tau_global)` must fail here rather than silently reintroduce the funnel.


def test_default_parametrization_is_non_centred():
    assert DEFAULT_PARAMETRIZATION == "non_centred"


def test_centred_is_only_available_for_diagnosis():
    assert set(PARAMETRIZATIONS) == {"non_centred", "centred"}


def test_unknown_parametrization_is_rejected():
    with pytest.raises(ValueError):
        build_hierarchical_model(dict(TWO_ASSETS), "partially_centred")


def test_single_asset_is_rejected():
    with pytest.raises(ValueError):
        build_hierarchical_model({"AAA": TWO_ASSETS["AAA"]})


def test_non_centred_model_samples_z_and_derives_mu_asset():
    pm = pytest.importorskip("pymc")  # graph construction needs PyMC

    model, assets, sigma_obs, observed_means = build_hierarchical_model(
        dict(TWO_ASSETS)
    )

    assert assets == ["AAA", "BBB"]
    assert len(sigma_obs) == 2
    assert observed_means == [0.31, -0.12]

    # z_asset is the free parameter; mu_asset is rebuilt deterministically from
    # it, so no funnel remains in the sampled space.
    assert "z_asset" in model.named_vars
    deterministics = [d.name for d in model.deterministics]
    free_names = [rv.name for rv in model.free_RVs]
    assert "mu_asset" in deterministics
    assert "mu_asset" not in free_names


def test_centred_model_keeps_mu_asset_as_a_free_parameter():
    pm = pytest.importorskip("pymc")

    model, _, _, _ = build_hierarchical_model(dict(TWO_ASSETS), "centred")

    # This is the pre-#2229 geometry, kept only as a reproduction aid.
    free_names = [rv.name for rv in model.free_RVs]
    assert "mu_asset" in free_names
    assert "z_asset" not in model.named_vars
