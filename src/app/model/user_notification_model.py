from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다 (create_all 로 새 테이블 생성).


class UserNotification(Base):
    """회원 앱 내 알림함. 지금은 게시글 블라인드 · 수정 요청 · 블라인드 해제 알림에 쓴다."""
    __tablename__ = "user_notifications"  # 회원 알림
    __table_args__ = (Index("ix_user_notifications_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)  # 받는 회원
    notification_type: Mapped[str] = mapped_column(String(40), nullable=False)  # POST_BLOCKED · POST_EDIT_REQUESTED · POST_UNBLOCKED
    title: Mapped[str] = mapped_column(String(200), nullable=False)  # 알림 제목
    body: Mapped[str] = mapped_column(Text, nullable=False)  # 알림 내용 (처리 사유 포함)
    link: Mapped[str | None] = mapped_column(String(300))  # 눌렀을 때 이동할 앱 경로
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))  # 생성 일시
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 읽은 일시 (NULL 이면 안 읽음)
