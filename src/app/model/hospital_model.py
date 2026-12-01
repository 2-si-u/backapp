from sqlalchemy import BigInteger, Boolean, CheckConstraint, Identity, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base


class Hospital(Base):
    """지도와 의료진 가입에서 공유하는 통합 기관 목록."""
    __tablename__ = "hospitals"
    __table_args__ = (CheckConstraint("from_delivery_list OR from_obgyn_list", name="ck_hospital_origin"),
        CheckConstraint("from_delivery_list OR hospital_night_service IS NULL", name="ck_hospital_night_origin"))
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    hospital_name: Mapped[str] = mapped_column(Text, nullable=False)
    hospital_type: Mapped[str] = mapped_column(String(40), nullable=False)
    hospital_address: Mapped[str] = mapped_column(Text, nullable=False)
    hospital_phone: Mapped[str | None] = mapped_column(Text)
    hospital_latitude: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    hospital_longitude: Mapped[float | None] = mapped_column(Numeric(asdecimal=False))
    from_delivery_list: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    from_obgyn_list: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hospital_night_service: Mapped[bool | None] = mapped_column(Boolean)
    obgyn_specialist_count: Mapped[int | None] = mapped_column(Integer)
    prenatal_service_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNCONFIRMED")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
