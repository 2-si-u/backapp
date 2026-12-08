"""행정안전부 '대한민국 공공서비스(혜택) 정보' API 호출.

명세: https://infuser.odcloud.kr/api/stages/44436/api-docs
"""
import asyncio
import logging
from typing import NamedTuple

import httpx

BASE_URL = "https://api.odcloud.kr/api/gov24/v3"
PER_PAGE = 500          # 서버의 최대값은 명세에 없다. 적게 돌려줘도 다음 페이지를 계속 읽는다.
TIMEOUT_SECONDS = 20
MAX_RETRIES = 3         # 첫 요청 뒤 다시 시도하는 횟수
BACKOFF_SECONDS = 2     # 2초, 4초, 8초 순으로 늘려 기다린다.
MAX_WAIT_SECONDS = 60

logger = logging.getLogger(__name__)
# 인증키가 주소(query)에 들어가므로 httpx 가 요청 주소를 로그에 남기지 않게 한다.
logging.getLogger("httpx").setLevel(logging.WARNING)


# 한 API의 전체 페이지를 읽은 결과. error 가 있으면 일부만 받은 것이다.
class FetchResult(NamedTuple):
    items: list[dict]
    error: str | None = None


# 호출 실패. 메시지에는 인증키가 들어가지 않는다.
class Gov24Error(Exception):
    pass


class Gov24Client:
    # max_calls: 수집 1회에서 보낼 수 있는 최대 요청 수 (호출 한도 보호)
    def __init__(self, http: httpx.AsyncClient, api_key: str, max_calls: int = 500):
        self.http = http
        self.api_key = api_key
        self.max_calls = max_calls
        self.calls = 0
        self.blocked = False  # 호출 한도에 걸리면 이후 요청을 보내지 않는다.

    # 페이지 1개 요청. 시간 초과·429·5xx 는 기다렸다가 다시 시도한다.
    async def _get_page(self, operation: str, page: int) -> dict:
        params = {"page": page, "perPage": PER_PAGE, "serviceKey": self.api_key}
        for attempt in range(MAX_RETRIES + 1):
            if self.blocked or self.calls >= self.max_calls:
                raise Gov24Error("호출 한도에 도달해 요청을 중단했습니다.")
            self.calls += 1
            wait = BACKOFF_SECONDS * 2 ** attempt
            try:
                response = await self.http.get(f"{BASE_URL}/{operation}", params=params, timeout=TIMEOUT_SECONDS)
            except httpx.TransportError as error:  # 시간 초과, 연결 실패
                reason = type(error).__name__
            else:
                if response.status_code == 200:
                    try:
                        body = response.json()
                    except ValueError:
                        raise Gov24Error("응답이 JSON 형식이 아닙니다.") from None
                    if not isinstance(body, dict) or not isinstance(body.get("data"), list):
                        raise Gov24Error("응답에 data 목록이 없습니다.")
                    return body
                reason = f"HTTP {response.status_code}"
                if response.status_code == 429:
                    retry_after = response.headers.get("Retry-After", "")
                    wait = int(retry_after) if retry_after.isdigit() else wait
                    if attempt == MAX_RETRIES or wait > MAX_WAIT_SECONDS:
                        self.blocked = True
                        raise Gov24Error("호출 한도를 초과했습니다 (HTTP 429).")
                elif response.status_code < 500:  # 401(인증키 오류) 등은 다시 보내도 같다.
                    raise Gov24Error(reason)
            if attempt < MAX_RETRIES:
                logger.warning("%s %s페이지 재시도 %s/%s (%s)", operation, page, attempt + 1, MAX_RETRIES, reason)
                await asyncio.sleep(wait)
        raise Gov24Error(reason)

    # 한 API의 모든 페이지를 읽는다. operation: serviceList, serviceDetail, supportConditions
    async def fetch_all(self, operation: str) -> FetchResult:
        items: list[dict] = []
        page = 1
        while True:
            try:
                body = await self._get_page(operation, page)
                # 조건 없이 조회하므로 matchCount 는 전체 건수와 같다. 없으면 totalCount 를 쓴다.
                total = body.get("matchCount", body.get("totalCount"))
                if not isinstance(total, int):
                    raise Gov24Error("응답에 전체 건수가 없습니다.")
                items.extend(body["data"])
                if len(items) >= total:
                    return FetchResult(items)
                if not body["data"]:
                    raise Gov24Error(f"{total}건 중 {len(items)}건만 받았습니다.")
            except Gov24Error as error:
                return FetchResult(items, f"{operation} {page}페이지: {error}")
            page += 1
