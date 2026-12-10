from datetime import date, datetime
from sqlalchemy import BigInteger, Date, DateTime, Identity, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base


class SupportPolicy(Base):
    __tablename__ = "support_policies"  # 정부 지원 정책
    # 같은 출처의 같은 정책은 한 번만 저장한다.
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_support_policy_source_external"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    source: Mapped[str] = mapped_column(String(30), nullable=False)  # 출처
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)  # 외부 고유 ID
    title: Mapped[str] = mapped_column(Text, nullable=False)  # 제목
    category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # SupportCategoryEnum
    service_field: Mapped[str | None] = mapped_column(Text)  # 원본의 서비스분야
    summary: Mapped[str | None] = mapped_column(Text)  # 요약
    content: Mapped[str | None] = mapped_column(Text)  # 상세 내용
    target: Mapped[str | None] = mapped_column(Text)  # 지원 대상
    eligibility: Mapped[str | None] = mapped_column(Text)  # 자격 조건
    amount_text: Mapped[str | None] = mapped_column(Text)  # 지원 금액 (정부24는 제공하지 않음)
    apply_method: Mapped[str | None] = mapped_column(Text)  # 신청 방법
    apply_start_date: Mapped[date | None] = mapped_column(Date)  # 신청 시작일
    apply_end_date: Mapped[date | None] = mapped_column(Date)  # 신청 마감일
    apply_period_text: Mapped[str | None] = mapped_column(Text)  # 신청 기간 원문
    apply_period_type: Mapped[str] = mapped_column(String(30), nullable=False)  # ApplyPeriodTypeEnum
    agency: Mapped[str | None] = mapped_column(Text)  # 담당 기관
    contact: Mapped[str | None] = mapped_column(Text)  # 문의처
    region: Mapped[str | None] = mapped_column(Text)  # 지역 (정부24는 제공하지 않음)
    region_code: Mapped[str | None] = mapped_column(String(20))  # 지역 코드 (정부24는 제공하지 않음)
    apply_url: Mapped[str | None] = mapped_column(Text)  # 신청 URL
    source_url: Mapped[str | None] = mapped_column(Text)  # 원본 URL
    source_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 원본 등록일
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 원본 수정일
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # SupportStatusEnum
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # 우리 DB 등록일
    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # 마지막 수집일
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # 내용이 바뀐 마지막 시각
