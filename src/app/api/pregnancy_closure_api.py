from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.postgresql import get_postgresql_db
from app.api.doctor_patient_api import approved_doctor, active_mother, check_mother_origin, response
from app.api.doctor_auth_api import check_origin
from app.schema.doctor_auth_schema import DoctorSessionDTO
from app.schema.user_schema import UserClaimDTO
from app.schema.pregnancy_closure_schema import ClosureCreate, ClosureDecision
from app.service.pregnancy_closure_service import PregnancyClosureService

doctor_router = APIRouter()
mother_router = APIRouter()


@doctor_router.get("/pregnancies/{pregnancy_id}/closure")
async def context(pregnancy_id: int, doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    return response(await PregnancyClosureService(db).context(doctor.id, pregnancy_id))


@doctor_router.post("/pregnancies/{pregnancy_id}/closure")
async def create(pregnancy_id: int, values: ClosureCreate, request: Request,
                 doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    check_origin(request)
    return response(await PregnancyClosureService(db).create(doctor.id, pregnancy_id, values))


@doctor_router.post("/pregnancies/{pregnancy_id}/closure/{closure_id}/cancel")
async def cancel(pregnancy_id: int, closure_id: int, request: Request,
                 doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    check_origin(request)
    return response(await PregnancyClosureService(db).cancel(doctor.id, pregnancy_id, closure_id))


@mother_router.get("/closure-requests")
async def maternal_list(user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    return response(await PregnancyClosureService(db).maternal_list(user.id))


@mother_router.post("/{pregnancy_id}/closure-requests/{closure_id}/decision")
async def decide(pregnancy_id: int, closure_id: int, values: ClosureDecision, request: Request,
                 user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    check_mother_origin(request)
    return response(await PregnancyClosureService(db).decide(user.id, pregnancy_id, closure_id, values))
