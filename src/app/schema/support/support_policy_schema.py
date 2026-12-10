from datetime import date, datetime
from pydantic import BaseModel, Field

from app.enum.support.support_enum import ApplyPeriodTypeEnum, SupportCategoryEnum, SupportSyncStatusEnum


# API에서 받아 변환한 정책 1건. 이 필드들이 하나라도 달라지면 '수정'으로 본다.
class SupportPolicyDTO(BaseModel):
    source: str
    external_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1)
    category: SupportCategoryEnum
    service_field: str | None = None
    summary: str | None = None
    content: str | None = None
    target: str | None = None
    eligibility: str | None = None
    amount_text: str | None = None
    apply_method: str | None = None
    apply_start_date: date | None = None
    apply_end_date: date | None = None
    apply_period_text: str | None = None
    apply_period_type: ApplyPeriodTypeEnum
    agency: str | None = None
    contact: str | None = None
    region: str | None = None
    region_code: str | None = None
    apply_url: str | None = None
    source_url: str | None = None
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None


# 수집 1회의 결과
class SupportSyncResultDTO(BaseModel):
    status: SupportSyncStatusEnum
    fetched_count: int = 0
    matched_count: int = 0
    created_count: int = 0
    updated_count: int = 0
    deactivated_count: int = 0
    failed_count: int = 0
    messages: list[str] = []
