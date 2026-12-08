from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Identity, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.config.shop.shop_config import KST
from app.infrastructure.postgresql import Base


class ProductInquiry(Base):
    __tablename__ = "product_inquiries"  # 상품 문의

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    inquiry_type: Mapped[str] = mapped_column(String(30), nullable=False)  # 문의 유형
    inquiry_title: Mapped[str] = mapped_column(String(200), nullable=False)  # 제목
    inquiry_content: Mapped[str] = mapped_column(Text, nullable=False)  # 내용
    inquiry_photos: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list, server_default="{}")  # 사진 주소 목록
    inquiry_is_secret: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")  # 비밀글 여부
    inquiry_status: Mapped[str] = mapped_column(String(30), nullable=False, default="WAITING")  # 답변 상태
    inquiry_answer: Mapped[str | None] = mapped_column(Text)  # 답변 내용
    inquiry_answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 답변 일시
    inquiry_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(KST))  # 작성 일시

    # 관계
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)  # 외래키 (FK)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False, index=True)  # 외래키 (FK)
