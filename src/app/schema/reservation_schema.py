from pydantic import BaseModel
from datetime import datetime

# VO (ERD 테이블: reservations / 병원 예약)
class ReservationVO(BaseModel):
    id: int

    reservations_date: datetime
    reservations_about: str
    reservation_memo: str = ""
    maternal_memo: str | None = None
    maternal_place: str | None = None
    created_by_mother: bool = False

    doctor_id: int | None = None
    pregnancy_id: int | None = None
