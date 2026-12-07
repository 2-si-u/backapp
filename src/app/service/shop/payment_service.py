from datetime import datetime

from fastapi import Depends, HTTPException

from app.config.shop.shop_config import KST
from app.enum.babyshop_enum import PaymentMethodEnum, PaymentStatusEnum
from app.infrastructure.shop.pg_client import confirm_payment
from app.repository.shop.order_repository import OrderRepository, get_order_repository
from app.schema.shop.order_schema import OrderDTO
from app.schema.shop.payment_schema import PaymentConfirmDTO
from app.util.shop.order_util import to_order_dto

# 결제 서비스가 알려 주는 결제 수단 이름 -> 우리 결제 수단
PAYMENT_METHODS = {
    "카드": PaymentMethodEnum.CARD,
    "계좌이체": PaymentMethodEnum.BANK_TRANSFER,
    "간편결제": PaymentMethodEnum.EASY_PAY,
    "가상계좌": PaymentMethodEnum.VIRTUAL_ACCOUNT,
}


class PaymentService:
    def __init__(self, repo: OrderRepository):
        self.repo = repo

    # 결제 승인: 금액을 주문 금액과 대조한 뒤 결제 서비스에 확정을 요청하고, 주문을 결제 완료로 바꾼다.
    async def confirm(self, user_id: int, dto: PaymentConfirmDTO) -> OrderDTO:
        order = await self.repo.find_order_by_number(user_id, dto.order_number, lock=True)
        if order is None:
            raise HTTPException(status_code=404, detail="주문을 찾을 수 없습니다.")
        if order.payment_status == PaymentStatusEnum.PAID.value:
            return to_order_dto(order)  # 같은 승인 요청이 다시 와도 한 번만 처리한다.
        if order.payment_status != PaymentStatusEnum.PENDING.value or order.order_cancelled_at is not None:
            raise HTTPException(status_code=409, detail="결제할 수 없는 주문입니다.")
        if dto.amount != order.order_final_price:
            raise HTTPException(status_code=400, detail="결제 금액이 주문 금액과 다릅니다.")

        result = await confirm_payment(dto.payment_key, order.order_number, dto.amount)

        order.payment_status = PaymentStatusEnum.PAID.value
        order.payment_key = dto.payment_key
        order.payment_method = PAYMENT_METHODS.get(result.get("method"), PaymentMethodEnum.CARD).value
        order.order_paid_at = datetime.now(KST)
        if order.user_coupon_id is not None:
            await self.repo.set_coupon_used(order.user_coupon_id, True)
        await self.repo.delete_ordered_cart_items(user_id, order.items)
        await self.repo.commit()
        return to_order_dto(order)


def get_payment_service(repo: OrderRepository = Depends(get_order_repository)):
    return PaymentService(repo)
