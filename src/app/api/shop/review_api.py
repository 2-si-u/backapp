from fastapi import APIRouter, Depends, Path, Query, status

from app.dependency.auth_dependency import get_current_user
from app.dependency.shop.optional_user_dependency import get_optional_user
from app.schema.common_schema import ApiResponseDTO
from app.schema.shop.review_schema import ReviewCreateDTO, ReviewListDTO
from app.schema.user_schema import UserClaimDTO
from app.service.shop.review_service import ReviewService, get_review_service

router = APIRouter()


# 리뷰 목록 (평균 별점, 별점별 개수 포함)
@router.get("/products/{product_id}/reviews", response_model=ApiResponseDTO[ReviewListDTO])
async def get_reviews(
    product_id: int = Path(gt=0),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=50),
    claims: UserClaimDTO | None = Depends(get_optional_user),
    service: ReviewService = Depends(get_review_service),
):
    result = await service.get_reviews(product_id, claims.id if claims else None, offset, limit)
    return ApiResponseDTO(success=True, message="리뷰 조회 성공", data=result)


# 리뷰 작성: 결제를 마친 내 주문 상품에 한 번만 쓸 수 있습니다.
@router.post("/reviews", response_model=ApiResponseDTO[None], status_code=status.HTTP_201_CREATED)
async def create_review(
    dto: ReviewCreateDTO,
    claims: UserClaimDTO = Depends(get_current_user),
    service: ReviewService = Depends(get_review_service),
):
    await service.create(claims.id, dto)
    return ApiResponseDTO(success=True, message="리뷰 작성 성공")
