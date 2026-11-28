from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base


class PrenatalRecordRevision(Base):
    __tablename__ = "prenatal_record_revisions"
    __table_args__ = (
        UniqueConstraint("prenatal_record_id", "record_version", name="uq_record_revision_version"),
        UniqueConstraint("doctor_id", "submission_key", name="uq_record_revision_submission"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    prenatal_record_id: Mapped[int] = mapped_column(ForeignKey("prenatal_records.id"), nullable=False, index=True)
    record_version: Mapped[int] = mapped_column(Integer, nullable=False)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    submission_key: Mapped[str | None] = mapped_column(String(36), nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
