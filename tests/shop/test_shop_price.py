"""베이비샵 금액 계산 검사."""
import unittest

from app.config.shop.shop_config import FREE_SHIPPING_PRICE, SHIPPING_FEE
from app.enum.shop.shop_enum import CouponTypeEnum
from app.util.shop.mask_util import mask_name
from app.util.shop.price_util import calc_coupon_discount, calc_discount_rate, calc_point, calc_shipping_fee


class ShopPriceTests(unittest.TestCase):
    def test_shipping_fee_is_free_from_the_threshold(self):
        self.assertEqual(calc_shipping_fee(FREE_SHIPPING_PRICE - 1), SHIPPING_FEE)
        self.assertEqual(calc_shipping_fee(FREE_SHIPPING_PRICE), 0)

    def test_discount_rate(self):
        self.assertEqual(calc_discount_rate(25500, 30000), 15)
        self.assertEqual(calc_discount_rate(30000, 30000), 0)
        self.assertEqual(calc_discount_rate(30000, None), 0)

    def test_point_is_one_percent(self):
        self.assertEqual(calc_point(25500), 255)

    def test_coupon_never_exceeds_product_total(self):
        self.assertEqual(calc_coupon_discount(CouponTypeEnum.FIXED, 3000, 10000), 3000)
        self.assertEqual(calc_coupon_discount(CouponTypeEnum.FIXED, 3000, 2000), 2000)
        self.assertEqual(calc_coupon_discount(CouponTypeEnum.PERCENT, 10, 25000), 2500)

    def test_mask_name(self):
        self.assertEqual(mask_name("김민수"), "김**")
        self.assertEqual(mask_name("김"), "김")
