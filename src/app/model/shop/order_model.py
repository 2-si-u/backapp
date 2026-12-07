from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.config.shop.shop_config import KST
from app.infrastructure.postgresql import Base


class ShopOrder(Base):
    __tablename__ = "shop_orders"  # 베이비샵 주문 (여러 상품을 한 번에 결제)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    order_number: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)  # 주문번호 (결제 서비스의 주문 ID)
    order_status: Mapped[str] = mapped_column(String(30), nullable=False, default="PLACED")  # 배송 상태
    order_product_price: Mapped[int] = mapped_column(Integer, nullable=False)  # 상품 금액 합계
    order_shipping_fee: Mapped[int] = mapped_column(Integer, nullable=False)  # 배송비
    order_coupon_discount: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")  # 쿠폰 할인액
    order_final_price: Mapped[int] = mapped_column(Integer, nullable=False)  # 결제해야 할 금액
    recipient_name: Mapped[str] = mapped_column(String(40), nullable=False)  # 받는 사람
    recipient_phone: Mapped[str] = mapped_column(String(30), nullable=False)  # 연락처
    shipping_address: Mapped[str] = mapped_column(Text, nullable=False)  # 배송지
    shipping_request: Mapped[str | None] = mapped_column(Text)  # 배송 요청사항
    payment_method: Mapped[str | None] = mapped_column(String(30))  # 결제 수단
    payment_status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING")  # 결제 상태
    payment_key: Mapped[str | None] = mapped_column(String(200), unique=True)  # 결제 서비스의 결제 키
    order_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(KST))  # 주문 일시
    order_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 결제 일시
    order_shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 배송 시작 일시
    order_delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 배송 완료 일시
    order_cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 취소 일시

    # 관계
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)  # 외래키 (FK)
    user_coupon_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("user_coupons.id"))  # 외래키 (FK)
    items: Mapped[list["ShopOrderItem"]] = relationship("ShopOrderItem", back_populates="order", cascade="all, delete-orphan")


class ShopOrderItem(Base):
    __tablename__ = "shop_order_items"  # 베이비샵 주문 상품 (주문 당시의 이름·가격을 그대로 보관)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    item_name: Mapped[str] = mapped_column(String(200), nullable=False)  # 주문 당시 상품명
    item_image_url: Mapped[str | None] = mapped_column(Text)  # 주문 당시 이미지 주소
    item_option: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")  # 선택 옵션
    item_quantity: Mapped[int] = mapped_column(Integer, nullable=False)  # 수량
    item_price: Mapped[int] = mapped_column(Integer, nullable=False)  # 주문 당시 판매가 (개당)

    # 관계
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_orders.id"), nullable=False, index=True)  # 외래키 (FK)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False)  # 외래키 (FK)
    order: Mapped["ShopOrder"] = relationship("ShopOrder", back_populates="items")
