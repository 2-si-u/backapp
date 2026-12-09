from datetime import datetime, timezone
from math import isfinite

from sqlalchemy import select

from app.config.risk_features import FEATURES
from app.model.doctor_model import Doctor
from app.model.prenatal_record_model import PrenatalRecord
from app.model.reservation_model import Reservation
from app.schema.maternal_prenatal_record_schema import (
    PrenatalMeasurement, PrenatalNextVisit, PrenatalRecordDetail, PrenatalRecordSummary,
)
from app.service.doctor_patient_service import KST


SYSTOLIC = "systolic_bp_mmhg"
DIASTOLIC = "diastolic_bp_mmhg"


def record_query(pregnancy_id):
    return select(PrenatalRecord, Doctor).join(Doctor, PrenatalRecord.doctor_id == Doctor.id).where(
        PrenatalRecord.pregnancy_id == pregnancy_id,
    )


def record_summary(record, doctor):
    return PrenatalRecordSummary(
        id=record.id, title=record.pren_record_title,
        visit_date=record.pren_record_visited_at.astimezone(KST).date(),
        doctor_name=doctor.doctor_name, hospital_name=doctor.doctor_hospital,
    )


def record_measurements(values):
    # 수치의 의미나 정상 여부는 추정하지 않고 등록된 항목과 단위만 제공합니다.
    values = values or {}
    numeric = {key: value for key, value in values.items() if type(value) in (int, float) and isfinite(value)}
    pressure_pair = SYSTOLIC in numeric and DIASTOLIC in numeric
    measurements = []
    for field in FEATURES:
        key = field["key"]
        if not field["enabled"] or field.get("input_hidden") or field["source"] == "baseline" or key not in numeric:
            continue
        if pressure_pair and key == SYSTOLIC:
            measurements.append(PrenatalMeasurement(
                key="blood_pressure", label="혈압",
                value=f"{numeric[SYSTOLIC]:g} / {numeric[DIASTOLIC]:g}", unit="mmHg",
            ))
        elif not pressure_pair or key != DIASTOLIC:
            measurements.append(PrenatalMeasurement(
                key=key, label=field["label"], value=numeric[key], unit=field["unit"],
            ))
    return measurements


async def record_detail(db, record, doctor):
    next_visit = None
    # 검진 저장 요청에 같이 포함된 예약만 표시합니다.
    if record.submission_key:
        visit = await db.scalar(select(Reservation).where(
            Reservation.pregnancy_id == record.pregnancy_id, Reservation.doctor_id == record.doctor_id,
            Reservation.submission_key == record.submission_key, Reservation.reservation_status == "SCHEDULED",
            Reservation.reservations_date > datetime.now(timezone.utc),
        ))
        if visit is not None:
            next_visit = PrenatalNextVisit(title=visit.reservations_about, scheduled_at=visit.reservations_date)
    public_notes = "\n\n".join(
        value.strip() for value in (record.pren_record_examination_notes, record.pren_record_test_results)
        if value and value.strip()
    )
    return PrenatalRecordDetail(
        **record_summary(record, doctor).model_dump(),
        department=doctor.doctor_profession, notes=public_notes or None,
        test_results=None,
        measurements=record_measurements(record.feature_values), next_visit=next_visit,
    )
