from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.postgresql import get_postgresql_db
from app.api.doctor_patient_api import approved_doctor, response
from app.api.doctor_auth_api import check_origin
from app.schema.doctor_auth_schema import DoctorSessionDTO
from app.schema.doctor_record_schema import DoctorRecordCreateDTO, RiskKind, RiskReviewUpdateDTO
from app.service.doctor_record_service import DoctorRecordService
from app.config.risk_features import FEATURES, FEATURE_SCHEMA_VERSION

router = APIRouter()


@router.get("/feature-schema")
async def feature_schema(doctor: DoctorSessionDTO = Depends(approved_doctor)):
    return response({"version": FEATURE_SCHEMA_VERSION, "provisional": True, "features": FEATURES})


@router.get("/pregnancies/{pregnancy_id}/records")
async def records(pregnancy_id: int, doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    return response(await DoctorRecordService(db).records(doctor.id, pregnancy_id))


@router.post("/pregnancies/{pregnancy_id}/records")
async def create_record(pregnancy_id: int, values: DoctorRecordCreateDTO, request: Request,
                        doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    check_origin(request)
    return response(await DoctorRecordService(db).create(doctor.id, pregnancy_id, values))


@router.put("/pregnancies/{pregnancy_id}/records/{record_id}/reviews/{kind}")
async def save_review(pregnancy_id: int, record_id: int, kind: RiskKind, values: RiskReviewUpdateDTO, request: Request,
                      doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    check_origin(request)
    return response(await DoctorRecordService(db).save_review(doctor.id, pregnancy_id, record_id, kind, values))
