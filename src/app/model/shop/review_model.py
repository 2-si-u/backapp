from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.config.shop.shop_config import KST
from app.infrastructure.postgresql import Base


class ShopReview(Base):
    __tablename__ = "shop_reviews"  # 상품 리뷰 (주문 상품 하나당 하나)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    review_rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 별점 (1~5)
    review_title: Mapped[str] = mapped_column(String(200), nullable=False)  # 제목
    review_content: Mapped[str] = mapped_column(Text, nullable=False)  # 내용
    review_photos: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list, server_default="{}")  # 사진 주소 목록
    review_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(KST))  # 작성 일시

    # 관계
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)  # 외래키 (FK)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False, index=True)  # 외래키 (FK)
    order_item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_order_items.id"), nullable=False, unique=True)  # 외래키 (FK)
