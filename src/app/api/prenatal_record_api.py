from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.doctor_patient_api import active_mother
from app.infrastructure.postgresql import get_postgresql_db
from app.repository.pregnancy_access import readable_pregnancy_query
from app.model.prenatal_record_model import PrenatalRecord
from app.schema.common_schema import ApiResponseDTO
from app.schema.maternal_prenatal_record_schema import PrenatalRecordDetail, PrenatalRecordPage
from app.schema.user_schema import UserClaimDTO
from app.service.maternal_prenatal_record_service import record_detail, record_query, record_summary

router = APIRouter()


async def require_readable_pregnancy(db, pregnancy_id, user_id):
    # 본인 또는 승인된 보호자만 읽을 수 있습니다. 이 API는 조회만 제공합니다.
    if await db.scalar(readable_pregnancy_query(pregnancy_id, user_id)) is None:
        raise HTTPException(404, "임신 정보를 찾을 수 없어요.")


@router.get("/pregnancies/{pregnancy_id}", response_model=ApiResponseDTO[PrenatalRecordPage])
async def list_records(
    response: Response, pregnancy_id: int = Path(gt=0), page: int = Query(1, ge=1),
    size: int = Query(5, ge=1, le=30), user: UserClaimDTO = Depends(active_mother),
    db: AsyncSession = Depends(get_postgresql_db),
):
    await require_readable_pregnancy(db, pregnancy_id, user.id)
    query = record_query(pregnancy_id).order_by(PrenatalRecord.pren_record_visited_at.desc(), PrenatalRecord.id.desc())
    rows = (await db.execute(query.offset((page - 1) * size).limit(size + 1))).all()
    response.headers["Cache-Control"] = "no-store"
    return ApiResponseDTO(success=True, message="진료기록을 조회했어요.", data=PrenatalRecordPage(
        items=[record_summary(record, doctor) for record, doctor in rows[:size]], has_more=len(rows) > size,
    ))


@router.get("/pregnancies/{pregnancy_id}/{record_id}", response_model=ApiResponseDTO[PrenatalRecordDetail])
async def get_record(
    response: Response, pregnancy_id: int = Path(gt=0), record_id: int = Path(gt=0),
    user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db),
):
    await require_readable_pregnancy(db, pregnancy_id, user.id)
    row = (await db.execute(record_query(pregnancy_id).where(PrenatalRecord.id == record_id))).one_or_none()
    if row is None:
        raise HTTPException(404, "진료기록을 찾을 수 없어요.")
    response.headers["Cache-Control"] = "no-store"
    return ApiResponseDTO(success=True, message="진료기록을 조회했어요.", data=await record_detail(db, *row))
