from app.config.shop.shop_config import FREE_SHIPPING_PRICE, POINT_RATE, SHIPPING_FEE
from app.enum.shop.shop_enum import CouponTypeEnum


# 배송비: 상품 금액이 기준 이상이면 무료
def calc_shipping_fee(product_total: int) -> int:
    return 0 if product_total >= FREE_SHIPPING_PRICE else SHIPPING_FEE


# 할인율(%): 할인 전 가격이 없거나 판매가 이하이면 0
def calc_discount_rate(price: int, original_price: int | None) -> int:
    if not original_price or original_price <= price:
        return 0
    return round((original_price - price) * 100 / original_price)


# 적립금
def calc_point(price: int) -> int:
    return int(price * POINT_RATE)


# 쿠폰 할인액: 상품 금액보다 많이 깎이지 않는다.
def calc_coupon_discount(coupon_type: str, value: int, product_total: int) -> int:
    discount = value if coupon_type == CouponTypeEnum.FIXED else product_total * value // 100
    return min(discount, product_total)


# 100% 쿠폰은 배송비까지 무료 (전액 무료)
def is_full_free_coupon(coupon_type: str, value: int) -> bool:
    return coupon_type == CouponTypeEnum.PERCENT and value == 100
