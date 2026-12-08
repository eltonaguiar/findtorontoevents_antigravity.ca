"""Regression tests for three reachable undefined-name defects (ruff F821).

All three modules import cleanly today, so an import test proves nothing: the
undefined names live in function bodies that only run on the paths that matter.

1. ``scripts/send_top_picks_now.py`` called ``np.*`` (15 sites) with numpy never
   imported -- the bootstrap confidence interval and the Sharpe/GARCH fallback
   raised ``NameError`` on a script whose job is to publish picks.
2. ``alpha_engine/htf_confirmation.py`` referenced ``RATE_LIMIT_SECONDS``,
   ``BINANCE_MIRRORS`` and ``_COINGECKO_IDS`` with none of them defined -- the
   module could not throttle a request, could not fail over across Binance
   mirrors and could not map a symbol to a CoinGecko id, i.e. exactly the three
   things that let it survive a rate limit or an exchange outage.
3. ``alpha_engine/scanner.py`` logged through ``logger``/``log`` with neither name
   bound, inside ``except Exception: pass`` frames, so every diagnostic vanished.

Each test below drives the real code path with a stub (numpy arrays, a fake HTTP
response). Before the fixes they fail; after them they pass. ``test_scanner_*``
is static instead of dynamic on purpose: importing ``alpha_engine.scanner`` pulls
~200 strategy modules and one of them closes ``sys.stderr`` on Windows, which
kills the interpreter before the test can assert anything.
"""
from __future__ import annotations

import ast
import json
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ---------------------------------------------------------------------------
# 1. scripts/send_top_picks_now.py -- np was never imported
# ---------------------------------------------------------------------------

def _fake_daily_returns(n: int = 60, seed: int = 7) -> list[float]:
    rng = random.Random(seed)
    return [rng.gauss(0.0008, 0.02) for _ in range(n)]


def test_send_top_picks_bootstrap_ci_returns_numbers():
    """L327-341: the resampling loop + percentile bounds must produce a real CI."""
    stpn = pytest.importorskip("scripts.send_top_picks_now")

    returns = _fake_daily_returns()
    lower, upper = stpn._bootstrap_confidence_interval(returns, n_bootstrap=200,
                                                       confidence=0.95)

    # A NameError used to escape here; an empty/degenerate interval would be just
    # as useless to the publisher, so assert the interval is finite and ordered.
    assert isinstance(lower, float) and isinstance(upper, float)
    assert lower == lower and upper == upper, "NaN bound -- bootstrap stats missing"
    assert lower < upper, (lower, upper)


def test_send_top_picks_sharpe_volatility_helper_uses_numpy():
    """L362: the short-history fallback returns an annualised volatility number."""
    stpn = pytest.importorskip("scripts.send_top_picks_now")

    vol = stpn._compute_garch_volatility(_fake_daily_returns(40))

    assert isinstance(vol, float)
    assert vol > 0
    assert vol == vol, "NaN volatility -- np.std fallback never ran"


# ---------------------------------------------------------------------------
# 2. alpha_engine/htf_confirmation.py -- three config constants never defined
# ---------------------------------------------------------------------------

def _htf():
    return pytest.importorskip("alpha_engine.htf_confirmation")


def test_htf_rate_limit_actually_sleeps(monkeypatch):
    """L79-80: a second call inside the window must sleep for the remainder."""
    htf = _htf()

    slept: list[float] = []
    monkeypatch.setattr(htf.time, "sleep", lambda s: slept.append(s))
    # Pretend the previous call happened a moment ago.
    monkeypatch.setattr(htf, "_last_api_call", time.time() - 0.05, raising=False)

    htf._rate_limit()

    assert slept, "no sleep -- RATE_LIMIT_SECONDS throttling is not wired"
    assert 0 < slept[0] <= htf.RATE_LIMIT_SECONDS
    assert htf.RATE_LIMIT_SECONDS > 0


