"""조회·관리자 API, XSS 처리, 중복 실행 방지 검사. DB·Redis·공공 API 는 mock 입니다."""
import unittest
from contextlib import asynccontextmanager
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.api.support import router
from app.repository.support.support_policy_repository import SupportPolicyRepository, visible_conditions, get_support_policy_repository
from app.schema.support.support_policy_schema import SupportSyncResultDTO
from app.service.admin_auth_service import AdminAuthService, get_admin_auth_service, require_admin
from app.service.support.support_sync_service import SupportSyncRunningError, run_support_sync
from app.util.support.support_policy_util import KST
from app.util.support.text_util import to_plain_text, to_safe_url

NOW = datetime(2026, 12, 8, tzinfo=KST)
ADMIN_ORIGIN = {"origin": "http://localhost:3002"}


# 저장된 정책 1건 흉내
def policy_row(**changes):
    return SimpleNamespace(**(dict(
        id=1, source="GOV24", title="출산 지원", category="BIRTH", service_field=None, summary="요약",
        content="<p>지원<script>alert(1)</script></p>", target="<지원대상> 산모", eligibility=None, amount_text=None,
        apply_method=None, apply_period_type="ALWAYS", apply_period_text="상시신청", apply_start_date=None,
        apply_end_date=None, agency="서울특별시 강서구", contact=None, region=None, apply_url="javascript:alert(1)",
        source_url="https://www.gov.kr/a", source_created_at=NOW, source_updated_at=NOW, last_synced_at=NOW,
    ) | changes))


# 지원 정책 라우터만 올린 테스트용 앱
def make_app(repo=None):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_admin_auth_service] = lambda: AdminAuthService(SimpleNamespace(get=AsyncMock(return_value=None)))
    if repo:
        app.dependency_overrides[get_support_policy_repository] = lambda: repo
    return app


class PublicApiTests(unittest.TestCase):
    def setUp(self):
        self.repo = SimpleNamespace(find_policies=AsyncMock(return_value=(21, [policy_row()])),
                                    find_policy=AsyncMock(return_value=policy_row()))
        self.client = TestClient(make_app(self.repo))

    # 로그인 없이 목록을 보고, 필터가 그대로 전달된다.
    def test_list(self):
        response = self.client.get("/support-policies", params={
            "category": "BIRTH", "region": " 서울 ", "keyword": "출산", "sort": "DEADLINE", "limit": 10})
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual((data["total_count"], data["total_pages"]), (21, 3))
        self.assertEqual(data["items"][0]["applyPeriodText"], "상시신청")
        self.assertEqual(self.repo.find_policies.await_args.args[:6], ("BIRTH", "서울", "출산", "DEADLINE", 0, 10))

    # 의료비 조건이 전달되고, 목록에 등록일과 마지막 수집일이 담긴다.
    def test_medical_and_dates(self):
        item = self.client.get("/support-policies?medical=true").json()["data"]["items"][0]
        self.assertIs(self.repo.find_policies.await_args.args[7], True)
        self.assertTrue(item["sourceCreatedAt"] and item["lastSyncedAt"])

    # 시작 예정 사업은 남기고, 서비스분야·검색 범위가 SQL 에 들어간다.
    def test_field_and_scope(self):
        self.client.get("/support-policies?field=a&field=b&scope=TITLE")
        self.assertEqual(self.repo.find_policies.await_args.args[8:10], (["a", "b"], "TITLE"))
        self.assertNotIn("apply_start_date", " ".join(str(c) for c in visible_conditions(date(2026, 12, 9))))

    # 잘못된 값은 422
    def test_validation(self):
        for query in ("limit=51", "offset=-1", "category=X", "sort=X"):
            self.assertEqual(self.client.get(f"/support-policies?{query}").status_code, 422, query)

    # 상세의 HTML 과 위험한 주소는 제거해서 내보낸다.
    def test_detail_is_sanitized(self):
        data = self.client.get("/support-policies/1").json()["data"]
        self.assertEqual(data["content"], "지원")
        self.assertEqual(data["target"], "<지원대상> 산모")
        self.assertIsNone(data["applyUrl"])
        self.assertEqual(data["sourceUrl"], "https://www.gov.kr/a")

    # 없거나 숨긴 정책은 404
    def test_detail_not_found(self):
        self.repo.find_policy.return_value = None
        self.assertEqual(self.client.get("/support-policies/9").status_code, 404)


