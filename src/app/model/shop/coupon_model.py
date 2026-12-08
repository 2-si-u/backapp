from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base


class Coupon(Base):
    __tablename__ = "coupons"  # 쿠폰 종류

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    coupon_name: Mapped[str] = mapped_column(String(100), nullable=False)  # 쿠폰명
    coupon_type: Mapped[str] = mapped_column(String(20), nullable=False)  # 할인 방식 (FIXED, PERCENT)
    coupon_value: Mapped[int] = mapped_column(Integer, nullable=False)  # 할인 값 (원 또는 %)
    coupon_min_price: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")  # 사용 가능 최소 상품 금액
    coupon_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 만료 일시 (없으면 기간 제한 없음)


class UserCoupon(Base):
    __tablename__ = "user_coupons"  # 회원이 가진 쿠폰
    __table_args__ = (UniqueConstraint("user_id", "coupon_id", name="uq_user_coupon"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    user_coupon_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 사용 일시 (없으면 미사용)

    # 관계
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)  # 외래키 (FK)
    coupon_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("coupons.id"), nullable=False)  # 외래키 (FK)
