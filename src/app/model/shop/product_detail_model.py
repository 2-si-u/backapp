from sqlalchemy import BigInteger, ForeignKey, Identity, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base


class ProductOption(Base):
    __tablename__ = "product_options"  # 상품 옵션 (색상, 사이즈 등)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    option_name: Mapped[str] = mapped_column(String(100), nullable=False)  # 옵션명
    option_color_code: Mapped[str | None] = mapped_column(String(20))  # 색상 코드
    option_image_url: Mapped[str | None] = mapped_column(Text)  # 옵션 이미지 주소

    # 관계
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False, index=True)  # 외래키 (FK)


class ProductImage(Base):
    __tablename__ = "product_images"  # 상품 이미지 (갤러리, 상세 설명)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    image_url: Mapped[str] = mapped_column(Text, nullable=False)  # 이미지 주소
    image_kind: Mapped[str] = mapped_column(String(20), nullable=False)  # 종류 (MAIN, DETAIL)
    image_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")  # 표시 순서

    # 관계
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False, index=True)  # 외래키 (FK)


class ProductFeature(Base):
    __tablename__ = "product_features"  # 상품 특징 소개

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    feature_title: Mapped[str] = mapped_column(String(200), nullable=False)  # 제목
    feature_description: Mapped[str] = mapped_column(Text, nullable=False)  # 설명

    # 관계
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False, index=True)  # 외래키 (FK)


class ProductSpec(Base):
    __tablename__ = "product_specs"  # 상품 정보표

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    spec_label: Mapped[str] = mapped_column(String(100), nullable=False)  # 항목
    spec_value: Mapped[str] = mapped_column(Text, nullable=False)  # 내용

    # 관계
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False, index=True)  # 외래키 (FK)
