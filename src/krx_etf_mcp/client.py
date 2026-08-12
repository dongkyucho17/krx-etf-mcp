"""data.go.kr `GetSecuritiesProductInfoService` client (ETF operation only).

Notes that cost real debugging time and are encoded here on purpose:

* The service key MUST be URL-encoded and spliced into the query string by
  hand. Letting httpx encode it via ``params=`` yields
  ``NO_MANDATORY_REQUEST_PARAMETERS_ERROR``.
* ``resultType=json`` is required; the XML branch is less consistent.
* Data lands roughly a day late, so "today" frequently returns
  ``totalCount: 0``. Every date must be resolved to a day that actually has
  rows -- see :meth:`KrxEtfClient.resolve_trading_day`.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import os
import urllib.parse
from typing import Any, Iterable

import httpx

from .dates import fmt as _fmt
from .dates import next_day, to_date as _to_date

# httpx logs every request line at INFO, and our service key lives *inside*
# the URL (it cannot be moved to a header -- see _build_url). Left alone, the
# key ends up in whatever log the host agent collects. Silence the request
# logger; failures still surface as exceptions, redacted by _redact().
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

BASE_URL = "https://apis.data.go.kr/1160100/service/GetSecuritiesProductInfoService"
ETF_OPERATION = "getETFPriceInfo"

#: The API caps a page at 1000 rows; the full ETF universe is ~1200 rows.
PAGE_SIZE = 1000
#: Guard against a paging bug turning into an unbounded request loop.
MAX_PAGES = 20
#: Calendar days to walk back before giving up on finding a day with data.
MAX_LOOKBACK_DAYS = 14

ENV_KEYS = ("DATA_GO_KR_API_KEY", "KRX_ETF_API_KEY")


class ApiError(RuntimeError):
    """The upstream API answered, but not with usable data."""


class MissingKeyError(ApiError):
    """No service key was configured."""


class NoDataError(ApiError):
    """No trading day with data was found in the lookback window."""


def _normalise_key(raw: str | None) -> str:
    """Return the key in the URL-encoded form the API expects.

    data.go.kr hands out both an "encoding" and a "decoding" key. A decoded
    key contains ``+`` / ``/`` / ``=`` and must be percent-encoded; an already
    encoded one contains ``%`` and must be left alone (double-encoding fails).
    """
    if raw is None or not raw.strip():
        raise MissingKeyError(
            "No service key. Set DATA_GO_KR_API_KEY (or KRX_ETF_API_KEY) to the "
            "key issued for 금융위원회_증권상품시세정보 at "
            "https://www.data.go.kr/data/15094775/openapi.do"
        )
    raw = raw.strip()
    return raw if "%" in raw else urllib.parse.quote(raw, safe="")


class KrxEtfClient:
    """Async client with an in-process cache of daily snapshots."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout: float = 30.0,
        max_retries: int = 3,
        cache_size: int = 12,
    ) -> None:
        if api_key is None:
            api_key = next((os.getenv(k) for k in ENV_KEYS if os.getenv(k)), None)
        self._key = _normalise_key(api_key)
        self._timeout = timeout
        self._max_retries = max_retries
        self._cache_size = cache_size
        self._day_cache: dict[str, list[dict[str, Any]]] = {}
        self._resolved_days: dict[str, str] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ HTTP

    def _redact(self, text: str) -> str:
        """Strip the service key out of anything that may reach a log or a caller.

        httpx exception messages embed the failing URL, which carries the key.
        """
        return str(text).replace(self._key, "***").replace(
            urllib.parse.unquote(self._key), "***"
        )

    def _build_url(self, operation: str, params: dict[str, Any]) -> str:
        query = "&".join(
            f"{key}={urllib.parse.quote(str(value), safe='')}"
            for key, value in params.items()
            if value is not None and value != ""
        )
        # serviceKey is spliced in pre-encoded; see module docstring.
        return f"{BASE_URL}/{operation}?serviceKey={self._key}&{query}"

    async def _call(self, operation: str, **params: Any) -> dict[str, Any]:
        payload = {"resultType": "json", "numOfRows": PAGE_SIZE, "pageNo": 1}
        payload.update(params)
        url = self._build_url(operation, payload)

        last_error: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.get(url)
                response.raise_for_status()
                return self._parse(response.text)
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt < self._max_retries - 1:
                    await asyncio.sleep(1.0 * (attempt + 1))
        raise ApiError(
            self._redact(f"Request to {operation} failed: {last_error}")
        ) from None  # `from None`: the original traceback still holds the URL.

    @staticmethod
    def _parse(text: str) -> dict[str, Any]:
        stripped = text.lstrip()
        if stripped.startswith("<"):
            # data.go.kr reports auth/quota problems as an XML envelope even
            # when resultType=json was requested.
            raise ApiError(f"API returned an error envelope instead of JSON: {stripped[:400]}")
        data = json.loads(text)
        header = data.get("response", {}).get("header", {})
        code = header.get("resultCode")
        if code not in (None, "00"):
            raise ApiError(f"API error {code}: {header.get('resultMsg')}")
        return data

    @staticmethod
    def _items(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
        body = payload.get("response", {}).get("body", {}) or {}
        items = (body.get("items") or {}).get("item") or []
        if isinstance(items, dict):  # single-row responses are not wrapped
            items = [items]
        try:
            total = int(body.get("totalCount") or 0)
        except (TypeError, ValueError):
            total = len(items)
        return items, total

    # ------------------------------------------------------------------ dates

    async def has_data(self, base_date: str) -> bool:
        payload = await self._call(ETF_OPERATION, basDt=base_date, numOfRows=1)
        _, total = self._items(payload)
        return total > 0

    async def resolve_trading_day(
        self, on_or_before: str | dt.date | None = None, *, lookback: int = MAX_LOOKBACK_DAYS
    ) -> str:
        """Walk backwards to the newest date at or before ``on_or_before`` that has rows.

        This covers weekends, holidays *and* the publication lag, which no
        calendar alone can predict.
        """
        target = _to_date(on_or_before) if on_or_before else dt.date.today()
        cache_key = _fmt(target)
        if cache_key in self._resolved_days:
            return self._resolved_days[cache_key]

        cursor = target
        for _ in range(lookback + 1):
            candidate = _fmt(cursor)
            if candidate in self._day_cache and self._day_cache[candidate]:
                self._resolved_days[cache_key] = candidate
                return candidate
            if await self.has_data(candidate):
                self._resolved_days[cache_key] = candidate
                return candidate
            cursor -= dt.timedelta(days=1)
        raise NoDataError(
            f"No ETF data on or before {cache_key} within {lookback} days. "
            "The portal usually publishes with a one-day lag."
        )

    # ------------------------------------------------------------------ fetch

    async def fetch_day(self, base_date: str | dt.date) -> list[dict[str, Any]]:
        """Every ETF row for one base date, paged and cached."""
        key = _fmt(_to_date(base_date))
        if key in self._day_cache:
            return self._day_cache[key]

        async with self._lock:
            if key in self._day_cache:  # filled while we waited
                return self._day_cache[key]

            rows: list[dict[str, Any]] = []
            for page in range(1, MAX_PAGES + 1):
                payload = await self._call(
                    ETF_OPERATION, basDt=key, numOfRows=PAGE_SIZE, pageNo=page
                )
                items, total = self._items(payload)
                rows.extend(items)
                if not items or len(rows) >= total:
                    break
            self._remember(key, rows)
            return rows

    async def fetch_history(
        self, code: str, begin_date: str | dt.date, end_date: str | dt.date
    ) -> list[dict[str, Any]]:
        """Daily rows for one ETF over a date range, oldest first."""
        begin = _fmt(_to_date(begin_date))
        # endBasDt is exclusive upstream; shift by a day so the caller's end
        # date is actually included. See dates.next_day.
        end_exclusive = next_day(end_date)
        rows: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            payload = await self._call(
                ETF_OPERATION,
                likeSrtnCd=code,
                beginBasDt=begin,
                endBasDt=end_exclusive,
                numOfRows=PAGE_SIZE,
                pageNo=page,
            )
            items, total = self._items(payload)
            rows.extend(items)
            if not items or len(rows) >= total:
                break
        # likeSrtnCd is a contains-match; keep only the exact ticker.
        rows = [r for r in rows if str(r.get("srtnCd", "")).strip() == str(code).strip()]
        rows.sort(key=lambda r: str(r.get("basDt", "")))
        return rows

    def _remember(self, key: str, rows: list[dict[str, Any]]) -> None:
        self._day_cache[key] = rows
        while len(self._day_cache) > self._cache_size:
            self._day_cache.pop(next(iter(self._day_cache)))

    def cached_days(self) -> Iterable[str]:
        return tuple(self._day_cache)