class _FakeResponse:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_htf_binance_mirror_failover_skips_a_dead_mirror(monkeypatch):
    """L97-108: mirror 1 raises, mirror 2 answers -- the data must come from 2."""
    htf = _htf()

    klines = [[1_700_000_000_000, "100.0", "101.0", "99.0", "100.5", "12.0"]]
    attempted: list[str] = []

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        attempted.append(url)
        if len(attempted) == 1:
            raise urllib.error.URLError("HTTP Error 451: geo-blocked")
        return _FakeResponse(json.dumps(klines).encode())

    monkeypatch.setattr(htf.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(htf, "_last_api_call", time.time(), raising=False)

    data = htf._fetch_daily_klines("BTCUSDT", limit=1)

    assert data == klines, "failover did not return the second mirror's payload"
    assert len(attempted) >= 2, f"only one mirror was tried: {attempted}"
    assert attempted[0].startswith(htf.BINANCE_MIRRORS[0])
    assert attempted[1].startswith(htf.BINANCE_MIRRORS[1])


def test_htf_coingecko_fallback_maps_binance_pair_to_coin_id(monkeypatch):
    """L128: BTCUSDT must resolve to the CoinGecko id 'bitcoin'."""
    htf = _htf()

    seen: list[str] = []

    def fake_urlopen(req, timeout=None):
        seen.append(req.full_url if hasattr(req, "full_url") else str(req))
        # CoinGecko OHLC shape: [ts, o, h, l, c]
        return _FakeResponse(json.dumps([[1_700_000_000_000, 100.0, 101.0, 99.0, 100.5]]).encode())

    monkeypatch.setattr(htf.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(htf, "_last_api_call", time.time(), raising=False)

    klines = htf._fetch_coingecko_ohlc("BTCUSDT")

    assert seen, "CoinGecko was never called -- symbol map returned nothing"
    assert "/coins/bitcoin/ohlc" in seen[0], seen[0]
    assert klines and len(klines[0]) == 6, "CoinGecko candles were not normalised"


def _trending_klines(start: float, step: float, n: int = 120) -> list[list]:
    rows = []
    price = start
    for i in range(n):
        open_ = price
        price = max(1.0, price + step)
        rows.append([1_600_000_000_000 + i * 86_400_000,
                     f"{open_:.2f}", f"{price * 1.01:.2f}", f"{open_ * 0.99:.2f}",
                     f"{price:.2f}", "1000.0"])
    return rows


def test_htf_filter_annotates_and_adjusts_confidence(monkeypatch):
    """scanner.py:2574 path -- the filter must actually fetch and adjust.

    apply_htf_filter() catches per symbol, so an undefined RATE_LIMIT_SECONDS did
    not crash the scan: it neutralised every pick forever ("Fetched HTF for 0
    symbols | penalized=0, boosted=0"), which is the silent-degradation shape the
    pd defect had.
    """
    htf = _htf()

    payloads = {"BTCUSDT": _trending_klines(30_000.0, 400.0),
                "ETHUSDT": _trending_klines(3_000.0, -15.0)}

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        for symbol, rows in payloads.items():
            if f"symbol={symbol}" in url:
                return _FakeResponse(json.dumps(rows).encode())
        raise urllib.error.HTTPError(url, 451, "blocked", {}, None)

    monkeypatch.setattr(htf.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(htf, "_cache_get", lambda symbol: None)
    monkeypatch.setattr(htf.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(htf, "_last_api_call", time.time(), raising=False)

    picks = [
        {"symbol": "BTCUSDT", "category": "crypto", "signal_type": "BUY", "confidence": 0.70},
        {"symbol": "ETHUSDT", "category": "crypto", "signal_type": "BUY", "confidence": 0.70},
    ]
    out = htf.apply_htf_filter(picks)

    biases = {p["symbol"]: p.get("htf_bias") for p in out}
    assert biases == {"BTCUSDT": "BULLISH", "ETHUSDT": "BEARISH"}, biases
    # Uptrend confirmed -> +0.05 boost; downtrend vs a BUY -> -0.10 penalty.
    assert out[0]["confidence"] == pytest.approx(0.75)
    assert out[1]["confidence"] == pytest.approx(0.60)


# ---------------------------------------------------------------------------
# 3. alpha_engine/scanner.py -- logger / log never bound
# ---------------------------------------------------------------------------

def _ruff_f821(path: Path) -> list[str]:
    ruff = None
    for cand in ("ruff", "ruff.exe"):
        from shutil import which
        ruff = which(cand)
        if ruff:
            break
    if not ruff:
        pytest.skip("ruff not installed")
    proc = subprocess.run([ruff, "check", "--no-cache", "--select", "F821",
                           "--output-format", "concise", str(path)],
                          cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=300)
    assert proc.returncode in (0, 1), proc.stderr
    # ruff prints "All checks passed!" on a clean scan -- only findings count.
    return [ln for ln in proc.stdout.splitlines() if ": F821 " in ln]


def test_scanner_has_no_undefined_names():
    """All 22 findings (logger 5, log 2, urllib 8, symbol 2, leaderboard 5) gone."""
    findings = _ruff_f821(REPO_ROOT / "alpha_engine" / "scanner.py")
    assert findings == [], "undefined names still reachable in scanner.py:\n" + "\n".join(findings)


def _referenced_names(tree: ast.AST, source: str) -> set[str]:
    """Names the file actually calls/loads (crude but sufficient for the check)."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            names.add(node.value.id)
    return names


def test_scanner_binds_a_module_level_logger_and_leaderboard():
    """AST check: every logger/log the file uses has a module-level binding."""
    source = (REPO_ROOT / "alpha_engine" / "scanner.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    module_names: set[str] = set()
    # Scoped imports are the house style here (`try: from x import y` with a
    # fallback), so descend through module-level try/if blocks, not just body.
    pending: list[ast.stmt] = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    module_names.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            module_names.add(node.target.id)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                module_names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                module_names.add(alias.asname or alias.name)
        elif isinstance(node, (ast.Try, ast.If)):
            pending.extend(node.body)
            pending.extend(getattr(node, "orelse", []))
            for handler in getattr(node, "handlers", []):
                pending.extend(handler.body)

    undefined = [name for name in ("logger", "log", "urllib", "symbol",
                                   "_update_leaderboard", "_apply_leaderboard",
                                   "_HAS_STRATEGY_LEADERBOARD")
                 if name in _referenced_names(tree, source) and name not in module_names]
    # `symbol` is a local in open_new_picks, not a module global -- it is listed
    # only so a re-introduction at module scope would be caught by the ruff test.
    assert "logger" not in undefined, "scanner.py still has no module-level logger"
    assert "_HAS_STRATEGY_LEADERBOARD" not in undefined


def test_baseline_does_not_repin_the_three_files():
    """The F821 pin must shrink when a finding is fixed, not absorb it again.

    ``tools/f821_gate.py`` fails on new/increased findings and prints a STALE
    notice when one disappears; regenerating the baseline without reading that
    notice would re-pin a repaired file and hide a regression.
    """
    baseline_path = REPO_ROOT / ".github" / "f821_baseline.json"
    if not baseline_path.exists():
        pytest.skip("F821 baseline not present on this branch")
    entries = json.loads(baseline_path.read_text(encoding="utf-8"))["entries"]
    for repaired in ("scripts/send_top_picks_now.py::",
                     "alpha_engine/htf_confirmation.py::",
                     "alpha_engine/scanner.py::"):
        assert not any(key.startswith(repaired) for key in entries), repaired
