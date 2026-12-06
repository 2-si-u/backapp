from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.postgresql import Base


class AppointmentReminder(Base):
    """같은 알림을 서버 재시작이나 다중 워커 때문에 다시 보내지 않도록 기록합니다."""

    __tablename__ = "appointment_reminders"

    reservation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("reservations.id", ondelete="CASCADE"), primary_key=True,
    )
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    delivery_key: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
