from datetime import datetime, timedelta, timezone
from sqlalchemy import BigInteger, String, Boolean, DateTime, Identity, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.model.pregnancy_model import Pregnancy
    from app.model.doctor_model import Doctor

KST = timezone(timedelta(hours=9))  # UTC+9

class PregnancyCareLink(Base):
    __tablename__ = "pregnancy_care_links"  # 임신·병원·의료진 연결

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    # 이전 코드 연결 이력만 보존합니다. 새 연결 요청에서는 사용하지 않습니다.
    preg_care_link_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    preg_care_link_code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    preg_care_link_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    preg_care_link_requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(KST))
    preg_care_link_request_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    preg_care_link_status: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)  # 연결 상태
    preg_care_link_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 연결 해제 일시
    share_symptoms: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    share_guardian_contacts: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    sharing_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    sharing_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # 관계
    pregnancy_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("pregnancies.id"), nullable=False)  # 외래키 (FK)
    doctor_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("doctors.id"), nullable=False)  # 외래키 (FK)
    pregnancy: Mapped["Pregnancy"] = relationship("Pregnancy", back_populates="pregnancy_care_links")
    doctor: Mapped["Doctor"] = relationship("Doctor", back_populates="pregnancy_care_links")
