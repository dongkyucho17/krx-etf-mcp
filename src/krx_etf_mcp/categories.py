"""Classify an ETF from its listed name.

**This is a heuristic, not an official classification.** The upstream API
exposes no asset-class field, so the only signal available is the product
name. Korean ETF names are highly conventional, which makes this workable --
but it will mislabel edge cases, and it cannot see through a name that omits
its own strategy.

Every result therefore carries :attr:`Classification.matched`, listing the
exact keywords that fired, so a caller can audit any single verdict.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Asset class: first rule that matches wins, so order is significant.
# "채권혼합" must precede "채권", otherwise every bond-mixed fund reads as a
# plain bond fund.
ASSET_CLASS_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("채권혼합", ("채권혼합",)),
    (
        "채권",
        (
            "채권", "국채", "통안채", "회사채", "크레딧", "하이일드",
            "물가채", "MMF", "CD금리", "KOFR", "SOFR",
        ),
    ),
    ("멀티에셋", ("TRF", "자산배분", "멀티에셋", "EMP", "밸런스")),
    ("부동산", ("리츠", "부동산", "인프라")),
    (
        "원자재",
        (
            "금현물", "금선물", "은선물", "골드", "실버", "원유", "천연가스",
            "구리", "농산물", "옥수수", "콩", "팔라듐", "백금", "니켈", "커피",
            "원자재", "commodity",
        ),
    ),
    ("통화", ("달러", "엔화", "위안화", "유로화")),
)
DEFAULT_ASSET_CLASS = "주식"

# Region: first match wins. Ticker-style company names are treated as US
# exposure because that is what they are in practice on KRX.
REGION_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "미국",
        (
            "미국", "나스닥", "S&P", "SP500", "다우", "필라델피아", "러셀",
            "테슬라", "애플", "엔비디아", "팔란티어", "아마존", "마이크로소프트",
            "구글", "알파벳", "메타", "브로드컴", "마이크론", "샌디스크",
            "코인베이스", "버크셔", "빅테크", "매그니피센트",
        ),
    ),
    ("중국", ("중국", "차이나", "항셍", "CSI", "심천", "홍콩")),
    ("일본", ("일본", "니케이", "TOPIX", "japan")),
    ("인도", ("인도", "니프티", "NIFTY")),
    ("베트남", ("베트남",)),
    ("유럽", ("유럽", "유로스톡스", "독일", "DAX")),
    ("신흥국", ("신흥국", "이머징", "emerging")),
    ("글로벌", ("글로벌", "선진국", "세계", "MSCI World", "ACWI")),
    (
        "국내",
        (
            "코스피", "코스닥", "KOSPI", "KOSDAQ", "KRX", "K-", "삼성", "현대차",
            "기아", "SK하이닉스", "LG", "포스코", "네이버", "카카오", "셀트리온",
            "한국",
        ),
    ),
)
#: Used when nothing matched. Most unmarked KRX ETFs are domestic, but the
#: guess is flagged rather than asserted.
DEFAULT_REGION = "국내"

# Strategies are additive: an ETF can be active *and* covered-call *and*
# currency-hedged at the same time.
STRATEGY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("커버드콜", ("커버드콜", "covered call")),
    ("레버리지", ("레버리지", "2X", "3X")),
    ("인버스", ("인버스", "선물인버스")),
    ("액티브", ("액티브", "active")),
    ("배당", ("배당", "인컴", "dividend")),
    ("환헤지", ("(H)",)),
    ("위클리", ("위클리", "weekly")),
    ("데일리", ("데일리", "daily")),
    ("월배당", ("월배당",)),
)

# "TR" as a standalone suffix means total return; "TRF" is a fund family and
# must not be swept up by it.
_TR_PATTERN = re.compile(r"TR(?![A-Za-z])")

# Former brand names, kept so a lookup for the old name still resolves.
# Korean ETF brands have been renamed several times (KBSTAR -> RISE and
# ARIRANG -> PLUS in 2024, KINDEX -> ACE in 2022, KOSEF/히어로즈 -> KIWOOM),
# and older write-ups still use the old names.
ISSUER_ALIASES: dict[str, str] = {
    "KBSTAR": "RISE",
    "ARIRANG": "PLUS",
    "KINDEX": "ACE",
    "KOSEF": "KIWOOM",
    "히어로즈": "KIWOOM",
}


def issuer(name: str) -> str:
    """The brand prefix of an ETF name, e.g. "KODEX 200" -> "KODEX".

    Every listed Korean ETF leads with its brand, so the first whitespace
    token identifies the issuer's product line for all 1,163 current listings.
    Deliberately *not* mapped to a management company name: the brand is what
    the data actually contains, and a hard-coded company table would rot every
    time a line is renamed or sold.
    """
    parts = (name or "").strip().split()
    return parts[0] if parts else ""


def resolve_issuer(query: str) -> str:
    """Normalise an issuer query, translating a former brand name."""
    query = (query or "").strip()
    return ISSUER_ALIASES.get(query.upper(), ISSUER_ALIASES.get(query, query))


@dataclass(frozen=True)
class Classification:
    """Name-derived tags for one ETF."""

    asset_class: str
    region: str
    strategies: tuple[str, ...] = ()
    matched: tuple[str, ...] = field(default=())
    #: True when no region keyword fired and the default was assumed.
    region_inferred: bool = False
    #: True when no asset-class keyword fired and the default was assumed.
    asset_class_inferred: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "asset_class": self.asset_class,
            "region": self.region,
            "strategies": list(self.strategies),
            "matched_keywords": list(self.matched),
            "region_inferred": self.region_inferred,
            "asset_class_inferred": self.asset_class_inferred,
        }


def _find(name: str, keywords: tuple[str, ...]) -> str | None:
    lowered = name.lower()
    for keyword in keywords:
        if keyword.lower() in lowered:
            return keyword
    return None


def classify(name: str) -> Classification:
    """Tag an ETF by its listed name."""
    name = (name or "").strip()
    matched: list[str] = []

    asset_class, asset_inferred = DEFAULT_ASSET_CLASS, True
    for label, keywords in ASSET_CLASS_RULES:
        hit = _find(name, keywords)
        if hit:
            asset_class, asset_inferred = label, False
            matched.append(hit)
            break

    region, region_inferred = DEFAULT_REGION, True
    for label, keywords in REGION_RULES:
        hit = _find(name, keywords)
        if hit:
            region, region_inferred = label, False
            matched.append(hit)
            break

    strategies: list[str] = []
    for label, keywords in STRATEGY_RULES:
        hit = _find(name, keywords)
        if hit:
            strategies.append(label)
            matched.append(hit)
    if _TR_PATTERN.search(name):
        strategies.append("TR")
        matched.append("TR")

    return Classification(
        asset_class=asset_class,
        region=region,
        strategies=tuple(strategies),
        matched=tuple(matched),
        region_inferred=region_inferred,
        asset_class_inferred=asset_inferred,
    )


def asset_classes() -> tuple[str, ...]:
    return tuple(label for label, _ in ASSET_CLASS_RULES) + (DEFAULT_ASSET_CLASS,)


def regions() -> tuple[str, ...]:
    return tuple(label for label, _ in REGION_RULES)


def strategies() -> tuple[str, ...]:
    return tuple(label for label, _ in STRATEGY_RULES) + ("TR",)
