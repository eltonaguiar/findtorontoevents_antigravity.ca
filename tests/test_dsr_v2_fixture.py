#!/usr/bin/env python3
"""Numeric fixture for the canonical Deflated Sharpe (dsr-v2.0.0).

WHY THIS FILE EXISTS
    The two boards read the same rows and published DSR 0.9736 on one and 0.0138
    on the other.  The bodies were not different: both used population moments,
    sr0 = bracket(N) * sqrt(V) and sqrt(n-1) in the outer scale.  The difference
    was V -- 1/n (the row's own Sharpe variance) versus 0.0273 (the measured
    cross-sectional dispersion).  A prose definition cannot catch that; a
    hand-computed fixture can.

WHAT IS PINNED
    1. the exact arithmetic of one series, computed here from rationals and
       math.erf WITHOUT importing dsr_v2;
    2. both admissible bases produce the documented, different numbers;
    3. the implementation the promotion path actually calls (audit3_tribunal in
       the hub repo, dsr_mint in the review repo) returns the same value;
    4. the module bytes match impl_sha256, so a vendored copy that drifts fails
       in the repo that drifted.

    python tests/test_dsr_v2_fixture.py     # standalone, exit 1 on failure
    python -m pytest tests/test_dsr_v2_fixture.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURE = os.path.join(HERE, "fixtures", "dsr_v2_fixture.json")
MODULE_CANDIDATES = (os.path.join(ROOT, "alpha_engine", "dsr_v2.py"),
                     os.path.join(ROOT, "tools", "dsr_v2.py"))
TOL = 1e-12


def _load_module():
    path = next((p for p in MODULE_CANDIDATES if os.path.exists(p)), None)
    assert path, "no dsr_v2.py under alpha_engine/ or tools/"
    spec = importlib.util.spec_from_file_location("dsr_v2_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, path


def _phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _independent(nets, n_trials, v):
    """Recompute the fixture from rational moments and math.erf only."""
    n = len(nets)
    fr = [Fraction(str(x)) for x in nets]
    mu = sum(fr) / n
    var = sum((x - mu) ** 2 for x in fr) / n
    sd = math.sqrt(float(var))
    mu_f = float(mu)
    sr = mu_f / sd
    skew = sum(((float(x) - mu_f) / sd) ** 3 for x in fr) / n
    kurt = sum(((float(x) - mu_f) / sd) ** 4 for x in fr) / n
    denom = math.sqrt(1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr)
    return {"n": n, "mean": mu_f, "sd": sd, "sharpe": sr, "skew": skew,
            "kurtosis": kurt, "denom": denom}


def test_fixture_file_is_identical_and_versioned():
    fx = json.load(open(FIXTURE, encoding="utf-8"))
    mod, path = _load_module()
    assert fx["impl_version"] == mod.IMPL_VERSION == "dsr-v2.0.0"
    raw = open(path, "rb").read().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == fx["impl_sha256"], (
        "dsr_v2.py drifted from the pinned implementation; copy the canonical "
        "file and regenerate the fixture in BOTH repos")


def test_independent_arithmetic_matches_the_fixture():
    fx = json.load(open(FIXTURE, encoding="utf-8"))
    got = _independent(fx["nets"], fx["n_trials"], fx["expected"]["row_variance"]["v"])
    assert got["n"] == fx["n"]
    for key in ("mean", "sd", "sharpe", "skew", "kurtosis", "denom"):
        assert abs(got[key] - fx["expected"][key]) <= 1e-9, (key, got[key], fx["expected"][key])

    # sr0 = sqrt(V) * bracket(N), with bracket pinned from a 50-dp evaluation.
    for name in ("row_variance", "cross_sectional"):
        exp = fx["expected"][name]
        sr0 = math.sqrt(exp["v"]) * fx["expected"]["bracket"]
        z = (got["sharpe"] - sr0) * math.sqrt(got["n"] - 1) / got["denom"]
        assert abs(sr0 - exp["sr0"]) <= 1e-12, (name, "sr0", sr0, exp["sr0"])
        assert abs(z - exp["z"]) <= 1e-12, (name, "z", z, exp["z"])
        assert abs(_phi(z) - exp["dsr"]) <= 1e-12, (name, "dsr", _phi(z), exp["dsr"])


def test_each_basis_returns_its_own_number():
    fx = json.load(open(FIXTURE, encoding="utf-8"))
    mod, _ = _load_module()
    nets, N = fx["nets"], fx["n_trials"]
    row = mod.deflated_sharpe(nets, N, basis=mod.BASIS_ROW_VARIANCE)
    cs = mod.deflated_sharpe(nets, N, basis=mod.BASIS_CROSS_SECTIONAL,
                             v=fx["cross_sectional_v"])
    exp = fx["expected"]
    # 2e-9 is Acklam's stated |error| < 1.15e-9, doubled for the two PhiInv calls.
    assert abs(row["sr0"] - exp["row_variance"]["sr0"]) <= 2e-9
    assert abs(row["dsr"] - exp["row_variance"]["dsr"]) <= 2e-9
    assert abs(row["v"] - 1.0 / fx["n"]) <= 1e-15
    assert abs(cs["sr0"] - exp["cross_sectional"]["sr0"]) <= 2e-9
    assert abs(cs["dsr"] - exp["cross_sectional"]["dsr"]) <= 2e-9
    assert row["impl"] == cs["impl"] == fx["impl_version"]
    # The two bases must not be silently interchangeable: this fixture is chosen
    # so they land on opposite sides of a 0.5 reading.
    assert row["dsr"] < 0.5 < cs["dsr"]
    try:
        mod.deflated_sharpe(nets, N, basis=mod.BASIS_CROSS_SECTIONAL)
    except ValueError:
        pass
    else:
        raise AssertionError("cross-sectional basis must require an explicit v")


def test_promotion_path_calls_the_canonical_implementation():
    """The hub and the review mint must both resolve to dsr_v2's arithmetic."""
    fx = json.load(open(FIXTURE, encoding="utf-8"))
    mod, _ = _load_module()
    expected = mod.deflated_sharpe(fx["nets"], fx["n_trials"])

    hub = os.path.join(ROOT, "alpha_engine", "audit3_tribunal.py")
    review = os.path.join(ROOT, "tools", "dsr_mint.py")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if os.path.exists(hub):
        from alpha_engine.audit3_tribunal import deflated_sharpe as wired
    elif os.path.exists(review):
        if os.path.join(ROOT, "tools") not in sys.path:
            sys.path.insert(0, os.path.join(ROOT, "tools"))
        from dsr_mint import deflated_sharpe as wired
    else:
        raise AssertionError("no promotion-path DSR implementation found")
    got = wired(fx["nets"], fx["n_trials"])
    for key in ("sharpe", "sr0", "dsr", "skew", "kurtosis"):
        assert abs(got[key] - expected[key]) <= TOL, (key, got[key], expected[key])
    assert got["impl"] == expected["impl"] == fx["impl_version"]


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as exc:
                failures += 1
                print("FAIL", name, "-", exc)
    print("%d failed" % failures)
    raise SystemExit(1 if failures else 0)
