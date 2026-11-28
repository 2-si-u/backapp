from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.postgresql import get_postgresql_db
from app.api.doctor_patient_api import approved_doctor, active_mother, check_mother_origin, response
from app.schema.doctor_auth_schema import DoctorSessionDTO
from app.schema.user_schema import UserClaimDTO
from app.schema.doctor_sharing_schema import MaternalSharingUpdate, GuardianSharingUpdate
from app.service.doctor_sharing_service import DoctorSharingService

doctor_router = APIRouter()
user_router = APIRouter()


@doctor_router.get("/pregnancies/{pregnancy_id}/shared-context")
async def shared_context(pregnancy_id: int, page: int = Query(1, ge=1), page_size: int = Query(5, ge=1, le=20),
                         doctor: DoctorSessionDTO = Depends(approved_doctor), db: AsyncSession = Depends(get_postgresql_db)):
    return response(await DoctorSharingService(db).doctor_context(doctor.id, pregnancy_id, page, page_size))


# active_mother는 활성 로그인 사용자 검증입니다. 실제 소유자/보호자 역할은 DB 관계로 별도 확인합니다.
@user_router.get("/sharing-settings")
async def sharing_settings(user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    service = DoctorSharingService(db)
    return response({"maternal": (await service.maternal_settings(user.id))["settings"],
        "guardian": (await service.guardian_settings(user.id))["settings"]})


@user_router.put("/{pregnancy_id}/doctor-sharing/{doctor_id}")
async def maternal_update(pregnancy_id: int, doctor_id: int, values: MaternalSharingUpdate, request: Request,
                          user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    check_mother_origin(request)
    return response(await DoctorSharingService(db).update_maternal(user.id, pregnancy_id, doctor_id, values))


@user_router.put("/{pregnancy_id}/guardian-contact-sharing")
async def guardian_update(pregnancy_id: int, values: GuardianSharingUpdate, request: Request,
                          user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    check_mother_origin(request)
    return response(await DoctorSharingService(db).update_guardian(user.id, pregnancy_id, values))
