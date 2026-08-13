"""Lookup-side behaviour: issuer, NAV premium, sorting, name resolution."""

import unittest

from krx_etf_mcp.categories import issuer, resolve_issuer
from krx_etf_mcp.returns import (
    find_records,
    matches,
    nav_premium,
    normalise_row,
    sort_records,
)


def row(code, name, close="10000", nav="10000", cap="1000000000", vol="1000"):
    return {
        "srtnCd": code,
        "isinCd": f"KR7{code}00",
        "itmsNm": name,
        "basDt": "20260811",
        "clpr": close,
        "nav": nav,
        "mrktTotAmt": cap,
        "trqu": vol,
    }


class TestIssuer(unittest.TestCase):
    def test_brand_prefix(self):
        cases = {
            "KODEX 200": "KODEX",
            "TIGER 미국나스닥100": "TIGER",
            "RISE 삼성그룹Top3채권혼합": "RISE",
            "1Q 코스닥150채권혼합50액티브": "1Q",
            "에셋플러스 글로벌플랫폼액티브": "에셋플러스",
            "KoAct 미국나스닥채권혼합50액티브": "KoAct",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(issuer(name), expected)

    def test_blank_name(self):
        self.assertEqual(issuer(""), "")
        self.assertEqual(issuer("   "), "")

    def test_legacy_brand_names_resolve(self):
        # Someone reading a 2023 article will type the old name.
        self.assertEqual(resolve_issuer("KBSTAR"), "RISE")
        self.assertEqual(resolve_issuer("kbstar"), "RISE")
        self.assertEqual(resolve_issuer("ARIRANG"), "PLUS")
        self.assertEqual(resolve_issuer("KINDEX"), "ACE")

    def test_current_names_pass_through(self):
        self.assertEqual(resolve_issuer("KODEX"), "KODEX")

    def test_filter_matches_case_insensitively(self):
        record = normalise_row(row("069500", "KODEX 200"))
        self.assertTrue(matches(record, issuer_name="kodex"))
        self.assertFalse(matches(record, issuer_name="TIGER"))

    def test_filter_accepts_legacy_name(self):
        record = normalise_row(row("148020", "RISE 200"))
        self.assertTrue(matches(record, issuer_name="KBSTAR"))


class TestNavPremium(unittest.TestCase):
    def test_premium_and_discount(self):
        self.assertEqual(nav_premium(99265.0, 99224.15), 0.041)
        self.assertEqual(nav_premium(9900.0, 10000.0), -1.0)

    def test_missing_inputs_are_none_not_zero(self):
        # Zero would read as "trades exactly at NAV", which is a real state.
        self.assertIsNone(nav_premium(None, 10000.0))
        self.assertIsNone(nav_premium(10000.0, None))
        self.assertIsNone(nav_premium(10000.0, 0.0))

    def test_present_on_normalised_record(self):
        record = normalise_row(row("069500", "KODEX 200", close="99265", nav="99224.15"))
        self.assertEqual(record["nav_premium_pct"], 0.041)
        self.assertEqual(record["issuer"], "KODEX")


class TestSorting(unittest.TestCase):
    def setUp(self):
        self.records = [
            normalise_row(row("111", "KODEX A", cap="300", vol="10")),
            normalise_row(row("222", "TIGER B", cap="100", vol="30")),
            normalise_row(row("333", "RISE C", cap="200", vol="20")),
        ]

    def test_descending_default(self):
        order = [r["code"] for r in sort_records(self.records)]
        self.assertEqual(order, ["111", "333", "222"])

    def test_ascending(self):
        order = [r["code"] for r in sort_records(self.records, descending=False)]
        self.assertEqual(order, ["222", "333", "111"])

    def test_alternate_field(self):
        order = [r["code"] for r in sort_records(self.records, sort_by="volume")]
        self.assertEqual(order, ["222", "333", "111"])

    def test_by_name_is_lexical(self):
        order = [r["code"] for r in sort_records(self.records, sort_by="name", descending=False)]
        self.assertEqual(order, ["111", "333", "222"])  # KODEX, RISE, TIGER

    def test_missing_values_sort_last_in_both_directions(self):
        blank = normalise_row(row("999", "WON Z", cap="", vol=""))
        for descending in (True, False):
            with self.subTest(descending=descending):
                order = [r["code"] for r in sort_records(self.records + [blank],
                                                         descending=descending)]
                self.assertEqual(order[-1], "999", "absent is not the same as zero")

    def test_unknown_field_rejected(self):
        with self.assertRaises(ValueError):
            sort_records(self.records, sort_by="expense_ratio")


class TestFindRecords(unittest.TestCase):
    def setUp(self):
        self.records = [
            normalise_row(row("069500", "KODEX 200", cap="300")),
            normalise_row(row("091160", "KODEX 반도체", cap="200")),
            normalise_row(row("494310", "KODEX 반도체레버리지", cap="100")),
        ]

    def test_by_code(self):
        found, _ = find_records(self.records, "069500")
        self.assertEqual(found["name"], "KODEX 200")

    def test_by_isin(self):
        found, _ = find_records(self.records, "KR706950000")
        self.assertEqual(found["code"], "069500")

    def test_by_exact_name(self):
        found, _ = find_records(self.records, "KODEX 반도체")
        self.assertEqual(found["code"], "091160")

    def test_exact_name_beats_partial(self):
        # "KODEX 반도체" is also a prefix of "KODEX 반도체레버리지"; the exact
        # product must win rather than the match being called ambiguous.
        found, candidates = find_records(self.records, "KODEX 반도체")
        self.assertIsNotNone(found)
        self.assertEqual(found["code"], "091160")

    def test_unique_partial_resolves(self):
        found, _ = find_records(self.records, "레버리지")
        self.assertEqual(found["code"], "494310")

    def test_ambiguous_partial_returns_candidates(self):
        found, candidates = find_records(self.records, "KODEX")
        self.assertIsNone(found)
        self.assertEqual(len(candidates), 3)
        self.assertEqual(candidates[0]["code"], "069500", "candidates sorted by market cap")

    def test_no_match(self):
        found, candidates = find_records(self.records, "존재하지않는이름")
        self.assertIsNone(found)
        self.assertEqual(candidates, [])

    def test_blank_query(self):
        found, candidates = find_records(self.records, "  ")
        self.assertIsNone(found)
        self.assertEqual(candidates, [])


class TestIndexFilter(unittest.TestCase):
    def test_exact_index_match(self):
        record = normalise_row({**row("069500", "KODEX 200"), "bssIdxIdxNm": "코스피 200"})
        self.assertTrue(matches(record, index_name="코스피 200"))
        self.assertFalse(matches(record, index_name="코스피 200 선물지수"))


if __name__ == "__main__":
    unittest.main()
