# krx-etf-mcp

**Find Korean ETFs by what they actually are — and rank them by what they actually did.**

An [MCP](https://modelcontextprotocol.io) server that puts the Korean ETF market (about 1,160
listings) in front of an AI assistant: search by category, pull quotes and history, and rank by
return over any period.

🇰🇷 [한국어 README](README.ko.md)

**Data source:** [공공데이터포털](https://www.data.go.kr) (data.go.kr), service
*금융위원회_증권상품시세정보* (`GetSecuritiesProductInfoService`). Prices originate from the
**Korea Exchange (KRX)**. This project is independent and not affiliated with either organisation.

> **Scope: ETF only.** The same upstream service also carries ETN and ELW. They are deliberately
> out of scope — see [Why ETF only](#why-etf-only).

---

## Table of contents

- [The problem this solves](#the-problem-this-solves)
- [What the raw API gives you](#what-the-raw-api-gives-you)
- [Install](#install)
- [Tools](#tools)
- [Usage examples](#usage-examples)
- [Classification: how it works and when it lies](#classification-how-it-works-and-when-it-lies)
- [Three things to know before trusting a number](#three-things-to-know-before-trusting-a-number)
- [API traps encoded in this server](#api-traps-encoded-in-this-server)
- [Development](#development)
- [Limitations](#limitations)
- [FAQ](#faq)

---

## The problem this solves

This project started with one question:

> *"Of the bond-mixed ETFs, which ten rose the most over the last three months?"*

That sounds like a lookup. It isn't. Answering it correctly requires six separate things, and the
public API provides none of them:

1. **Find today's data.** Ask for today and you get `totalCount: 0` — the portal publishes with a
   lag. You have to walk backwards to find a day that has rows.
2. **Identify bond-mixed ETFs.** There is no asset-class field. None. The only signal is the
   product name.
3. **Fetch the whole universe twice.** ~1,160 rows per day, paginated, for both ends of the period.
4. **Join the two days by ticker** and compute the change.
5. **Handle the ones that don't join.** Nine of the thirty bond-mixed ETFs listed *during* the
   period. Drop them silently and your ranking is quietly biased toward survivors.
6. **Say what the number means.** It is a price return. Distributions are excluded — which matters
   a great deal for exactly this category.

An assistant asked to do that on the fly will write six pieces of throwaway code and get at least
one of them wrong, differently each time. The arithmetic belongs in tested code; the judgement
belongs to you.

By the way, the honest answer to the original question was: **only five of them rose at all.** A
naive "top 10" quietly lists five losers as winners. This server reports `positive_count`
alongside the ranking so that fact is visible rather than buried.

## What the raw API gives you

| What you want to ask | What `getETFPriceInfo` returns | What this server does |
|---|---|---|
| "Today's prices" | `totalCount: 0` — data lands a day late | Resolves backwards to the last day with rows, and tells you which day it used |
| "Bond-mixed ETFs" | No category field at all | Infers asset class, region and strategy from product names, with an audit trail |
| "Top 10 over 3 months" | No return calculation, no ranking | Joins two daily snapshots and ranks, with filters |
| "The whole ETF universe" | ~1,160 rows across paged requests | Pages and caches per day, in process |
| "Was anything skipped?" | Silence | Returns an `excluded` list with a reason for every omission |
| "Is this total return?" | Nothing | Says `price return only` on every return-bearing response |

## Install

Requires **Python 3.10+** and a free data.go.kr service key.

### 1. Get a service key

1. Sign up at [data.go.kr](https://www.data.go.kr) (Korean phone/ID not required for the basic tier).
2. Go to [금융위원회_증권상품시세정보](https://www.data.go.kr/data/15094775/openapi.do) and click
   **활용신청** (request access). Approval for the development tier is immediate.
3. Copy your key from 마이페이지 → 인증키.

The portal shows the key in two forms, **Encoding** and **Decoding**. Either works — this server
detects which one you pasted and normalises it. (Getting this wrong is the single most common
cause of `NO_MANDATORY_REQUEST_PARAMETERS_ERROR`.)

### 2. Register the server with your MCP client

**Claude Desktop** (`claude_desktop_config.json`) or **Claude Code** (`.mcp.json`):

```json
{
  "mcpServers": {
    "krx-etf": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/dongkyucho17/krx-etf-mcp", "krx-etf-mcp"],
      "env": { "DATA_GO_KR_API_KEY": "paste-your-key-here" }
    }
  }
}
```

**Cursor / Cline / Zed** — same shape, in that client's MCP config file.

**Any agent framework that speaks stdio MCP:**

```bash
DATA_GO_KR_API_KEY=... uvx --from git+https://github.com/dongkyucho17/krx-etf-mcp krx-etf-mcp
```

**From a local checkout:**

```bash
git clone https://github.com/dongkyucho17/krx-etf-mcp && cd krx-etf-mcp
cp .env.example .env          # paste your key into .env
uv run krx-etf-mcp
```

The key is read from `DATA_GO_KR_API_KEY`, or `KRX_ETF_API_KEY` if you prefer to scope it. It is
never written to disk, never logged, and never appears in a tool response — see
[Why the key needs care](#why-the-key-needs-care).

### 3. Check it works

Ask your assistant: *"What's the latest KRX ETF trading day?"* You should get a resolved date and
a lag count.

## Tools

| Tool | Purpose |
|---|---|
| `latest_trading_day` | Resolve the newest date that actually has data |
| `search_etf` | Find ETFs by name fragment and/or classification, with the latest quote |
| `get_etf_quote` | Full one-day quote for one ticker |
| `get_etf_history` | Daily closing-price series for one ticker |
| `rank_etf_return` | Rank ETFs by price return over a period, within a filter |
| `compare_etf` | Compare specific tickers over one shared period |
| `list_filters` | List the accepted `asset_class` / `region` / `strategy` values |
| `explain_classification` | Show which keywords drove a classification verdict |
| `server_info` | Version, data source, and limitations |

Every tool returns `{"ok": true, ...}` or `{"ok": false, "error": ..., "message": ...}`. Nothing
raises across the MCP boundary, so a bad date or an expired key produces a readable answer rather
than a dead tool.

## Usage examples

All output below is real, captured from live responses on 2026-08-11.

### Rank a category by return

> **You:** "Top 3 bond-mixed ETFs by 3-month return."

```python
rank_etf_return(asset_class="채권혼합", months=3, top=3)
```

```jsonc
{
  "ok": true,
  "start_date": "20260511",       // both ends resolved to days that have data
  "end_date": "20260811",
  "requested_start": "20260511",
  "candidates": 30,
  "positive_count": 5,            // ← only 5 of 30 actually rose
  "negative_count": 25,
  "ranking": [
    {
      "rank": 1,
      "code": "447660",
      "name": "PLUS 애플채권혼합",
      "start_close": 13495.0,
      "end_close": 13690.0,
      "return_pct": 1.44,
      "market_cap": 22588500000.0,
      "volume": 21545.0,
      "nav": 13689.78,
      "index_name": "FnGuide 애플채권혼합 지수",
      "asset_class": "채권혼합",
      "region": "미국",
      "strategies": []
    },
    { "rank": 2, "code": "0049K0", "name": "ACE 미국배당퀄리티채권혼합50",
      "return_pct": 1.43, "region": "미국", "strategies": ["배당"] },
    { "rank": 3, "code": "447620", "name": "SOL 미국TOP5채권혼합50",
      "return_pct": 0.68, "region": "미국", "strategies": [] }
  ],
  "excluded_count": 9,            // ← reported, not silently dropped
  "excluded": [
    { "code": "0184N0", "name": "PLUS 은채권혼합",
      "reason": "no_data_at_period_start",
      "detail": "Listed after the start date, or not traded that day." }
  ],
  "return_disclaimer": "Price return only: computed from closing prices, distributions excluded. ..."
}
```

Note what the shape of this answer lets an assistant say: *"Five of thirty rose; the top three are
all US-underlying; nine were excluded because they listed mid-period."* That is a different
answer from "here are the top three", and a more honest one.

### Find the losers instead

```python
rank_etf_return(asset_class="채권혼합", months=3, top=3, worst=True)
```

```jsonc
{
  "start_date": "20260511", "end_date": "20260811",
  "ranking": [
    { "rank": 1, "code": "0186S0", "name": "1Q 코스닥150채권혼합50액티브",
      "start_close": 9870.0, "end_close": 8630.0, "return_pct": -12.56,
      "region": "국내", "strategies": ["액티브"] },
    { "rank": 2, "code": "0132K0", "name": "PLUS 테슬라위클리커버드콜채권혼합",
      "start_close": 9165.0, "end_close": 8120.0, "return_pct": -11.4 }
  ]
}
```

### Search by strategy and region

> **You:** "Show me US covered-call ETFs."

```python
search_etf(strategy="커버드콜", region="미국", limit=3)
```

```jsonc
{
  "ok": true,
  "base_date": "20260811",
  "universe_size": 1163,
  "match_count": 38,
  "results": [
    {
      "code": "486290",
      "isin": "KR7486290000",
      "name": "TIGER 미국나스닥100타겟데일리커버드콜",
      "close": 10965.0,
      "change": -65.0,
      "change_pct": -0.59,
      "volume": 1109611.0,
      "market_cap": 2357475000000.0,
      "nav": 10936.12,
      "index_name": "NASDAQ 100 Daily Covered Call Target Premium 15% 지수(TR)",
      "asset_class": "주식",
      "region": "미국",
      "strategies": ["커버드콜", "데일리"],
      "region_inferred": false,
      "asset_class_inferred": true   // ← no asset keyword fired; equity was assumed
    }
  ]
}
```

Results are sorted by market cap, so the liquid names come first. Combine filters freely —
`search_etf(asset_class="채권혼합", region="미국")`, `search_etf(strategy="레버리지")`,
`search_etf(query="반도체", min_market_cap=1e11)`.

### Price history for one ETF

```python
get_etf_history(code="069500", months=1)
```

```jsonc
{
  "ok": true,
  "code": "069500",
  "name": "KODEX 200",
  "start_date": "20260713",
  "end_date": "20260811",
  "trading_days": 21,
  "period_return_pct": -8.78,
  "series": [
    { "base_date": "20260713", "close": 108820.0, "change_pct": -9.77,
      "volume": 28358089.0, "nav": 108583.09, "market_cap": 23793493000000.0 },
    { "base_date": "20260714", "close": 109720.0, "change_pct": 0.83, "volume": 33989327.0 },
    { "base_date": "20260715", "close": 116735.0, "change_pct": 6.39, "volume": 21886708.0 }
  ]
}
```

### Compare specific tickers

> **You:** "KODEX 200 vs TIGER 나스닥100 vs TIGER S&P500, past 6 months."

```python
compare_etf(codes=["069500", "133690", "360750"], months=6)
```

```jsonc
{
  "start_date": "20260211",
  "end_date": "20260811",
  "comparison": [
    { "rank": 1, "code": "069500", "name": "KODEX 200",
      "start_close": 79115.0, "end_close": 99265.0, "return_pct": 25.47, "region": "국내" },
    { "rank": 2, "code": "133690", "name": "TIGER 미국나스닥100",
      "start_close": 161860.0, "end_close": 185825.0, "return_pct": 14.81, "region": "미국" },
    { "rank": 3, "code": "360750", "name": "TIGER 미국S&P500",
      "start_close": 25015.0, "end_close": 27215.0, "return_pct": 8.79, "region": "미국" }
  ],
  "not_found": []
}
```

### Audit a classification you don't trust

```python
explain_classification(name="SOL 팔란티어커버드콜OTM채권혼합")
```

```jsonc
{
  "name": "SOL 팔란티어커버드콜OTM채권혼합",
  "asset_class": "채권혼합",
  "region": "미국",
  "strategies": ["커버드콜"],
  "matched_keywords": ["채권혼합", "팔란티어", "커버드콜"],
  "region_inferred": false,
  "asset_class_inferred": false
}
```

Three keywords fired, and you can see all three. If a verdict looks wrong, this is where you find
out why — and it makes a good bug report.

### Prompts that work well

- "Which US-underlying bond-mixed ETFs beat their domestic equivalents over 6 months?"
- "Find covered-call ETFs with more than 100 billion KRW in market cap, ranked by 3-month return."
- "Compare every KOSPI 200 tracker and tell me which has the tightest NAV spread."
- "What were the worst-performing leveraged ETFs last month, and how many were excluded?"

## Classification: how it works and when it lies

The upstream service exposes **no category field whatsoever**. Asset class, region and strategy
are therefore derived from the product name.

This works better than it sounds, because Korean ETF names are highly conventional — the issuer
prefix, underlying, and strategy are all encoded in the name by convention. It is still a
heuristic, and it will be wrong sometimes.

**Accepted values** (from `list_filters`):

| Dimension | Values | Rule |
|---|---|---|
| `asset_class` | 채권혼합, 채권, 멀티에셋, 부동산, 원자재, 통화, 주식 | First match wins; 주식 is the default |
| `region` | 미국, 중국, 일본, 인도, 베트남, 유럽, 신흥국, 글로벌, 국내 | First match wins; 국내 is the default |
| `strategy` | 커버드콜, 레버리지, 인버스, 액티브, 배당, 환헤지, 위클리, 데일리, 월배당, TR | Additive — an ETF can carry several |

**Order matters, deliberately.** `채권혼합` (bond-mixed) is checked before `채권` (bond), because
"채권혼합" *contains* "채권" — a naive rule set files every bond-mixed fund as a plain bond fund.
There is a regression test pinning exactly this.

**Three safeguards** against the heuristic quietly misleading you:

1. `asset_class_inferred` / `region_inferred` are `true` when no keyword fired and a default was
   assumed. A `true` here means *"guessed"*, not *"determined"*.
2. `explain_classification` shows every keyword that matched.
3. Each search response repeats `classification_note` so a reading assistant relays the caveat.

**Known blind spots.** A bond-mixed fund whose name omits "채권혼합" will be missed. A US-underlying
fund named only after an index this server doesn't recognise falls back to 국내. Company names are
enumerated, so a newly popular underlying may not be recognised until it's added.
[Issues](https://github.com/dongkyucho17/krx-etf-mcp/issues) with the product name and the
verdict you expected are welcome and easy to fix — the rules are plain tuples in
[`categories.py`](src/krx_etf_mcp/categories.py).

## Three things to know before trusting a number

**1. Returns are price returns.** The feed carries closing prices only, so distributions are not
reinvested. This understates total return — materially for high-distribution categories such as
covered-call and bond-mixed ETFs, which is to say exactly the categories people most often rank.
Every return-bearing response repeats this in `return_disclaimer`.

**2. Dates resolve backwards, silently but visibly.** The portal publishes with roughly a one-day
lag; weekends and holidays add more. Any date you pass is walked back up to 14 days to the newest
day with rows. The date actually used is echoed in every response as `start_date` / `end_date` /
`base_date`. **Never assume the date you asked for is the date you got** — read it back.

**3. Nothing is dropped silently.** ETFs missing a price at either end of a period are returned in
`excluded` with a machine-readable `reason`, not omitted. This is not politeness: in the founding
example, 9 of 39 bond-mixed ETFs had listed mid-period, and dropping them without comment would
have biased the ranking toward whatever happened to have survived the whole window.

## API traps encoded in this server

These cost real debugging time. They're documented here so you don't repeat them, and encoded in
the code so you don't have to.

| Trap | What happens | Where it's handled |
|---|---|---|
| **`endBasDt` is exclusive** | The spec reads *"기준일자가 검색값보다 작은"* — strictly less than — while `beginBasDt` is inclusive. Passing your end date verbatim silently drops the most recent day | [`dates.next_day`](src/krx_etf_mcp/dates.py) |
| **Service key must be spliced into the URL pre-encoded** | Letting an HTTP library encode it via `params=` yields `NO_MANDATORY_REQUEST_PARAMETERS_ERROR` | [`client._build_url`](src/krx_etf_mcp/client.py) |
| **Encoding vs decoding key** | The portal issues both; double-encoding the encoded one fails | `client._normalise_key` |
| **`resultType=json` is required** | The XML branch is less consistent under the same parameters | `client._call` |
| **Errors arrive as XML even when JSON was requested** | Auth and quota failures return an XML envelope, so a naive `json.loads` throws something unhelpful | `client._parse` |
| **Today is usually empty** | `totalCount: 0` is normal, not an error | `client.resolve_trading_day` |
| **Rates arrive as `".71"`** | Not `"0.71"` — a strict parser chokes | `returns.to_float` |

### Why the key needs care

Because the key must live *inside the URL* (see above), it lands in any HTTP request log. `httpx`
logs every request line at `INFO`, so a default setup writes your key in plaintext to wherever
your agent's stderr goes. This server:

- lowers the `httpx` and `httpcore` loggers to `WARNING` at import,
- redacts the key from every exception message before re-raising (both encoded and decoded forms),
- and uses `raise ... from None` so the chained traceback, which also carries the URL, is dropped.

If you use another data.go.kr client alongside this one, **check its logs.** This is easy to get
wrong and invisible until you look.

## Development

```bash
uv sync --extra dev
uv run pytest
```

Or with no dependencies at all:

```bash
PYTHONPATH=src python -m unittest discover -s tests
```

31 tests, no network and no key required. Fixtures are real product names and real closing prices
captured from live responses, so they double as a regression net for the classification rules.

```
src/krx_etf_mcp/
├── client.py       # HTTP, paging, date resolution, key handling, caching
├── categories.py   # name → asset class / region / strategy
├── dates.py        # YYYYMMDD maths, including the exclusive-endBasDt shift
├── returns.py      # normalisation, filtering, period-return join
└── server.py       # MCP tool definitions
```

The three modules below `server.py` have no MCP dependency and can be imported directly if you
want the data without an agent.

Contributions are welcome — especially classification rules for products this misfiles.

## Limitations

- **ETF only.** No ETN, ELW, or non-KRX listings.
- **Price return only.** No distributions, so no total return.
- **Name-based classification.** Not an official KRX taxonomy.
- **Daily closes only.** No intraday, no order book, no flows.
- **No holdings data.** The upstream service carries prices, not constituents.
- **Rate limits.** 30 TPS upstream; daily call quotas depend on your data.go.kr account tier.
  Daily snapshots are cached in-process, so a session that ranks several categories over the same
  period costs one pair of fetches, not one per query.
- **History depth** is whatever the portal retains; it does not extend to an ETF's full history.

### Why ETF only

The same upstream service exposes ETN and ELW, and adding them would be perhaps fifty lines. They
are excluded on purpose: their response schemas differ (ETN carries indicative value, ELW carries
strike and expiry), the classification rules would not transfer, and a tool named for one job it
does well is more useful than one named for three it does adequately. If you want them, open an
issue — the case is worth hearing.

## FAQ

**Is the data real-time?** No. Daily closes, published with roughly a one-day lag.

**Does it cost anything?** No. The data.go.kr development tier is free.

**Can I use it without an AI assistant?** Yes — import `client.py`, `categories.py` and
`returns.py` directly. They are plain Python with no MCP dependency.

**Why not use the KRX API directly?** KRX's own open API exists but requires separate
registration and returns a different shape. This server uses the public-portal relay because the
key is easier to get and the data is the same, sourced from KRX.

**A classification is wrong.** Run `explain_classification` on the name, then open an issue with
the name and the verdict you expected. The rules are plain tuples and easy to correct.

**Which `mcp` SDK versions work?** Both 1.x (`FastMCP`) and 2.x (`MCPServer`) — the import is
version-detecting.

## License

MIT — see [LICENSE](LICENSE).
