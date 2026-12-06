"""Tests for derive_asset_class() in audit_trail/backfill_local_sources.py.

P0 fix from PR #118 diagnosis: the mirror was emitting EQUITY 169 outcomes
vs CRYPTO 53k because derive_asset_class() hard-coded a 13-symbol allowlist
and always re-derived asset_class from symbol, ignoring the source row's
asset_class field. AMZN/GOOGL/META/AMD/NFLX (~35 symbols in
alpha_engine.config.EQUITY_SYMBOLS + LARGE_CAP_EQUITY_SYMBOLS) mirrored in
as UNKNOWN.

This test pins:
  1. row asset_class is honored when non-empty/non-UNKNOWN
  2. symbol-based fallback uses the EQUITY_SYMBOLS allowlist (incl. AMZN)
  3. CRYPTO derivation still works
  4. UNKNOWN/None row asset_class falls through to symbol-based derivation
"""

import os
import sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from audit_trail.backfill_local_sources import derive_asset_class


def test_row_asset_class_honored_for_amzn():
    # Source row says EQUITY → honored even though AMZN was previously
    # missing from the hard-coded allowlist.
    assert derive_asset_class("AMZN", row_asset_class="EQUITY") == "EQUITY"


def test_symbol_fallback_amzn_now_equity():
    # No row asset_class → symbol-based derivation must now classify AMZN
    # as EQUITY via the imported EQUITY_SYMBOLS allowlist.
    assert derive_asset_class("AMZN") == "EQUITY"
    assert derive_asset_class("GOOGL") == "EQUITY"
    assert derive_asset_class("META") == "EQUITY"
    assert derive_asset_class("AMD") == "EQUITY"


def test_row_asset_class_honored_for_crypto():
    assert derive_asset_class("BTCUSDT", row_asset_class="CRYPTO") == "CRYPTO"


def test_symbol_fallback_crypto_still_works():
    assert derive_asset_class("BTCUSDT") == "CRYPTO"
    assert derive_asset_class("ETHUSDT") == "CRYPTO"


def test_unknown_row_asset_class_falls_through():
    # Empty / UNKNOWN / None / "null" should NOT short-circuit — must fall
    # back to symbol-based derivation.
    assert derive_asset_class("AMZN", row_asset_class="") == "EQUITY"
    assert derive_asset_class("AMZN", row_asset_class="UNKNOWN") == "EQUITY"
    assert derive_asset_class("AMZN", row_asset_class=None) == "EQUITY"
    assert derive_asset_class("AMZN", row_asset_class="null") == "EQUITY"


def test_row_asset_class_normalized_uppercase():
    # Source row may use lowercase — derive must normalize.
    assert derive_asset_class("AMZN", row_asset_class="equity") == "EQUITY"
    assert derive_asset_class("BTCUSDT", row_asset_class=" crypto ") == "CRYPTO"


def test_truly_unknown_symbol_returns_unknown():
    assert derive_asset_class("ZZZZZZ") == "UNKNOWN"


def test_row_asset_class_overrides_symbol_derivation():
    # If source row explicitly tags an outcome as BOND but symbol would
    # otherwise resolve to CRYPTO, the row wins. This is the central
    # behavior change of this P0 fix.
    assert derive_asset_class("BTCUSDT", row_asset_class="BOND") == "BOND"


# ── 2026-12-06: a stray CRYPTO tag must never out-vote the symbol ───────────
# 156 rows in at_signal_outcomes carried asset_class='CRYPTO' on an ETF / bond
# ETF / futures / forex symbol because the upstream label was honored verbatim.
# Every one of them inflated the CRYPTO book's win-rate.


def test_crypto_tag_on_etf_symbol_is_corrected():
    assert derive_asset_class("GLD", row_asset_class="CRYPTO") == "ETF"
    assert derive_asset_class("VTI", row_asset_class="CRYPTO") == "ETF"
    assert derive_asset_class("SMH", row_asset_class="CRYPTO") == "ETF"
    assert derive_asset_class("ARKK", row_asset_class="CRYPTO") == "ETF"
    assert derive_asset_class("XLV", row_asset_class="CRYPTO") == "ETF"


def test_crypto_tag_on_bond_etf_symbol_is_corrected():
    assert derive_asset_class("IEF", row_asset_class="CRYPTO") == "BOND"
    assert derive_asset_class("TLT", row_asset_class="CRYPTO") == "BOND"
    assert derive_asset_class("AGG", row_asset_class="CRYPTO") == "BOND"
    assert derive_asset_class("JNK", row_asset_class="CRYPTO") == "BOND"


def test_crypto_tag_on_futures_symbol_is_corrected():
    assert derive_asset_class("ES=F", row_asset_class="CRYPTO") == "FUTURES"
    assert derive_asset_class("NQ=F", row_asset_class="CRYPTO") == "FUTURES"
    assert derive_asset_class("ZW=F", row_asset_class="CRYPTO") == "FUTURES"


def test_crypto_tag_on_forex_symbol_is_corrected():
    assert derive_asset_class("NZDUSD=X", row_asset_class="CRYPTO") == "FOREX"
    assert derive_asset_class("CADJPY=X", row_asset_class="CRYPTO") == "FOREX"


def test_crypto_tag_on_equity_symbol_is_corrected():
    assert derive_asset_class("META", row_asset_class="CRYPTO") == "EQUITY"
    assert derive_asset_class("GOOGL", row_asset_class="CRYPTO") == "EQUITY"


def test_genuine_crypto_keeps_its_crypto_label():
    # The correction must not touch real crypto: labelled and unlabelled.
    assert derive_asset_class("BTCUSDT", row_asset_class="CRYPTO") == "CRYPTO"
    assert derive_asset_class("ETH-USD", row_asset_class="CRYPTO") == "CRYPTO"
    assert derive_asset_class("ADA-USD", row_asset_class="CRYPTO") == "CRYPTO"


def test_bare_crypto_code_with_crypto_label_unchanged():
    # Bare codes (ADA/SOL) are "unknown" to the canonical symbol classifier,
    # so a CRYPTO label on them is still the best evidence available.
    assert derive_asset_class("ADA", row_asset_class="CRYPTO") == "CRYPTO"
    assert derive_asset_class("SOL", row_asset_class="CRYPTO") == "CRYPTO"


def test_non_crypto_label_still_honored_unchanged():
    # The fix is a CRYPTO-only veto; other upstream labels keep their existing
    # precedence (even when the symbol suggests a different non-crypto class).
    assert derive_asset_class("IEF", row_asset_class="ETF") == "ETF"
    assert derive_asset_class("BTCUSDT", row_asset_class="BOND") == "BOND"
