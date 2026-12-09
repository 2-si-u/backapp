from datetime import datetime, timedelta, timezone
from sqlalchemy import BigInteger, Text, DateTime, Identity, ForeignKey, String, UniqueConstraint, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.model.fetus_model import Fetus
    from app.model.doctor_model import Doctor
    from app.model.pregnancy_risk_model import PregnancyRisk

KST = timezone(timedelta(hours=9))  # UTC+9

class PrenatalRecord(Base):
    __tablename__ = "prenatal_records"  # 병원 검진 기록
    __table_args__ = (UniqueConstraint("doctor_id", "submission_key", name="uq_prenatal_submission"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    pregnancy_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("pregnancies.id"), nullable=False)
    pren_record_title: Mapped[str] = mapped_column(String(100), nullable=False, default="산전 검진", server_default="산전 검진")
    feature_schema_version: Mapped[str] = mapped_column(String(40), nullable=False, default="draft-v1", server_default="draft-v1")
    feature_values: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    submission_key: Mapped[str | None] = mapped_column(String(36))
    payload_hash: Mapped[str | None] = mapped_column(String(64))
    record_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    record_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pren_record_visited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # 검진 일시
    pren_record_confirmed_due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 병원 확인 출산 예정일
    pren_record_examination_notes: Mapped[str | None] = mapped_column(Text)  # 검진 내용
    pren_record_ehg: Mapped[str | None] = mapped_column(Text)  # EHG 수치 (ERD 타입 미정 - 추후 따로 ehg 타입 생성 예정)
    pren_record_test_results: Mapped[str | None] = mapped_column(Text)  # 기존 산모 공개 검사 결과
    pren_record_private_memo: Mapped[str | None] = mapped_column(Text)  # 작성 의료진 전용 메모
    pren_record_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(KST))  # 작성 일시

    # 관계
    fetus_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("fetuses.id"), nullable=True)  # 태아별 검사일 때만 연결
    doctor_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("doctors.id"), nullable=False)  # 외래키 (FK)
    fetus: Mapped["Fetus | None"] = relationship("Fetus", back_populates="prenatal_records")
    doctor: Mapped["Doctor"] = relationship("Doctor", back_populates="prenatal_records")
    pregnancy_risks: Mapped[list["PregnancyRisk"]] = relationship("PregnancyRisk", back_populates="prenatal_record", cascade="all, delete-orphan")
