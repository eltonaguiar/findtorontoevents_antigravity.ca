"""The DARWIN hourly job may not publish fabricated prices.

Defect (2026-12-24): ``genome/genetic_programmer.py::fetch_market_data`` answered
ANY total fetch failure with ``OHLCVData.synthetic()`` and returned it as market
data.  Every Binance mirror answers HTTP 451 from a GitHub-hosted runner, so
"no real data" was the normal case, and the hourly ``darwin-evolution.yml`` job
committed the result: ``genome/data/gp_active_picks.json`` and
``genome/data/darwin_portfolios.json`` carried ETHUSDT 26484.45 / SOLUSDT
62167.42 against real 1567.03 / 60.98, rewritten every hour, with the pick
confidence derived from a backtest over the fake bars.

These tests pin three things:
  1. fabricated bars require an explicit opt-in and are labelled synthetic;
  2. a pick file always carries its provenance (``data_source``);
  3. the workflow no longer swallows the GP step and refuses a synthetic file.
"""
from __future__ import annotations

import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GP_PATH = ROOT / "genome" / "genetic_programmer.py"
WORKFLOW = ROOT / ".github" / "workflows" / "darwin-evolution.yml"


def _load_gp():
    import importlib.util

    spec = importlib.util.spec_from_file_location("gp_under_test", GP_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def gp():
    return _load_gp()


@pytest.fixture
def no_exchange(gp, monkeypatch):
    """Make both real-data paths answer nothing."""
    monkeypatch.setattr(gp, "_shared_klines", lambda *a, **k: None)
    monkeypatch.setitem(sys.modules, "ccxt", None)  # ImportError on `import ccxt`
    monkeypatch.delenv("GENOME_ALLOW_SYNTHETIC", raising=False)
    return gp


# ---------------------------------------------------------------- fetch policy

def test_no_real_data_raises_instead_of_fabricating(no_exchange):
    with pytest.raises(no_exchange.NoRealMarketData):
        no_exchange.fetch_market_data(["BTCUSDT"], limit=750)


def test_synthetic_requires_an_explicit_flag(no_exchange, monkeypatch):
    monkeypatch.setenv("GENOME_ALLOW_SYNTHETIC", "1")
    data = no_exchange.fetch_market_data(["BTCUSDT"], limit=750)
    assert data["BTCUSDT"].source == "synthetic"


def test_synthetic_is_labelled_on_the_container(gp):
    assert gp.OHLCVData.synthetic("BTCUSDT").source == "synthetic"


def test_real_bars_are_labelled_real(gp):
    rows = [[i * 3600000, 1, 2, 0.5, 1.5, 10] for i in range(150)]
    assert gp.OHLCVData.from_ccxt_ohlcv(rows).source == "real"


def test_shared_path_is_used_before_ccxt(monkeypatch, gp):
    rows = [[i * 3600000, 1, 2, 0.5, 1.5, 10] for i in range(150)]
    monkeypatch.setattr(gp, "_shared_klines", lambda s, t, l: rows)
    monkeypatch.setitem(sys.modules, "ccxt", None)
    data = gp.fetch_market_data(["ETHUSDT"], limit=750)
    assert data["ETHUSDT"].source == "real:shared"
    assert len(data["ETHUSDT"]) == 150


def test_small_limit_is_not_rejected(gp, monkeypatch):
    """The portfolio tracker asks for 10 bars; a >100 gate would starve it."""
    rows = [[i * 3600000, 1, 2, 0.5, 1.5, 10] for i in range(10)]
    monkeypatch.setattr(gp, "_shared_klines", lambda s, t, l: rows)
    monkeypatch.setitem(sys.modules, "ccxt", None)
    assert len(gp.fetch_market_data(["ETHUSDT"], limit=10)["ETHUSDT"]) == 10


def test_shared_klines_rejects_a_thin_answer(gp, monkeypatch):
    monkeypatch.setitem(sys.modules, "shared.binance_api", types.SimpleNamespace(
        get_binance_klines=lambda *a, **k: [[1, 1, 1, 1, 1, 1]]))
    assert gp._shared_klines("ETHUSDT", "1h", 750) is None


# ------------------------------------------------------------- pick provenance

class _DummyWinner:
    name = "GP_test"
    generation = 10
    parents = []
    tp_pct = 0.05
    sl_pct = 0.03

    def __init__(self):
        self.buy_tree = types.SimpleNamespace(to_string=lambda: "gt(close, ema_9)")
        self.sell_tree = types.SimpleNamespace(to_string=lambda: "lt(close, ema_9)")
        self.fitness = {"per_symbol": {"ETHUSDT": {
            "overall_fitness": 0.9, "trades": [{"direction": "LONG"}],
            "win_rate": 0.5, "sharpe_ratio": 1.0, "profit_factor": 1.2,
            "total_trades": 10, "max_drawdown_pct": 5.0,
        }}}

    def dna_hash(self):
        return "deadbeef"


def _write_picks(gp, tmp_path, monkeypatch, source):
    monkeypatch.setattr(gp, "PICKS_OUTPUT", tmp_path / "gp_active_picks.json")
    evolver = gp.GeneticProgrammingEvolver(population_size=2, generations=1,
                                           symbols=["ETHUSDT"])
    evolver.market_data = {"ETHUSDT": types.SimpleNamespace(source=source)}
    gp.GeneticProgrammingEvolver._save_picks_json(evolver, [_DummyWinner()])
    return json.loads((tmp_path / "gp_active_picks.json").read_text())


def test_synthetic_picks_are_stamped_in_the_file(gp, tmp_path, monkeypatch):
    out = _write_picks(gp, tmp_path, monkeypatch, "synthetic")
    assert out["data_source"] == "synthetic"
    assert out["synthetic_symbols"] == ["ETHUSDT"]
    assert out["picks"][0]["data_source"] == "synthetic"


def test_real_picks_are_stamped_real(gp, tmp_path, monkeypatch):
    out = _write_picks(gp, tmp_path, monkeypatch, "real:shared")
    assert out["data_source"] == "real"
    assert out["synthetic_symbols"] == []


# ------------------------------------------------------------------- workflow

def test_workflow_no_longer_swallows_the_gp_step():
    yml = WORKFLOW.read_text(encoding="utf-8")
    gp_line = [ln for ln in yml.splitlines() if "genetic_programmer.py --pop" in ln]
    assert gp_line, "GP step not found in the workflow"
    assert "|| echo" not in gp_line[0], (
        "the GP step still downgrades a data failure to an echo: " + gp_line[0].strip()
    )


def test_workflow_never_enables_synthetic_data():
    yml = WORKFLOW.read_text(encoding="utf-8")
    assert "GENOME_ALLOW_SYNTHETIC: 1" not in yml
    assert "GENOME_ALLOW_SYNTHETIC=1" not in yml


def test_workflow_asserts_the_committed_file_is_real():
    yml = WORKFLOW.read_text(encoding="utf-8")
    assert "tools/genome_provenance_gate.py" in yml, (
        "no step refuses a synthetic gp_active_picks.json before it is committed"
    )


def test_gp_module_imports_clean():
    proc = subprocess.run([sys.executable, "-c",
                           "import importlib.util,sys;"
                           f"s=importlib.util.spec_from_file_location('g','{GP_PATH}');"
                           "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
                           "print(m.NoRealMarketData.__name__)"],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert "NoRealMarketData" in proc.stdout
