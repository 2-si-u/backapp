from datetime import datetime

from app.enum.shop.shop_enum import CouponTypeEnum
from app.schema.shop.base_schema import CamelDTO


# 내 쿠폰 (id 는 회원이 가진 쿠폰의 id 이며, 주문할 때 userCouponId 로 보낸다)
class CouponDTO(CamelDTO):
    id: int
    name: str
    type: CouponTypeEnum
    value: int
    min_price: int
    expires_at: datetime | None = None
    used: bool
