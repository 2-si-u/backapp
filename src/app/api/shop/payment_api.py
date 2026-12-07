from fastapi import APIRouter, Depends

from app.dependency.auth_dependency import get_current_user
from app.schema.common_schema import ApiResponseDTO
from app.schema.shop.order_schema import OrderDTO
from app.schema.shop.payment_schema import PaymentConfirmDTO
from app.schema.user_schema import UserClaimDTO
from app.service.shop.payment_service import PaymentService, get_payment_service

router = APIRouter()


# 결제 승인: 결제창에서 돌아온 뒤 호출합니다. 승인이 끝나야 주문이 결제 완료가 됩니다.
@router.post("/payments/confirm", response_model=ApiResponseDTO[OrderDTO])
async def confirm_payment(
    dto: PaymentConfirmDTO,
    claims: UserClaimDTO = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
):
    result = await service.confirm(claims.id, dto)
    return ApiResponseDTO(success=True, message="결제 승인 성공", data=result)
