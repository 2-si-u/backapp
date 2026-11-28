from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, String, Text, UniqueConstraint, Index, text
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base

SCOPE_VERSION = "CLINICAL_RECORDS_V1"


class ClinicalRecordAccess(Base):
    __tablename__ = "clinical_record_access"
    __table_args__ = (
        UniqueConstraint("doctor_id", "submission_key", name="uq_clinical_access_submission"),
        Index("uq_clinical_access_open", "pregnancy_id", "doctor_id", unique=True,
              postgresql_where=text("status IN ('PENDING', 'APPROVED')")),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pregnancy_id: Mapped[int] = mapped_column(ForeignKey("pregnancies.id"), nullable=False)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False)
    scope_version: Mapped[str] = mapped_column(String(40), default=SCOPE_VERSION, nullable=False)
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_key: Mapped[str] = mapped_column(String(36), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class ClinicalRecordAccessEvent(Base):
    __tablename__ = "clinical_record_access_events"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    access_id: Mapped[int] = mapped_column(ForeignKey("clinical_record_access.id"), nullable=False, index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), nullable=False)
    pregnancy_id: Mapped[int] = mapped_column(ForeignKey("pregnancies.id"), nullable=False)
    record_id: Mapped[int | None] = mapped_column(ForeignKey("prenatal_records.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
