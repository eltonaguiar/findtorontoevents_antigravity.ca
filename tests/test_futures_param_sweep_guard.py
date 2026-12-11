"""futures_param_sweep must never publish a zero-trade ledger over a live row.

Measured 2026-12-09 (run 48308777809): the sweep read data/cache/futures_roll, a
cache the scheduled exploration workflow never builds, so every variant traded
nothing. The script still wrote the FU-06-V1 submission with n=0, which emptied a
published 151-trade row and tripped the fail-closed panel-freshness gate - the whole
board froze. An absent input is a data block: it must produce a named SKIP and leave
the published artefacts untouched.

These tests exercise the real script as a subprocess through its documented
overrides (FUTURES_PARAM_SWEEP_CACHE / FUTURES_PARAM_SWEEP_ROOT) so the guard is
proven by behaviour, not by reading the source.
"""
import json
import os
import random
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO_ROOT, "tools", "futures_param_sweep.py")

pytestmark = pytest.mark.skipif(
    not os.path.exists(SCRIPT), reason="futures_param_sweep.py not present"
)


def _out_tree(tmp_path):
    root = tmp_path / "repo"
    (root / "research" / "theory_lab").mkdir(parents=True)
    (root / "docs" / "strategy_hub" / "submissions").mkdir(parents=True)
    return root


def _run(cache_dir, out_root, timeout=300):
    env = dict(os.environ)
    env["FUTURES_PARAM_SWEEP_CACHE"] = str(cache_dir)
    env["FUTURES_PARAM_SWEEP_ROOT"] = str(out_root)
    return subprocess.run(
        [sys.executable, SCRIPT],
        capture_output=True, text=True, timeout=timeout, env=env,
        encoding="utf-8", errors="replace",
    )


def test_absent_cache_skips_and_writes_nothing(tmp_path):
    cache = tmp_path / "empty_cache"
    cache.mkdir()
    out = _out_tree(tmp_path)

    res = _run(cache, out)

    assert res.returncode == 0, res.stderr
    assert "SKIP: no futures series" in res.stdout, res.stdout[-800:]
    # The published artefacts must be left exactly as they were: nothing written.
    assert os.listdir(out / "research" / "theory_lab") == []
    assert os.listdir(out / "docs" / "strategy_hub" / "submissions") == []


def test_short_series_is_treated_as_absent(tmp_path):
    cache = tmp_path / "short_cache"
    cache.mkdir()
    # 50 bars is below MIN_BARS: a series too short to measure is not a signal.
    lines = ["Date,Open,High,Low,Close,Volume"]
    for i in range(50):
        px = 70 + i * 0.1
        lines.append(f"2021-01-{(i % 28) + 1:02d},{px:.2f},{px + 0.5:.2f},{px - 0.5:.2f},{px:.2f},100000")
    (cache / "CL_CONT_1d.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = _out_tree(tmp_path)

    res = _run(cache, out)

    assert res.returncode == 0, res.stderr
    assert "SKIP: no futures series" in res.stdout, res.stdout[-800:]
    assert os.listdir(out / "docs" / "strategy_hub" / "submissions") == []


def test_present_series_still_writes_a_real_ledger(tmp_path):
    """The guard must not disable the sweep when its input IS available."""
    cache = tmp_path / "full_cache"
    cache.mkdir()
    rng = random.Random(7)
    lines = ["Date,Open,High,Low,Close,Volume"]
    px = 70.0
    import datetime as dt
    day = dt.date(2020, 1, 2)
    for i in range(600):
        day += dt.timedelta(days=1)
        if day.weekday() >= 5:
            day += dt.timedelta(days=2)
        drift = 0.06 * ((i // 120) % 2 * 2 - 1)
        px = max(5.0, px * (1 + drift / 100 + rng.uniform(-0.012, 0.012)))
        o = px * (1 + rng.uniform(-0.004, 0.004))
        hi = max(o, px) * (1 + abs(rng.uniform(0, 0.01)))
        lo = min(o, px) * (1 - abs(rng.uniform(0, 0.01)))
        lines.append(f"{day.isoformat()},{o:.4f},{hi:.4f},{lo:.4f},{px:.4f},{rng.randint(100000, 900000)}")
    (cache / "CL_CONT_1d.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = _out_tree(tmp_path)

    res = _run(cache, out)

    assert res.returncode == 0, res.stderr
    sub = out / "docs" / "strategy_hub" / "submissions" / "buffy_futures_optimized.json"
    sweep = out / "research" / "theory_lab" / "futures_param_sweep.json"
    assert sub.exists() and sweep.exists(), res.stdout[-800:]
    doc = json.loads(sub.read_text(encoding="utf-8"))
    ev = doc["strategies"][0]["evidence"]
    assert ev["n"] > 0 and len(ev["trades"]) == ev["n"]
    assert ev["window"] and ".." in ev["window"]
    sdoc = json.loads(sweep.read_text(encoding="utf-8"))
    assert sdoc["symbols"] == ["CL=F"]
    assert sdoc["best"]["stats"]["n"] > 0
