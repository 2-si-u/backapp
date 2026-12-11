from datetime import date, datetime
from sqlalchemy import BigInteger, Date, DateTime, Identity, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base


class PregnancyGuide(Base):
    __tablename__ = "pregnancy_guides"  # 임신정보 안내 글

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    guide_key: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)  # 화면에서 쓰는 글 ID
    category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # 분류 (임신 준비 등)
    title: Mapped[str] = mapped_column(String(200), nullable=False)  # 제목
    summary: Mapped[str] = mapped_column(Text, nullable=False)  # 요약
    sections: Mapped[list] = mapped_column(JSONB, nullable=False)  # [{"title": 소제목, "content": [문단]}]
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)  # 출처 이름
    source_url: Mapped[str] = mapped_column(Text, nullable=False)  # 원문 링크
    collected_at: Mapped[date | None] = mapped_column(Date)  # 자료 정리일
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # 보여 주는 순서
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())  # 등록일
