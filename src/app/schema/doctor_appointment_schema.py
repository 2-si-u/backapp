from typing import Literal
from uuid import UUID
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

AppointmentScope = Literal["upcoming", "past", "cancelled"]


class AppointmentValues(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    scheduled_at: AwareDatetime
    title: str = Field(min_length=1, max_length=200)
    memo: str = Field(default="", max_length=2000)


class AppointmentCreate(AppointmentValues):
    submission_key: UUID


class AppointmentUpdate(AppointmentValues):
    expected_version: int = Field(ge=1)


class AppointmentCancel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
