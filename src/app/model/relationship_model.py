from datetime import datetime, timedelta, timezone
from sqlalchemy import BigInteger, String, Boolean, DateTime, Identity, ForeignKey, Index, Integer, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다.
from app.infrastructure.postgresql import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.model.pregnancy_model import Pregnancy
    from app.model.user_model import User

KST = timezone(timedelta(hours=9))  # UTC+9

class Relationship(Base):
    __tablename__ = "relationship"  # 임신·보호자 연결
    # 보호자 한 명의 기본 산모는 하나만 허용합니다.
    __table_args__ = (
        Index("uq_relationship_default_per_user", "user_id", unique=True,
              postgresql_where=text("relationship_is_default"), sqlite_where=text("relationship_is_default")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    relationship_status: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # 승인 상태
    relationship_access_scope: Mapped[str] = mapped_column(String(120), nullable=False)  # 기록 열람 범위
    relationship_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 승인 일시(산모 최종 승인 시점에 자동 갱신)
    relationship_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 관계 해제 일시
    relationship_is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")  # 보호자가 고른 기본 산모
    share_contact_with_doctors:Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    contact_sharing_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    contact_sharing_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # 관계
    pregnancy_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("pregnancies.id"), nullable=False)  # 외래키 (FK)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)  # 외래키 (FK)
    pregnancy: Mapped["Pregnancy"] = relationship("Pregnancy", back_populates="relationships")
    user: Mapped["User"] = relationship("User", back_populates="relationships")
