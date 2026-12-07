from sqlalchemy import BigInteger, Boolean, ForeignKey, Identity, String, Text
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base


class ShippingAddress(Base):
    __tablename__ = "shipping_addresses"  # 배송지

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    recipient_name: Mapped[str] = mapped_column(String(40), nullable=False)  # 받는 사람
    recipient_phone: Mapped[str] = mapped_column(String(30), nullable=False)  # 연락처
    shipping_address: Mapped[str] = mapped_column(Text, nullable=False)  # 주소
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")  # 기본 배송지 여부

    # 관계
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)  # 외래키 (FK)
