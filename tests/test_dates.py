"""Date arithmetic, including the exclusive-endBasDt workaround."""

import datetime as dt
import unittest

from krx_etf_mcp.dates import fmt, months_before, next_day, to_date


class TestParsing(unittest.TestCase):
    def test_accepts_both_forms(self):
        self.assertEqual(to_date("20260811"), dt.date(2026, 8, 11))
        self.assertEqual(to_date("2026-08-11"), dt.date(2026, 8, 11))

    def test_rejects_garbage(self):
        for bad in ("2026811", "", "hello", "2026-8-1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                to_date(bad)

    def test_round_trip(self):
        self.assertEqual(fmt(to_date("20260811")), "20260811")


class TestMonthsBefore(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(months_before(dt.date(2026, 8, 11), 3), dt.date(2026, 5, 11))

    def test_crosses_year_boundary(self):
        self.assertEqual(months_before(dt.date(2026, 2, 15), 3), dt.date(2025, 11, 15))
        self.assertEqual(months_before(dt.date(2026, 1, 31), 12), dt.date(2025, 1, 31))

    def test_clamps_to_shorter_month(self):
        # 31 May minus 3 months is 28 February, not an invalid 31 February.
        self.assertEqual(months_before(dt.date(2026, 5, 31), 3), dt.date(2026, 2, 28))
        self.assertEqual(months_before(dt.date(2024, 4, 30), 2), dt.date(2024, 2, 29))


class TestNextDay(unittest.TestCase):
    def test_advances_one_day(self):
        # Guards the exclusive endBasDt bug: asking for 20260811 without this
        # shift returns rows only up to 20260810.
        self.assertEqual(next_day("20260811"), "20260812")

    def test_crosses_month_and_year(self):
        self.assertEqual(next_day("20260831"), "20260901")
        self.assertEqual(next_day("20261231"), "20270101")


if __name__ == "__main__":
    unittest.main()
