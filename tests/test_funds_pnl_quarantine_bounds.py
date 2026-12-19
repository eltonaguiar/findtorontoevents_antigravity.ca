"""R1 display-quarantine bounds must mirror the writer clamp.

The browser display helper in audit_dashboard/funds.html
(PNL_CLAMP_CRYPTO / PNL_CLAMP_NON_CRYPTO) re-applies the writer bounds from
audit_trail/pnl_ingest_sanity.py at display time (hub sanitization audit
2026-12-19, rule R1). This test pins the two sides together so the JS
constants cannot silently drift from the Python writer bounds.
"""

import re
from pathlib import Path

from audit_trail.pnl_ingest_sanity import _PNL_CLAMP_CRYPTO, _PNL_CLAMP_NON_CRYPTO

FUNDS_HTML = Path(__file__).resolve().parent.parent / "audit_dashboard" / "funds.html"


def _js_bounds() -> tuple[tuple[float, float], tuple[float, float]]:
    text = FUNDS_HTML.read_text(encoding="utf-8")
    m_crypto = re.search(r"const PNL_CLAMP_CRYPTO = \[(-?[\d.]+),\s*(-?[\d.]+)\]", text)
    m_non = re.search(r"const PNL_CLAMP_NON_CRYPTO = \[(-?[\d.]+),\s*(-?[\d.]+)\]", text)
    assert m_crypto and m_non, "PNL_CLAMP_* constants not found in funds.html"
    crypto = (float(m_crypto.group(1)), float(m_crypto.group(2)))
    non_crypto = (float(m_non.group(1)), float(m_non.group(2)))
    return crypto, non_crypto


def test_display_crypto_bounds_match_writer():
    crypto, _ = _js_bounds()
    assert crypto == _PNL_CLAMP_CRYPTO


def test_display_non_crypto_bounds_match_writer():
    _, non_crypto = _js_bounds()
    assert non_crypto == _PNL_CLAMP_NON_CRYPTO
