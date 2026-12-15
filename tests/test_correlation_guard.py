import json
import math
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.correlation_guard import evaluate, ols, pearson, main


def test_ols_recovers_exact_coefficients():
    x_rows = [[i / 10.0, (i % 7) - 3.0, math.sin(i), i * i] for i in range(30)]
    y = [0.5 + 1.5 * r[0] - 0.25 * r[1] + 0.75 * r[2] - 0.1 * r[3] for r in x_rows]
    fit = ols(y, x_rows)
    assert abs(fit["alpha"] - 0.5) < 1e-8
    expected = [1.5, -0.25, 0.75, -0.1]
    for got, exp in zip(fit["betas"], expected):
        assert abs(got - exp) < 1e-8
    assert fit["r2"] is not None and fit["r2"] > 0.999999


def _payload(seed=7, n=36, min_beta_noise=0.0):
    rng = random.Random(seed)
    factors = ["SPY", "HYG", "TLT", "GLD", "CARRY"]
    rows = []
    for m in range(n):
        f = {k: rng.uniform(-0.04, 0.04) for k in factors}
        market = 0.6 * f["SPY"] + 0.2 * f["GLD"]
        ym = "%04d-%02d" % (2020 + m // 12, (m % 12) + 1)
        rows.append((ym, f, market))

    def sleeve_from(base, noise_scale, beta_spy):
        periods = []
        for ym, f, market in rows:
            r = beta_spy * f["SPY"] + noise_scale * rng.uniform(-1, 1) + base * market
            periods.append({"entry": ym + "-01", "exit": ym + "-28", "ret": r, "factors": dict(f)})
        return {"periods": periods}

    # A, B, C share the same market factor => high pairwise corr; D is independent noise.
    sleeves = {
        "A": sleeve_from(1.0, 0.001, 0.5),
        "B": sleeve_from(1.0, 0.001, 0.5),
        "C": sleeve_from(1.0, 0.002, 0.5),
        "D": {"periods": [
            {"entry": ym + "-01", "exit": ym + "-28", "ret": rng.uniform(-0.03, 0.03), "factors": dict(f)}
            for ym, f, _ in rows]},
    }
    return {"required_factors": factors, "sleeves": sleeves}


def test_pairwise_corr_and_union_find_merge_counts_trials_once():
    res = evaluate(_payload(), threshold=0.6, min_n=24)
    assert res["gate_pass"] is True
    assert res["trials_reported"] == 4
    # A, B, C are one merged sleeve; D stands alone.
    assert res["clusters"] == [["A", "B", "C"], ["D"]]
    assert res["independent_trial_count"] == 2
    merged_pairs = {(p["a"], p["b"]) for p in res["pairs"] if p["abs_corr_gt_threshold"]}
    assert ("A", "B") in merged_pairs and ("B", "C") in merged_pairs
    ab = next(p for p in res["pairs"] if (p["a"], p["b"]) == ("A", "B"))
    assert ab["corr"] is not None and abs(ab["corr"]) > 0.6 and ab["n_months"] == 36
    # betas are reported for every certified sleeve
    for name in ("A", "B", "C", "D"):
        d = res["sleeves"][name]
        assert d["status"] == "OK" and set(d["betas"].keys()) == set(res["factor_names"])


def test_insufficient_data_marks_sleeve_and_fails_gate(tmp_path):
    p = _payload(n=36)
    # 10 periods < min_n 24: must not be certified even though factor rows exist.
    p["sleeves"]["A"]["periods"] = p["sleeves"]["A"]["periods"][:10]
    res = evaluate(p, threshold=0.6, min_n=24)
    assert res["sleeves"]["A"]["status"] == "INSUFFICIENT_DATA"
    assert "betas" not in res["sleeves"]["A"]
    assert res["gate_pass"] is False
    assert any("A" in f and "min_n" in f for f in res["flags"])
    inp = tmp_path / "in.json"
    inp.write_text(json.dumps(p))
    out = tmp_path / "out.json"
    rc = main(["--input", str(inp), "--out", str(out), "--strict"])
    assert rc == 2
    assert json.loads(out.read_text())["gate_pass"] is False


def test_missing_factor_is_flagged():
    p = _payload(n=36)
    for period in p["sleeves"]["D"]["periods"]:
        period["factors"].pop("CARRY")
    res = evaluate(p, threshold=0.6, min_n=24)
    assert res["sleeves"]["D"]["status"] == "INSUFFICIENT_DATA"
    assert "CARRY" in res["sleeves"]["D"]["missing_factors"]
    assert res["gate_pass"] is False
