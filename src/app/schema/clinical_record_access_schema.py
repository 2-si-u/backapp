from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


DirectoryPregnancyStatus = Literal["active", "ended"]


class AccessRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    submission_key: UUID
    purpose: str = Field(min_length=1, max_length=1000)


class AccessDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["APPROVED", "REJECTED"]
    duration_days: Literal[1, 7, 30] = 1
    note: str = Field(default="", max_length=1000)
