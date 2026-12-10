from fastapi import APIRouter, Depends, Path, Query

from app.enum.support.support_enum import SupportCategoryEnum, SupportSearchScopeEnum, SupportSortEnum
from app.schema.common_schema import ApiResponseDTO, PageResponseDTO
from app.schema.support.support_api_schema import SupportPolicyDetailDTO, SupportPolicyItemDTO
from app.service.support.support_policy_service import SupportPolicyService, get_support_policy_service

router = APIRouter()


# 지원 정책 목록 (babyshop 상품 조회처럼 로그인 없이 볼 수 있습니다.)
@router.get("", response_model=ApiResponseDTO[PageResponseDTO[SupportPolicyItemDTO]])
async def get_support_policies(
    category: SupportCategoryEnum | None = Query(default=None),
    region: str | None = Query(default=None, max_length=30, description="담당 기관명에 포함된 지역 (예: 서울특별시, 강서구)"),
    keyword: str | None = Query(default=None, max_length=50),
    sort: SupportSortEnum = Query(default=SupportSortEnum.LATEST),
    medical: bool = Query(default=False, description="true 면 의료비 관련 정책만"),
    field: list[str] | None = Query(default=None, max_length=10, description="서비스분야 (여러 번 보낼 수 있음)"),
    scope: SupportSearchScopeEnum = Query(default=SupportSearchScopeEnum.ALL, description="검색어를 찾을 범위"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=50),
    service: SupportPolicyService = Depends(get_support_policy_service),
):
    result = await service.get_policies(category, region, keyword, sort, offset, limit, medical, field, scope)
    return ApiResponseDTO(success=True, message="지원 정책 목록 조회 성공", data=result)


# 지원 정책 상세
@router.get("/{policy_id}", response_model=ApiResponseDTO[SupportPolicyDetailDTO])
async def get_support_policy(
    policy_id: int = Path(gt=0),
    service: SupportPolicyService = Depends(get_support_policy_service),
):
    result = await service.get_policy(policy_id)
    return ApiResponseDTO(success=True, message="지원 정책 상세 조회 성공", data=result)
