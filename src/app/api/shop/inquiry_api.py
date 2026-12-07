from fastapi import APIRouter, Depends, Path, Query, status

from app.dependency.auth_dependency import get_current_user
from app.dependency.shop.optional_user_dependency import get_optional_user
from app.schema.common_schema import ApiResponseDTO, PageResponseDTO
from app.schema.shop.inquiry_schema import InquiryCreateDTO, InquiryDTO
from app.schema.user_schema import UserClaimDTO
from app.service.shop.inquiry_service import InquiryService, get_inquiry_service

router = APIRouter()


# 상품 문의 목록 (비밀글은 작성자 본인만 내용을 볼 수 있습니다.)
@router.get("/products/{product_id}/inquiries", response_model=ApiResponseDTO[PageResponseDTO[InquiryDTO]])
async def get_inquiries(
    product_id: int = Path(gt=0),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=50),
    claims: UserClaimDTO | None = Depends(get_optional_user),
    service: InquiryService = Depends(get_inquiry_service),
):
    result = await service.get_inquiries(product_id, claims.id if claims else None, offset, limit)
    return ApiResponseDTO(success=True, message="상품 문의 조회 성공", data=result)


@router.post("/inquiries", response_model=ApiResponseDTO[None], status_code=status.HTTP_201_CREATED)
async def create_inquiry(
    dto: InquiryCreateDTO,
    claims: UserClaimDTO = Depends(get_current_user),
    service: InquiryService = Depends(get_inquiry_service),
):
    await service.create(claims.id, dto)
    return ApiResponseDTO(success=True, message="상품 문의 작성 성공")
