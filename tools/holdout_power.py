#!/usr/bin/env python3
"""The holdout t-test has three outcomes, not two: PASS / FAIL / UNDERPOWERED.

The gate's holdout clause is "|t| >= min_t on the last 30% of round trips". Nothing in
the registry said how many holdout trades that clause needs, so a candidate whose
holdout is thin was reported FAIL - the same word used for a rule whose edge is
measurably absent. A 70/30 split of a 224-trade rule yields 67 holdout trades, and at
C3 SPY-DIP-5D's in-sample effect a 67-trade holdout has ~0.52 power against the 2.24
bar: a coin flip. The honest reading there is "not measurable at this n", not "no edge".

This module computes the missing quantity and returns one of three verdicts:

  PASS          t_holdout >= min_t. The bar is cleared at the stated alpha; power does
                not apply to a positive result (it bounds the chance of MISSING an
                effect, not the validity of finding one). PASS does not require
                n >= holdout_min_n: a cleared bar on a small sample is still a
                rejection, and the floor exists only to stop a FAILURE being read as
                an absence.
  FAIL          t_holdout < min_t at power >= power_floor. The test could have found an
                effect the size of the in-sample one and did not, so the holdout effect
                is below the bar. This is a measurement, not a lack of data. Power
                decides this, not holdout_min_n: a powered miss below the n floor is
                still a FAIL, because the floor must never manufacture an "unknown".
  UNDERPOWERED  t_holdout < min_t at power < power_floor. At this n the bar cannot
                resolve the effect the rule was selected on; the verdict is UNKNOWN.
                sizing_allowed stays False: UNDERPOWERED is never a soft pass.

POWER IS COMPUTED AT THE IN-SAMPLE EFFECT, NOT THE HOLDOUT'S.
    Using the holdout's own effect would be circular: a small observed effect would
    always report low power, and every failure would become "unknown" for ever. The
    in-sample (70% block) per-trade mean and sd are a PRE-holdout quantity - the thing
    the holdout exists to confirm - so a FAIL here means "the effect did not survive at
    the size it was measured in-sample", which is the question the gate is asking.

METHOD
    Power is the non-central t survival function at the bar:
        T ~ nct(df=n-1, ncp=(mean/sd)*sqrt(n)),  power = P(T >= min_t)
    evaluated with scipy.stats.nct.sf (scipy>=1.10 is in requirements.txt). The normal
    approximation P(Z >= min_t - ncp) is also reported for continuity with the defect
    report that opened this card (it gives 0.515 where the exact value is 0.518 at
    n=67); the exact figure is the one the verdict uses.

A FEASIBILITY CEILING, SO "UNKNOWN" CANNOT LAST FOR EVER
    If even max_holdout_n trades could not reach power_floor at the in-sample effect,
    the effect is below what the gate can resolve in any attainable sample. That is a
    FAIL (reason effect_below_resolution), not UNDERPOWERED: "unknown for ever" is not
    a promotion state, and it would let a trivially small effect sit in the gate as a
    permanent maybe.

REMEDY WHERE UNDERPOWERED
    More holdout trades from a LONGER window (forward paper/live accumulation, or a
    longer backtest whose holdout has not been looked at). Never a re-split of the same
    holdout: re-cutting the boundary after seeing it is the selection trap the
    preregistration exists to prevent.
"""
from __future__ import annotations

import math
from statistics import NormalDist

try:  # scipy is a declared dependency (requirements.txt); fail loud if it is absent.
    from scipy.stats import nct as _nct
except ImportError:  # pragma: no cover - exercised only in a broken environment
    _nct = None

PASS, FAIL, UNDERPOWERED = "PASS", "FAIL", "UNDERPOWERED"
VERDICTS = (PASS, FAIL, UNDERPOWERED)

#: Machine-readable why-codes, so a reader (or a downstream card) never has to parse prose.
REASON_CLEARED_BAR = "cleared_bar"
REASON_MEASURED_ABSENT = "effect_measured_absent"
REASON_BELOW_RESOLUTION = "effect_below_resolution"
REASON_POWER_FLOOR = "power_below_floor"
REASON_THIN_HOLDOUT = "holdout_below_min_n"
REASON_NO_DISPERSION = "no_dispersion"

