from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Identity, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base


class LicenseForgeryLog(Base):
    """면허증 이미지 위조 AI 판정과 사람의 최종 판정을 한 행에 묶어 남깁니다.

    이미지·이름·연락처는 저장하지 않습니다(의료진 id 와 제출 회차만). 기준선 보정과 성능 검증용입니다.
    """
    __tablename__ = "license_forgery_logs"
    __table_args__ = (UniqueConstraint("doctor_id", "submission_version", name="uq_forgery_log_doctor_version"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    doctor_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("doctors.id"), nullable=False, index=True)
    submission_version: Mapped[int] = mapped_column(Integer, nullable=False)
    ai_score: Mapped[float | None] = mapped_column(Float)
    ai_seg_max: Mapped[float | None] = mapped_column(Float)
    ai_level: Mapped[str | None] = mapped_column(String(16))
    ai_review_thr: Mapped[float | None] = mapped_column(Float)
    ai_high_risk_thr: Mapped[float | None] = mapped_column(Float)
    model_id: Mapped[str | None] = mapped_column(String(64))
    ai_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    human_decision: Mapped[str | None] = mapped_column(String(16))   # APPROVED / REJECTED
    reviewer: Mapped[str | None] = mapped_column(String(100))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
