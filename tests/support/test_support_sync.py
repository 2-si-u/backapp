"""API 호출(재시도·한도)과 수집 서비스 검사. API 와 DB 는 mock 입니다."""
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
from sqlalchemy.dialects import postgresql

from app.infrastructure.support.gov24_client import FetchResult, Gov24Client
from app.repository.support.support_policy_repository import build_upsert
from app.service.support.support_sync_service import SupportSyncService
from app.util.support.support_policy_util import KST


# 정해 둔 응답을 차례대로 돌려주는 가짜 API 클라이언트를 만든다.
def make_client(*responses, max_calls=500):
    queue, requests = list(responses), []

    def handler(request):
        requests.append(request)
        response = queue.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return Gov24Client(http, "secret-key", max_calls), requests


# 성공 응답 1페이지
def page(data, total):
    return httpx.Response(200, json={"data": data, "totalCount": total, "matchCount": total})


@patch("app.infrastructure.support.gov24_client.asyncio.sleep", new_callable=AsyncMock)
class Gov24ClientTests(unittest.IsolatedAsyncioTestCase):
    # 전체 건수를 채울 때까지 다음 페이지를 읽는다.
    async def test_reads_all_pages(self, sleep):
        client, requests = make_client(page([{"n": 1}], 2), page([{"n": 2}], 2))
        result = await client.fetch_all("serviceList")
        self.assertEqual((len(result.items), result.error), (2, None))
        self.assertEqual([r.url.params["page"] for r in requests], ["1", "2"])

    # 시간 초과와 5xx 는 다시 시도한다.
    async def test_retries_timeout_and_server_error(self, sleep):
        client, _ = make_client(httpx.ReadTimeout("t"), httpx.Response(500), page([{}], 1))
        self.assertIsNone((await client.fetch_all("serviceList")).error)
        self.assertEqual(client.calls, 3)

    # 인증 실패는 다시 시도하지 않고, 오류 문구에 키가 없다.
    async def test_auth_error_is_not_retried_and_hides_key(self, sleep):
        client, _ = make_client(httpx.Response(401))
        result = await client.fetch_all("serviceList")
        self.assertIn("401", result.error)
        self.assertNotIn("secret-key", result.error)
        self.assertEqual(client.calls, 1)

    # 429 가 계속되면 이후 요청을 보내지 않는다.
    async def test_stops_after_quota_exceeded(self, sleep):
        client, requests = make_client(*[httpx.Response(429)] * 4)
        self.assertIn("429", (await client.fetch_all("serviceList")).error)
        self.assertIsNotNone((await client.fetch_all("serviceDetail")).error)
        self.assertEqual(len(requests), 4)

    # 설정한 최대 호출 수를 넘지 않는다.
    async def test_call_budget(self, sleep):
        client, requests = make_client(page([{}], 5), max_calls=1)
        result = await client.fetch_all("serviceList")
        self.assertEqual((len(result.items), len(requests)), (1, 1))
        self.assertIsNotNone(result.error)

    # 중간에 빈 페이지가 오면 실패로 본다.
    async def test_short_result_is_an_error(self, sleep):
        client, _ = make_client(page([{}], 3), page([], 3))
        self.assertIsNotNone((await client.fetch_all("serviceList")).error)


class SyncServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repo = SimpleNamespace(
            count_active=AsyncMock(return_value=2), upsert=AsyncMock(return_value=(1, 1)),
            deactivate_missing=AsyncMock(return_value=3), add_run=Mock(), commit=AsyncMock(),
        )
        recent = datetime.now(KST).strftime("%Y%m%d%H%M%S")
        self.rows = [{"서비스ID": "A", "서비스명": "출산 지원", "수정일시": recent},
                     {"서비스ID": "B", "서비스명": "임신 지원", "수정일시": recent},
                     {"서비스ID": "C", "서비스명": "농업 지원", "수정일시": recent}]

    # serviceList, serviceDetail, supportConditions 순서의 결과를 넣고 수집한다.
    async def run_sync(self, services, details=FetchResult([]), conditions=FetchResult([])):
        client = SimpleNamespace(fetch_all=AsyncMock(side_effect=[services, details, conditions]))
        return await SupportSyncService(self.repo, client).sync()

    # 전부 성공하면 관련 정책만 저장하고 비활성화한다.
    async def test_success(self):
        result = await self.run_sync(FetchResult(self.rows))
        self.assertEqual((result.status, result.fetched_count, result.matched_count), ("SUCCESS", 3, 2))
        self.assertEqual((result.created_count, result.updated_count, result.deactivated_count), (1, 1, 3))
        self.assertEqual([p.external_id for p in self.repo.upsert.await_args.args[0]], ["A", "B"])
        self.repo.commit.assert_awaited_once()

    # 마감일이 지난 정책은 저장하지 않고, 실패로도 세지 않는다.
    async def test_expired_policy_is_excluded(self):
        rows = [{"서비스ID": "OLD", "서비스명": "출산 지원", "신청기한": "2023.01.01~2023.12.31"},
                {"서비스ID": "NEW", "서비스명": "출산 지원", "신청기한": "2023.01.01~2999.12.31"},
                {"서비스ID": "ANY", "서비스명": "임신 지원", "신청기한": "상시신청"}]
        result = await self.run_sync(FetchResult(rows))
        self.assertEqual((result.matched_count, result.failed_count), (2, 0))
        self.assertEqual([p.external_id for p in self.repo.upsert.await_args.args[0]], ["NEW", "ANY"])

    # 기간을 알 수 없으면 최근 1년 안에 수정된 것만 저장한다.
    async def test_unknown_period_needs_recent_update(self):
        def row(service_id, days_ago):
            updated = (datetime.now(KST) - timedelta(days=days_ago)).strftime("%Y%m%d%H%M%S")
            return {"서비스ID": service_id, "서비스명": "출산 지원", "신청기한": "접수기관 별 상이", "수정일시": updated}

        rows = [row("RECENT", 365), row("OLD", 366), {"서비스ID": "NODATE", "서비스명": "출산 지원"},
                row("ALWAYS", 900) | {"신청기한": "상시신청"}]
        await self.run_sync(FetchResult(rows))
        self.assertEqual([p.external_id for p in self.repo.upsert.await_args.args[0]], ["RECENT", "ALWAYS"])

    # 목록이 일부만 오면 받은 것은 저장하되 비활성화하지 않는다.
    async def test_partial_list_skips_deactivation(self):
        result = await self.run_sync(FetchResult(self.rows[:1], "serviceList 2페이지: HTTP 500"))
        self.assertEqual(result.status, "PARTIAL")
        self.repo.upsert.assert_awaited_once()
        self.repo.deactivate_missing.assert_not_awaited()

    # 상세가 끊기면 짝이 없는 건은 저장하지 않고 실패로 센다.
    async def test_missing_detail_is_not_saved(self):
        result = await self.run_sync(FetchResult(self.rows), details=FetchResult([{"서비스ID": "A"}], "끊김"))
        self.assertEqual((result.matched_count, result.failed_count), (1, 2))
        self.repo.deactivate_missing.assert_not_awaited()

    # 필수값이 없는 건은 실패로 세고 비활성화하지 않는다.
    async def test_bad_item(self):
        bad = {"서비스명": "출산 장려", "신청기한": "상시신청"}  # 서비스ID 가 없는 건
        result = await self.run_sync(FetchResult(self.rows + [bad]))
        self.assertEqual(result.failed_count, 1)
        self.repo.deactivate_missing.assert_not_awaited()

    # 관련 건수가 급감하면 비활성화하지 않는다.
    async def test_sharp_drop(self):
        self.repo.count_active.return_value = 100
        result = await self.run_sync(FetchResult(self.rows))
        self.assertEqual((result.status, result.deactivated_count), ("PARTIAL", 0))
        self.repo.deactivate_missing.assert_not_awaited()

    # 아무것도 못 받으면 실패이며 저장·비활성화를 하지 않는다.
    async def test_total_failure(self):
        result = await self.run_sync(FetchResult([], "HTTP 401"))
        self.assertEqual(result.status, "FAILED")
        self.repo.upsert.assert_not_awaited()
        self.repo.deactivate_missing.assert_not_awaited()


class UpsertSqlTests(unittest.TestCase):
    # 중복은 갱신하고, 수정일은 값이 달라진 경우에만 바꾼다.
    def test_upsert_sql(self):
        row = {"source": "GOV24", "external_id": "A", "updated_at": datetime.now(KST)}
        sql = str(build_upsert([row]).compile(dialect=postgresql.dialect()))
        self.assertIn("ON CONFLICT (source, external_id) DO UPDATE", sql)
        self.assertIn("IS DISTINCT FROM excluded.title", sql)
        self.assertIn("updated_at = CASE WHEN", sql)