NORMAL = NormalDist()

#: Registry keys this module reads. Named here so validate_holdout_gate and the
#: consumers cannot drift apart.
REQUIRED_GATE_KEYS = ("holdout_min_n", "power_floor", "max_holdout_n",
                      "power_reference", "verdicts", "reasoning", "remedy")


def per_trade_sharpe(mean_pct, sd_pct):
    """(mean / sd) per round trip - the effect size a t-test is powered against."""
    if not isinstance(mean_pct, (int, float)) or not isinstance(sd_pct, (int, float)):
        return None
    if sd_pct <= 0:
        return None
    return float(mean_pct) / float(sd_pct)


def _require_scipy():
    if _nct is None:  # pragma: no cover
        raise RuntimeError(
            "tools/holdout_power.py needs scipy (scipy.stats.nct) to compute the "
            "non-central t power; scipy>=1.10 is declared in requirements.txt. "
            "Refusing to fall back silently: a normal approximation at small df would "
            "overstate power and turn FAILs into UNDERPOWERED without saying so.")
    return _nct


def power_at_n(n, mean_pct, sd_pct, min_t):
    """P(t >= min_t) for a one-sample t-test at this n and per-trade effect, or None."""
    s = per_trade_sharpe(mean_pct, sd_pct)
    if s is None or not isinstance(n, int) or n < 2:
        return None
    return float(_require_scipy().sf(min_t, n - 1, s * math.sqrt(n)))


def power_normal_approx(n, mean_pct, sd_pct, min_t):
    """P(Z >= min_t - ncp): the approximation the 2026-12-08 defect report quoted."""
    s = per_trade_sharpe(mean_pct, sd_pct)
    if s is None or not isinstance(n, int) or n < 2:
        return None
    return float(NORMAL.cdf(s * math.sqrt(n) - min_t))


def expected_t(n, mean_pct, sd_pct):
    """The t this effect would be EXPECTED to produce at n (mean/(sd/sqrt(n)))."""
    s = per_trade_sharpe(mean_pct, sd_pct)
    return None if s is None else s * math.sqrt(n)


def n_at_bar(mean_pct, sd_pct, min_t):
    """n at which the effect is expected to land exactly on the bar (power ~ 0.5).

    This is the "171 holdout trades" figure in the defect report: 2.24 / 0.171 = 13.1,
    squared = 171.5. It is the n at which the test stops being a coin flip - NOT the n
    needed for the 0.80 power floor, which is larger.

    A zero or negative effect has no finite such n: no sample makes an effect of 0 reach
    a positive bar, and none makes a negative effect reach it from the right side.
    """
    s = per_trade_sharpe(mean_pct, sd_pct)
    if s is None or s <= 0:
        return None
    return (min_t / s) ** 2


def required_n(mean_pct, sd_pct, min_t, target, ceiling):
    """Smallest n with power >= target, or None when that n exceeds `ceiling`."""
    s = per_trade_sharpe(mean_pct, sd_pct)
    if s is None or s <= 0:
        return None
    if not 0 < target < 1:
        raise ValueError("target power must be in (0, 1), got %r" % (target,))
    seed = int(math.floor(((min_t + NORMAL.inv_cdf(target)) / s) ** 2))
    n = max(2, seed - 5)
    while n <= ceiling:
        p = power_at_n(n, mean_pct, sd_pct, min_t)
        if p is not None and p >= target:
            return n
        n += 1
    return None


def _fmt_power(p):
    return "n/a" if p is None else "%.3f" % p


