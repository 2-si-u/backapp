"""결제 승인(금액 대조·중복 승인·실패)과 리뷰 작성 권한 검사. 결제 서비스 호출과 DB 는 mock 입니다."""
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app.config.shop.shop_config import KST
from app.model.shop.order_model import ShopOrder, ShopOrderItem
from app.schema.shop.payment_schema import PaymentConfirmDTO
from app.schema.shop.review_schema import ReviewCreateDTO
from app.service.shop.payment_service import PaymentService
from app.service.shop.review_service import ReviewService


def pending_order(**changes):
    return ShopOrder(**({
        "id": 1, "order_number": "N1", "order_status": "PLACED", "order_product_price": 20000, "order_shipping_fee": 0,
        "order_coupon_discount": 0, "order_final_price": 20000, "recipient_name": "홍", "recipient_phone": "010",
        "shipping_address": "서울", "payment_status": "PENDING", "user_id": 7, "user_coupon_id": 5,
        "order_created_at": datetime.now(KST),
        "items": [ShopOrderItem(id=1, product_id=1, item_name="상품", item_option="", item_quantity=2, item_price=10000)],
    } | changes))


class PaymentServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repo = SimpleNamespace(
            find_order_by_number=AsyncMock(return_value=pending_order()),
            set_coupon_used=AsyncMock(), delete_ordered_cart_items=AsyncMock(), commit=AsyncMock(),
        )
        self.service = PaymentService(self.repo)
        self.dto = PaymentConfirmDTO(paymentKey="pk", orderNumber="N1", amount=20000)

    async def test_confirm_marks_paid_and_cleans_up(self):
        with patch("app.service.shop.payment_service.confirm_payment", new=AsyncMock(return_value={"method": "간편결제"})):
            result = await self.service.confirm(7, self.dto)
        self.assertEqual(result.payment_status, "PAID")
        self.assertEqual(result.payment_method, "EASY_PAY")
        self.repo.set_coupon_used.assert_awaited_once_with(5, True)
        self.repo.delete_ordered_cart_items.assert_awaited_once()
        self.repo.commit.assert_awaited_once()

    async def test_confirm_rejects_a_different_amount_without_calling_pg(self):
        with patch("app.service.shop.payment_service.confirm_payment", new=AsyncMock()) as confirm_payment:
            with self.assertRaises(HTTPException) as caught:
                await self.service.confirm(7, PaymentConfirmDTO(paymentKey="pk", orderNumber="N1", amount=1))
        self.assertEqual(caught.exception.status_code, 400)
        confirm_payment.assert_not_awaited()

    async def test_confirm_twice_is_handled_once(self):
        self.repo.find_order_by_number.return_value = pending_order(payment_status="PAID")
        with patch("app.service.shop.payment_service.confirm_payment", new=AsyncMock()) as confirm_payment:
            result = await self.service.confirm(7, self.dto)
        self.assertEqual(result.payment_status, "PAID")
        confirm_payment.assert_not_awaited()
        self.repo.commit.assert_not_awaited()

    async def test_pg_failure_keeps_the_order_pending(self):
        order = pending_order()
        self.repo.find_order_by_number.return_value = order
        failure = AsyncMock(side_effect=HTTPException(status_code=400, detail="카드 한도 초과"))
        with patch("app.service.shop.payment_service.confirm_payment", new=failure):
            with self.assertRaises(HTTPException):
                await self.service.confirm(7, self.dto)
        self.assertEqual(order.payment_status, "PENDING")
        self.repo.commit.assert_not_awaited()


class ReviewServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repo = SimpleNamespace(
            find_order_item=AsyncMock(return_value=(SimpleNamespace(id=1, product_id=1), SimpleNamespace(payment_status="PAID"))),
            exists_review=AsyncMock(return_value=False), add_review=AsyncMock(),
        )
        self.service = ReviewService(self.repo)
        self.dto = ReviewCreateDTO(orderItemId=1, rating=5, title="좋아요", content="만족해요")

    async def test_review_is_saved_for_a_paid_order(self):
        await self.service.create(7, self.dto)
        saved = self.repo.add_review.await_args.args[0]
        self.assertEqual((saved.user_id, saved.product_id, saved.order_item_id), (7, 1, 1))

    async def test_review_is_rejected_for_other_users_unpaid_or_duplicate(self):
        self.repo.find_order_item.return_value = None
        with self.assertRaises(HTTPException) as caught:
            await self.service.create(7, self.dto)
        self.assertEqual(caught.exception.status_code, 404)

        self.repo.find_order_item.return_value = (SimpleNamespace(id=1, product_id=1), SimpleNamespace(payment_status="REFUNDED"))
        with self.assertRaises(HTTPException) as caught:
            await self.service.create(7, self.dto)
        self.assertEqual(caught.exception.status_code, 409)

        self.repo.find_order_item.return_value = (SimpleNamespace(id=1, product_id=1), SimpleNamespace(payment_status="PAID"))
        self.repo.exists_review.return_value = True
        with self.assertRaises(HTTPException) as caught:
            await self.service.create(7, self.dto)
        self.assertEqual(caught.exception.status_code, 409)
        self.repo.add_review.assert_not_awaited()

    def test_rating_must_be_between_one_and_five(self):
        with self.assertRaises(ValueError):
            ReviewCreateDTO(orderItemId=1, rating=6, title="a", content="b")
