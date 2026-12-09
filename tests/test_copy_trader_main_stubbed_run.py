"""Guard: a full stubbed ``copy_trader_intel/main.py`` run must not NameError.

The scan shipped with ``all_picks.extend(bx_picks)`` and no ``bx_picks``
assignment anywhere (main.py:492, found 2026-12-08). ``py_compile`` passed
because an undefined name is a runtime error, not a syntax error, and no test
imported the module -- so every hourly scan crashed right after the Bybit block
and produced nothing after it while the workflow still reported the step green.

This test imports the module and runs ``main()`` with every scraper stubbed to
return ``[]``, once per flag combination that selects a different set of scraper
blocks. An undefined name on the scan path fails the test immediately.
"""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# Every scraper entry point main() calls on the scan path. If one is renamed or
# dropped, the hasattr assertion below fails -- the stub list is the contract.
SCRAPER_FUNCS = (
    "run_okx_scraper",
    "run_hyperliquid_scraper",
    "run_polymarket_scraper",
    "run_bitget_scraper",
    "run_bybit_scraper",
    "run_gate_scraper",
    "run_dex_scraper",
    "run_gmx_scraper",
    "run_drift_scraper",
    "run_binance_scraper",
    "run_multi_asset_bridge",
    "run_coinglass_scraper",
    "run_okx_futures_scraper",
    "run_htx_scraper",
    "run_dune_scraper",
    "run_nansen_scraper",
    "run_zulutrade_scraper",
    "run_etoro_scraper",
    "run_myfxbook_scraper",
)

# Flag sets that each take a different branch through the scraper section.
FLAG_SETS = (
    (),
    ("--fast",),
    ("--cex-only",),
    ("--dex-only",),
    ("--okx-only",),
    ("--hl-only",),
    ("--myfxbook-only",),
)


def _import_main():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    return importlib.import_module("copy_trader_intel.main")


@pytest.fixture()
def stubbed_main(monkeypatch, tmp_path):
    """main() with no network access and no writes outside tmp_path."""
    main_mod = _import_main()

    for name in SCRAPER_FUNCS:
        assert hasattr(main_mod, name), f"main.py lost its scraper entry point {name}"
        monkeypatch.setattr(main_mod, name, lambda *a, **k: [])

    # Imported inside main(); replace with no-op modules so the run never
    # touches the network or the real data directory.
    bridge = types.ModuleType("cme_futures_bridge")
    bridge.bridge_futures_picks = lambda *a, **k: []
    monkeypatch.setitem(sys.modules, "cme_futures_bridge", bridge)

    wrapper = types.ModuleType("olivierdanvel_wrapper")
    wrapper.save_myfxbook_format_picks = lambda *a, **k: {
        "count": 0,
        "actual_platform": "none",
    }
    monkeypatch.setitem(sys.modules, "olivierdanvel_wrapper", wrapper)

    monkeypatch.setattr(main_mod, "DATA_DIR", tmp_path)
    # main() also resolves the GP-9 OlivierDanvel wrapper file relative to its
    # own __file__ (copy_trader_intel/data/), not DATA_DIR. Re-anchor the module
    # at tmp_path so the run cannot ingest tracked picks data and turn "every
    # scraper returned []" into a full pipeline pass.
    monkeypatch.setattr(main_mod, "__file__", str(tmp_path / "main.py"))
    return main_mod, tmp_path


def test_module_imports():
    """The module must be importable at all (no import-time NameError)."""
    assert _import_main() is not None


@pytest.mark.parametrize("flags", FLAG_SETS, ids=lambda f: " ".join(f) or "default")
def test_main_completes_with_all_scrapers_empty(stubbed_main, monkeypatch, flags):
    main_mod, tmp_path = stubbed_main
    monkeypatch.setattr(sys, "argv", ["main.py", *flags])

    result = main_mod.main()

    assert result == []
    # main() reached the end of its scan path and wrote the consolidated picks
    # file, i.e. it did not die partway through the scraper blocks.
    written = tmp_path / "active_picks.json"
    assert written.is_file(), "main() did not write active_picks.json"
    assert written.read_text(encoding="utf-8").strip() == "[]"
