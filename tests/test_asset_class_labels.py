import unittest

from alpha_engine.asset_class_labels import (
    BOARD_CLASSES,
    normalize,
    is_meme,
    is_penny_stock,
)


class AssetClassLabelsNormalizeTest(unittest.TestCase):
    def test_meme_aliases_to_memecoin(self):
        for alias in ("MEMECOIN", "meme_coin", "MEME_COINS",
                      "MEMECOIN_CRYPTO", "Meme", "meme"):
            self.assertEqual(normalize(alias), "MEMECOIN", alias)

    def test_penny_aliases_to_penny_stock(self):
        for alias in ("PENNY", "pennystock", "CHEAP_STOCK", "cheap_stocks",
                      "PENNY_STOCKS", "PENNYSTOCKS", "CheapStock"):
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

    def test_helpers(self):
        self.assertTrue(is_meme("MEMECOIN"))
        self.assertTrue(is_meme("MEME"))
        self.assertFalse(is_meme("CHEAP_STOCK"))
        self.assertTrue(is_penny_stock("PENNY"))
        self.assertFalse(is_penny_stock("MEMECOIN"))


if __name__ == "__main__":
    unittest.main()
