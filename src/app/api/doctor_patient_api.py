import os
from urllib.parse import urlsplit
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependency.auth_dependency import get_access_token, get_current_user
from app.infrastructure.postgresql import get_postgresql_db
from app.model.doctor_model import Doctor
from app.repository.hospital_repository import HospitalRepository
from app.schema.common_schema import ApiResponseDTO
from app.schema.user_schema import UserClaimDTO
from app.schema.doctor_auth_schema import DoctorSessionDTO
from app.schema.doctor_patient_schema import CareRequestCreateDTO, CareRequestDecisionDTO
from app.service.doctor_auth_service import SESSION_COOKIE, DoctorAuthService, get_doctor_auth_service
from app.api.doctor_auth_api import check_origin
from app.service.doctor_patient_service import DoctorPatientService
from app.service.auth_service import AuthService, get_auth_service
from app.model.user_model import User

doctor_router = APIRouter()
mother_router = APIRouter()


async def active_mother(request: Request, user: UserClaimDTO = Depends(get_current_user),
                        db: AsyncSession = Depends(get_postgresql_db),
                        auth: AuthService = Depends(get_auth_service)):
    if await auth.is_blacklisted_token(get_access_token(request)):
        raise HTTPException(401, "다시 로그인해 주세요.")
    member = await db.get(User, user.id)
    if not member or not member.user_status or member.user_deleted_at:
        raise HTTPException(403, "이용할 수 없는 회원입니다.")
    return user


def check_mother_origin(request):
    # 모바일 앱은 Bearer 토큰으로 인증합니다. 브라우저가 자동으로 붙이지 않는 헤더라 CSRF 대상이 아니고,
    # 앱 요청에는 Origin 헤더도 없으므로 이 검사를 건너뜁니다.
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return
    frontend = urlsplit(os.getenv("FRONTEND_URL", "http://localhost:3000"))
    if request.headers.get("origin") != f"{frontend.scheme}://{frontend.netloc}":
        raise HTTPException(403, "허용되지 않은 요청입니다.")


def response(data):
    return JSONResponse(ApiResponseDTO(success=True, message="요청 처리 완료", data=data).model_dump(mode="json"),
        headers={"Cache-Control": "no-store"})


async def approved_doctor(request: Request, service: DoctorAuthService = Depends(get_doctor_auth_service)):
    doctor = await service.session(request.cookies.get(SESSION_COOKIE))
    if doctor.verification_status != "APPROVED":
        raise HTTPException(403, "자격 승인 후 이용할 수 있습니다.")
    return doctor


@doctor_router.get("/connections")
async def connections(doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    return response(await DoctorPatientService(db).list_connections(doctor.id))


@doctor_router.post("/requests/{link_id}/decision")
async def decide(link_id: int, values: CareRequestDecisionDTO, request: Request, background: BackgroundTasks,
                 doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    check_origin(request)
    return response(await DoctorPatientService(db).decide(doctor.id, link_id, values.decision, background))


@mother_router.get("/care-hospitals")
async def care_hospitals(query: str = Query(default="", max_length=100),
                         user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    hospitals = await HospitalRepository(db).search_active_directory(query)
    return response([{"id": h.id, "hospital_name": h.hospital_name, "hospital_address": h.hospital_address}
                     for h in hospitals])


@mother_router.get("/doctors")
async def doctors(query: str = Query(default="", max_length=100),
                  user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db),
                  hospital_id: int | None = Query(default=None, gt=0)):
    q = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    statement = select(Doctor.id, Doctor.doctor_name, Doctor.doctor_hospital).where(
        Doctor.doctor_review_status == "APPROVED", Doctor.doctor_status.is_(True), Doctor.doctor_deleted_at.is_(None))
    if q:
        statement = statement.where(or_(Doctor.doctor_name.ilike(f"%{q}%", escape="\\"), Doctor.doctor_hospital.ilike(f"%{q}%", escape="\\")))
    if hospital_id is not None:
        statement = statement.where(Doctor.hospital_id == hospital_id)
    statement = statement.order_by(Doctor.doctor_hospital, Doctor.doctor_name, Doctor.id)
    if hospital_id is None:
        statement = statement.limit(30)
    rows = (await db.execute(statement)).all()
    return response([{"id": d.id, "doctor_name": d.doctor_name, "doctor_hospital": d.doctor_hospital} for d in rows])


@mother_router.post("/{pregnancy_id}/care-requests")
async def create_request(pregnancy_id: int, values: CareRequestCreateDTO, request: Request,
                         user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    check_mother_origin(request)
    return response(await DoctorPatientService(db).create_request(pregnancy_id, user.id, values.doctor_id))


@mother_router.get("/care-context")
async def maternal_context(user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    return response(await DoctorPatientService(db).maternal_context(user.id))


@mother_router.delete("/{pregnancy_id}/care-requests/{link_id}")
async def cancel_request(pregnancy_id: int, link_id: int, request: Request,
                         user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    check_mother_origin(request)
    return response(await DoctorPatientService(db).cancel_request(user.id, pregnancy_id, link_id))
