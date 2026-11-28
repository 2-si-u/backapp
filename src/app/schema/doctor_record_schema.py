import math
from datetime import date, datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.config.risk_features import FEATURE_MAP
from app.service.doctor_patient_service import KST

RiskKind = Literal["MATERNAL", "PRETERM"]
ReviewItem = Literal["verify_inputs", "review_context", "plan_follow_up"]


class DoctorRecordCreateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    submission_key: UUID
    visit_date: date
    title: str = Field(min_length=1, max_length=100)
    notes: str = Field(default="", max_length=10000)
    test_results: str = Field(default="", max_length=10000)
    feature_schema_version: Literal["draft-v1"]
    features: dict[str, float | None] = Field(default_factory=dict)
    fetus_id: int | None = Field(default=None, gt=0)

    @field_validator("visit_date")
    @classmethod
    def not_future(cls, value):
        if value > datetime.now(KST).date():
            raise ValueError("미래 검진일은 저장할 수 없습니다.")
        return value

    @field_validator("features", mode="before")
    @classmethod
    def known_measurements(cls, values):
        if not isinstance(values, dict) or set(values) - set(FEATURE_MAP):
            raise ValueError("정의되지 않은 입력 항목이 있습니다.")
        for key, value in values.items():
            spec = FEATURE_MAP[key]
            if value is None:
                continue
            if not spec["enabled"]:
                raise ValueError(f"{spec['label']} 항목은 정의 확정 후 입력할 수 있습니다.")
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"{spec['label']} 값은 유한한 숫자여야 합니다.")
            if not spec["minimum"] <= value <= spec["maximum"] or (spec["step"] == 1 and value != int(value)):
                raise ValueError(f"{spec['label']} 값의 단위와 입력 형식을 확인해 주세요.")
        return values


class RiskReviewUpdateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: int = Field(ge=0)
    note_text: str = Field(default="", max_length=4000)
    checked_items: list[ReviewItem] = Field(default_factory=list, max_length=3)
