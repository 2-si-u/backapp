from fastapi import APIRouter, Depends

from app.dependency.auth_dependency import get_current_user
from app.schema.common_schema import ApiResponseDTO
from app.schema.shop.coupon_schema import CouponDTO
from app.schema.user_schema import UserClaimDTO
from app.service.shop.coupon_service import CouponService, get_coupon_service

router = APIRouter()


# 내 쿠폰 (사용하지 않은 쿠폰이 먼저 나옵니다.)
@router.get("/coupons", response_model=ApiResponseDTO[list[CouponDTO]])
async def get_coupons(claims: UserClaimDTO = Depends(get_current_user), service: CouponService = Depends(get_coupon_service)):
    result = await service.get_coupons(claims.id)
    return ApiResponseDTO(success=True, message="쿠폰 조회 성공", data=result)
