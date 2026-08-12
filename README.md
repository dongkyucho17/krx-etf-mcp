# krx-etf-mcp

An [MCP](https://modelcontextprotocol.io) server for **Korean (KRX) ETF market data** — search
by name or category, pull daily quotes and history, and rank ETFs by return over a period.

**Data source:** [공공데이터포털](https://www.data.go.kr) (data.go.kr), service
*금융위원회_증권상품시세정보* (`GetSecuritiesProductInfoService`). The underlying prices originate
from the **Korea Exchange (KRX)**. This project is not affiliated with either organisation.

> Scope is **ETF only**. The same upstream service also exposes ETN and ELW; those are out of scope.

---

## Why this exists

The raw API answers one question — "what were the prices on date X?" — and answers it awkwardly.
Everything people actually want to ask needs work on top:

| What you want | What the raw API gives you |
|---|---|
| "Today's prices" | `totalCount: 0` — data lands a day late |
| "Bond-mixed ETFs" | No asset-class field at all |
| "Top 10 over 3 months" | No return calculation, no ranking |
| "The whole ETF universe" | ~1,200 rows across paged requests |
| "Did anything get skipped?" | Silence |

This server closes each of those gaps, and states its assumptions in every response rather than
hiding them.

## Install

Requires Python 3.10+ and a data.go.kr service key.

### 1. Get a key

Sign up at [data.go.kr](https://www.data.go.kr), then request access to
[금융위원회_증권상품시세정보](https://www.data.go.kr/data/15094775/openapi.do) (활용신청).
Approval is usually immediate. Either the *encoding* or the *decoding* form of the key works —
the server detects which one you pasted.

### 2. Add it to your MCP client

**Claude Desktop / Claude Code** (`claude_desktop_config.json` or `.mcp.json`):

```json
{
  "mcpServers": {
    "krx-etf": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/OWNER/krx-etf-mcp", "krx-etf-mcp"],
      "env": { "DATA_GO_KR_API_KEY": "your-service-key-here" }
    }
  }
}
```

**From a local checkout:**

```bash
git clone https://github.com/OWNER/krx-etf-mcp && cd krx-etf-mcp
cp .env.example .env   # then paste your key into .env
uv run krx-etf-mcp
```

The key is read from `DATA_GO_KR_API_KEY` (or `KRX_ETF_API_KEY`). It is never written to disk,
logged, or included in any tool response.

## Tools

| Tool | What it does |
|---|---|
| `latest_trading_day` | Resolves the newest date that actually has data |
| `search_etf` | Finds ETFs by name fragment and/or category, with the latest quote |
| `get_etf_quote` | Full one-day quote for one ticker |
| `get_etf_history` | Daily closing-price series for one ticker |
| `rank_etf_return` | Ranks ETFs by price return over a period, within a filter |
| `compare_etf` | Compares specific tickers over one shared period |
| `list_filters` | Lists accepted `asset_class` / `region` / `strategy` values |
| `explain_classification` | Shows which keywords drove a classification verdict |
| `server_info` | Version, source, and limitations |

### Example

> "Top 10 bond-mixed ETFs by 3-month return"

```
rank_etf_return(asset_class="채권혼합", months=3, top=10)
```

```jsonc
{
  "start_date": "20260511",     // resolved backwards from the requested date
  "end_date": "20260811",
  "candidates": 30,
  "positive_count": 5,          // only 5 of 30 actually rose
  "ranking": [
    { "rank": 1, "code": "447660", "name": "PLUS 애플채권혼합",
      "start_close": 13495.0, "end_close": 13690.0, "return_pct": 1.44,
      "asset_class": "채권혼합", "region": "미국", "strategies": [] }
  ],
  "excluded_count": 9,          // listed mid-period — reported, not dropped
  "return_disclaimer": "Price return only: ..."
}
```

## Design notes

Three decisions are worth knowing about before you trust a number.

**Dates resolve backwards.** The portal publishes with roughly a one-day lag, and weekends and
holidays add more. Any date you pass is walked back (up to 14 days) to the newest day that has
rows, and the resolved date is echoed in the response. Never assume the date you asked for is the
date you got.

**Returns are price returns.** The feed carries closing prices only, so distributions are not
reinvested. This understates total return, materially so for high-distribution products such as
covered-call and bond-mixed ETFs. Every return-bearing response says so in `return_disclaimer`.

**Classification is inferred from product names.** The upstream service has no asset-class field,
so `asset_class`, `region` and `strategy` are derived from naming conventions. This works because
Korean ETF names are highly conventional, but it will mislabel edge cases and cannot see a
strategy the name omits. Two safeguards: results carry `region_inferred` / `asset_class_inferred`
flags when a default was assumed, and `explain_classification` shows exactly which keywords fired.
When a verdict looks wrong, check it there — and please open an issue.

**Nothing is dropped silently.** ETFs missing a price at either end of a period (typically listed
mid-period) are returned in `excluded` with a reason, not omitted. Omitting them would bias every
ranking toward survivors.

## Development

```bash
uv sync --extra dev
uv run pytest              # or: PYTHONPATH=src python -m unittest discover -s tests
```

Tests cover classification rules and return arithmetic, and run without a key or a network —
the fixtures are real product names and real prices captured from live responses.

## Limitations

- ETF only; no ETN, ELW, or non-KRX listings.
- Price return only (see above).
- Name-based classification (see above).
- The upstream service is rate limited (30 TPS); daily call quotas depend on your data.go.kr
  account tier. Daily snapshots are cached in-process to keep call counts low.
- No intraday data. Daily closes only.

## License

MIT — see [LICENSE](LICENSE).
