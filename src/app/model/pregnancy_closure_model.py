"""의료진이 요청하고 산모 본인이 확정하는 임신 종료 묶음."""
from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base


class PregnancyClosure(Base):
    __tablename__ = "pregnancy_closures"
    __table_args__ = (UniqueConstraint("doctor_id", "submission_key", name="uq_closure_submission"),)  # 같은 의사가 같은 저장 요청 키로 중복 생성하지 못하게 하는 고유 제약
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    pregnancy_id: Mapped[int] = mapped_column(ForeignKey("pregnancies.id"), nullable=False)  # 외래키 (FK): 종료 대상 임신
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), nullable=False)  # 외래키 (FK): 종료를 요청한 의사
    status: Mapped[str] = mapped_column(String(16), default="CONSIDERING", server_default="CONSIDERING")  # 묶음 상태 (CONSIDERING 검토중, ACCEPT 수락, REJECT 반려, CANCELLED 의사 취소)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())  # 요청 일시 (DB 현재 시각)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")  # 의사가 남긴 요청 메모
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # 산모 결정(수락·반려) 또는 의사 취소 일시
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)  # 외래키 (FK): 결정한 산모(사용자)
    decision_note: Mapped[str] = mapped_column(Text, default="", server_default="")  # 산모가 남긴 결정 메모
    submission_key: Mapped[str] = mapped_column(String(36), nullable=False)  # 중복 저장 방지용 요청 키 (UUID)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # 요청 내용의 해시 (같은 키로 다른 내용이 들어오는 것을 감지)
