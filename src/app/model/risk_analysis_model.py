from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Integer, Numeric, String, Text, UniqueConstraint, CheckConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base


class RiskPredictionRun(Base):
    __tablename__ = "risk_prediction_runs"
    __table_args__ = (
        CheckConstraint("score_0_100 IS NULL OR score_0_100 BETWEEN 0 AND 100", name="ck_run_score"),
        CheckConstraint("probability IS NULL OR probability BETWEEN 0 AND 1", name="ck_run_probability"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    prenatal_record_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("prenatal_records.id"), nullable=False, index=True)
    risk_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    record_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="NOT_CONFIGURED")
    feature_schema_version: Mapped[str] = mapped_column(String(40), nullable=False)
    input_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(100))
    output_kind: Mapped[str | None] = mapped_column(String(24))  # PROBABILITY / RISK_INDEX, 미확정은 null
    output_definition: Mapped[str | None] = mapped_column(Text)
    probability: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    score_0_100: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    result_payload: Mapped[dict | None] = mapped_column(JSONB)
    explanation_payload: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    predicted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RiskReviewNote(Base):
    __tablename__ = "risk_review_notes"
    __table_args__ = (UniqueConstraint("prenatal_record_id", "doctor_id", "risk_kind", "record_version", name="uq_risk_review_owner"),)
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    prenatal_record_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("prenatal_records.id"), nullable=False)
    doctor_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("doctors.id"), nullable=False)
    risk_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    record_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    note_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    checked_items: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
