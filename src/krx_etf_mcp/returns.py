"""Row normalisation and period-return maths.

Deliberately free of I/O so the arithmetic can be unit-tested without a
service key or a network.

One caveat is structural and is repeated in every payload the server returns:
the upstream feed carries closing prices only, so these are **price returns**.
Distributions are not reinvested, which understates total return -- materially
so for high-distribution products such as covered-call and bond-mixed ETFs.
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from .categories import classify

#: Stated on every return-bearing payload.
RETURN_DISCLAIMER = (
    "Price return only: computed from closing prices, distributions excluded. "
    "Total return is higher for distributing ETFs."
)


def to_float(value: Any) -> float | None:
    """Parse an API numeric field, tolerating '', None, commas and '.71'."""
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text or text in {"-", "N/A"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def normalise_row(row: dict[str, Any]) -> dict[str, Any]:
    """Turn one raw API row into a typed, classified record."""
    name = str(row.get("itmsNm", "")).strip()
    tags = classify(name)
    return {
        "code": str(row.get("srtnCd", "")).strip(),
        "isin": str(row.get("isinCd", "")).strip(),
        "name": name,
        "base_date": str(row.get("basDt", "")).strip(),
        "close": to_float(row.get("clpr")),
        "change": to_float(row.get("vs")),
        "change_pct": to_float(row.get("fltRt")),
        "open": to_float(row.get("mkp")),
        "high": to_float(row.get("hipr")),
        "low": to_float(row.get("lopr")),
        "volume": to_float(row.get("trqu")),
        "trade_value": to_float(row.get("trPrc")),
        "market_cap": to_float(row.get("mrktTotAmt")),
        "nav": to_float(row.get("nav")),
        "net_asset_total": to_float(row.get("nPptTotAmt")),
        "listed_shares": to_float(row.get("stLstgCnt")),
        "index_name": str(row.get("bssIdxIdxNm", "")).strip() or None,
        "index_close": to_float(row.get("bssIdxClpr")),
        **tags.as_dict(),
    }


def matches(
    record: dict[str, Any],
    *,
    query: str | None = None,
    asset_class: str | None = None,
    region: str | None = None,
    strategy: str | None = None,
    exclude: str | None = None,
    min_market_cap: float | None = None,
    min_volume: float | None = None,
) -> bool:
    """Apply the shared filter set used by search and ranking."""
    name = record.get("name", "")
    if query and query.lower() not in name.lower() and query != record.get("code"):
        return False
    if exclude and exclude.lower() in name.lower():
        return False
    if asset_class and record.get("asset_class") != asset_class:
        return False
    if region and record.get("region") != region:
        return False
    if strategy and strategy not in (record.get("strategies") or []):
        return False
    cap = record.get("market_cap")
    if min_market_cap is not None and (cap is None or cap < min_market_cap):
        return False
    vol = record.get("volume")
    if min_volume is not None and (vol is None or vol < min_volume):
        return False
    return True


def compute_period_returns(
    start_rows: Iterable[dict[str, Any]],
    end_rows: Iterable[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Join two daily snapshots by ticker and compute the price return.

    Returns ``(ranked, excluded)``. Anything without a usable price on *both*
    ends lands in ``excluded`` with a reason -- silence here would quietly bias
    a ranking toward whatever happened to have data.
    """
    start_by_code = {
        str(r.get("srtnCd", "")).strip(): r for r in start_rows if r.get("srtnCd")
    }

    ranked: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for raw in end_rows:
        record = normalise_row(raw)
        code = record["code"]
        start_raw = start_by_code.get(code)
        if start_raw is None:
            excluded.append(
                {
                    "code": code,
                    "name": record["name"],
                    "reason": "no_data_at_period_start",
                    "detail": "Listed after the start date, or not traded that day.",
                }
            )
            continue

        start_close = to_float(start_raw.get("clpr"))
        end_close = record["close"]
        if not start_close or end_close is None:
            excluded.append(
                {
                    "code": code,
                    "name": record["name"],
                    "reason": "missing_or_zero_close",
                    "detail": f"start={start_close!r}, end={end_close!r}",
                }
            )
            continue

        record["start_close"] = start_close
        record["end_close"] = end_close
        record["return_pct"] = round((end_close / start_close - 1) * 100, 2)
        ranked.append(record)

    ranked.sort(key=lambda r: r["return_pct"], reverse=True)
    return ranked, excluded


def slim(record: dict[str, Any], fields: Sequence[str]) -> dict[str, Any]:
    """Project a record down to the fields a tool actually promised."""
    return {key: record[key] for key in fields if key in record}
