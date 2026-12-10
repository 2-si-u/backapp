import logging
import os
from datetime import date, datetime

import httpx

from app.enum.support.support_enum import ApplyPeriodTypeEnum, SupportSyncStatusEnum
from app.infrastructure.postgresql import AsyncSessionLocal
from app.infrastructure.support.gov24_client import Gov24Client
from app.model.support.support_sync_model import SupportSyncRun
from app.repository.support.support_lock_repository import support_sync_lock
from app.repository.support.support_policy_repository import SupportPolicyRepository
from app.schema.support.support_policy_schema import SupportPolicyDTO, SupportSyncResultDTO
from app.util.support.support_policy_util import KST, SOURCE_GOV24, UNKNOWN_PERIOD_MAX_AGE, classify, clean, to_policy

# 이번 관련 건수가 기존 활성 건수의 70% 미만이면 급감으로 보고 비활성화하지 않는다.
MIN_KEEP_RATIO = 0.7

logger = logging.getLogger(__name__)


# 지금도 보여줄 정책인지 판단한다.
def is_current(policy: SupportPolicyDTO, today: date) -> bool:
    if policy.apply_end_date:  # 마감일이 있으면 지나지 않아야 한다.
        return policy.apply_end_date >= today
    if policy.apply_period_type == ApplyPeriodTypeEnum.UNKNOWN:  # 수정일도 없으면 최근인지 알 수 없어 제외한다.
        updated = policy.source_updated_at
        return updated is not None and updated.astimezone(KST).date() >= today - UNKNOWN_PERIOD_MAX_AGE
    return True  # 상시, 예산 소진 시까지


class SupportSyncService:
    def __init__(self, repo: SupportPolicyRepository, client: Gov24Client):
        self.repo = repo
        self.client = client

    # 전체 수집 → 필터링 → 변환 → 저장 → 비활성화 → 수집 기록
    async def sync(self) -> SupportSyncResultDTO:
        started = datetime.now(KST)
        services = await self.client.fetch_all("serviceList")
        details = await self.client.fetch_all("serviceDetail")
        conditions = await self.client.fetch_all("supportConditions")
        messages = [result.error for result in (services, details, conditions) if result.error]
        policies, failed = self._convert(services, details, conditions)

        created = updated = deactivated = 0
        active_before = await self.repo.count_active(SOURCE_GOV24)
        if policies:
            created, updated = await self.repo.upsert(policies, started)

        # 전부 성공했고 건수가 급감하지 않았을 때만 사라진 정책을 비활성화한다.
        if messages or failed:
            messages.append("일부 실패가 있어 비활성화를 건너뜁니다.")
        elif not policies or len(policies) < active_before * MIN_KEEP_RATIO:
            messages.append(f"수집 건수 급감(활성 {active_before}건 → 이번 {len(policies)}건)으로 비활성화를 건너뜁니다.")
        else:
            deactivated = await self.repo.deactivate_missing(SOURCE_GOV24, started)

        if not messages:
            status = SupportSyncStatusEnum.SUCCESS
        else:
            status = SupportSyncStatusEnum.PARTIAL if policies else SupportSyncStatusEnum.FAILED
        result = SupportSyncResultDTO(
            status=status, fetched_count=len(services.items), matched_count=len(policies),
            created_count=created, updated_count=updated, deactivated_count=deactivated,
            failed_count=failed, messages=messages,
        )
        self.repo.add_run(SupportSyncRun(
            source=SOURCE_GOV24, started_at=started, finished_at=datetime.now(KST),
            error_message="\n".join(messages) or None, **result.model_dump(exclude={"messages"}),
        ))
        await self.repo.commit()

        for message in messages:
            logger.warning(message)
        logger.info("지원 정책 수집 %s: 받음 %d, 관련 %d, 신규 %d, 수정 %d, 비활성화 %d, 실패 %d",
                    status, result.fetched_count, result.matched_count, created, updated, deactivated, failed)
        return result

    # 관련 있고 지금도 유효한 정책만 골라 DTO 로 바꾼다. (정책 목록, 실패 건수)를 돌려준다.
    def _convert(self, services, details, conditions):
        detail_by_id = {clean(row.get("서비스ID")): row for row in details.items}
        condition_by_id = {clean(row.get("서비스ID")): row for row in conditions.items}
        policies = {}  # 서비스ID 가 중복되면 마지막 것만 남긴다.
        failed = 0
        today = datetime.now(KST).date()
        for service in services.items:
            service_id = clean(service.get("서비스ID"))
            # 상세·조건 수집이 끊겨 짝이 없는 건은 저장하지 않는다 (기존 값이 빈 값으로 덮이는 것을 막는다).
            if (details.error and service_id not in detail_by_id) or (conditions.error and service_id not in condition_by_id):
                failed += 1
                continue
            category = classify(service, condition_by_id.get(service_id, {}))
            if category is None:
                continue
            try:
                policy = to_policy(service, detail_by_id.get(service_id, {}), category)
            except ValueError as error:  # 필수값 누락 등
                failed += 1
                logger.warning("정책 변환 실패 (서비스ID=%s): %s", service_id, type(error).__name__)
                continue
            # 지난 정책은 저장하지 않는다. (이미 저장된 것은 비활성화 대상이 된다.)
            if is_current(policy, today):
                policies[service_id] = policy
        return list(policies.values()), failed


# 이미 수집 중일 때
class SupportSyncRunningError(Exception):
    pass


# 인증키가 설정되지 않았을 때
class SupportApiKeyMissingError(Exception):
    pass


# 수집의 공통 입구(스크립트·관리자 API·스케줄러): 키 확인 → 잠금 → 수집
# needed 를 주면 잠금을 잡은 뒤 물어보고, False 면 수집하지 않고 None 을 돌려준다.
async def run_support_sync(needed=None) -> SupportSyncResultDTO | None:
    api_key = os.getenv("SUPPORT_GOV24_API_KEY", "").strip()
    if not api_key:
        raise SupportApiKeyMissingError("SUPPORT_GOV24_API_KEY 가 설정되지 않았습니다.")
    async with support_sync_lock() as locked:
        if not locked:
            raise SupportSyncRunningError("이미 수집이 실행 중입니다.")
        async with AsyncSessionLocal() as db, httpx.AsyncClient() as http:
            repo = SupportPolicyRepository(db)
            if needed and not await needed(repo):
                return None
            client = Gov24Client(http, api_key, int(os.getenv("SUPPORT_API_MAX_CALLS") or 500))
            return await SupportSyncService(repo, client).sync()
