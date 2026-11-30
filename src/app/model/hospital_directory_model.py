from datetime import date
from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, Identity, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base


class HospitalDirectory(Base):
    """의료진 가입 시 소속을 고르는 후보 기관. 분만 가능 여부를 뜻하지 않습니다."""
    __tablename__ = "hospital_directory"
    __table_args__ = (
        UniqueConstraint("source_name", "source_hospital_id", name="uq_hospital_directory_source"),
        CheckConstraint("obgyn_specialist_count >= 0", name="ck_hospital_directory_specialist_count"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source_hospital_id: Mapped[str] = mapped_column(String(256), nullable=False)
    hospital_name: Mapped[str] = mapped_column(Text, nullable=False)
    hospital_type: Mapped[str] = mapped_column(String(40), nullable=False)
    hospital_address: Mapped[str] = mapped_column(Text, nullable=False)
    hospital_phone: Mapped[str | None] = mapped_column(Text)
    hospital_latitude: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    hospital_longitude: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    department_code: Mapped[str] = mapped_column(String(10), nullable=False)
    department_name: Mapped[str] = mapped_column(String(40), nullable=False)
    obgyn_specialist_count: Mapped[int] = mapped_column(Integer, nullable=False)
    prenatal_service_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNCONFIRMED", server_default="UNCONFIRMED")
    source_name: Mapped[str] = mapped_column(String(40), nullable=False)
    source_reference_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
