from fastapi import APIRouter, Depends, Path, Query, Response

from app.dependency.auth_dependency import get_current_user
from app.enum.pregnancy_enum import PregSymptomType
from app.schema.common_schema import ApiResponseDTO
from app.schema.pregnancy_symptom_schema import (
    SymptomDetailResponseDTO, SymptomListResponseDTO, SymptomRecordResponseDTO, SymptomSummaryResponseDTO,
    SymptomTodayResponseDTO, SymptomTodaySaveDTO,
)
from app.schema.user_schema import UserClaimDTO
from app.service.symptom_service import SymptomService, get_symptom_service

# main.py에서 prefix="/pregnancies"로 등록합니다. 증상 기록은 임신 정보(pregnancy_id)에 속합니다.
router = APIRouter()


# 증상 목록: 최신순, 기간(period_days)·증상 필터, offset/limit 으로 "이전 기록 더보기"
# (주의: /today, /summary 는 /{record_id} 보다 먼저 등록해야 합니다.)
@router.get("/{pregnancy_id}/symptoms", response_model=ApiResponseDTO[SymptomListResponseDTO])
async def get_symptom_list(
    response: Response,
    pregnancy_id: int = Path(gt=0),
    period_days: int | None = Query(default=None, ge=1, le=3650, description="최근 N일 (없으면 전체 기간)"),
    symptoms: list[PregSymptomType] = Query(default=[], description="선택한 증상 중 하나라도 가진 기록만"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=6, ge=1, le=50),
    claims: UserClaimDTO = Depends(get_current_user),
    service: SymptomService = Depends(get_symptom_service),
):
    response.headers["Cache-Control"] = "no-store"
    result = await service.list_records(
        claims.id, pregnancy_id, period_days, [s.value for s in symptoms], offset, limit)
    return ApiResponseDTO(success=True, message="증상 목록 조회 성공", data=result)


# 월 증상 요약: 기록한 날, 평균 컨디션, 평균 강도, 자주 나타난 증상, 컨디션 분포 (기본: 이번 달)
@router.get("/{pregnancy_id}/symptoms/summary", response_model=ApiResponseDTO[SymptomSummaryResponseDTO])
async def get_symptom_summary(
    response: Response,
    pregnancy_id: int = Path(gt=0),
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    claims: UserClaimDTO = Depends(get_current_user),
    service: SymptomService = Depends(get_symptom_service),
):
    response.headers["Cache-Control"] = "no-store"
    result = await service.get_summary(claims.id, pregnancy_id, year, month)
    return ApiResponseDTO(success=True, message="월 증상 요약 조회 성공", data=result)


# 증상 기록 페이지 조회: 오늘 작성한 기록 + 최근 증상 기록
@router.get("/{pregnancy_id}/symptoms/today", response_model=ApiResponseDTO[SymptomTodayResponseDTO])
async def get_symptom_today(
    response: Response,
    pregnancy_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: SymptomService = Depends(get_symptom_service),
):
    response.headers["Cache-Control"] = "no-store"
    result = await service.get_today(claims.id, pregnancy_id)
    return ApiResponseDTO(success=True, message="오늘의 증상 기록 조회 성공", data=result)


# 오늘의 증상 기록 저장: 오늘 기록이 있으면 수정, 없으면 등록
@router.put("/{pregnancy_id}/symptoms/today", response_model=ApiResponseDTO[SymptomRecordResponseDTO])
async def save_symptom_today(
    dto: SymptomTodaySaveDTO,
    pregnancy_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: SymptomService = Depends(get_symptom_service),
):
    # pregnancy_id 소유권은 검증된 토큰의 ID로 확인합니다.
    result = await service.save_today(claims.id, pregnancy_id, dto)
    return ApiResponseDTO(success=True, message="오늘의 증상 기록 저장 성공", data=result)


# 증상 기록 수정: 지정한 기록(날짜)의 내용을 고칩니다. (/today 보다 뒤에 둬서 "today" 가 기록 ID로 해석되지 않게 함)
@router.put("/{pregnancy_id}/symptoms/{record_id}", response_model=ApiResponseDTO[SymptomRecordResponseDTO])
async def update_symptom_record(
    dto: SymptomTodaySaveDTO,
    pregnancy_id: int = Path(gt=0),
    record_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: SymptomService = Depends(get_symptom_service),
):
    result = await service.update_record(claims.id, pregnancy_id, record_id, dto)
    return ApiResponseDTO(success=True, message="증상 기록 수정 성공", data=result)


# 증상 기록 상세: 기록 + 이번 주 컨디션 + 이전/다음 기록
@router.get("/{pregnancy_id}/symptoms/{record_id}", response_model=ApiResponseDTO[SymptomDetailResponseDTO])
async def get_symptom_detail(
    response: Response,
    pregnancy_id: int = Path(gt=0),
    record_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: SymptomService = Depends(get_symptom_service),
):
    response.headers["Cache-Control"] = "no-store"
    result = await service.get_detail(claims.id, pregnancy_id, record_id)
    return ApiResponseDTO(success=True, message="증상 기록 상세 조회 성공", data=result)


# 증상 기록 삭제
@router.delete("/{pregnancy_id}/symptoms/{record_id}", response_model=ApiResponseDTO)
async def delete_symptom_record(
    pregnancy_id: int = Path(gt=0),
    record_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: SymptomService = Depends(get_symptom_service),
):
    await service.delete_record(claims.id, pregnancy_id, record_id)
    return ApiResponseDTO(success=True, message="증상 기록 삭제 성공")
