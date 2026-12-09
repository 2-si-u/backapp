import math
from datetime import date, datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from app.config.risk_features import FEATURE_MAP, available_for_version, LEGACY_FEATURE_SCHEMA_VERSION
from app.service.doctor_patient_service import KST
from app.schema.doctor_appointment_schema import AppointmentValues

RiskKind = Literal["MATERNAL", "PRETERM"]
ReviewItem = Literal["verify_inputs", "review_context", "plan_follow_up"]


class DoctorRecordValuesDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    visit_date: date
    title: str = Field(min_length=1, max_length=100)
    notes: str = Field(default="", max_length=20002)  # 기존 공개 내용 두 칸을 합쳐도 보존합니다.
    test_results: str = Field(default="", max_length=10000)
    private_memo: str | None = Field(default=None, max_length=10000)
    feature_schema_version: Literal["draft-v1", "risk-v1"]
    features: dict[str, float | None] = Field(default_factory=dict)

    @field_validator("visit_date")
    @classmethod
    def not_future(cls, value):
        if value > datetime.now(KST).date():
            raise ValueError("미래 검진일은 저장할 수 없습니다.")
        return value

    @field_validator("features", mode="before")
    @classmethod
    def known_measurements(cls, values, info: ValidationInfo):
        if not isinstance(values, dict) or set(values) - set(FEATURE_MAP):
            raise ValueError("정의되지 않은 입력 항목이 있습니다.")
        version = info.data.get("feature_schema_version")
        for key, value in values.items():
            spec = FEATURE_MAP[key]
            if not available_for_version(spec, version):
                raise ValueError(f"{spec['label']} 항목은 이 검진의 입력 항목에 포함되지 않습니다.")
            if value is None:
                continue
            if not spec["enabled"]:
                raise ValueError("원자료 코드의 변환 기준이 확정되지 않았습니다.")
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"{spec['label']} 값은 유한한 숫자여야 합니다.")
            minimum = 0 if version == LEGACY_FEATURE_SCHEMA_VERSION else spec["minimum"]
            if not minimum <= value <= spec["maximum"] or (spec["step"] == 1 and value != int(value)):
                raise ValueError(f"{spec['label']} 값의 단위와 입력 형식을 확인해 주세요.")
        return values


class DoctorRecordCreateDTO(DoctorRecordValuesDTO):
    submission_key: UUID
    fetus_id: int | None = Field(default=None, gt=0)
    next_appointment: AppointmentValues | None = None


class DoctorRecordCorrectionDTO(DoctorRecordValuesDTO):
    submission_key: UUID
    expected_record_version: int = Field(ge=1)
    correction_reason: str = Field(min_length=1, max_length=1000)


class RiskReviewUpdateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: int = Field(ge=0)
    expected_record_version: int = Field(default=1, ge=1)
    note_text: str = Field(default="", max_length=4000)
    checked_items: list[ReviewItem] = Field(default_factory=list, max_length=3)
