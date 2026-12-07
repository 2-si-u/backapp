from sqlalchemy import BigInteger, ForeignKey, Identity, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base


class CartItem(Base):
    __tablename__ = "cart_items"  # 장바구니
    __table_args__ = (UniqueConstraint("user_id", "product_id", "cart_option", name="uq_cart_user_product_option"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    cart_option: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")  # 선택 옵션 (없으면 빈 문자열)
    cart_quantity: Mapped[int] = mapped_column(Integer, nullable=False)  # 수량

    # 관계
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)  # 외래키 (FK)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False)  # 외래키 (FK)


class Wishlist(Base):
    __tablename__ = "wishlists"  # 좋아요
    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uq_wishlist_user_product"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)

    # 관계
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)  # 외래키 (FK)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False)  # 외래키 (FK)
