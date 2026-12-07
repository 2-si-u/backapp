"""주문 생성 금액·쿠폰·취소·교환/반품 규칙 검사. 실회원 데이터와 DB 는 쓰지 않습니다."""
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app.config.shop.shop_config import KST, SHIPPING_FEE
from app.model.shop.order_model import ShopOrder
from app.schema.shop.order_schema import OrderCreateDTO, ReturnCreateDTO
from app.service.shop.order_service import OrderService


def product(id, price):
    return SimpleNamespace(id=id, name=f"상품{id}", product_price=price, product_image_url=None)


def create_dto(**changes):
    return OrderCreateDTO(**({
        "items": [{"productId": 1, "quantity": 2}, {"productId": 2, "quantity": 1}],
        "recipientName": "홍길동", "recipientPhone": "010-0000-0000", "shippingAddress": "서울시",
    } | changes))


def saved_order(**changes):
    order = ShopOrder(**({
        "id": 1, "order_number": "N1", "order_status": "PLACED", "order_product_price": 20000, "order_shipping_fee": 0,
        "order_coupon_discount": 0, "order_final_price": 20000, "recipient_name": "홍", "recipient_phone": "010",
        "shipping_address": "서울", "payment_status": "PAID", "payment_key": "pk", "user_id": 7,
        "order_created_at": datetime.now(KST), "items": [],
    } | changes))
    return order


class OrderServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        def add_order(order):
            order.id = 1
            order.order_created_at = datetime.now(KST)
            for number, item in enumerate(order.items, start=1):
                item.id = number

        self.repo = SimpleNamespace(
            find_visible_products=AsyncMock(return_value=[product(1, 10000), product(2, 5000)]),
            find_user_coupon=AsyncMock(return_value=None),
            add_order=AsyncMock(side_effect=add_order),
            find_order=AsyncMock(),
            find_return=AsyncMock(return_value=None),
            add_return=AsyncMock(),
            set_coupon_used=AsyncMock(),
            commit=AsyncMock(),
        )
        self.service = OrderService(self.repo)

    async def test_create_calculates_amounts_on_the_server(self):
        result = await self.service.create(7, create_dto())
        self.assertEqual(result.product_price, 25000)
        self.assertEqual(result.shipping_fee, SHIPPING_FEE)
        self.assertEqual(result.final_price, 25000 + SHIPPING_FEE)
        self.assertEqual([item.price for item in result.items], [10000, 5000])

    async def test_create_rejects_unknown_product(self):
        self.repo.find_visible_products.return_value = [product(1, 10000)]
        with self.assertRaises(HTTPException) as caught:
            await self.service.create(7, create_dto())
        self.assertEqual(caught.exception.status_code, 404)

    async def test_create_applies_coupon_and_rejects_used_one(self):
        coupon = SimpleNamespace(coupon_type="FIXED", coupon_value=3000, coupon_min_price=10000, coupon_expires_at=None)
        self.repo.find_user_coupon.return_value = (SimpleNamespace(user_coupon_used_at=None), coupon)
        result = await self.service.create(7, create_dto(userCouponId=5))
        self.assertEqual(result.coupon_discount, 3000)
        self.assertEqual(result.final_price, 25000 - 3000 + SHIPPING_FEE)

        self.repo.find_user_coupon.return_value = (SimpleNamespace(user_coupon_used_at=datetime.now(KST)), coupon)
        with self.assertRaises(HTTPException) as caught:
            await self.service.create(7, create_dto(userCouponId=5))
        self.assertEqual(caught.exception.status_code, 400)

    async def test_cancel_refunds_paid_order_and_restores_coupon(self):
        self.repo.find_order.return_value = saved_order(user_coupon_id=5)
        with patch("app.service.shop.order_service.cancel_payment", new=AsyncMock()) as cancel_payment:
            result = await self.service.cancel(7, 1)
        cancel_payment.assert_awaited_once()
        self.assertEqual(result.payment_status, "REFUNDED")
        self.assertIsNotNone(result.cancelled_at)
        self.repo.set_coupon_used.assert_awaited_once_with(5, False)

    async def test_cancel_is_rejected_once_shipping_started(self):
        self.repo.find_order.return_value = saved_order(order_status="ONDELIVERY")
        with self.assertRaises(HTTPException) as caught:
            await self.service.cancel(7, 1)
        self.assertEqual(caught.exception.status_code, 409)

    async def test_return_only_after_delivery_within_the_period(self):
        dto = ReturnCreateDTO(type="RETURN", reason="단순 변심")

        self.repo.find_order.return_value = saved_order(order_status="PLACED")
        with self.assertRaises(HTTPException):
            await self.service.create_return(7, 1, dto)

        self.repo.find_order.return_value = saved_order(order_status="COMPLETE", order_delivered_at=datetime.now(KST) - timedelta(days=8))
        with self.assertRaises(HTTPException):
            await self.service.create_return(7, 1, dto)

        self.repo.find_order.return_value = saved_order(order_status="COMPLETE", order_delivered_at=datetime.now(KST) - timedelta(days=1))
        self.repo.add_return.side_effect = lambda request: setattr(request, "id", 3) or setattr(request, "return_created_at", datetime.now(KST)) or setattr(request, "return_status", "REQUESTED")
        result = await self.service.create_return(7, 1, dto)
        self.assertEqual(result.id, 3)
