"""Classification rules, pinned against real KRX product names.

Every name below was taken from a live getETFPriceInfo response, so these
double as a regression net for the rule ordering.
"""

import unittest

from krx_etf_mcp.categories import classify


class TestAssetClass(unittest.TestCase):
    def test_bond_mixed_wins_over_bond(self):
        # The ordering bug this guards against: "채권혼합" contains "채권",
        # so a naive rule set files every bond-mixed fund under 채권.
        for name in (
            "KODEX 삼성전자채권혼합",
            "PLUS 금채권혼합",
            "TIGER 미국나스닥100채권혼합50",
            "KoAct 미국나스닥채권혼합50액티브",
        ):
            with self.subTest(name=name):
                self.assertEqual(classify(name).asset_class, "채권혼합")

    def test_plain_bond(self):
        for name in (
            "KODEX 종합채권(AA-이상)액티브",
            "TIGER 단기채권액티브",
            "KODEX 단기변동금리부채권액티브",
        ):
            with self.subTest(name=name):
                self.assertEqual(classify(name).asset_class, "채권")

    def test_equity_is_the_default(self):
        result = classify("KODEX 200")
        self.assertEqual(result.asset_class, "주식")
        self.assertTrue(result.asset_class_inferred)

    def test_other_classes(self):
        cases = {
            "TIGER 리츠부동산인프라": "부동산",
            "KODEX 골드선물(H)": "원자재",
            "KODEX 미국달러선물": "통화",
            "KODEX TRF3070": "멀티에셋",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(classify(name).asset_class, expected)


class TestRegion(unittest.TestCase):
    def test_us_from_company_names(self):
        for name in ("ACE 엔비디아채권혼합", "PLUS 애플채권혼합", "TIGER 테슬라채권혼합Fn"):
            with self.subTest(name=name):
                self.assertEqual(classify(name).region, "미국")

    def test_domestic_from_index(self):
        self.assertEqual(classify("RISE 200채권혼합50").region, "국내")

    def test_default_is_flagged(self):
        result = classify("PLUS 스마트베타Quality채권혼합")
        self.assertEqual(result.region, "국내")
        self.assertTrue(result.region_inferred, "a guessed region must be marked as inferred")


class TestStrategies(unittest.TestCase):
    def test_multiple_strategies_stack(self):
        result = classify("PLUS 테슬라위클리커버드콜채권혼합")
        self.assertIn("커버드콜", result.strategies)
        self.assertIn("위클리", result.strategies)

    def test_tr_suffix_does_not_swallow_trf(self):
        self.assertIn("TR", classify("KODEX 미국S&P500TR").strategies)
        self.assertNotIn("TR", classify("KODEX TRF3070").strategies)

    def test_hedge_marker(self):
        self.assertIn("환헤지", classify("KODEX 미국종합채권ESG액티브(H)").strategies)


class TestAuditTrail(unittest.TestCase):
    def test_matched_keywords_are_reported(self):
        result = classify("KODEX 삼성전자채권혼합")
        self.assertIn("채권혼합", result.matched)
        self.assertIn("삼성", result.matched)

    def test_blank_name_is_safe(self):
        result = classify("")
        self.assertEqual(result.asset_class, "주식")
        self.assertEqual(result.strategies, ())


if __name__ == "__main__":
    unittest.main()
