"""Return arithmetic and filtering. No network, no service key."""

import unittest

from krx_etf_mcp.returns import compute_period_returns, matches, normalise_row, to_float


def row(code, name, close, **extra):
    base = {
        "srtnCd": code,
        "isinCd": f"KR7{code}00",
        "itmsNm": name,
        "basDt": "20260811",
        "clpr": close,
    }
    base.update(extra)
    return base


class TestToFloat(unittest.TestCase):
    def test_parses_api_quirks(self):
        # The feed really does send a bare ".71" for -0.71-style rates and
        # comma-grouped integers for large amounts.
        self.assertEqual(to_float("-.71"), -0.71)
        self.assertEqual(to_float("5,140,149,000,000"), 5140149000000.0)
        self.assertIsNone(to_float(""))
        self.assertIsNone(to_float(None))
        self.assertIsNone(to_float("-"))


class TestPeriodReturns(unittest.TestCase):
    def setUp(self):
        self.start = [
            row("447660", "PLUS 애플채권혼합", "13495"),
            row("448330", "KODEX 삼성전자채권혼합", "17350"),
            row("237440", "TIGER 경기방어채권혼합", "10400"),
        ]
        self.end = [
            row("447660", "PLUS 애플채권혼합", "13690"),
            row("448330", "KODEX 삼성전자채권혼합", "16905"),
            row("237440", "TIGER 경기방어채권혼합", "10400"),
            row("999999", "NEW 신규상장채권혼합", "10100"),
        ]

    def test_known_values(self):
        ranked, _ = compute_period_returns(self.start, self.end)
        by_code = {r["code"]: r["return_pct"] for r in ranked}
        self.assertEqual(by_code["447660"], 1.44)
        self.assertEqual(by_code["448330"], -2.56)
        self.assertEqual(by_code["237440"], 0.0)

    def test_sorted_descending(self):
        ranked, _ = compute_period_returns(self.start, self.end)
        values = [r["return_pct"] for r in ranked]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_new_listing_is_excluded_not_dropped(self):
        # Silently dropping these would bias a ranking toward survivors.
        ranked, excluded = compute_period_returns(self.start, self.end)
        self.assertNotIn("999999", {r["code"] for r in ranked})
        self.assertEqual(len(excluded), 1)
        self.assertEqual(excluded[0]["code"], "999999")
        self.assertEqual(excluded[0]["reason"], "no_data_at_period_start")

    def test_zero_start_price_does_not_divide_by_zero(self):
        ranked, excluded = compute_period_returns(
            [row("111111", "BROKEN", "0")], [row("111111", "BROKEN", "1000")]
        )
        self.assertEqual(ranked, [])
        self.assertEqual(excluded[0]["reason"], "missing_or_zero_close")

    def test_empty_close_is_excluded(self):
        _, excluded = compute_period_returns(
            [row("222222", "HALTED", "1000")], [row("222222", "HALTED", "")]
        )
        self.assertEqual(excluded[0]["reason"], "missing_or_zero_close")


class TestNormalise(unittest.TestCase):
    def test_carries_classification(self):
        record = normalise_row(row("448330", "KODEX 삼성전자채권혼합", "16905", mrktTotAmt="1234"))
        self.assertEqual(record["asset_class"], "채권혼합")
        self.assertEqual(record["close"], 16905.0)
        self.assertEqual(record["market_cap"], 1234.0)


class TestMatches(unittest.TestCase):
    def setUp(self):
        self.record = normalise_row(
            row("448330", "KODEX 삼성전자채권혼합", "16905", mrktTotAmt="1234000000000", trqu="50000")
        )

    def test_filters_combine_with_and(self):
        self.assertTrue(matches(self.record, query="채권혼합", asset_class="채권혼합"))
        self.assertFalse(matches(self.record, query="채권혼합", asset_class="채권"))

    def test_code_lookup(self):
        self.assertTrue(matches(self.record, query="448330"))

    def test_exclude_and_thresholds(self):
        self.assertFalse(matches(self.record, exclude="삼성"))
        self.assertFalse(matches(self.record, min_market_cap=9e18))
        self.assertTrue(matches(self.record, min_volume=1000))

    def test_missing_metric_fails_threshold_rather_than_passing(self):
        blank = normalise_row(row("000001", "NO CAP", "100"))
        self.assertFalse(matches(blank, min_market_cap=1))


if __name__ == "__main__":
    unittest.main()
