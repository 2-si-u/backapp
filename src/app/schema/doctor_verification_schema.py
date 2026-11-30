import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class DoctorApplicationDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    doctor_name: str = Field(min_length=1, max_length=40)
    doctor_email: str = Field(min_length=3, max_length=255)
    doctor_phone: str = Field(min_length=9, max_length=20)
    hospital_directory_id: int = Field(gt=0)
    doctor_license_number: str = Field(min_length=1, max_length=100)
    confirmed_information: Literal[True]
    confirmed_evidence: Literal[True]

    @field_validator("doctor_email")
    @classmethod
    def email(cls, value):
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("이메일 형식을 확인해 주세요.")
        return value

    @field_validator("doctor_phone")
    @classmethod
    def phone(cls, value):
        if not re.fullmatch(r"(?:0\d{8,10}|\+\d{8,15})", re.sub(r"[\s-]", "", value)):
            raise ValueError("연락처 형식을 확인해 주세요.")
        return value


class AdminLoginDTO(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


class DoctorReviewDTO(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    submission_version: int = Field(gt=0)
    reason: str = Field(default="", max_length=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value):
        return value.strip()
