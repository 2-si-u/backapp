from datetime import datetime
from sqlalchemy import BigInteger, DateTime, Identity, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.postgresql import Base


class SupportSyncRun(Base):
    __tablename__ = "support_sync_runs"  # 지원 정책 수집 기록

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    source: Mapped[str] = mapped_column(String(30), nullable=False)  # 출처
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # SupportSyncStatusEnum
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # 시작 시각
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # 종료 시각
    fetched_count: Mapped[int] = mapped_column(Integer, nullable=False)  # API에서 받은 목록 건수
    matched_count: Mapped[int] = mapped_column(Integer, nullable=False)  # 임신·출산·육아 관련 건수
    created_count: Mapped[int] = mapped_column(Integer, nullable=False)  # 신규
    updated_count: Mapped[int] = mapped_column(Integer, nullable=False)  # 수정
    deactivated_count: Mapped[int] = mapped_column(Integer, nullable=False)  # 비활성화
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False)  # 실패
    error_message: Mapped[str | None] = mapped_column(Text)  # 실패·건너뜀 사유
