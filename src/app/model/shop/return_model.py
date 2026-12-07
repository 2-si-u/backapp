from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, String, Text
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.config.shop.shop_config import KST
from app.infrastructure.postgresql import Base


class ReturnRequest(Base):
    __tablename__ = "return_requests"  # 교환·반품 신청 (주문 하나당 한 번)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    return_type: Mapped[str] = mapped_column(String(20), nullable=False)  # 구분 (EXCHANGE, RETURN)
    return_reason: Mapped[str] = mapped_column(Text, nullable=False)  # 사유
    return_status: Mapped[str] = mapped_column(String(20), nullable=False, default="REQUESTED")  # 처리 상태
    return_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(KST))  # 신청 일시

    # 관계
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_orders.id"), nullable=False, unique=True)  # 외래키 (FK)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)  # 외래키 (FK)
