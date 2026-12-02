"""Regression test: importing ``alpha_engine.enhanced_strategies`` as a package
(with only the repo root on sys.path) must resolve the real symbol universe
from sibling ``config``/``indicators`` modules, not the 8-ticker fallback.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_package_import_uses_real_symbol_universe():
    """Subprocess import must yield >20 symbols, not the 8-ticker fallback."""
    code = (
        "import sys; "
        f"sys.path.insert(0, {str(REPO_ROOT)!r}); "
        "import alpha_engine.enhanced_strategies as e; "
        "print(len(e.ALL_SYMBOLS))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    count = int(result.stdout.strip())
    assert count > 20, (
        f"ALL_SYMBOLS only has {count} entries (8-ticker fallback). "
        f"stderr={result.stderr!r}"
    )


def test_enhanced_strategies_has_ten_entries():
    """The module must still expose all 10 enhanced strategies."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    import alpha_engine.enhanced_strategies as e

    assert len(e.ENHANCED_STRATEGIES) == 10
