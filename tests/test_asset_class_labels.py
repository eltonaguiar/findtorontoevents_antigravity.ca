"""Canonical asset-class labels (#2398, 2026-12-16).

Before this fix, two modules asserted opposite canonical names for the same
class: ``tools/asset_class_canon`` said ``MEMECOIN`` (matching the DB enum and
the measured intrabar bucket) while ``alpha_engine/asset_class_labels`` said
``MEME``. Both suites passed because they never touched the same string, so a
class could silently split into two buckets.

``asset_class_labels`` now delegates to ``tools.asset_class_canon``, so there is
one canonical vocabulary. These tests pin ``MEMECOIN`` (not ``MEME``) as the
canonical name and assert the two modules agree on every shared alias.
"""
import unittest

from alpha_engine.asset_class_labels import (
    BOARD_CLASSES,
    normalize,
    is_meme,
    is_penny_stock,
)
from tools.asset_class_canon import canonical_class


class AssetClassLabelsNormalizeTest(unittest.TestCase):
    def test_meme_aliases_to_memecoin(self):
        # Canonical is MEMECOIN (DB enum + intrabar bucket), NOT the board name MEME.
        for alias in ("MEMECOIN", "meme_coin", "MEME_COINS",
                      "MEMECOIN_CRYPTO", "Meme", "meme", "MEME"):
            self.assertEqual(normalize(alias), "MEMECOIN", alias)

    def test_penny_aliases_to_penny_stock(self):
        for alias in ("PENNY", "pennies", "pennystock", "CHEAP_STOCK", "cheap_stocks",
                      "CHEAPSTOCK", "CHEAPSTOCKS", "PENNY_STOCKS", "PENNYSTOCKS", "CheapStock"):
            self.assertEqual(normalize(alias), "PENNY_STOCK", alias)

    def test_identity_for_other_classes(self):
        for cls in ("CRYPTO", "EQUITY", "ETF", "FOREX", "FUTURES",
                    "COMMODITY", "BOND", "MUTUAL_FUND", "INDEX",
                    "SPORTS", "PREDICTION_MARKET", "UNKNOWN"):
            self.assertEqual(normalize(cls), cls)

    def test_case_and_separator_insensitive(self):
        self.assertEqual(normalize(" cheap-stocks "), "PENNY_STOCK")
        self.assertEqual(normalize(" mEmE"), "MEMECOIN")
        self.assertEqual(normalize("penny_stock"), "PENNY_STOCK")

    def test_none_and_empty_default(self):
        self.assertEqual(normalize(None), "UNKNOWN")
        self.assertEqual(normalize(""), "UNKNOWN")
        self.assertEqual(normalize(None, default="UNCLASSIFIED"),
                         "UNCLASSIFIED")

    def test_unknown_passthrough(self):
        self.assertEqual(normalize("MY_NEW_CLASS"), "MY_NEW_CLASS")

    def test_board_classes_include_memecoin_and_penny(self):
        self.assertIn("MEMECOIN", BOARD_CLASSES)
        self.assertIn("PENNY_STOCK", BOARD_CLASSES)
        self.assertNotIn("MEME", BOARD_CLASSES)

    def test_helpers(self):
        self.assertTrue(is_meme("MEMECOIN"))
        self.assertTrue(is_meme("MEME"))          # alias still recognised
        self.assertFalse(is_meme("CHEAP_STOCK"))
        self.assertTrue(is_penny_stock("PENNY"))
        self.assertFalse(is_penny_stock("MEMECOIN"))

    def test_modules_agree_on_every_shared_alias(self):
        # The whole point of #2398: the two normalizers must not disagree.
        aliases = (
            "MEME", "MEMECOIN", "MEME_COIN", "MEME_COINS", "MEMECOIN_CRYPTO",
            "PENNY", "PENNY_STOCK", "PENNY_STOCKS", "PENNYSTOCK",
            "PENNYSTOCKS", "CHEAP_STOCK", "CHEAP_STOCKS",
            "CRYPTO", "EQUITY", "STOCK", "STOCKS", "ETF", "ETFS",
            "FOREX", "FX", "FUTURES", "COMMODITY", "COMMODITIES",
            "BOND", "BONDS", "INDEX", "INDICES", "UNKNOWN",
        )
        for alias in aliases:
            self.assertEqual(normalize(alias), canonical_class(alias), alias)


if __name__ == "__main__":
    unittest.main()
