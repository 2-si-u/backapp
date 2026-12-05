from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base

# PostgreSQL의 Base를 상속받아서 서버가 켜질 때 동기화시킨다 (create_all 로 새 테이블 생성).


class PostReport(Base):
    """커뮤니티 게시글 신고. 회원 1명은 게시글 1개를 한 번만 신고할 수 있다.

    처리 결과는 같은 게시글의 미처리 신고 전체에 함께 기록한다. 원문은 지우지 않고,
    블라인드 시 posts.post_status 를 BLOCKED 로 바꾼다.
    """
    __tablename__ = "post_reports"  # 게시글 신고
    __table_args__ = (
        UniqueConstraint("post_id", "reporter_id", name="uq_post_report_reporter"),
        Index("ix_post_reports_pending", "post_id", postgresql_where=text("report_status = 'PENDING'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)  # 기본키 (PK)
    post_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True)  # 신고 대상 게시글
    reporter_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)  # 신고한 회원
    report_reason: Mapped[str] = mapped_column(String(40), nullable=False)  # 신고 분류 (PostReportReason)
    report_note: Mapped[str] = mapped_column(Text, nullable=False, default="")  # 신고 상세 내용
    report_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))  # 신고 일시
    report_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")  # PENDING · ACTIONED · DISMISSED
    handled_action: Mapped[str | None] = mapped_column(String(16))  # 처리 방식 (BLOCK · KEEP · ASK · DISMISS)
    handled_reason: Mapped[str | None] = mapped_column(Text)  # 처리 사유 (필수 입력, 감사용)
    handled_by: Mapped[str | None] = mapped_column(String(100))  # 처리한 관리자 아이디
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 처리 일시
    # 블라인드 해제 기록. 해제하면 그 게시글의 BLOCK 처리 신고 전체에 함께 남긴다.
    reverted_by: Mapped[str | None] = mapped_column(String(100))  # 해제한 관리자 아이디
    reverted_reason: Mapped[str | None] = mapped_column(Text)  # 해제 사유
    reverted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 해제 일시
