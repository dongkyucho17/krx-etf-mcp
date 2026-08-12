"""MCP server exposing KRX ETF data from Korea's public data portal."""

from __future__ import annotations

import datetime as dt
from typing import Any

try:  # mcp >= 2.0
    from mcp.server import MCPServer as _Server
except ImportError:  # mcp 1.x, where the same decorator API is called FastMCP
    from mcp.server.fastmcp import FastMCP as _Server

from . import __version__, categories
from .categories import classify
from .client import KrxEtfClient
from .dates import fmt as _fmt
from .dates import months_before, to_date as _to_date
from .returns import (
    RETURN_DISCLAIMER,
    compute_period_returns,
    matches,
    normalise_row,
    slim,
)

mcp = _Server("krx-etf")

_client: KrxEtfClient | None = None

SOURCE = {
    "provider": "공공데이터포털 (data.go.kr)",
    "service": "금융위원회_증권상품시세정보 / getETFPriceInfo",
    "originator": "한국거래소 (KRX)",
    "update_frequency": "daily, published with roughly a one-day lag",
}

SEARCH_FIELDS = (
    "code", "isin", "name", "base_date", "close", "change", "change_pct",
    "volume", "market_cap", "nav", "index_name",
    "asset_class", "region", "strategies",
    "region_inferred", "asset_class_inferred",
)
RANK_FIELDS = (
    "code", "name", "start_close", "end_close", "return_pct",
    "market_cap", "volume", "nav", "index_name",
    "asset_class", "region", "strategies",
)


def get_client() -> KrxEtfClient:
    """Build the client lazily so a missing key surfaces per call, not at boot."""
    global _client
    if _client is None:
        _client = KrxEtfClient()
    return _client


def _error(exc: Exception) -> dict[str, Any]:
    return {"ok": False, "error": type(exc).__name__, "message": str(exc)}


@mcp.tool()
async def latest_trading_day(on_or_before: str | None = None) -> dict[str, Any]:
    """Resolve the most recent date that actually has ETF data.

    The portal publishes with a lag, so "today" is often empty. Call this
    before assuming any date is usable.

    Args:
        on_or_before: YYYYMMDD to search back from. Defaults to today.
    """
    try:
        client = get_client()
        resolved = await client.resolve_trading_day(on_or_before)
        requested = _fmt(_to_date(on_or_before)) if on_or_before else _fmt(dt.date.today())
        return {
            "ok": True,
            "requested_date": requested,
            "resolved_date": resolved,
            "lag_days": (_to_date(requested) - _to_date(resolved)).days,
            "source": SOURCE,
        }
    except Exception as exc:  # noqa: BLE001 - tool boundary
        return _error(exc)


