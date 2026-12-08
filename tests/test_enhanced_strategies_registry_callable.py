"""Every callable in ENHANCED_STRATEGIES must reach its pandas calls.

Background
----------
``alpha_engine/enhanced_strategies.py`` calls ``pd.isna`` / ``pd.DataFrame`` /
``pd.to_numeric`` but (until 2026-12-08) never imported pandas.  Nothing caught
it, and nothing could:

* the module has ``from __future__ import annotations``, so the ``pd.Series``
  parameter annotations are never evaluated -- ``import`` succeeds;
* every strategy body is wrapped in ``try: ... except Exception: continue``, so
  the ``NameError: name 'pd' is not defined`` was swallowed per symbol and the
  strategy returned ``[]``.  The scanner printed ``[connors_rsi2] -> 0 signal(s)``
  and nothing else;
* ``alpha_engine/crypto_strategies.py`` merges the registry behind
  ``except ImportError: pass``, which cannot fire for a NameError.

Net effect: ten strategies were registered for live scanning and were dead on
every call, silently, with no log line anywhere.  ``ruff --select F821`` is the
only gate in this repo that sees this class of defect (``py_compile`` passes and
the pytest suite never imported the module).

What these tests pin
--------------------
1. pandas is imported by the module;
2. the indicator primitives resolve and ``CRYPTO_SYMBOLS`` keeps the production
   dict shape (the flat-import fallback used to leave ``rsi``/``ema``/``atr``
   undefined and ``ALL_SYMBOLS`` a list -- a second, independent NameError);
3. the registry is exactly the ten documented strategies (a strategy that
   cannot work must be deleted, not left raising);
4. no registered strategy raises NameError on any of several synthetic frames,
   observed with ``sys.settrace`` so *caught* exceptions are visible too;
5. every strategy whose bytecode references ``pd`` actually executes a pandas
   attribute access on at least one frame -- this is what separates the six real
   ``pd`` call sites from the annotation-only hits.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine import enhanced_strategies as es  # noqa: E402

# The registry documented in the module and merged into the live
# CRYPTO_STRATEGIES registry.  Pinned so a strategy cannot disappear silently.
EXPECTED_REGISTRY = [
    "rsi_mean_reversion_optimized",
    "connors_rsi2",
    "anti_confluence_contrarian",
    "keltner_chop_scalper",
    "time_filtered_momentum",
    "star_symbol_tracker",
    "fear_greed_roc_spike",
    "volatility_contraction_breakout",
    "cme_gap_fill",
    "stop_hunt_reversal",
]

BARS = 260


# ---------------------------------------------------------------------------
# Synthetic frames -- one per regime the strategies gate on
# ---------------------------------------------------------------------------

def _frame(close: np.ndarray, volume: np.ndarray, wick: float = 0.008) -> pd.DataFrame:
    close_s = pd.Series(close, dtype="float64")
    return pd.DataFrame({
        "Open": close_s.shift(1).bfill(),
        "High": close_s * (1.0 + wick),
        "Low": close_s * (1.0 - wick),
        "Close": close_s,
        "Volume": pd.Series(volume, dtype="float64"),
    })


def frame_capitulation() -> pd.DataFrame:
    """Downtrend that ends in a volume-backed flush: RSI(14) < 30, vol > 1.5x."""
    rng = np.random.default_rng(11)
    close = 30000 * np.exp(rng.normal(0, 0.006, BARS).cumsum())
    close[-6:] = close[-7] * np.array([0.988, 0.973, 0.962, 0.945, 0.932, 0.923])
    volume = rng.uniform(1_000, 4_000, BARS)
    volume[-1] = volume[-20:].mean() * 3.0
    return _frame(close, volume)


def frame_chop() -> pd.DataFrame:
    """Tight range, price parked on the lower band: BB width < 6%, ADX < 20."""
    rng = np.random.default_rng(3)
    close = 100 + np.sin(np.arange(BARS) / 6.0) * 0.8 + rng.normal(0, 0.08, BARS)
    close[-1] = close[-20:].mean() - 1.6
    return _frame(close, rng.uniform(1_000, 1_200, BARS), wick=0.0015)


def frame_squeeze_breakout() -> pd.DataFrame:
    """Quiet range then a volume-backed break: ATR contraction, neutral RSI."""
    rng = np.random.default_rng(5)
    close = 50 + rng.normal(0, 0.02, BARS).cumsum() * 0.05
    close[-40:] = close[-40] + np.linspace(0, 0.05, 40)
    close[-1] = close[-40:-1].max() * 1.01
    volume = rng.uniform(1_000, 1_100, BARS)
    volume[-1] = volume[-20:].mean() * 2.0
    return _frame(close, volume, wick=0.01)


def frame_uptrend_pullback() -> pd.DataFrame:
    """Steady uptrend with a shallow pullback: RSI in the 30-45 band."""
    rng = np.random.default_rng(17)
    close = 200 * np.exp(rng.normal(0.0012, 0.004, BARS).cumsum())
    close[-3:] = close[-4] * np.array([0.99, 0.975, 0.968])
    volume = rng.uniform(1_000, 2_000, BARS)
    volume[-1] = volume[-20:].mean() * 1.8
    return _frame(close, volume)


FRAME_BUILDERS = {
    "capitulation": frame_capitulation,
    "chop": frame_chop,
    "squeeze_breakout": frame_squeeze_breakout,
    "uptrend_pullback": frame_uptrend_pullback,
}


# A slice of the universe is enough: every strategy iterates CRYPTO_SYMBOLS and skips
# the symbols it does not get a frame for, so a dozen of them plus the star symbols
# exercise the same code paths at a fraction of the runtime.
FRAME_SYMBOLS = 12
STAR_SYMBOLS = ("RNDR-USD", "FET-USD", "BNB-USD")


@pytest.fixture(scope="module")
def frames():
    """variant -> {symbol: frame} over a representative slice of the universe."""
    universe = list(es.CRYPTO_SYMBOLS)
    symbols = universe[:FRAME_SYMBOLS]
    symbols += [s for s in STAR_SYMBOLS if s in es.CRYPTO_SYMBOLS and s not in symbols]
    return {name: {sym: build() for sym in symbols}
            for name, build in FRAME_BUILDERS.items()}


@pytest.fixture
def offline(monkeypatch):
    """No test may touch the network: fear_greed_roc_spike fetches alternative.me."""
    import urllib.request

    def _boom(*_a, **_kw):
        raise OSError("network disabled in tests")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)


def _references_pd(func) -> bool:
    """True when the function (or a nested code object) loads the name ``pd``."""
    stack = [func.__code__]
    while stack:
        code = stack.pop()
        if "pd" in code.co_names:
            return True
        stack.extend(c for c in code.co_consts if hasattr(c, "co_names"))
    return False


# ---------------------------------------------------------------------------
# 1-3: structural
# ---------------------------------------------------------------------------

def test_module_imports_pandas():
    assert "pd" in vars(es), (
        "enhanced_strategies.py calls pd.isna/pd.DataFrame/pd.to_numeric but does "
        "not import pandas; every call dies with NameError inside try/except"
    )
    assert es.pd is pd


def test_indicator_primitives_and_symbol_universe_resolve():
    missing = [n for n in ("rsi", "sma", "ema", "atr", "adx",
                           "bollinger_bands", "volume_ratio")
               if n not in vars(es)]
    assert not missing, (
        f"indicator primitives not bound in enhanced_strategies: {missing}. "
        "Every strategy uses them, so a missing name is a swallowed NameError."
    )
    # _get_category() calls ALL_SYMBOLS.get(), so a list fallback is also fatal.
    assert isinstance(es.CRYPTO_SYMBOLS, dict), (
        "CRYPTO_SYMBOLS must be alpha_engine.config's dict, not the fallback list"
    )


def test_registry_is_exactly_the_documented_ten():
    assert sorted(es.ENHANCED_STRATEGIES) == sorted(EXPECTED_REGISTRY), (
        "registry drifted: a strategy that cannot work must be deleted from "
        "ENHANCED_STRATEGIES deliberately, and this list updated with it"
    )
    for name, func in es.ENHANCED_STRATEGIES.items():
        assert "pd" in func.__globals__, f"{name} cannot resolve pandas"
        assert callable(func)


# ---------------------------------------------------------------------------
# 4: no NameError, even the swallowed ones
# ---------------------------------------------------------------------------

def test_registered_strategies_never_raise_nameerror(frames, offline):
    """sys.settrace sees exceptions that ``except Exception: continue`` eats."""
    module_file = str(Path(es.__file__).resolve())
    name_errors: list[str] = []

    def tracer(frame, event, arg):
        if event == "exception":
            exc_type, exc_val, _tb = arg
            if (exc_type is NameError
                    and str(Path(frame.f_code.co_filename).resolve()) == module_file):
                name_errors.append(
                    f"{frame.f_code.co_name}: {exc_val} (line {frame.f_lineno})"
                )
        return tracer

    sys.settrace(tracer)
    try:
        for variant, data in frames.items():
            for name, func in es.ENHANCED_STRATEGIES.items():
                name_errors.clear()  # reset per call, keep the report tight
                try:
                    func(data, context={})
                except NameError:
                    pass  # already recorded by the tracer
                except Exception:
                    pass  # may fail for other reasons; not this test's claim
                assert not name_errors, (
                    f"{name} raised NameError on the {variant} frame: "
                    + "; ".join(sorted(set(name_errors)))
                )
    finally:
        sys.settrace(None)


# ---------------------------------------------------------------------------
# 5: the pd references are executed, not merely parseable
# ---------------------------------------------------------------------------

class _PdSpy:
    """Counts attribute lookups on the real pandas module."""

    def __init__(self, real):
        self._real = real
        self.hits = 0

    def __getattr__(self, item):
        self.hits += 1
        return getattr(self._real, item)


def test_every_pd_calling_strategy_reaches_pandas(frames, offline, monkeypatch):
    spy = _PdSpy(pd)
    monkeypatch.setattr(es, "pd", spy)

    pd_strategies = [n for n, f in es.ENHANCED_STRATEGIES.items() if _references_pd(f)]
    assert pd_strategies, "no strategy references pd -- has the module been rewritten?"

    annotations_only = sorted(set(EXPECTED_REGISTRY) - set(pd_strategies))
    assert len(pd_strategies) + len(annotations_only) == len(EXPECTED_REGISTRY)

    unreached = []
    for name in pd_strategies:
        func = es.ENHANCED_STRATEGIES[name]
        reached_on = None
        for variant, data in frames.items():
            spy.hits = 0
            try:
                func(data, context={})
            except Exception:
                pass
            if spy.hits:
                reached_on = variant
                break
        if reached_on is None:
            unreached.append(name)

    assert not unreached, (
        "these strategies reference pd but never executed a pandas call on any "
        f"synthetic frame, so they are dead regardless of the import: {unreached}"
    )


# ---------------------------------------------------------------------------
# 6: the registry still emits -- "callable" must not mean "silently empty"
# ---------------------------------------------------------------------------

def test_registry_still_emits_at_least_one_signal(frames, offline):
    """A registry that runs cleanly and returns [] for everything is the state
    this fix exists to end, so pin that at least one strategy still fires."""
    emitted = {}
    for variant, data in frames.items():
        for name, func in es.ENHANCED_STRATEGIES.items():
            try:
                signals = func(data, context={})
            except Exception:
                continue
            if signals:
                emitted.setdefault(name, []).append((variant, len(signals)))

    assert emitted, (
        "every registered strategy returned no signals on all synthetic frames; "
        "the registry is importable but not alive"
    )
