"""API 응답 DTO. 외부에서 받은 글과 주소는 여기서 안전하게 바뀐 뒤 나간다."""
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict
from pydantic.alias_generators import to_camel

from app.enum.support.support_enum import ApplyPeriodTypeEnum, SupportCategoryEnum, SupportSyncStatusEnum
from app.util.support.text_util import to_plain_text, to_safe_url

SafeText = Annotated[str | None, BeforeValidator(to_plain_text)]
SafeUrl = Annotated[str | None, BeforeValidator(to_safe_url)]


# 웹·앱이 쓰는 camelCase 로 내보내는 DTO 의 공통 부모
class SupportCamelDTO(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


# 목록 1건
class SupportPolicyItemDTO(SupportCamelDTO):
    id: int
    title: SafeText
    category: SupportCategoryEnum
    summary: SafeText
    agency: SafeText
    apply_period_type: ApplyPeriodTypeEnum
    apply_period_text: SafeText
    apply_start_date: date | None
    apply_end_date: date | None
    source_updated_at: datetime | None
    source_created_at: datetime | None  # 신규 표시에 사용
    last_synced_at: datetime            # 마지막 업데이트 표시에 사용


# 상세
class SupportPolicyDetailDTO(SupportPolicyItemDTO):
    source: str
    service_field: SafeText
    content: SafeText
    target: SafeText
    eligibility: SafeText
    amount_text: SafeText
    apply_method: SafeText
    contact: SafeText
    region: SafeText
    apply_url: SafeUrl
    source_url: SafeUrl


# 수집 기록 1건
class SupportSyncRunDTO(SupportCamelDTO):
    status: SupportSyncStatusEnum
    started_at: datetime
    finished_at: datetime
    fetched_count: int
    matched_count: int
    created_count: int
    updated_count: int
    deactivated_count: int
    failed_count: int
    error_message: str | None


# 관리자용 수집 상태
class SupportSyncStatusDTO(SupportCamelDTO):
    is_running: bool                    # 지금 수집 중인지
    active_count: int                   # 활성 정책 수
    last_changed_at: datetime | None    # 정책 내용이 마지막으로 바뀐 시각
    last_run: SupportSyncRunDTO | None  # 마지막으로 끝난 수집 (없으면 null)
