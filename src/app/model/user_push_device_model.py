from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.postgresql import Base


class UserPushDevice(Base):
    __tablename__ = "user_push_devices"

    expo_token: Mapped[str] = mapped_column(String(240), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
