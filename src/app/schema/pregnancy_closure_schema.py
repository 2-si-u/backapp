from datetime import date, datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.service.doctor_patient_service import KST


class ClosureItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fetus_id: int = Field(gt=0)
    outcome: Literal["PREMATUREBIRTH", "ABORTION", "FULLTERM"]
    ended_on: date

    @field_validator("ended_on")
    @classmethod
    def not_future(cls, value):
        if value > datetime.now(KST).date():
            raise ValueError("종료일은 오늘 또는 이전 날짜를 선택해 주세요.")
        return value


class ClosureCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    submission_key: UUID
    items: list[ClosureItem] = Field(min_length=1, max_length=20)
    note: str = Field(default="", max_length=2000)

    @field_validator("items")
    @classmethod
    def unique_fetuses(cls, value):
        if len({item.fetus_id for item in value}) != len(value):
            raise ValueError("같은 태아가 중복되어 있습니다.")
        return value


class ClosureDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["ACCEPT", "REJECT"]
    note: str = Field(default="", max_length=1000)