@mcp.tool()
async def search_etf(
    query: str = "",
    asset_class: str | None = None,
    region: str | None = None,
    strategy: str | None = None,
    exclude: str | None = None,
    min_market_cap: float | None = None,
    min_volume: float | None = None,
    base_date: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """Find ETFs by name fragment and/or classification, with the latest quote.

    Filters combine with AND. Classification is derived from the product name
    (see `list_filters`) because the upstream feed has no category field.

    Args:
        query: Substring of the ETF name, or an exact 6-digit ticker.
        asset_class: e.g. 채권혼합, 채권, 주식, 원자재, 부동산, 통화, 멀티에셋.
        region: e.g. 국내, 미국, 중국, 일본, 인도, 유럽, 신흥국, 글로벌.
        strategy: e.g. 커버드콜, 레버리지, 인버스, 액티브, 배당, 환헤지, TR.
        exclude: Drop results whose name contains this substring.
        min_market_cap: Minimum market cap in KRW.
        min_volume: Minimum share volume on the base date.
        base_date: YYYYMMDD; resolved backwards to a day with data.
        limit: Max rows to return, ranked by market cap.
    """
    try:
        client = get_client()
        resolved = await client.resolve_trading_day(base_date)
        rows = await client.fetch_day(resolved)
        records = [normalise_row(row) for row in rows]
        hits = [
            r
            for r in records
            if matches(
                r,
                query=query or None,
                asset_class=asset_class,
                region=region,
                strategy=strategy,
                exclude=exclude,
                min_market_cap=min_market_cap,
                min_volume=min_volume,
            )
        ]
        hits.sort(key=lambda r: r.get("market_cap") or 0, reverse=True)
        return {
            "ok": True,
            "base_date": resolved,
            "universe_size": len(records),
            "match_count": len(hits),
            "returned": min(len(hits), limit),
            "results": [slim(r, SEARCH_FIELDS) for r in hits[:limit]],
            "classification_note": (
                "asset_class/region/strategies are inferred from the product name, "
                "not an official KRX classification. Check matched_keywords via "
                "`explain_classification` when a verdict looks wrong."
            ),
            "source": SOURCE,
        }
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


@mcp.tool()
async def get_etf_quote(code: str, base_date: str | None = None) -> dict[str, Any]:
    """Full one-day quote for a single ETF ticker.

    Args:
        code: 6-digit short code, e.g. "069500".
        base_date: YYYYMMDD; resolved backwards to a day with data.
    """
    try:
        client = get_client()
        resolved = await client.resolve_trading_day(base_date)
        rows = await client.fetch_day(resolved)
        for row in rows:
            if str(row.get("srtnCd", "")).strip() == code.strip():
                return {"ok": True, "base_date": resolved, "quote": normalise_row(row), "source": SOURCE}
        return {
            "ok": False,
            "error": "NotFound",
            "message": f"No ETF with code {code} on {resolved}.",
            "base_date": resolved,
        }
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


@mcp.tool()
async def get_etf_history(
    code: str,
    start_date: str | None = None,
    end_date: str | None = None,
    months: int = 3,
) -> dict[str, Any]:
    """Daily closing-price history for one ETF.

    Args:
        code: 6-digit short code.
        start_date: YYYYMMDD. Defaults to `months` before the end date.
        end_date: YYYYMMDD. Defaults to the latest day with data.
        months: Lookback used when start_date is omitted.
    """
    try:
        client = get_client()
        end = await client.resolve_trading_day(end_date)
        start = start_date or _fmt(months_before(_to_date(end), months))
        rows = await client.fetch_history(code, start, end)
        if not rows:
            return {
                "ok": False,
                "error": "NotFound",
                "message": f"No rows for {code} between {start} and {end}.",
            }
        series = [normalise_row(row) for row in rows]
        first, last = series[0], series[-1]
        change = None
        if first["close"] and last["close"] is not None:
            change = round((last["close"] / first["close"] - 1) * 100, 2)
        return {
            "ok": True,
            "code": code,
            "name": last["name"],
            "start_date": first["base_date"],
            "end_date": last["base_date"],
            "trading_days": len(series),
            "period_return_pct": change,
            "return_disclaimer": RETURN_DISCLAIMER,
            "series": [
                slim(r, ("base_date", "close", "change_pct", "volume", "nav", "market_cap"))
                for r in series
            ],
            "source": SOURCE,
        }
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


@mcp.tool()
async def rank_etf_return(
    months: int = 3,
    top: int = 10,
    query: str = "",
    asset_class: str | None = None,
    region: str | None = None,
    strategy: str | None = None,
    exclude: str | None = None,
    min_market_cap: float | None = None,
    min_volume: float | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    worst: bool = False,
) -> dict[str, Any]:
    """Rank ETFs by price return over a period, within an optional filter set.

    Both endpoints are resolved to days that actually have data, then joined by
    ticker. ETFs missing a price at either end are reported separately in
    `excluded` rather than dropped silently.

    Args:
        months: Lookback when start_date is omitted.
        top: How many rows to return.
        query: Name substring filter, e.g. "채권혼합".
        asset_class: Classification filter, e.g. 채권혼합.
        region: Classification filter, e.g. 미국.
        strategy: Classification filter, e.g. 커버드콜.
        exclude: Drop names containing this substring.
        min_market_cap: Minimum market cap in KRW, to skip illiquid tickers.
        min_volume: Minimum share volume on the end date.
        start_date: YYYYMMDD override for the period start.
        end_date: YYYYMMDD override for the period end.
        worst: Rank ascending (biggest losers first) instead of descending.
    """
    try:
        client = get_client()
        end = await client.resolve_trading_day(end_date)
        start_target = start_date or _fmt(months_before(_to_date(end), months))
        start = await client.resolve_trading_day(start_target)
        if start == end:
            return {
                "ok": False,
                "error": "EmptyPeriod",
                "message": f"Start and end resolved to the same day ({end}).",
            }

        end_rows = await client.fetch_day(end)
        start_rows = await client.fetch_day(start)
        ranked, excluded = compute_period_returns(start_rows, end_rows)

        filters = dict(
            query=query or None,
            asset_class=asset_class,
            region=region,
            strategy=strategy,
            exclude=exclude,
            min_market_cap=min_market_cap,
            min_volume=min_volume,
        )
        selected = [r for r in ranked if matches(r, **filters)]

        # Report only the exclusions that fall inside the same filter, so a
        # "채권혼합" ranking does not list every unrelated new listing. Price
        # filters cannot apply here -- these rows have no usable price.
        name_filters = {
            k: v for k, v in filters.items()
            if k in ("query", "asset_class", "region", "strategy", "exclude")
        }
        relevant_exclusions = [
            e
            for e in excluded
            if matches({"name": e["name"], "code": e["code"],
                        **classify(e["name"]).as_dict()}, **name_filters)
        ]

        if worst:
            selected = list(reversed(selected))

        positive = sum(1 for r in selected if r["return_pct"] > 0)
        return {
            "ok": True,
            "start_date": start,
            "end_date": end,
            "requested_start": start_target,
            "candidates": len(selected),
            "positive_count": positive,
            "negative_count": len(selected) - positive,
            "returned": min(len(selected), top),
            "ranking": [
                {"rank": i, **slim(r, RANK_FIELDS)}
                for i, r in enumerate(selected[:top], start=1)
            ],
            "excluded_count": len(relevant_exclusions),
            "excluded": relevant_exclusions[:50],
            "return_disclaimer": RETURN_DISCLAIMER,
            "source": SOURCE,
        }
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


@mcp.tool()
async def compare_etf(
    codes: list[str],
    months: int = 3,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Compare price returns of specific ETFs over one shared period.

    Args:
        codes: 6-digit short codes to compare.
        months: Lookback when start_date is omitted.
        start_date: YYYYMMDD override for the period start.
        end_date: YYYYMMDD override for the period end.
    """
    try:
        client = get_client()
        end = await client.resolve_trading_day(end_date)
        start_target = start_date or _fmt(months_before(_to_date(end), months))
        start = await client.resolve_trading_day(start_target)

        end_rows = await client.fetch_day(end)
        start_rows = await client.fetch_day(start)
        ranked, excluded = compute_period_returns(start_rows, end_rows)

        wanted = {c.strip() for c in codes}
        found = {r["code"]: r for r in ranked}
        results = [
            {"rank": i, **slim(found[c], RANK_FIELDS)}
            for i, c in enumerate(
                sorted(
                    (c for c in wanted if c in found),
                    key=lambda c: found[c]["return_pct"],
                    reverse=True,
                ),
                start=1,
            )
        ]
        problems = [e for e in excluded if e["code"] in wanted]
        missing = sorted(wanted - set(found) - {e["code"] for e in problems})
        return {
            "ok": True,
            "start_date": start,
            "end_date": end,
            "comparison": results,
            "excluded": problems,
            "not_found": missing,
            "return_disclaimer": RETURN_DISCLAIMER,
            "source": SOURCE,
        }
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


@mcp.tool()
def list_filters() -> dict[str, Any]:
    """List the classification values accepted by the filter arguments."""
    return {
        "ok": True,
        "asset_class": list(categories.asset_classes()),
        "region": list(categories.regions()),
        "strategy": list(categories.strategies()),
        "note": (
            "Derived from product names, not an official KRX taxonomy. "
            "First matching rule wins for asset_class and region; strategies are additive."
        ),
    }


@mcp.tool()
def explain_classification(name: str) -> dict[str, Any]:
    """Show which keywords drove the classification of an ETF name.

    Use this to audit a filter result that looks wrong.

    Args:
        name: The ETF product name, e.g. "KODEX 삼성전자채권혼합".
    """
    return {"ok": True, "name": name, **categories.classify(name).as_dict()}


@mcp.tool()
def server_info() -> dict[str, Any]:
    """Version, data source, and known limitations of this server."""
    return {
        "ok": True,
        "name": "krx-etf-mcp",
        "version": __version__,
        "source": SOURCE,
        "limitations": [
            RETURN_DISCLAIMER,
            "Asset class, region and strategy are inferred from product names.",
            "ETF only. ETN and ELW are out of scope.",
            "Data is published with a lag; dates resolve backwards to the last day with rows.",
            "The upstream service is rate limited (30 TPS) and daily call quotas depend on your data.go.kr account tier.",
        ],
    }


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
