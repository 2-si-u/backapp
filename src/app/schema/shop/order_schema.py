from datetime import datetime

from pydantic import Field

from app.config.shop.shop_config import CART_QUANTITY_LIMIT
from app.enum.babyshop_enum import OrderStatusEnum, PaymentMethodEnum, PaymentStatusEnum
from app.enum.shop.shop_enum import ReturnStatusEnum, ReturnTypeEnum
from app.schema.shop.base_schema import CamelDTO


# 주문 요청의 상품 한 줄 (가격은 받지 않고 서버가 정한다)
class OrderItemRequestDTO(CamelDTO):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=CART_QUANTITY_LIMIT)
    option: str = Field(default="", max_length=100)


class OrderCreateDTO(CamelDTO):
    items: list[OrderItemRequestDTO] = Field(min_length=1)
    recipient_name: str = Field(min_length=1, max_length=40)
    recipient_phone: str = Field(min_length=1, max_length=30)
    shipping_address: str = Field(min_length=1)
    shipping_request: str | None = None
    user_coupon_id: int | None = Field(default=None, gt=0)


class OrderItemDTO(CamelDTO):
    id: int
    product_id: int
    name: str
    image_url: str | None = None
    option: str
    quantity: int
    price: int
    reviewed: bool = False  # 이미 리뷰를 썼는지


class OrderDTO(CamelDTO):
    id: int
    order_number: str
    order_status: OrderStatusEnum
    payment_status: PaymentStatusEnum
    payment_method: PaymentMethodEnum | None = None
    product_price: int
    shipping_fee: int
    coupon_discount: int
    final_price: int
    recipient_name: str
    recipient_phone: str
    shipping_address: str
    shipping_request: str | None = None
    created_at: datetime
    paid_at: datetime | None = None
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None
    cancelled_at: datetime | None = None
    items: list[OrderItemDTO]


# 교환·반품 신청
class ReturnCreateDTO(CamelDTO):
    type: ReturnTypeEnum
    reason: str = Field(min_length=1, max_length=1000)


class ReturnDTO(CamelDTO):
    id: int
    order_id: int
    type: ReturnTypeEnum
    reason: str
    status: ReturnStatusEnum
    created_at: datetime


# 배송지
class AddressDTO(CamelDTO):
    id: int
    recipient_name: str
    recipient_phone: str
    shipping_address: str
    is_default: bool


class AddressCreateDTO(CamelDTO):
    recipient_name: str = Field(min_length=1, max_length=40)
    recipient_phone: str = Field(min_length=1, max_length=30)
    shipping_address: str = Field(min_length=1)
    is_default: bool = False


# 일부 항목만 보내도 된다. 보낸 항목만 바뀐다.
class AddressUpdateDTO(CamelDTO):
    recipient_name: str | None = Field(default=None, min_length=1, max_length=40)
    recipient_phone: str | None = Field(default=None, min_length=1, max_length=30)
    shipping_address: str | None = Field(default=None, min_length=1)
    is_default: bool | None = None
