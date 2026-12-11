from datetime import datetime, timedelta

from fastapi import Depends, HTTPException

from app.config.shop.shop_config import KST, RETURN_PERIOD_DAYS
from app.enum.babyshop_enum import OrderStatusEnum, PaymentStatusEnum
from app.infrastructure.shop.pg_client import cancel_payment
from app.model.shop.address_model import ShippingAddress
from app.model.shop.order_model import ShopOrder, ShopOrderItem
from app.model.shop.return_model import ReturnRequest
from app.repository.shop.order_repository import OrderRepository, get_order_repository
from app.schema.shop.order_schema import (
    AddressCreateDTO, AddressDTO, AddressUpdateDTO, OrderCreateDTO, OrderDTO, ReturnCreateDTO, ReturnDTO,
)
from app.util.shop.order_number_util import generate_order_number
from app.util.shop.order_util import to_order_dto
from app.util.shop.price_util import calc_coupon_discount, calc_shipping_fee, is_full_free_coupon


class OrderService:
    def __init__(self, repo: OrderRepository):
        self.repo = repo

    async def _get_order(self, user_id: int, order_id: int) -> ShopOrder:
        order = await self.repo.find_order(user_id, order_id)
        if order is None:
            raise HTTPException(status_code=404, detail="주문을 찾을 수 없습니다.")
        return order

    async def _get_address(self, user_id: int, address_id: int) -> ShippingAddress:
        address = await self.repo.find_address(user_id, address_id)
        if address is None:
            raise HTTPException(status_code=404, detail="배송지를 찾을 수 없습니다.")
        return address

    # 쿠폰을 쓸 수 있으면 (할인액, 배송비도 무료인지)를 돌려준다. 이미 썼거나 만료됐거나 최소 금액보다 적으면 거절
    async def _get_coupon_discount(self, user_id: int, user_coupon_id: int, product_total: int) -> tuple[int, bool]:
        found = await self.repo.find_user_coupon(user_id, user_coupon_id)
        if found is None:
            raise HTTPException(status_code=404, detail="쿠폰을 찾을 수 없습니다.")
        user_coupon, coupon = found
        expired = coupon.coupon_expires_at is not None and coupon.coupon_expires_at < datetime.now(KST)
        if user_coupon.user_coupon_used_at is not None or expired or product_total < coupon.coupon_min_price:
            raise HTTPException(status_code=400, detail="사용할 수 없는 쿠폰입니다.")
        discount = calc_coupon_discount(coupon.coupon_type, coupon.coupon_value, product_total)
        return discount, is_full_free_coupon(coupon.coupon_type, coupon.coupon_value)

    # 1. 주문 생성 (결제 대기 상태). 금액은 서버가 상품 가격으로 계산한다.
    async def create(self, user_id: int, dto: OrderCreateDTO) -> OrderDTO:
        product_ids = {item.product_id for item in dto.items}
        products = {product.id: product for product in await self.repo.find_visible_products(product_ids)}
        if len(products) != len(product_ids):
            raise HTTPException(status_code=404, detail="판매하지 않는 상품이 포함되어 있습니다.")

        product_total = sum(products[item.product_id].product_price * item.quantity for item in dto.items)
        coupon_discount, free_shipping = 0, False
        if dto.user_coupon_id is not None:
            coupon_discount, free_shipping = await self._get_coupon_discount(user_id, dto.user_coupon_id, product_total)
        shipping_fee = 0 if free_shipping else calc_shipping_fee(product_total)

        order = ShopOrder(
            order_number=generate_order_number(),
            order_status=OrderStatusEnum.PLACED.value,
            payment_status=PaymentStatusEnum.PENDING.value,
            order_product_price=product_total,
            order_shipping_fee=shipping_fee,
            order_coupon_discount=coupon_discount,
            order_final_price=product_total - coupon_discount + shipping_fee,
            recipient_name=dto.recipient_name,
            recipient_phone=dto.recipient_phone,
            shipping_address=dto.shipping_address,
            shipping_request=dto.shipping_request,
            user_id=user_id,
            user_coupon_id=dto.user_coupon_id,
            items=[
                ShopOrderItem(
                    product_id=item.product_id,
                    item_name=products[item.product_id].name,
                    item_image_url=products[item.product_id].product_image_url,
                    item_option=item.option,
                    item_quantity=item.quantity,
                    item_price=products[item.product_id].product_price,
                )
                for item in dto.items
            ],
        )
        await self.repo.add_order(order)
        return to_order_dto(order)

    async def get_orders(self, user_id: int) -> list[OrderDTO]:
        orders = await self.repo.find_orders(user_id)
        reviewed_ids = await self.repo.find_reviewed_item_ids([item.id for order in orders for item in order.items])
        return [to_order_dto(order, reviewed_ids) for order in orders]

    async def get_order(self, user_id: int, order_id: int) -> OrderDTO:
        order = await self._get_order(user_id, order_id)
        reviewed_ids = await self.repo.find_reviewed_item_ids([item.id for item in order.items])
        return to_order_dto(order, reviewed_ids)

    # 2. 주문 취소: 배송 전까지만 가능하고, 결제한 주문은 전액 환불한다.
    async def cancel(self, user_id: int, order_id: int) -> OrderDTO:
        order = await self._get_order(user_id, order_id)
        if order.order_cancelled_at is not None:
            raise HTTPException(status_code=409, detail="이미 취소된 주문입니다.")
        if order.order_status not in (OrderStatusEnum.PLACED.value, OrderStatusEnum.UNSHIPPED.value):
            raise HTTPException(status_code=409, detail="배송이 시작된 주문은 취소할 수 없습니다.")

        if order.payment_status == PaymentStatusEnum.PAID.value:
            await cancel_payment(order.payment_key, "고객 요청 취소")
            order.payment_status = PaymentStatusEnum.REFUNDED.value
            if order.user_coupon_id is not None:
                await self.repo.set_coupon_used(order.user_coupon_id, False)
        order.order_cancelled_at = datetime.now(KST)
        await self.repo.commit()
        return to_order_dto(order)

    # 3. 교환·반품 신청: 배송 완료 후 정해진 기간 안에 한 번만
    async def create_return(self, user_id: int, order_id: int, dto: ReturnCreateDTO) -> ReturnDTO:
        order = await self._get_order(user_id, order_id)
        if order.order_status != OrderStatusEnum.COMPLETE.value or order.order_delivered_at is None or order.order_cancelled_at is not None:
            raise HTTPException(status_code=409, detail="배송이 완료된 주문만 신청할 수 있습니다.")
        if datetime.now(KST) - order.order_delivered_at > timedelta(days=RETURN_PERIOD_DAYS):
            raise HTTPException(status_code=409, detail=f"배송 완료 후 {RETURN_PERIOD_DAYS}일이 지나 신청할 수 없습니다.")
        if await self.repo.find_return(order_id) is not None:
            raise HTTPException(status_code=409, detail="이미 신청한 주문입니다.")

        request = ReturnRequest(return_type=dto.type.value, return_reason=dto.reason, order_id=order_id, user_id=user_id)
        await self.repo.add_return(request)
        return ReturnDTO(
            id=request.id, order_id=order_id, type=request.return_type, reason=request.return_reason,
            status=request.return_status, created_at=request.return_created_at,
        )

    # 4. 배송지
    async def get_addresses(self, user_id: int) -> list[AddressDTO]:
        return [AddressDTO.model_validate(address) for address in await self.repo.find_addresses(user_id)]

    async def create_address(self, user_id: int, dto: AddressCreateDTO) -> AddressDTO:
        if dto.is_default:
            await self.repo.clear_default_addresses(user_id)
        address = ShippingAddress(**dto.model_dump(), user_id=user_id)
        await self.repo.add_address(address)
        return AddressDTO.model_validate(address)

    async def update_address(self, user_id: int, address_id: int, dto: AddressUpdateDTO) -> AddressDTO:
        address = await self._get_address(user_id, address_id)
        changes = dto.model_dump(exclude_unset=True, exclude_none=True)
        if changes.get("is_default"):
            await self.repo.clear_default_addresses(user_id)
        for field, value in changes.items():
            setattr(address, field, value)
        await self.repo.commit()
        return AddressDTO.model_validate(address)

    async def delete_address(self, user_id: int, address_id: int):
        await self.repo.delete_address(await self._get_address(user_id, address_id))


def get_order_service(repo: OrderRepository = Depends(get_order_repository)):
    return OrderService(repo)
