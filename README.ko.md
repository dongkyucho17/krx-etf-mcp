# krx-etf-mcp

**한국 ETF를 "실제 성격"으로 찾고, "실제 성과"로 줄 세운다.**

국내 상장 ETF 약 1,160종을 AI 어시스턴트 앞에 놓아주는 [MCP](https://modelcontextprotocol.io)
서버입니다. **조회가 우선입니다** — 이름·운용사·기초지수·분류로 찾고, 찾은 종목의 상세를
괴리율까지 포함해 읽습니다. 그다음이 랭킹·비교·시계열입니다.

🇬🇧 [English README](README.md)

**데이터 출처:** [공공데이터포털](https://www.data.go.kr) `금융위원회_증권상품시세정보`
(`GetSecuritiesProductInfoService`). 원 데이터는 **한국거래소(KRX)** 제공입니다.
이 프로젝트는 두 기관과 무관한 개인 프로젝트입니다.

> **범위는 ETF 전용입니다.** 같은 서비스에 ETN·ELW도 있지만 의도적으로 제외했습니다 —
> [왜 ETF만 하는가](#왜-etf만-하는가) 참조.

---

## 목차

- [무엇을 위한 도구인가](#무엇을-위한-도구인가)
- [왜 만들었나](#왜-만들었나)
- [원본 API가 주는 것](#원본-api가-주는-것)
- [설치](#설치)
- [도구 목록](#도구-목록)
- [사용 예시](#사용-예시)
- [분류는 어떻게 되고, 언제 틀리나](#분류는-어떻게-되고-언제-틀리나)
- [숫자를 믿기 전에 알아야 할 3가지](#숫자를-믿기-전에-알아야-할-3가지)
- [이 서버에 박아둔 API 함정들](#이-서버에-박아둔-api-함정들)
- [개발](#개발)
- [한계](#한계)
- [자주 묻는 질문](#자주-묻는-질문)

---

## 무엇을 위한 도구인가

우선순위 순입니다.

1. **ETF 찾기.** 이름·운용사·기초지수·분류로 찾고, 찾은 뒤 상세를 읽습니다. 일상적으로 가장
   많이 쓰는 기능입니다.
2. **랭킹.** 이 중에서 기간 성과가 좋았던 것.
3. **상세·비교.** 전체 시세 필드, 일별 시계열, 종목 간 맞비교.

아래 문서도 같은 순서로 씁니다.

## 왜 만들었나

조회 문제와 랭킹 문제는 뿌리가 같습니다. 이 프로젝트를 시작하게 한 질문으로 보는 게
빠릅니다.

> *"채권혼합 ETF 중에서 지난 3개월 동안 상승률 상위 10개를 알려줘."*

단순 조회처럼 들리지만 아닙니다. 제대로 답하려면 여섯 가지가 필요한데, 공공 API는 그중
**하나도** 제공하지 않습니다.

1. **오늘 데이터를 찾는다.** 당일을 조회하면 `totalCount: 0`이 옵니다. 포털은 하루 늦게
   올립니다. 데이터가 있는 날까지 거슬러 올라가야 합니다.
2. **채권혼합을 골라낸다.** 자산분류 필드가 **아예 없습니다.** 단서는 종목명뿐입니다.
3. **전 종목을 두 번 긁는다.** 하루치 약 1,160행을 페이징으로, 기간 양 끝에 대해 각각.
4. **두 날짜를 종목코드로 조인**하고 변화율을 계산한다.
5. **조인이 안 되는 것을 처리한다.** 채권혼합 39종 중 9종이 기간 중간에 상장했습니다.
   말없이 버리면 순위가 "살아남은 것들" 쪽으로 조용히 기웁니다.
6. **그 숫자가 뭔지 밝힌다.** 이건 price return입니다. 분배금이 빠져 있고, 하필
   채권혼합에서 그 차이가 큽니다.

이걸 매번 즉석에서 하는 어시스턴트는 여섯 조각의 일회용 코드를 짜고, 그중 최소 하나를
**매번 다르게** 틀립니다. 계산은 테스트된 코드에 있어야 하고, 판단은 사람이 해야 합니다.

참고로 원래 질문의 정직한 답은 **"상승한 건 5개뿐"**이었습니다. 순진하게 "상위 10개"를
뽑으면 하락 종목 5개가 상위권으로 둔갑합니다. 이 서버는 순위와 함께 `positive_count`를
돌려주기 때문에 그 사실이 숨지 않습니다.

## 원본 API가 주는 것

| 묻고 싶은 것 | `getETFPriceInfo`의 응답 | 이 서버가 하는 일 |
|---|---|---|
| "오늘 시세" | `totalCount: 0` — 하루 늦게 올라옴 | 데이터 있는 날까지 역탐색하고, 쓴 날짜를 알려줌 |
| "채권혼합 ETF" | 분류 필드 없음 | 종목명에서 자산군·지역·전략 추론 + 근거 제공 |
| "3개월 상위 10개" | 수익률 계산도 정렬도 없음 | 두 날짜를 조인해 필터와 함께 랭킹 |
| "전 종목" | 페이징된 1,160여 행 | 일자별 페이징 + 프로세스 내 캐시 |
| "빠진 건 없나?" | 침묵 | 제외 사유가 붙은 `excluded` 목록 |
| "이거 총수익률인가?" | 아무 말 없음 | 모든 수익률 응답에 `price return only` 명시 |
| "NAV랑 얼마나 벌어졌나?" | `clpr`·`nav`를 따로 주고 나눗셈은 알아서 | 모든 레코드에 `nav_premium_pct` |
| "어느 운용사 거지?" | 이름 안에 있지만 파싱 안 됨 | `issuer` 필드 + 필터 |
| "같은 지수 추종 ETF는?" | 없음 | `find_similar_etf`가 기초지수로 묶어줌 |

## 설치

**Python 3.10+**와 무료 data.go.kr 인증키가 필요합니다.

### 1. 인증키 발급

1. [data.go.kr](https://www.data.go.kr) 회원가입
2. [금융위원회_증권상품시세정보](https://www.data.go.kr/data/15094775/openapi.do)에서
   **활용신청**. 개발계정은 즉시 승인됩니다
3. 마이페이지 → 인증키에서 복사

포털은 키를 **Encoding**과 **Decoding** 두 형태로 보여줍니다. 어느 쪽이든 됩니다 — 이 서버가
어느 것을 붙여넣었는지 판별해서 맞춥니다. (이걸 잘못 넣는 게
`NO_MANDATORY_REQUEST_PARAMETERS_ERROR`의 1순위 원인입니다.)

### 2. MCP 클라이언트에 등록

**Claude Desktop** (`claude_desktop_config.json`) 또는 **Claude Code** (`.mcp.json`):

```json
{
  "mcpServers": {
    "krx-etf": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/dongkyucho17/krx-etf-mcp", "krx-etf-mcp"],
      "env": { "DATA_GO_KR_API_KEY": "발급받은-키" }
    }
  }
}
```

**Cursor / Cline / Zed** — 각 클라이언트의 MCP 설정 파일에 같은 형태로 넣습니다.

**stdio MCP를 지원하는 에이전트 프레임워크 일반:**

```bash
DATA_GO_KR_API_KEY=... uvx --from git+https://github.com/dongkyucho17/krx-etf-mcp krx-etf-mcp
```

**로컬 체크아웃:**

```bash
git clone https://github.com/dongkyucho17/krx-etf-mcp && cd krx-etf-mcp
cp .env.example .env          # .env에 키를 넣습니다
uv run krx-etf-mcp
```

키는 `DATA_GO_KR_API_KEY`에서 읽습니다(분리하고 싶으면 `KRX_ETF_API_KEY`도 가능).
디스크에 쓰지 않고, 로그에 남기지 않고, 도구 응답에도 넣지 않습니다 —
[키를 조심해야 하는 이유](#키를-조심해야-하는-이유) 참조.

### 3. 확인

어시스턴트에게 *"최신 ETF 거래일이 언제야?"*라고 물어보세요. 해석된 날짜와 지연 일수가
나오면 정상입니다.

## 도구 목록

도구 11개, 하는 일별로 묶으면 이렇습니다.

**ETF 찾기** — 주 용도

| 도구 | 역할 |
|---|---|
| `search_etf` | 이름·운용사·기초지수·분류로 검색. 정렬 지정 가능 |
| `get_etf_quote` | 단일 종목 전체 상세. 코드·ISIN·**이름** 모두 가능 |
| `find_similar_etf` | 같은 기초지수를 추종하는 ETF 전부 |
| `list_indices` | 어떤 기초지수가 있고 각각 몇 개가 추종하는지 |
| `list_filters` | 사용 가능한 필터·정렬 값 |
| `explain_classification` | 분류 판정의 근거 키워드 |

**성과**

| 도구 | 역할 |
|---|---|
| `rank_etf_return` | 기간 수익률 랭킹 (필터 적용) |
| `compare_etf` | 지정 종목들을 같은 기간으로 비교 |
| `get_etf_history` | 단일 종목 일별 종가 시계열 |

**보조**

| 도구 | 역할 |
|---|---|
| `latest_trading_day` | 실제 데이터가 있는 최신 일자 해석 |
| `server_info` | 버전·출처·한계 |

모든 도구는 `{"ok": true, ...}` 또는 `{"ok": false, "error": ..., "message": ...}`를
돌려줍니다. MCP 경계 밖으로 예외를 던지지 않으므로, 날짜가 틀리거나 키가 만료돼도 도구가
죽는 대신 읽을 수 있는 답이 나옵니다.

## 사용 예시

아래 출력은 전부 실제 응답입니다.

### 이름으로 상세 조회

6자리 코드를 외우는 사람은 없습니다. `get_etf_quote`는 코드·ISIN·이름을 모두 받습니다.

```python
get_etf_quote(code_or_name="KODEX 200")
```

```jsonc
{
  "ok": true,
  "base_date": "20260812",
  "quote": {
    "code": "069500", "isin": "KR7069500007", "name": "KODEX 200", "issuer": "KODEX",
    "close": 103250.0, "change": 1000.0, "change_pct": 1.02,
    "open": 97570.0, "high": 100350.0, "low": 96650.0,        // 시가·고가·저가
    "volume": 15084783.0, "trade_value": 1391450049502.0,
    "market_cap": 24119200000000.0,
    "nav": 103464.35, "nav_premium_pct": -0.207,              // ← 원본에 없는 계산값
    "net_asset_total": 23178762287104.0, "listed_shares": 231850000.0,
    "index_name": "코스피 200", "index_close": 987.4,
    "asset_class": "주식", "region": "국내", "strategies": []
  }
}
```

이름 조각이 여러 종목에 걸리면 임의로 하나를 고르지 않고 후보를 돌려줍니다.

```python
get_etf_quote(code_or_name="반도체")
```

```jsonc
{
  "ok": true, "quote": null, "ambiguous": true,
  "message": "59 ETFs match '반도체'. Pick one by code.",
  "candidates": [
    { "code": "396500", "name": "TIGER 반도체TOP10" },
    { "code": "091160", "name": "KODEX 반도체" }
  ]
}
```

### 운용사별로 훑어보기, 원하는 순서로

```python
search_etf(issuer="TIGER", sort_by="volume", limit=5)
```

```
TIGER — 230종목, 거래량 내림차순
  252710  TIGER 200선물인버스2X          134,043,548
  0195S0  TIGER SK하이닉스단일종목레버리지     26,619,021
  360750  TIGER 미국S&P500              23,437,266
```

**구 브랜드명도 통합니다.** `issuer="KBSTAR"`로 검색하면 현재 RISE 143종목이 나옵니다.
`ARIRANG`·`KINDEX`·`KOSEF`·`히어로즈`도 마찬가지입니다. 정렬은 `market_cap`·`volume`·
`trade_value`·`close`·`change_pct`·`nav_premium_pct`·`name`·`code` 중에서 오름/내림 지정.

### "코스피200 ETF, 어느 걸 사야 하나"

코스피 200을 추종하는 ETF는 25개입니다. `find_similar_etf`가 이들을 갈라놓는 세 가지 —
규모·유동성·괴리율 — 를 나란히 보여줍니다.

```python
find_similar_etf(code_or_name="KODEX 200", sort_by="market_cap")
```

```
기준: KODEX 200   지수: 코스피 200   총 25개

  종목명                     시총(억)         거래량     괴리율%
  KODEX 200                241,192  15,084,783      -0.207
  TIGER 200                 99,632   9,257,408      -0.203
  KODEX 레버리지              58,676  20,595,774      -0.612
  RISE 200                  44,367     802,169      -0.205
  ACE 200                   18,277     235,324      -0.132
  PLUS 200                  14,559     288,751      -0.279
```

레버리지 상품도 함께 나옵니다 — 실제로 같은 지수를 추종하기 때문입니다. `strategies` 필드에
표시되고, `search_etf(index_name="코스피 200")`에 필터를 더하면 걸러집니다.

### 기초지수로 시장 지도 보기

```python
list_indices(min_etf_count=10)
```

```
  25개  코스피 200            최대 KODEX 200
  24개  S&P 500             최대 TIGER 미국S&P500
  16개  NASDAQ 100          최대 TIGER 미국나스닥100
  16개  코스피 200 선물지수      최대 KODEX 인버스
  13개  코스피                최대 KODEX 코스피
  12개  코스닥 150            최대 KODEX 코스닥150
  11개  코리아 밸류업 지수       최대 RISE 코리아밸류업
  11개  미국달러선물지수         최대 KODEX 미국달러선물인버스2X
```

여기 나온 문자열을 그대로 `search_etf(index_name=...)`에 넣으면 됩니다.

### 괴리율이 큰 종목 / 작은 종목

```python
search_etf(min_volume=10000, sort_by="nav_premium_pct", limit=3)
search_etf(min_volume=10000, sort_by="nav_premium_pct", ascending=True, limit=3)
```

```
  +7.785%  RISE 코리아밸류업위클리고정커버드콜
  +6.991%  RISE 미국AI클라우드인프라
  ...
  -2.987%  TIGER 차이나항셍테크레버리지(합성 H)
  -2.841%  KODEX 차이나H레버리지(H)
```

### 분류별 수익률 랭킹

> **사용자:** "채권혼합 ETF 3개월 수익률 상위 3개."

```python
rank_etf_return(asset_class="채권혼합", months=3, top=3)
```

```jsonc
{
  "ok": true,
  "start_date": "20260511",       // 양 끝 모두 데이터 있는 날로 해석됨
  "end_date": "20260811",
  "candidates": 30,
  "positive_count": 5,            // ← 30개 중 실제 상승은 5개뿐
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
  "excluded_count": 9,            // ← 조용히 버리지 않고 보고
  "excluded": [
    { "code": "0184N0", "name": "PLUS 은채권혼합",
      "reason": "no_data_at_period_start",
      "detail": "Listed after the start date, or not traded that day." }
  ],
  "return_disclaimer": "Price return only: ..."
}
```

이 응답 구조 덕분에 어시스턴트는 이렇게 말할 수 있습니다 — *"30개 중 5개만 올랐고, 상위 3개는
전부 미국 기초자산이며, 9개는 기간 중 상장이라 제외됐습니다."* "상위 3개는 이것입니다"와는
다른 답이고, 더 정직한 답입니다.

### 반대로 하위권 보기

```python
rank_etf_return(asset_class="채권혼합", months=3, top=3, worst=True)
```

```jsonc
{
  "ranking": [
    { "rank": 1, "code": "0186S0", "name": "1Q 코스닥150채권혼합50액티브",
      "start_close": 9870.0, "end_close": 8630.0, "return_pct": -12.56,
      "region": "국내", "strategies": ["액티브"] },
    { "rank": 2, "code": "0132K0", "name": "PLUS 테슬라위클리커버드콜채권혼합",
      "start_close": 9165.0, "end_close": 8120.0, "return_pct": -11.4 }
  ]
}
```

### 전략·지역으로 검색

> **사용자:** "미국 커버드콜 ETF 보여줘."

```python
search_etf(strategy="커버드콜", region="미국", limit=3)
```

```jsonc
{
  "base_date": "20260811",
  "universe_size": 1163,
  "match_count": 38,
  "results": [
    {
      "code": "486290",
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
      "asset_class_inferred": true   // ← 자산군 키워드가 없어 '주식'으로 가정함
    }
  ]
}
```

기본 정렬은 시가총액 순이라 유동성 있는 종목이 먼저 나옵니다. 필터는 자유롭게 조합됩니다.

```python
search_etf(asset_class="채권혼합", region="미국")
search_etf(strategy="레버리지", issuer="KODEX")
search_etf(query="반도체", min_market_cap=1e11, sort_by="change_pct")
search_etf(index_name="S&P 500", sort_by="nav_premium_pct", ascending=True)
```

### 단일 종목 시계열

```python
get_etf_history(code="069500", months=1)
```

```jsonc
{
  "code": "069500",
  "name": "KODEX 200",
  "start_date": "20260713",
  "end_date": "20260811",
  "trading_days": 21,
  "period_return_pct": -8.78,
  "series": [
    { "base_date": "20260713", "close": 108820.0, "change_pct": -9.77,
      "volume": 28358089.0, "nav": 108583.09 },
    { "base_date": "20260714", "close": 109720.0, "change_pct": 0.83 },
    { "base_date": "20260715", "close": 116735.0, "change_pct": 6.39 }
  ]
}
```

### 지정 종목 비교

> **사용자:** "KODEX 200이랑 TIGER 나스닥100, TIGER S&P500 최근 6개월 비교해줘."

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

### 분류가 미심쩍을 때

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

키워드 3개가 걸렸고, 셋 다 보입니다. 판정이 이상하면 여기서 이유를 확인할 수 있고,
그대로 이슈로 올리기도 좋습니다.

### 잘 통하는 질문들

조회:

- "KODEX 200 지금 얼마고 NAV랑 얼마나 벌어져 있어?"
- "TIGER 중에 미국 관련 ETF 큰 순서로 보여줘"
- "S&P500 추종 ETF 뭐가 있어? 괴리율 작은 순으로"
- "코스피200 ETF 사려는데 제일 크고 잘 거래되는 게 뭐야?"
- "ETF가 제일 많이 몰린 지수가 어디야?"

성과:

- "미국 기초 채권혼합이 국내 기초보다 6개월 수익률이 좋았어?"
- "시가총액 1,000억 넘는 커버드콜 ETF를 3개월 수익률로 정렬해줘"
- "코스피200 추종 ETF 전부 비교해서 NAV 괴리가 가장 작은 걸 알려줘"
- "지난달 레버리지 ETF 하위권과, 제외된 종목이 몇 개인지"

## 분류는 어떻게 되고, 언제 틀리나

원본 서비스에는 **분류 필드가 전혀 없습니다.** 그래서 자산군·지역·전략을 전부 종목명에서
추론합니다.

들리는 것보다는 잘 동작합니다. 국내 ETF 이름은 운용사 접두어·기초자산·전략이 관례적으로
다 들어가 있기 때문입니다. 그래도 휴리스틱이고, 가끔 틀립니다.

**사용 가능한 값** (`list_filters` 기준):

| 구분 | 값 | 규칙 |
|---|---|---|
| `asset_class` | 채권혼합, 채권, 멀티에셋, 부동산, 원자재, 통화, 주식 | 먼저 걸리는 것이 이김. 기본값은 주식 |
| `region` | 미국, 중국, 일본, 인도, 베트남, 유럽, 신흥국, 글로벌, 국내 | 먼저 걸리는 것이 이김. 기본값은 국내 |
| `strategy` | 커버드콜, 레버리지, 인버스, 액티브, 배당, 환헤지, 위클리, 데일리, 월배당, TR | 중복 가능 |
| `issuer` | KODEX, TIGER, RISE, ACE, PLUS, SOL, KIWOOM, HANARO, 1Q, KoAct, TIME, WON, … | **추론 아님** — 아래 참조 |

`issuer`는 유일하게 추측이 없는 분류입니다. 국내 상장 ETF는 예외 없이 브랜드로 시작하기
때문에, 첫 토큰이 현재 1,163종목 **전부**를 정확히 식별합니다. 운용사 법인명으로 매핑하지
**않은** 것은 의도적입니다 — 데이터에 실제로 있는 건 브랜드이고, 법인명 테이블은 브랜드가
바뀌거나 팔릴 때마다 썩습니다. 개명은 반대 방향으로 처리했습니다. **옛 브랜드명**(`KBSTAR`,
`ARIRANG`, `KINDEX`, `KOSEF`, `히어로즈`)으로 검색하면 현재 브랜드로 연결되므로, 예전 글에
나온 이름을 그대로 검색어로 써도 됩니다.

**순서가 중요합니다.** `채권혼합`을 `채권`보다 먼저 검사합니다. "채권혼합"이 "채권"을
**포함**하기 때문에, 순진하게 짜면 채권혼합이 전부 일반 채권으로 분류됩니다. 이 케이스를
고정하는 회귀 테스트가 있습니다.

**휴리스틱이 조용히 속이지 않도록 3중 안전장치**를 뒀습니다.

1. 키워드가 안 걸려 기본값을 쓴 경우 `asset_class_inferred` / `region_inferred`가 `true`가
   됩니다. `true`는 **"확정"이 아니라 "추측"**이라는 뜻입니다.
2. `explain_classification`이 걸린 키워드를 전부 보여줍니다.
3. 검색 응답마다 `classification_note`를 반복해 넣어, 읽는 어시스턴트가 주의사항을 함께
   전달하게 합니다.

**알려진 사각지대.** 이름에 "채권혼합"이 없는 채권혼합형은 놓칩니다. 인식 못 하는 해외지수만
이름에 있으면 국내로 떨어집니다. 기업명은 열거식이라 새로 뜬 기초자산은 추가 전까지 인식되지
않습니다. [이슈](https://github.com/dongkyucho17/krx-etf-mcp/issues)로 종목명과 기대한 분류를
알려주시면 쉽게 고칩니다 — 규칙은 [`categories.py`](src/krx_etf_mcp/categories.py)의 평범한
튜플입니다.

## 숫자를 믿기 전에 알아야 할 3가지

**1. 전부 price return입니다.** 피드가 종가만 주기 때문에 분배금이 재투자되지 않습니다.
총수익률을 과소평가하며, 하필 커버드콜·채권혼합처럼 **사람들이 가장 자주 순위를 매기는
분류**에서 차이가 큽니다. 모든 수익률 응답의 `return_disclaimer`에 명시됩니다.

**2. 날짜는 뒤로 밀립니다 — 조용히, 그러나 보이게.** 포털은 하루 정도 늦게 올리고 주말·공휴일이
더해집니다. 넘긴 날짜는 최대 14일까지 거슬러 올라가 데이터가 있는 날로 바뀝니다. 실제로 쓴
날짜는 `start_date`·`end_date`·`base_date`로 항상 응답에 담깁니다.
**요청한 날짜가 사용된 날짜라고 가정하지 마세요** — 응답을 읽으세요.

**3. 조용히 버리는 것은 없습니다.** 기간 양 끝 중 한쪽에 가격이 없는 종목은 기계가 읽을 수 있는
`reason`과 함께 `excluded`로 돌려줍니다. 예의 차원이 아닙니다. 이 프로젝트를 만들게 한 그
질문에서 채권혼합 39종 중 9종이 기간 중 상장이었고, 말없이 뺐다면 순위가 "구간 전체를
살아남은 종목" 쪽으로 기울었을 겁니다.

## 이 서버에 박아둔 API 함정들

전부 실제로 시간을 쓴 것들입니다. 반복하지 않도록 문서화했고, 신경 쓸 필요 없도록 코드에
박아뒀습니다.

| 함정 | 증상 | 처리 위치 |
|---|---|---|
| **`endBasDt`는 "미만"** | 명세가 *"기준일자가 검색값보다 작은"* — 미만입니다. 반면 `beginBasDt`는 "이상". 종료일을 그대로 넣으면 마지막 날이 조용히 빠짐 | [`dates.next_day`](src/krx_etf_mcp/dates.py) |
| **인증키는 URL-Encode 후 URL에 직접 삽입** | HTTP 라이브러리가 `params=`로 인코딩하면 `NO_MANDATORY_REQUEST_PARAMETERS_ERROR` | [`client._build_url`](src/krx_etf_mcp/client.py) |
| **Encoding키 vs Decoding키** | 포털이 둘 다 줌. 인코딩된 키를 또 인코딩하면 실패 | `client._normalise_key` |
| **`resultType=json` 필수** | 같은 조건에서도 XML 쪽이 덜 일관적 | `client._call` |
| **오류는 JSON을 요청해도 XML로 옴** | 인증·쿼터 실패가 XML 봉투로 오기 때문에 순진한 `json.loads`는 엉뚱한 예외를 냄 | `client._parse` |
| **오늘 조회는 대개 비어 있음** | `totalCount: 0`은 오류가 아니라 정상 | `client.resolve_trading_day` |
| **등락률이 `".71"` 형태** | `"0.71"`이 아님. 엄격한 파서는 막힘 | `returns.to_float` |

### 키를 조심해야 하는 이유

인증키가 **URL 안에** 들어가야만 동작하기 때문에(위 참조), 모든 HTTP 요청 로그에 키가 남습니다.
`httpx`는 요청 라인을 `INFO`로 찍으므로, 기본 설정이면 에이전트 stderr가 가는 곳 어디든
**평문 키가 기록됩니다.** 이 서버는

- import 시점에 `httpx`·`httpcore` 로거를 `WARNING`으로 낮추고,
- 모든 예외 메시지에서 키를 redact하며(인코딩·디코딩 양쪽 형태 모두),
- `raise ... from None`으로 URL이 담긴 연쇄 트레이스백을 끊습니다.

**다른 data.go.kr 클라이언트를 함께 쓰신다면 그쪽 로그를 확인해 보세요.** 놓치기 쉽고,
들여다보기 전까지는 보이지 않습니다.

## 개발

```bash
uv sync --extra dev
uv run pytest
```

의존성 없이:

```bash
PYTHONPATH=src python -m unittest discover -s tests
```

테스트 31개, 네트워크도 키도 필요 없습니다. 픽스처는 실제 응답에서 캡처한 실제 종목명과
실제 종가라, 분류 규칙의 회귀 테스트 역할도 합니다.

```
src/krx_etf_mcp/
├── client.py       # HTTP·페이징·날짜해석·키처리·캐시
├── categories.py   # 종목명 → 자산군/지역/전략
├── dates.py        # YYYYMMDD 계산, endBasDt 보정 포함
├── returns.py      # 정규화·필터·기간수익률 조인
└── server.py       # MCP 도구 정의
```

`server.py` 아래 세 모듈은 MCP 의존성이 없어서, 에이전트 없이 데이터만 쓰고 싶으면 그대로
import하면 됩니다.

기여 환영합니다 — 특히 잘못 분류되는 상품의 규칙 보강이 반갑습니다.

## 한계

- **ETF 전용.** ETN·ELW·해외 상장은 다루지 않습니다
- **Price return만.** 분배금 미반영이라 총수익률이 아닙니다
- **종목명 기반 분류.** 공식 KRX 분류가 아닙니다
- **일별 종가만.** 장중 데이터·호가·자금흐름 없음
- **구성종목·보수율·분배금 이력 없음.** 원본 서비스는 시세만 줍니다
- **동종 그룹은 기초지수명 완전일치** 기준입니다. 같은 시장을 다른 이름의 지수(예: 선물지수)로
  추종하는 상품은 함께 묶이지 않습니다
- **호출 제한.** 상단 30 TPS이고 일일 쿼터는 data.go.kr 계정 등급에 따릅니다. 일자별 스냅샷을
  프로세스 내에 캐시하므로, 같은 기간으로 여러 분류를 조회해도 조회는 두 번뿐입니다
- **이력 깊이**는 포털 보유분까지입니다. ETF 전체 상장 이력이 다 있지는 않습니다

### 왜 ETF만 하는가

같은 서비스에 ETN·ELW가 있고, 추가하는 데 50줄쯤이면 됩니다. 일부러 뺐습니다. 응답 스키마가
다르고(ETN은 지표가치, ELW는 행사가·만기), 분류 규칙이 그대로 넘어가지 않으며, 무엇보다
**한 가지를 잘하는 이름의 도구가 세 가지를 무난히 하는 도구보다 쓸모 있습니다.**
필요하시면 이슈로 남겨 주세요. 들어볼 만한 이야기입니다.

## 자주 묻는 질문

**실시간인가요?** 아닙니다. 일별 종가이고 하루 정도 늦습니다.

**비용이 드나요?** 아니요. data.go.kr 개발계정은 무료입니다.

**AI 어시스턴트 없이 쓸 수 있나요?** 됩니다. `client.py`·`categories.py`·`returns.py`를 직접
import하세요. MCP 의존성이 없는 순수 파이썬입니다.

**KRX API를 직접 쓰지 않는 이유는?** KRX 자체 오픈API도 있지만 별도 등록이 필요하고 응답
형태가 다릅니다. 공공포털 경유가 키 발급이 쉽고, 데이터는 어차피 KRX 것으로 동일합니다.

**분류가 틀렸어요.** 해당 이름으로 `explain_classification`을 돌려보고, 종목명과 기대한 분류를
이슈로 올려 주세요. 규칙은 평범한 튜플이라 고치기 쉽습니다.

**어떤 `mcp` SDK 버전에서 되나요?** 1.x(`FastMCP`)와 2.x(`MCPServer`) 둘 다 됩니다. import가
버전을 감지합니다.

## 라이선스

MIT — [LICENSE](LICENSE) 참조.
