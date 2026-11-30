from datetime import datetime
from sqlalchemy import BigInteger, String, DateTime, Identity, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.model.fetus_model import Fetus
    from app.model.doctor_model import Doctor

class PregnancyEndRequest(Base):
    __tablename__ = "pregnancy_end_requests"  # 임신 종료 신청

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    preg_end_request_outcome: Mapped[str | None] = mapped_column(String(40))  # 종료 종류 (조산, 유산, 만삭) - 산모 신청 시 NULL, 의사가 확정
    preg_end_request_ended_on: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 종료 날짜 - 산모 신청 시 NULL, 의사가 확정
    preg_end_request_status: Mapped[str] = mapped_column(String(40), nullable=False, default="CONSIDERING")  # 신청 상태 (수락, 반려, 검토중)
    preg_end_request_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 종료 확정 일시

    # 관계
    fetus_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("fetuses.id"), nullable=False)  # 외래키 (FK)
    doctor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("doctors.id"), nullable=True)  # 외래키 (FK) - 산모 신청 시 NULL, 수락하는 의사로 확정
    closure_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("pregnancy_closures.id"), nullable=True)
    fetus: Mapped["Fetus"] = relationship("Fetus", back_populates="pregnancy_end_requests")
    doctor: Mapped["Doctor | None"] = relationship("Doctor", back_populates="pregnancy_end_requests")
