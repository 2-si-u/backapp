from datetime import datetime
from sqlalchemy import BigInteger, Text, DateTime, Identity, ForeignKey, String, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.model.doctor_model import Doctor
    from app.model.pregnancy_model import Pregnancy

class Reservation(Base):
    __tablename__ = "reservations"  # 병원 예약
    __table_args__ = (UniqueConstraint("doctor_id", "submission_key", name="uq_reservation_submission"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    reservations_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # 예약 일시
    reservations_about: Mapped[str] = mapped_column(Text, nullable=False)  # 검사 종류
    reservation_status: Mapped[str] = mapped_column(String(16), default="SCHEDULED", server_default="SCHEDULED")
    reservation_memo: Mapped[str] = mapped_column(Text, default="", server_default="")
    maternal_memo: Mapped[str | None] = mapped_column(Text)
    maternal_place: Mapped[str | None] = mapped_column(Text)
    created_by_mother: Mapped[bool] = mapped_column(default=False, server_default="false")
    reservation_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    reservation_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reservation_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reservation_cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_key: Mapped[str | None] = mapped_column(String(36), nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # 관계
    doctor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("doctors.id"), nullable=True)  # 외래키 (FK)
    pregnancy_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("pregnancies.id"), nullable=True)  # 외래키 (FK)
    doctor: Mapped["Doctor | None"] = relationship("Doctor", back_populates="reservations")
    pregnancy: Mapped["Pregnancy | None"] = relationship("Pregnancy", back_populates="reservations")
