from datetime import datetime, timezone
from sqlalchemy import BigInteger, Boolean, DateTime, Identity, String
from sqlalchemy.orm import Mapped, mapped_column
from app.infrastructure.postgresql import Base


class AdminAccount(Base):
    """관리자 계정. 비밀번호는 pbkdf2 해시만 저장합니다."""
    __tablename__ = "admin_accounts"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