def evaluate_holdout(t_holdout, n_holdout, ref_mean_pct, ref_sd_pct,
                     obs_mean_pct, obs_sd_pct, min_t, gate):
    """Classify one candidate's holdout into PASS / FAIL / UNDERPOWERED.

    t_holdout/n_holdout are the holdout measurement; ref_* is the in-sample (70% block)
    effect power is computed at; obs_* is the holdout's own effect (reported, not used
    for the verdict).
    """
    gate = gate or {}
    floor = float(gate.get("power_floor", 0.80))
    min_n = int(gate.get("holdout_min_n", 0))
    max_n = int(gate.get("max_holdout_n", 1000))

    p_ref = power_at_n(n_holdout, ref_mean_pct, ref_sd_pct, min_t)
    p_obs = power_at_n(n_holdout, obs_mean_pct, obs_sd_pct, min_t)
    p_ref_approx = power_normal_approx(n_holdout, ref_mean_pct, ref_sd_pct, min_t)
    n_floor_ref = required_n(ref_mean_pct, ref_sd_pct, min_t, floor, max_n)
    n_floor_obs = required_n(obs_mean_pct, obs_sd_pct, min_t, floor, max_n)
    n_bar_obs = n_at_bar(obs_mean_pct, obs_sd_pct, min_t)
    n_bar_ref = n_at_bar(ref_mean_pct, ref_sd_pct, min_t)
    s_obs = per_trade_sharpe(obs_mean_pct, obs_sd_pct)

    verdict, code, reason, remedy = None, None, None, None
    if t_holdout is None or not isinstance(n_holdout, int) or n_holdout < 2 or p_ref is None:
        verdict, code = UNDERPOWERED, REASON_NO_DISPERSION
        reason = ("the holdout has no usable t (n=%s, sd=%s): there is nothing to "
                  "measure at this n." % (n_holdout, obs_sd_pct))
    elif abs(t_holdout) >= min_t:
        verdict, code = PASS, REASON_CLEARED_BAR
        reason = ("t %.3f >= %.2f on %d holdout round trips: the bar is cleared at the "
                  "stated alpha." % (t_holdout, min_t, n_holdout))
        if n_holdout < min_n:
            reason += (" n=%d is below holdout_min_n=%d, but a cleared bar is still a "
                       "rejection: the floor keeps a FAILURE from reading as an absence."
                       % (n_holdout, min_n))
    elif p_ref >= floor:
        # Power decides FAIL, not the n floor: a test that could have resolved the bar
        # and missed it has measured an absence even below holdout_min_n. Letting the
        # floor turn that into UNDERPOWERED would be the soft pass this gate forbids.
        verdict, code = FAIL, REASON_MEASURED_ABSENT
        reason = ("t %.3f < %.2f on %d holdout round trips with power %s (floor %.2f) at "
                  "the in-sample effect: the test could have resolved an effect that "
                  "size and did not, so the holdout effect is below the bar."
                  % (t_holdout, min_t, n_holdout, _fmt_power(p_ref), floor))
    elif n_floor_ref is None:
        verdict, code = FAIL, REASON_BELOW_RESOLUTION
        reason = ("t %.3f < %.2f on %d holdout round trips, and the in-sample effect "
                  "needs more than max_holdout_n=%d holdout round trips for %.0f%% power: "
                  "no attainable holdout can certify an effect this small, so this is a "
                  "failure of resolution, not an unknown."
                  % (t_holdout, min_t, n_holdout, max_n, floor * 100))
    else:
        verdict, code = UNDERPOWERED, (REASON_THIN_HOLDOUT if n_holdout < min_n
                                       else REASON_POWER_FLOOR)
        reason = ("t %.3f < %.2f on %d holdout round trips, but the test has only %s "
                  "power (floor %.2f) at the in-sample effect: at this n the bar is close "
                  "to a coin flip, so the holdout cannot distinguish 'no edge' from 'not "
                  "enough data'. Required n for the floor: %d."
                  % (t_holdout, min_t, n_holdout, _fmt_power(p_ref), floor, n_floor_ref))
        remedy = ("needs %d more holdout round trips (%d in total at the in-sample "
                  "effect; %s at the observed effect) from a LONGER window - forward "
                  "paper/live accumulation or an untouched later period. Do not re-split "
                  "this holdout: re-cutting the boundary after seeing it is the selection "
                  "trap the preregistration exists to prevent."
                  % (max(0, n_floor_ref - n_holdout), n_floor_ref,
                     "n/a" if n_floor_obs is None else n_floor_obs))

    projection = None
    if n_floor_obs is not None and s_obs is not None:
        t_proj = round(s_obs * math.sqrt(n_floor_obs), 3)
        projection = {
            "basis": "the observed holdout effect (mean/sd) held constant, t scales with sqrt(n)",
            "n": n_floor_obs,
            "t_projected": t_proj,
            "clears_bar": bool(t_proj >= min_t),
            "meaning": ("at the n that gives %.0f%% power at the observed effect, a "
                        "holdout that kept that effect would %s the %.2f bar"
                        % (floor * 100, "clear" if t_proj >= min_t else "still miss", min_t)),
        }

    block = {
        "verdict": verdict,
        "reason_code": code,
        "reason": reason,
        "sizing_allowed": verdict == PASS,
        "remedy": remedy,
        "t_holdout": t_holdout,
        "n_holdout": n_holdout,
        "min_t": min_t,
        "holdout_min_n": min_n,
        "power_floor": floor,
        "max_holdout_n": max_n,
        "power_reference": gate.get("power_reference", "in_sample_effect"),
        "power_at_reference_effect": None if p_ref is None else round(p_ref, 4),
        "power_at_observed_effect": None if p_obs is None else round(p_obs, 4),
        "power_normal_approx_at_reference": None if p_ref_approx is None else round(p_ref_approx, 4),
        "required_n": {
            "for_power_floor_at_reference_effect": n_floor_ref,
            "for_power_floor_at_observed_effect": n_floor_obs,
            "for_expected_t_at_bar_reference_effect": None if n_bar_ref is None else round(n_bar_ref, 1),
            "for_expected_t_at_bar_observed_effect": None if n_bar_obs is None else round(n_bar_obs, 1),
        },
        "projection": projection,
    }
    return block


