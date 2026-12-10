import math
from datetime import datetime

from fastapi import Depends, HTTPException

from app.enum.support.support_enum import SupportCategoryEnum, SupportSortEnum, SupportSearchScopeEnum
from app.repository.support.support_lock_repository import is_support_sync_running
from app.repository.support.support_policy_repository import SupportPolicyRepository, get_support_policy_repository
from app.schema.common_schema import PageResponseDTO
from app.schema.support.support_api_schema import (
    SupportPolicyDetailDTO, SupportPolicyItemDTO, SupportSyncRunDTO, SupportSyncStatusDTO,
)
from app.util.support.support_policy_util import KST


class SupportPolicyService:
    def __init__(self, repo: SupportPolicyRepository):
        self.repo = repo

    # 1. 정책 목록 (카테고리, 의료비, 지역, 검색어, 정렬, 페이지)
    async def get_policies(
        self, category: SupportCategoryEnum | None, region: str | None, keyword: str | None,
        sort: SupportSortEnum, offset: int, limit: int, medical: bool = False,
        fields: list[str] | None = None, scope: SupportSearchScopeEnum = SupportSearchScopeEnum.ALL,
    ) -> PageResponseDTO[SupportPolicyItemDTO]:
        total, rows = await self.repo.find_policies(
            category, (region or "").strip(), (keyword or "").strip(), sort, offset, limit, datetime.now(KST).date(), medical, fields, scope)
        return PageResponseDTO[SupportPolicyItemDTO](
            total_count=total,
            total_pages=max(1, math.ceil(total / limit)),
            offset=offset,
            limit=limit,
            items=[SupportPolicyItemDTO.model_validate(row) for row in rows],
        )

    # 2. 정책 상세
    async def get_policy(self, policy_id: int) -> SupportPolicyDetailDTO:
        row = await self.repo.find_policy(policy_id, datetime.now(KST).date())
        if row is None:
            raise HTTPException(status_code=404, detail="지원 정책을 찾을 수 없습니다.")
        return SupportPolicyDetailDTO.model_validate(row)

    # 3. 관리자: 수집 상태와 마지막 결과
    async def get_sync_status(self) -> SupportSyncStatusDTO:
        run = await self.repo.find_last_run()
        active_count, last_changed_at = await self.repo.summarize()
        return SupportSyncStatusDTO(
            is_running=await is_support_sync_running(self.repo.db),
            active_count=active_count,
            last_changed_at=last_changed_at,
            last_run=SupportSyncRunDTO.model_validate(run) if run else None,
        )


# 의존성 주입용
def get_support_policy_service(repo: SupportPolicyRepository = Depends(get_support_policy_repository)):
    return SupportPolicyService(repo)