class SanitizeTests(unittest.TestCase):
    # 태그·이벤트 속성·닫히지 않은 태그가 남지 않는다.
    def test_text(self):
        for value in ('<img src=x onerror=alert(1)>', '<img src=x onerror=alert(1)', '&lt;script&gt;alert(1)&lt;/script&gt;',
                      '<a href="javascript:alert(1)">글</a>'):
            self.assertNotRegex(to_plain_text(value) or "", r"<[a-zA-Z!/]", value)
        self.assertEqual(to_plain_text("만 3세 < 아동 & 부모"), "만 3세 < 아동 & 부모")

    # http/https 주소만 통과한다.
    def test_url(self):
        self.assertEqual(to_safe_url("www.example.or.kr/a"), "https://www.example.or.kr/a")
        for value in ("javascript:alert(1)", "data:text/html,x", "방문 신청", "//evil.com", ""):
            self.assertIsNone(to_safe_url(value), value)


class AdminApiTests(unittest.TestCase):
    # 로그인하지 않으면 두 관리자 API 모두 401 이고 수집이 실행되지 않는다.
    def test_requires_login(self):
        client = TestClient(make_app(SimpleNamespace()))
        with patch("app.api.support.support_admin_api.run_support_sync", new=AsyncMock()) as run:
            for headers in ({}, {"cookie": "nestep_admin_session=forged"}):
                self.assertEqual(client.post("/admin/support-policies/sync", headers=ADMIN_ORIGIN | headers).status_code, 401)
                self.assertEqual(client.get("/admin/support-policies/sync", headers=headers).status_code, 401)
        run.assert_not_awaited()

    # 로그인했어도 허용되지 않은 출처는 403, 실행 중이면 409
    def test_origin_and_duplicate(self):
        app = make_app()
        app.dependency_overrides[require_admin] = lambda: "admin"
        client = TestClient(app)
        result = SupportSyncResultDTO(status="SUCCESS", created_count=2)
        with patch.dict("os.environ", {"ADMIN_FRONTEND_URL": "http://localhost:3002"}), \
                patch("app.api.support.support_admin_api.run_support_sync", new=AsyncMock(return_value=result)) as run:
            self.assertEqual(client.post("/admin/support-policies/sync").status_code, 403)
            run.assert_not_awaited()
            response = client.post("/admin/support-policies/sync", headers=ADMIN_ORIGIN)
            self.assertEqual(response.json()["data"]["created_count"], 2)
            run.side_effect = SupportSyncRunningError("이미 수집이 실행 중입니다.")
            self.assertEqual(client.post("/admin/support-policies/sync", headers=ADMIN_ORIGIN).status_code, 409)


class RunLockTests(unittest.IsolatedAsyncioTestCase):
    # 잠금을 얻지 못하면 수집을 시작하지 않는다.
    async def test_locked(self):
        @asynccontextmanager
        async def busy():
            yield False

        with patch.dict("os.environ", {"SUPPORT_GOV24_API_KEY": "k"}), \
                patch("app.service.support.support_sync_service.support_sync_lock", busy), \
                patch("app.service.support.support_sync_service.Gov24Client") as client:
            with self.assertRaises(SupportSyncRunningError):
                await run_support_sync()
        client.assert_not_called()


class QueryTests(unittest.IsolatedAsyncioTestCase):
    # 활성·미마감 조건, 검색어 이스케이프, 마감 임박순 정렬이 SQL 에 들어간다.
    async def test_list_sql(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=0),
                             scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [])))
        await SupportPolicyRepository(db).find_policies(None, "서울", "100%", "DEADLINE", 0, 10, date(2026, 12, 8))
        compiled = db.scalars.await_args.args[0].compile(dialect=postgresql.dialect())
        sql = str(compiled)
        self.assertIn("support_policies.status =", sql)
        self.assertIn("apply_end_date >=", sql)
        self.assertIn("ORDER BY support_policies.apply_end_date ASC NULLS LAST", sql)
        self.assertIn("100/%", compiled.params.values())
        await SupportPolicyRepository(db).find_policies(None, "", "", "LATEST", 0, 10, date(2026, 12, 8), medical=True)
        self.assertIn("의료비", db.scalars.await_args.args[0].compile(dialect=postgresql.dialect()).params.values())
        self.assertIn("ORDER BY support_policies.source_created_at DESC", str(db.scalars.await_args.args[0].compile(dialect=postgresql.dialect())))
