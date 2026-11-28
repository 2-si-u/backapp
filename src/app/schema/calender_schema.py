from pydantic import BaseModel, field_validator
from datetime import datetime, timedelta, timezone
from app.enum.calender_enum import CalenderType

# VO (ERD 테이블: calenders / 캘린더)
class CalenderVO(BaseModel):
    id: int

    calender_date: datetime
    calender_memo: str | None = None
    calender_type: CalenderType
    calender_place: str | None = None
    calender_push: bool = False

    pregnancy_id: int


KST = timezone(timedelta(hours=9))  # UTC+9


# 시간대가 없는 값은 KST로 간주하고, 과거 일시는 허용하지 않는다.
def _validate_future_date(value: datetime | None) -> datetime | None:
    if value is None:
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=KST)
    if value <= datetime.now(KST):
        raise ValueError("일정 일시는 현재 시각 이후여야 합니다.")
    return value


# 1. 일정 등록 (pregnancy_id는 받지 않고, 로그인한 회원의 임신 정보로 서버에서 지정)
class CalenderCreateDTO(BaseModel):
    calender_date: datetime
    calender_memo: str | None = None
    calender_type: CalenderType
    calender_place: str | None = None
    calender_push: bool = False  # True면 하루 전 18시, 1시간 전 두 번 알람

    @field_validator("calender_date")
    @classmethod
    def check_calender_date(cls, value: datetime) -> datetime:
        return _validate_future_date(value)


# 2. 일정 수정 (보낸 필드만 수정)
class CalenderUpdateDTO(BaseModel):
    calender_date: datetime | None = None
    calender_memo: str | None = None
    calender_type: CalenderType | None = None
    calender_place: str | None = None
    calender_push: bool | None = None

    @field_validator("calender_date")
    @classmethod
    def check_calender_date(cls, value: datetime | None) -> datetime | None:
        return _validate_future_date(value)


# 3. 일정 응답
class CalenderResponseDTO(BaseModel):
    id: int
    calender_date: datetime
    calender_memo: str | None = None
    calender_type: CalenderType
    calender_place: str | None = None
    calender_push: bool

    class Config:
        from_attributes = True