def validate_holdout_gate(registry):
    """Schema errors for the registry's holdout_gate block, or [] when conformant.

    Called by the rescore tool (so it cannot measure a holdout under an undeclared
    floor) and by tests/test_holdout_power.py.
    """
    errors = []
    g = (registry or {}).get("holdout_gate")
    if not isinstance(g, dict):
        return ["registry has no holdout_gate block: the holdout t-test would keep "
                "returning FAIL for 'not measurable at this n'"]
    missing = [k for k in REQUIRED_GATE_KEYS if k not in g]
    if missing:
        errors.append("holdout_gate is missing %s" % ", ".join(missing))
    mn = g.get("holdout_min_n")
    if not isinstance(mn, int) or mn < 2:
        errors.append("holdout_gate.holdout_min_n must be an int >= 2, got %r" % (mn,))
    pf = g.get("power_floor")
    if not isinstance(pf, (int, float)) or not 0 < pf < 1:
        errors.append("holdout_gate.power_floor must be in (0, 1), got %r" % (pf,))
    mx = g.get("max_holdout_n")
    if not isinstance(mx, int) or (isinstance(mn, int) and mx <= mn):
        errors.append("holdout_gate.max_holdout_n must be an int > holdout_min_n, got %r" % (mx,))
    if g.get("power_reference") != "in_sample_effect":
        errors.append("holdout_gate.power_reference must be 'in_sample_effect' (power at "
                      "the holdout's own effect is circular), got %r" % (g.get("power_reference"),))
    v = g.get("verdicts")
    if not isinstance(v, dict) or sorted(v) != sorted(VERDICTS):
        errors.append("holdout_gate.verdicts must define exactly %s" % (list(VERDICTS),))
    elif not all(str(v[k]).strip() for k in VERDICTS):
        errors.append("holdout_gate.verdicts has an empty definition")
    reasoning = g.get("reasoning")
    if not isinstance(reasoning, list) or len(reasoning) < 3:
        errors.append("holdout_gate.reasoning must record at least 3 points (why a floor, "
                      "why this number, why sizing stays closed)")
    if not str(g.get("remedy") or "").strip():
        errors.append("holdout_gate.remedy must name what to do when UNDERPOWERED")
    sizing = str(g.get("sizing_rule") or "").lower()
    if "underpowered" not in sizing or "false" not in sizing:
        errors.append("holdout_gate.sizing_rule must state that UNDERPOWERED keeps "
                      "sizing_allowed false")
    if "unchanged" not in str(g.get("min_t_clause") or "").lower():
        errors.append("holdout_gate.min_t_clause must state that the bar is unchanged "
                      "(this block labels the measurement, it does not relax min_t)")
    return errors
