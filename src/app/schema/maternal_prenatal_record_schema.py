from datetime import date, datetime

from pydantic import BaseModel


class PrenatalRecordSummary(BaseModel):
    id: int
    title: str
    visit_date: date
    doctor_name: str
    hospital_name: str


class PrenatalRecordPage(BaseModel):
    items: list[PrenatalRecordSummary]
    has_more: bool
    total: int = 0  # 전체 진료기록 수 (번호 페이지네이션용)


class PrenatalMeasurement(BaseModel):
    key: str
    label: str
    value: str | int | float
    unit: str


class PrenatalNextVisit(BaseModel):
    title: str
    scheduled_at: datetime


class PrenatalRecordDetail(PrenatalRecordSummary):
    department: str
    notes: str | None
    test_results: str | None
    measurements: list[PrenatalMeasurement]
    next_visit: PrenatalNextVisit | None
