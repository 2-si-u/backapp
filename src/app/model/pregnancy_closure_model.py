"""의료진이 요청하고 산모 본인이 확정하는 임신 종료 묶음."""
from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base


class PregnancyClosure(Base):
    __tablename__ = "pregnancy_closures"
    __table_args__ = (UniqueConstraint("doctor_id", "submission_key", name="uq_closure_submission"),)
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pregnancy_id: Mapped[int] = mapped_column(ForeignKey("pregnancies.id"), nullable=False)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="CONSIDERING", server_default="CONSIDERING")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    submission_key: Mapped[str] = mapped_column(String(36), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
